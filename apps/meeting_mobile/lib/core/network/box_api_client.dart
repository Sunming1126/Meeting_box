import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:meeting_mobile/core/errors/meeting_request_error.dart';

class MeetingApi {
  MeetingApi(
    this.base, {
    this.timeout = const Duration(seconds: 45),
    this.token = '',
  });
  final String base;
  final Duration timeout;
  final String token;
  Future<dynamic> call(
    String path, {
    Object? json,
    Uint8List? pcm,
    int? seq,
    bool archiveOnly = false,
  }) async {
    final client = HttpClient()..connectionTimeout = timeout;
    try {
      final request = await client
          .openUrl(
            json != null || pcm != null ? 'POST' : 'GET',
            Uri.parse('$base$path'),
          )
          .timeout(timeout);
      if (token.isNotEmpty) {
        request.headers.set('Authorization', 'Bearer $token');
      }
      if (pcm != null) {
        request.contentLength = pcm.length;
        request.headers.set('Content-Type', 'application/octet-stream');
        request.headers.set('X-Sequence', '$seq');
        if (archiveOnly) request.headers.set('X-Archive-Only', '1');
        request.add(pcm);
      } else if (json != null) {
        final bytes = utf8.encode(jsonEncode(json));
        request.contentLength = bytes.length;
        request.headers.contentType = ContentType.json;
        request.add(bytes);
      }
      final response = await request.close().timeout(timeout);
      final body = jsonDecode(
        await utf8.decoder.bind(response).join().timeout(timeout),
      );
      if (response.statusCode >= 400) {
        throw MeetingRequestError(
          response.statusCode,
          body['error'] ?? '请求失败（${response.statusCode}）',
        );
      }
      return body;
    } finally {
      client.close(force: true);
    }
  }

  Future<void> downloadRecording(String id, File file) =>
      downloadAudio('/api/meetings/$id/audio', file);

  Future<void> downloadAudio(String path, File file) async {
    final client = HttpClient()..connectionTimeout = timeout;
    try {
      final request = await client.getUrl(Uri.parse('$base$path'));
      request.headers.set('Authorization', 'Bearer $token');
      final response = await request.close().timeout(timeout);
      if (response.statusCode != 200) {
        throw Exception('无法读取原始录音（${response.statusCode}）');
      }
      await response.timeout(timeout).pipe(file.openWrite());
    } finally {
      client.close(force: true);
    }
  }
}
