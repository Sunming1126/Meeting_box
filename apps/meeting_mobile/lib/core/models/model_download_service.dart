import 'dart:io';
import 'dart:isolate';
import 'package:crypto/crypto.dart';
import 'package:flutter/services.dart';
import 'model_manifest.dart';

Future<bool> _verifyPaths(List<({String path, int size, String hash})> paths) =>
    Isolate.run(() async {
      for (final entry in paths) {
        final file = File(entry.path);
        if (!await file.exists() || await file.length() != entry.size) {
          return false;
        }
        if ((await sha256.bind(file.openRead()).first).toString() !=
            entry.hash) {
          return false;
        }
      }
      return true;
    });

class ModelDownloadService {
  ModelDownloadService(this.directory, {this.files = phoneModelFiles});
  final Directory directory;
  final List<MobileModelFile> files;
  HttpClient? _client;
  bool _cancelled = false;
  bool _downloading = false;
  Future<void>? _install;

  /// No network or large Dart byte buffer: Android extracts and verifies on a worker.
  Future<void> ensureBundled() =>
      _install ??= _ensureBundled().whenComplete(() => _install = null);
  Future<void> _ensureBundled() async {
    if (await verify()) return;
    await const MethodChannel(
      'localmeeting/device',
    ).invokeMethod<void>('installBundledAsr', {'directory': directory.path});
    if (!await verify()) throw StateError('内置模型校验失败，请重新安装完整APK');
  }

  Future<bool> verify() async {
    final paths = files
        .map(
          (f) => (
            path: '${directory.path}/${f.name}',
            size: f.bytes,
            hash: f.sha256,
          ),
        )
        .toList();
    return _verifyPaths(paths);
  }

  void cancel() {
    _cancelled = true;
    _client?.close(force: true);
  }

  Future<void> download(
    String boxBase, {
    void Function(int received, int total)? onProgress,
  }) async {
    if (_downloading) throw StateError('模型正在初始化');
    _downloading = true;
    _cancelled = false;
    _client = HttpClient()..connectionTimeout = const Duration(seconds: 12);
    final total = files.fold<int>(0, (n, f) => n + f.bytes);
    var done = 0;
    try {
      await directory.create(recursive: true);
      for (final entry in files) {
        if (_cancelled) throw StateError('模型初始化已暂停，可继续下载');
        final target = File('${directory.path}/${entry.name}');
        if (await target.exists() &&
            await target.length() == entry.bytes &&
            (await sha256.bind(target.openRead()).first).toString() ==
                entry.sha256) {
          done += entry.bytes;
          onProgress?.call(done, total);
          continue;
        }
        final part = File('${target.path}.part');
        var offset = await part.exists() ? await part.length() : 0;
        if (offset > entry.bytes) {
          await part.delete();
          offset = 0;
        }
        if (offset < entry.bytes) {
          final uri = Uri.parse(
            '$boxBase/api/models/mobile-asr/files/${entry.id}',
          );
          final request = await _client!.getUrl(uri);
          if (offset > 0) {
            request.headers.set(HttpHeaders.rangeHeader, 'bytes=$offset-');
          }
          final response = await request.close().timeout(
            const Duration(seconds: 30),
          );
          if (response.statusCode != 200 && response.statusCode != 206) {
            throw HttpException('盒子未提供模型文件（${response.statusCode}），请更新盒子服务');
          }
          if (response.statusCode == 206) {
            final range =
                response.headers.value(HttpHeaders.contentRangeHeader) ?? '';
            final match = RegExp(
              r'^bytes (\d+)-(\d+)/(\d+)$',
            ).firstMatch(range);
            if (match == null ||
                int.parse(match[1]!) != offset ||
                int.parse(match[3]!) != entry.bytes) {
              throw StateError('模型续传范围不匹配');
            }
          } else {
            offset = 0;
          }
          final sink = part.openWrite(
            mode: offset > 0 ? FileMode.append : FileMode.write,
          );
          var received = offset;
          try {
            await for (final bytes in response.timeout(
              const Duration(seconds: 30),
            )) {
              if (_cancelled) throw StateError('模型初始化已暂停');
              received += bytes.length;
              if (received > entry.bytes) throw StateError('模型文件超过清单大小');
              sink.add(bytes);
              onProgress?.call(done + received, total);
            }
            await sink.flush();
          } finally {
            await sink.close();
          }
        }
        if (await part.length() != entry.bytes ||
            (await sha256.bind(part.openRead()).first).toString() !=
                entry.sha256) {
          await part.delete();
          throw StateError('模型校验失败，请重新下载');
        }
        await part.rename(target.path);
        done += entry.bytes;
      }
      if (!await verify()) throw StateError('模型初始化未完整完成');
    } finally {
      _client?.close(force: true);
      _client = null;
      _downloading = false;
    }
  }
}
