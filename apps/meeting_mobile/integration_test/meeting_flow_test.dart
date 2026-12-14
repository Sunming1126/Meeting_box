import 'dart:async';
import 'dart:io';
import 'dart:math';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:meeting_mobile/main.dart';
import 'package:meeting_mobile/meeting.dart';

class FixtureRecorder extends Recorder {
  final stream = StreamController<Uint8List>.broadcast();

  @override
  Stream<Uint8List> get audio => stream.stream;
  @override
  Future<void> start() async {}
  @override
  Future<void> stop() async {}
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets(
    'account, live meeting, summary, history, recording and box status',
    (tester) async {
      const endpoint = String.fromEnvironment(
        'QA_BOX',
        defaultValue: 'http://10.0.2.2:8191',
      );
      const fixture = String.fromEnvironment(
        'QA_FIXTURE',
        defaultValue: 'http://10.0.2.2:8192/meeting-fixture.wav',
      );
      final name = 'qa-${DateTime.now().millisecondsSinceEpoch}';
      final password = base64Password();
      Finder key(String value) => find.byKey(Key(value));
      Finder tab(String value) => find
          .descendant(of: find.byType(GlassTabBar), matching: find.text(value))
          .hitTestable()
          .first;

      Future<void> until(bool Function() condition, {int seconds = 45}) async {
        final deadline = DateTime.now().add(Duration(seconds: seconds));
        while (!condition()) {
          if (DateTime.now().isAfter(deadline)) {
            throw TimeoutException('等待 App 状态超时');
          }
          await tester.pump(const Duration(milliseconds: 100));
          await Future<void>.delayed(const Duration(milliseconds: 100));
        }
        await tester.pump(const Duration(milliseconds: 350));
      }

      final native = MeetingController(
        autoDiscovery: false,
        requireAccount: true,
      );
      await native.init();
      await native.connect(endpoint);
      expect(native.connected, isTrue, reason: native.error);
      expect(
        await MeetingApi(endpoint).call('/health'),
        containsPair('auth_required', true),
      );
      await expectLater(
        MeetingApi(endpoint).call('/api/meetings'),
        throwsA(
          isA<MeetingRequestError>().having((e) => e.status, 'status', 401),
        ),
      );
      await native.login(name, password);
      expect(native.account, name);
      await native.start('Android 原生麦克风验收');
      expect(native.recording, isTrue, reason: native.error);
      await Future<void>.delayed(const Duration(seconds: 2));
      await native.toggleMic();
      expect(native.muted, isTrue);
      await Future<void>.delayed(const Duration(seconds: 2));
      await native.toggleMic();
      expect(native.muted, isFalse);
      await native.end();
      expect(native.current?['samples'], greaterThan(16000));
      expect(native.ending, isFalse, reason: native.error);
      await until(
        () => native.current?['summary_state'] != 'running',
        seconds: 240,
      );
      await native.logout();
      native.dispose();

      await LiquidGlassWidgets.initialize();
      final recorder = FixtureRecorder();
      final c = MeetingController(
        recorder: recorder,
        autoDiscovery: false,
        requireAccount: true,
      );
      await tester.pumpWidget(
        LiquidGlassWidgets.wrap(child: MeetingApp(controller: c)),
      );
      await until(() => key('login').evaluate().isNotEmpty);
      expect(find.text('登录 / 注册'), findsOneWidget);
      await c.connect(endpoint);
      await tester.pump();
      await expectLater(
        MeetingApi(endpoint).call(
          '/api/account',
          json: {'account': name, 'password': 'wrong-password'},
        ),
        throwsA(
          isA<MeetingRequestError>().having((e) => e.status, 'status', 401),
        ),
      );
      await tester.enterText(key('account'), name);
      await tester.enterText(key('password'), password);
      await tester.tap(key('login'));
      await until(() => c.account == name && !c.busy);
      expect(find.byType(GlassTabBar), findsOneWidget);
      expect(tab('首页'), findsOneWidget);
      expect(tab('历史会议'), findsOneWidget);
      expect(tab('我的'), findsOneWidget);

      final client = HttpClient();
      final response = await (await client.getUrl(Uri.parse(fixture))).close();
      expect(response.statusCode, 200);
      final wav = Uint8List.fromList(
        await response.expand((chunk) => chunk).toList(),
      );
      client.close();
      final headers = ByteData.sublistView(wav);
      var offset = 12;
      while (String.fromCharCodes(wav.sublist(offset, offset + 4)) != 'data') {
        final length = headers.getUint32(offset + 4, Endian.little);
        offset += 8 + length + length % 2;
      }
      final audio = Uint8List.sublistView(
        wav,
        offset + 8,
        offset + 8 + headers.getUint32(offset + 4, Endian.little),
      );

      await tester.tap(key('liveCaptions'));
      await tester.pump();
      await tester.tap(key('liveCaptions'));
      await tester.pump();
      const title = '离线会议流程验收';
      await tester.enterText(key('meetingTitle'), title);
      await tester.testTextInput.receiveAction(TextInputAction.done);
      await tester.tap(key('startMeeting'));
      await until(() => c.recording && !c.busy);
      for (var i = 0; i < audio.length; i += 32000) {
        recorder.stream.add(
          Uint8List.sublistView(audio, i, min(i + 32000, audio.length)),
        );
        await Future<void>.delayed(const Duration(milliseconds: 25));
      }
      await c.writes;
      await c.pump();
      expect(c.segments, isNotEmpty, reason: c.error);
      expect(c.recording, isTrue);
      await tester.pump();
      expect(find.text('实时转写'), findsOneWidget);
      await tester.tap(key('endMeeting'));
      await tester.pumpAndSettle();
      await tester.tap(key('endConfirm'));
      await until(() => !c.ending && c.current?['state'] == 'done');
      await until(() => c.current?['summary_state'] != 'running', seconds: 240);
      expect(c.current?['summary_state'], 'done', reason: c.error);
      expect(c.current?['summary'], isNotEmpty);
      final id = c.id;
      final original = await Directory.systemTemp.createTemp('qa_audio');
      final downloaded = File('${original.path}/recording.wav');
      await c.api.downloadRecording(id, downloaded);
      expect((await downloaded.readAsBytes()).sublist(44), audio);
      await downloaded.delete();
      await original.delete();

      final second = await MeetingApi(endpoint).call(
        '/api/account',
        json: {'account': '$name-other', 'password': password},
      );
      final secondApi = MeetingApi(endpoint, token: second['token']);
      expect(await secondApi.call('/api/meetings'), isEmpty);
      await expectLater(
        secondApi.call('/api/meetings/$id'),
        throwsA(
          isA<MeetingRequestError>().having((e) => e.status, 'status', 404),
        ),
      );
      await secondApi.call('/api/logout', json: {});

      await tester.tap(tab('历史会议'));
      await until(() => key('history-$id').evaluate().isNotEmpty);
      await tester.tap(key('history-$id'));
      await until(() => key('summaryText').evaluate().isNotEmpty);
      expect(find.text('AI 会议总结'), findsOneWidget);
      await tester.tap(key('openRecording'));
      await until(() => key('playRecording').evaluate().isNotEmpty);
      expect(find.text('转写原文'), findsOneWidget);
      await tester.tap(key('playRecording'));
      await until(() => find.text('暂停播放').evaluate().isNotEmpty);
      await tester.tap(find.text('暂停播放'));
      await until(() => find.text('播放录音').evaluate().isNotEmpty);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tester.pageBack();
      await tester.pumpAndSettle();

      await tester.tap(tab('我的'));
      await until(
        () => c.box != null && key('profileAccount').evaluate().isNotEmpty,
      );
      expect(find.text(name), findsOneWidget);
      expect(c.box?['memory_available'], greaterThan(0));
      expect(c.box?['disk_free'], greaterThan(0));
      final restarted = MeetingController(
        autoDiscovery: false,
        requireAccount: true,
      );
      await restarted.init();
      expect(restarted.account, name);
      await restarted.connect(endpoint);
      expect(restarted.history.any((doc) => doc['id'] == id), isTrue);
      restarted.dispose();
      await tester.ensureVisible(key('logout'));
      await tester.tap(key('logout'));
      await until(() => key('login').evaluate().isNotEmpty);
      await tester.pumpWidget(const SizedBox());
      await recorder.stream.close();
    },
    timeout: const Timeout(Duration(minutes: 12)),
  );
}

String base64Password() {
  final random = Random.secure();
  return List.generate(
    24,
    (_) => String.fromCharCode(97 + random.nextInt(26)),
  ).join();
}
