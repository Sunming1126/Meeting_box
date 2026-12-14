import 'dart:async';
import 'dart:math';
import 'dart:typed_data';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:meeting_mobile/main.dart';
import 'package:meeting_mobile/meeting.dart';
import 'package:meeting_mobile/groups.dart';

class RoomTestRecorder extends Recorder {
  final frames = StreamController<Uint8List>.broadcast();
  @override
  Stream<Uint8List> get audio => frames.stream;
  @override
  Future<void> start() async {}
  @override
  Future<void> startLive() async {}
  @override
  Future<void> stop() async {}
  @override
  Future<void> mute(bool value) async {}
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets(
    'new account, organization, invitation, room and speaker transcript',
    (tester) async {
      const box = String.fromEnvironment(
        'QA_GROUP_BOX',
        defaultValue: 'http://10.0.2.2:8292',
      );
      const fixture = String.fromEnvironment(
        'QA_FIXTURE',
        defaultValue: 'http://10.0.2.2:8192/meeting-fixture.wav',
      );
      final suffix = DateTime.now().millisecondsSinceEpoch;
      final pass = List.generate(
        24,
        (_) => String.fromCharCode(97 + Random.secure().nextInt(26)),
      ).join();

      Future<void> until(Finder finder, {int seconds = 35}) async {
        final deadline = DateTime.now().add(Duration(seconds: seconds));
        while (finder.evaluate().isEmpty) {
          if (DateTime.now().isAfter(deadline)) {
            throw StateError('Missing: $finder');
          }
          await tester.pump(const Duration(milliseconds: 150));
          await Future<void>.delayed(const Duration(milliseconds: 120));
        }
        await tester.pump(const Duration(milliseconds: 450));
      }

      await LiquidGlassWidgets.initialize();
      final recorder = RoomTestRecorder();
      addTearDown(recorder.frames.close);
      final c = MeetingController(
        recorder: recorder,
        autoDiscovery: false,
        requireAccount: true,
      );
      await tester.pumpWidget(
        LiquidGlassWidgets.wrap(child: MeetingApp(controller: c)),
      );
      await until(find.byKey(const Key('login')));
      await c.connect(box);
      expect(c.groupsAvailable, isTrue, reason: c.error);
      expect(c.groupAudioWs, isTrue);
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const Key('account')),
        'group-host-$suffix',
      );
      await tester.enterText(find.byKey(const Key('password')), pass);
      await tester.enterText(find.byKey(const Key('displayName')), '发起人');
      await tester.pumpAndSettle();
      final formButton = tester.widget<FilledButton>(
        find.byKey(const Key('login')),
      );
      expect(formButton.onPressed, isNotNull);
      formButton.onPressed!();
      await until(find.text('发起组织'));
      await tester.tap(find.text('发起组织'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField).last, '移动端测试公司');
      await tester.tap(find.text('确认'));
      await until(find.byType(QrImageView));
      final org = await c.api.call('/api/organizations');
      expect(find.text(org['code']), findsOneWidget);

      final guest = await MeetingApi(box).call(
        '/api/account',
        json: {
          'account': 'group-guest-$suffix',
          'name': '测试参会人',
          'password': pass,
        },
      );
      final guestApi = MeetingApi(box, token: guest['token']);
      await guestApi.call(
        '/api/organizations/join',
        json: {'code': org['code']},
      );
      await tester.tap(find.byTooltip('关闭'));
      await until(find.byKey(const Key('startGroup')));
      await tester.tap(find.byKey(const Key('startGroup')));
      await until(find.byType(CheckboxListTile));
      await tester.tap(find.byType(CheckboxListTile));
      await tester.pump();
      await tester.tap(find.text('发送邀请并进入会议'));
      await until(find.text('成员 1'));
      expect(find.byType(MemberAvatar), findsOneWidget);

      final invitations = records(await guestApi.call('/api/groups'));
      expect(invitations.single['invite'], 'invited');
      final path = '/api/groups/${invitations.single['id']}';
      await guestApi.call('$path/accept', json: {});
      await until(find.text('成员 2'));
      expect(find.text('测试参会人'), findsOneWidget);
      await tester.tap(find.text('打开麦克风'));
      await until(find.text('静音'));
      final guestStream = await WebSocket.connect(
        '${box.replaceFirst('http', 'ws')}$path/live',
        headers: {'Authorization': 'Bearer ${guest['token']}'},
      );
      addTearDown(guestStream.close);
      final inbound = guestStream.first.timeout(const Duration(seconds: 6));
      final liveFrame = Uint8List.fromList(List.generate(1600, (i) => i % 251));
      recorder.frames.add(liveFrame);
      final forwarded = (await inbound) as List<int>;
      expect(forwarded.sublist(2 + forwarded[1]), liveFrame);
      expect(
        (await c.api.call(path))['next_seq'],
        0,
        reason: 'Live relay precedes the recording upload',
      );
      await tester.tap(find.text('静音'));
      await until(find.text('打开麦克风'));
      await tester.tap(find.text('成员 2'));
      await until(find.text('会议成员'));
      await tester.tap(find.byTooltip('关闭成员列表'));
      await tester.pumpAndSettle();

      final client = HttpClient();
      final response = await (await client.getUrl(Uri.parse(fixture))).close();
      final wav = Uint8List.fromList(
        await response.expand((chunk) => chunk).toList(),
      );
      client.close();
      final headers = ByteData.sublistView(wav);
      var offset = 12;
      while (String.fromCharCodes(wav.sublist(offset, offset + 4)) != 'data') {
        final size = headers.getUint32(offset + 4, Endian.little);
        offset += 8 + size + size % 2;
      }
      await guestApi.call('$path/mic', json: {'muted': false});
      for (var i = 0; i < 5; i++) {
        final start = offset + 8 + i * 32000;
        await guestApi.call(
          '$path/chunk',
          pcm: Uint8List.sublistView(wav, start, start + 32000),
          seq: i,
        );
      }
      final caption = find.byWidgetPredicate(
        (w) => w is Text && w.textSpan?.toPlainText().contains('测试参会人') == true,
      );
      await until(caption);
      await tester.tap(find.text('结束'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('确认'));
      await until(find.text('AI 会议总结'));
      await guestApi.call('$path/seal', json: {});
      await until(find.byTooltip('各成员录音与原文'));
      await tester.tap(find.byTooltip('各成员录音与原文'));
      await until(find.text('测试参会人'));
      await tester.tap(find.text('测试参会人'));
      await until(find.text('播放原始录音'));
      expect(find.text('转写原文'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    },
    timeout: const Timeout(Duration(minutes: 5)),
  );
}
