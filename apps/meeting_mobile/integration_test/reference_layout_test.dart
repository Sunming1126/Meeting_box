import 'dart:io';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:meeting_mobile/app/app_services.dart';
import 'package:meeting_mobile/app/meeting_app.dart';
import 'package:meeting_mobile/app/coordinators/workspace_controller.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/application/legacy_meeting_controller.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/offline_workspace_page.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/offline_meeting_page.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/annotations/data/annotation_repository.dart';
import 'package:meeting_mobile/features/summary/data/summary_repository.dart';
import 'package:meeting_mobile/features/transcription/domain/recognition_mode.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'reference layout, actual local list filters/search and microphone flow',
    (tester) async {
      await LiquidGlassWidgets.initialize();
      final files = (await Recorder().settings())['files'] as String;
      final root = await Directory(
        '$files/reference-layout-qa',
      ).create(recursive: true);
      final db = AppDatabase.file(
        File('${root.path}/${DateTime.now().millisecondsSinceEpoch}.sqlite'),
      );
      final s = AppServices(db, root);
      final workspace = WorkspaceController(
        s,
        legacy: MeetingController(autoDiscovery: false, requireAccount: true),
      );
      final repo = LocalMeetingRepository(db);
      // Explicit synthetic QA records live only in this isolated debug database.
      for (var i = 0; i < 3; i++) {
        final m = await repo.create(['产品周会', '项目讨论', '方案评审'][i]);
        final seg = await TranscriptRepository(
          db,
        ).append(m.id, 0, 16000, i == 0 ? '先完成测试，上线日期未定' : '讨论测试方案');
        await repo.setState(m.id, RecordingState.saved);
        await db.customStatement(
          'UPDATE meetings SET processed_samples=?,created_ms=? WHERE id=?',
          [
            (i == 0
                    ? 32
                    : i == 1
                    ? 18
                    : 45) *
                60 *
                16000,
            DateTime.now()
                .subtract(Duration(days: i == 2 ? 2 : 0, hours: i))
                .millisecondsSinceEpoch,
            m.id,
          ],
        );
        if (i == 0) {
          final job = await SummaryRepository(db).request(m.id);
          await SummaryRepository(db).update(job.id, {
            'id': 'qa-summary',
            'state': 'done',
            'content': {'summary': '先完成测试，上线日期未定'},
          });
          await AnnotationRepository(db).saveNote(m.id, '仅个人可见的检索词');
        }
        if (i == 2) await AnnotationRepository(db).toggleStar(m.id, seg.id);
      }
      await workspace.init();
      await tester.pumpWidget(
        LiquidGlassWidgets.wrap(
          child: MeetingApp(
            home: OfflineWorkspacePage(services: s, controller: workspace),
          ),
        ),
      );
      Future<void> settle() async {
        await tester.pump(const Duration(milliseconds: 300));
        await Future<void>.delayed(const Duration(milliseconds: 300));
        await tester.pump(const Duration(milliseconds: 300));
      }

      Future<void> tap(Finder f) async {
        await tester.ensureVisible(f);
        await settle();
        await tester.tap(f);
        await settle();
      }

      Future<void> capture(String name) async {
        await settle();
        final marker = File('$files/reference-$name-ready');
        if (await marker.exists()) await marker.delete();
        debugPrint('REFERENCE_CAPTURE $name');
        for (var i = 0; i < 100 && !await marker.exists(); i++) {
          await Future<void>.delayed(const Duration(milliseconds: 100));
        }
        expect(
          await marker.exists(),
          true,
          reason: 'host screenshot acknowledgement',
        );
      }

      await settle();
      expect(find.text('今天'), findsOneWidget);
      expect(find.textContaining('把讨论'), findsNothing);
      await capture('home');
      await tap(find.text('会议').last);
      await capture('meetings');
      await tap(find.text('已标星'));
      expect(find.text('方案评审'), findsOneWidget);
      expect(find.text('产品周会'), findsNothing);
      await tap(find.text('待总结'));
      expect(find.text('产品周会'), findsNothing);
      await tap(find.text('全部'));
      await tester.enterText(
        find.byKey(const Key('meeting-search')),
        '仅个人可见的检索词',
      );
      await settle();
      expect(find.text('产品周会'), findsOneWidget);
      expect(find.text('项目讨论'), findsNothing);
      await tester.enterText(find.byKey(const Key('meeting-search')), '');
      await tester.testTextInput.receiveAction(TextInputAction.done);
      await settle();
      await tap(find.text('我的').last);
      await capture('profile');
      await tap(find.text('存储与数据'));
      expect(find.text('会议记录'), findsOneWidget);
      await tester.pageBack();
      await settle();
      await tap(find.text('首页').last);
      await tap(find.byKey(const Key('phone-new-meeting')));
      expect(find.text('个人记录，仅自己可见'), findsOneWidget);
      await capture('personal');
      await tester.pageBack();
      await settle();
      await tap(find.text('多人会议'));
      expect(find.text('受邀成员'), findsOneWidget);
      await capture('sharing-offline');
      expect(
        tester
            .widget<FilledButton>(
              find.byKey(const Key('start-prepared-meeting')),
            )
            .onPressed,
        isNull,
      );
      await tester.pageBack();
      await settle();
      await tap(find.byKey(const Key('phone-new-meeting')));
      await tester.enterText(find.byKey(const Key('meeting-title')), '原生录音验收');
      await tester.testTextInput.receiveAction(TextInputAction.done);
      await tap(find.byKey(const Key('start-prepared-meeting')));
      for (
        var i = 0;
        i < 90 && find.byType(OfflineMeetingPage).evaluate().isEmpty;
        i++
      ) {
        await settle();
      }
      expect(find.byType(OfflineMeetingPage), findsOneWidget);
      await tap(find.text('结束会议'));
      await tap(find.text('结束并保存'));
      for (var i = 0; i < 60 && s.session.active; i++) {
        await settle();
      }
      expect(s.session.active, false);
      expect(find.textContaining('让每一次'), findsNothing);
      expect(tester.takeException(), isNull);
      debugPrint(
        'REFERENCE_LAYOUT_REPORT ${jsonEncode({'syntheticUiFixtures': true, 'referencePagesCaptured': 5, 'actualStarsPendingAndPrivateNoteSearch': true, 'actualMicrophoneStartStop': true, 'noPromotionalCopy': true, 'productionBoxTouched': false})}',
      );
      await tester.pumpWidget(const SizedBox());
      await settle();
      workspace.dispose();
      s.box.dispose();
      s.session.dispose();
      await db.close();
    },
    timeout: const Timeout(Duration(minutes: 7)),
  );
}
