import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:meeting_mobile/main.dart';
import 'package:meeting_mobile/meeting.dart';

class SmokeRecorder extends Recorder {
  SmokeRecorder(this.directory);
  final String directory;
  @override
  Future<Doc> settings() async => {'files': directory};
  @override
  Future<void> save(String base) async {}
  @override
  Stream<Uint8List> get audio => const Stream.empty();
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'module extraction preserves history, summary and transcript navigation',
    (tester) async {
      await LiquidGlassWidgets.initialize();
      final directory = await Directory.systemTemp.createTemp('module-smoke-');
      final doc = <String, dynamic>{
        'id': '11111111111111111111111111111111',
        'title': '模块迁移验收会议',
        'created': 1796191200,
        'state': 'done',
        'summary_state': 'done',
        'summary': '保留原有会议详情和原文导航。',
        'has_audio': false,
        'segments': [
          {'id': 1, 'start': 0, 'end': 2, 'text': '旧会议逐字稿仍然可读。'},
        ],
      };
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      server.listen((request) async {
        final Object body = switch (request.uri.path) {
          '/health' => {'service': 'rk3588-meeting', 'status': 'ready'},
          '/api/meetings' => [doc],
          '/api/meetings/11111111111111111111111111111111' => doc,
          _ => <String, dynamic>{},
        };
        request.response.headers.contentType = ContentType.json;
        request.response.write(jsonEncode(body));
        await request.response.close();
      });
      final controller = MeetingController(
        recorder: SmokeRecorder(directory.path),
        autoDiscovery: false,
      );
      await tester.pumpWidget(
        LiquidGlassWidgets.wrap(child: MeetingApp(controller: controller)),
      );
      Future<void> until(bool Function() predicate) async {
        for (var i = 0; i < 100; i++) {
          await tester.pump(const Duration(milliseconds: 100));
          if (predicate()) return;
          await Future<void>.delayed(const Duration(milliseconds: 50));
        }
        fail('UI condition timed out: ${controller.error}');
      }

      await until(() => controller.spool != null);
      await controller.connect('http://127.0.0.1:${server.port}');
      expect(controller.connected, true, reason: controller.error);
      await tester.pump(const Duration(milliseconds: 300));
      await tester.tap(
        find
            .descendant(
              of: find.byType(GlassTabBar),
              matching: find.text('历史会议'),
            )
            .hitTestable()
            .first,
      );
      await until(
        () =>
            find.byKey(ValueKey('history-${doc['id']}')).evaluate().isNotEmpty,
      );
      await tester.tap(find.byKey(ValueKey('history-${doc['id']}')));
      await until(
        () => find.byKey(const Key('summaryText')).evaluate().isNotEmpty,
      );
      await tester.tap(find.byKey(const Key('openRecording')));
      await until(() => find.text('旧会议逐字稿仍然可读。').evaluate().isNotEmpty);
      expect(find.text('此会议没有保存原始录音'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      await server.close(force: true);
      await directory.delete(recursive: true);
    },
    timeout: const Timeout(Duration(minutes: 2)),
  );
}
