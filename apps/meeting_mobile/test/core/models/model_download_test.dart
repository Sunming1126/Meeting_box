import 'dart:convert';
import 'dart:io';
import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/core/models/model_download_service.dart';
import 'package:meeting_mobile/core/models/model_manifest.dart';

void main() {
  test(
    'model initialization resumes only a matching HTTP range and verifies SHA256 before activation',
    () async {
      final dir = await Directory.systemTemp.createTemp('model-resume-');
      final bytes = utf8.encode('verified-model-data');
      final entry = MobileModelFile(
        'test',
        'test.onnx',
        bytes.length,
        sha256.convert(bytes).toString(),
      );
      await File(
        '${dir.path}/test.onnx.part',
      ).writeAsBytes(bytes.take(5).toList());
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      server.listen((r) async {
        expect(r.headers.value(HttpHeaders.rangeHeader), 'bytes=5-');
        r.response.statusCode = 206;
        r.response.headers.set(
          HttpHeaders.contentRangeHeader,
          'bytes 5-${bytes.length - 1}/${bytes.length}',
        );
        r.response.add(bytes.sublist(5));
        await r.response.close();
      });
      final models = ModelDownloadService(dir, files: [entry]);
      expect(await models.verify(), false);
      await models.download('http://127.0.0.1:${server.port}');
      expect(await models.verify(), true);
      expect(await File('${dir.path}/test.onnx.part').exists(), false);
      expect(await File('${dir.path}/test.onnx').readAsBytes(), bytes);
      await server.close(force: true);
      await dir.delete(recursive: true);
    },
  );
  test('corrupted model is never published as ready', () async {
    final dir = await Directory.systemTemp.createTemp('model-bad-');
    final expected = utf8.encode('correct-data');
    final entry = MobileModelFile(
      'test',
      'test.onnx',
      expected.length,
      sha256.convert(expected).toString(),
    );
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    server.listen((r) async {
      r.response.add(List.filled(expected.length, 0));
      await r.response.close();
    });
    final models = ModelDownloadService(dir, files: [entry]);
    await expectLater(
      models.download('http://127.0.0.1:${server.port}'),
      throwsStateError,
    );
    expect(await models.verify(), false);
    expect(await File('${dir.path}/test.onnx').exists(), false);
    await server.close(force: true);
    await dir.delete(recursive: true);
  });
}
