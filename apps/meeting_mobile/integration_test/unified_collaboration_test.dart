import 'dart:io';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:meeting_mobile/app/app_services.dart';
import 'package:meeting_mobile/app/coordinators/workspace_controller.dart';
import 'package:meeting_mobile/app/meeting_app.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/network/box_api_client.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/application/legacy_meeting_controller.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/offline_workspace_page.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/meeting_preparation_page.dart';
import 'package:meeting_mobile/features/groups/presentation/pages/group_room_page.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'unified invitation, shared room and account isolation against real protocol fixture',
    (tester) async {
      await LiquidGlassWidgets.initialize();
      final recorder = Recorder();
      final saved = await recorder.settings();
      const base = 'http://10.0.2.2:18201';
      final suffix = DateTime.now().millisecondsSinceEpoch;
      final db = AppDatabase.file(
        File('${saved['files']}/collab-$suffix.sqlite'),
      );
      final s = AppServices(db, Directory('${saved['files']}/collab-$suffix'));
      final c = MeetingController(requireAccount: true, autoDiscovery: false);
      final workspace = WorkspaceController(s, legacy: c);
      final guest = await MeetingApi(base).call(
        '/api/account',
        json: {
          'account': 'ui-guest-$suffix',
          'password': 'qa-only-$suffix',
          'name': '协作测试成员',
        },
      );
      final guestApi = MeetingApi(base, token: guest['token']);
      String? activeRoom;
      try {
        await workspace.init();
        await c.connect(base);
        await c.login('ui-host-$suffix', 'qa-only-$suffix', display: '协作测试主持人');
        expect(c.account, isNotEmpty, reason: c.error);
        final org = await c.api.call(
          '/api/organizations',
          json: {'name': '界面验收测试组'},
        );
        await guestApi.call(
          '/api/organizations/join',
          json: {'code': org['code']},
        );
        await workspace.refresh();
        await tester.pumpWidget(
          LiquidGlassWidgets.wrap(
            child: MeetingApp(
              home: OfflineWorkspacePage(services: s, controller: workspace),
            ),
          ),
        );
        Future<void> settle() async {
          await tester.pump(const Duration(milliseconds: 300));
          await Future<void>.delayed(const Duration(milliseconds: 350));
          await tester.pump(const Duration(milliseconds: 300));
        }

        Future<void> until(Finder f) async {
          for (var i = 0; i < 60 && f.evaluate().isEmpty; i++) {
            await settle();
          }
          expect(f, findsWidgets);
        }

        Future<void> tap(Finder f) async {
          await until(f);
          await tester.ensureVisible(f);
          await settle();
          await tester.tap(f);
          await settle();
        }

        await settle();
        await tap(find.text('多人会议'));
        expect(find.byType(MeetingPreparationPage), findsOneWidget);
        await tester.enterText(find.byKey(const Key('meeting-title')), '产品周会');
        await tester.testTextInput.receiveAction(TextInputAction.done);
        await tap(find.text('邀请'));
        await until(find.text('协作测试成员'));

        await tap(find.byType(CheckboxListTile));
        await tap(find.text('完成'));
        final captureReady = File(
          '${saved['files']}/reference-sharing-connected-ready',
        );
        if (await captureReady.exists()) await captureReady.delete();
        debugPrint('REFERENCE_CAPTURE sharing-connected');
        for (var i = 0; i < 100 && !await captureReady.exists(); i++) {
          await Future<void>.delayed(const Duration(milliseconds: 100));
        }
        expect(await captureReady.exists(), true);
        await tap(find.byKey(const Key('start-prepared-meeting')));
        await until(find.byType(GroupRoomPage));
        final inbox = await guestApi.call('/api/groups') as List;
        activeRoom = inbox.single['id'] as String;
        expect(inbox.single['invite'], 'invited');
        await guestApi.call('/api/groups/$activeRoom/accept', json: {});
        await until(find.text('成员 2'));
        expect(find.text('结束'), findsOneWidget);
        expect(find.text('离开'), findsNothing);
        await tap(find.text('结束'));
        await tap(find.text('确认'));
        await until(find.text('AI 会议总结'));
        await guestApi.call('/api/groups/$activeRoom/seal', json: {});
        for (var i = 0; i < 60; i++) {
          final finished = await c.api.call('/api/groups/$activeRoom');
          if (!['active', 'closing', 'finishing'].contains(finished['state'])) {
            break;
          }
          await Future<void>.delayed(const Duration(milliseconds: 250));
        }
        activeRoom = null;
        // Reopen the unified shell with its same app-level owner, not a disposed controller.
        await tester.pumpWidget(const SizedBox());
        await settle();
        final second = await guestApi.call(
          '/api/groups',
          json: {
            'members': [c.account],
            'title': '会议室加入验收',
          },
        );
        activeRoom = second['id'] as String;
        await workspace.refresh();
        await tester.pumpWidget(
          LiquidGlassWidgets.wrap(
            child: MeetingApp(
              home: OfflineWorkspacePage(services: s, controller: workspace),
            ),
          ),
        );
        await settle();
        await tap(find.text('会议室'));
        await tap(find.text('选择'));
        await tap(find.text('会议室加入验收'));
        await tap(find.byKey(const Key('start-prepared-meeting')));
        await until(find.byType(GroupRoomPage));
        expect(find.text('离开'), findsOneWidget);
        expect(find.text('结束'), findsNothing);
        await tap(find.text('离开'));
        await tap(find.text('确认'));
        await settle();
        await guestApi.call('/api/groups/$activeRoom/end', json: {});
        activeRoom = null;
        await workspace.refresh();
        await c.logout();
        await workspace.refresh();
        expect(workspace.entries.where((e) => e.shared), isEmpty);
        expect(workspace.groups, isEmpty);
        expect(tester.takeException(), isNull);
        debugPrint(
          'MOBILE_QA_COLLAB_REPORT ${jsonEncode({'realPythonProtocol': true, 'modelInference': false, 'invitationCreated': true, 'sharedPreparation': true, 'roomAccepted': true, 'hostEndMemberLeave': true, 'accountIsolation': true, 'productionBoxTouched': false})}',
        );
      } finally {
        if (activeRoom != null) {
          try {
            await guestApi.call('/api/groups/$activeRoom/end', json: {});
          } catch (_) {}
        }
        await tester.pumpWidget(const SizedBox());
        workspace.dispose();
        s.box.dispose();
        s.session.dispose();
        await recorder.save(saved['base'] as String? ?? '');
        await recorder.saveAccount(
          saved['account'] as String? ?? '',
          saved['sessionToken'] as String? ?? '',
        );
        await db.close();
      }
    },
    timeout: const Timeout(Duration(minutes: 5)),
  );
}
