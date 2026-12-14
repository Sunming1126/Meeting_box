import 'dart:io';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:liquid_glass_widgets/liquid_glass_widgets.dart';
import 'package:meeting_mobile/app/app_services.dart';
import 'package:meeting_mobile/app/meeting_app.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/offline_workspace_page.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/offline_meeting_page.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/meeting_preparation_page.dart';
import 'package:meeting_mobile/features/transcription/domain/recognition_mode.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'bundled model repair and unified Android entry, recording, notes and history',
    (tester) async {
      await LiquidGlassWidgets.initialize();
      final files = (await Recorder().settings())['files'] as String;
      final root = Directory('$files/ui-redesign-qa');
      await root.create(recursive: true);
      final db = AppDatabase.file(
        File('${root.path}/ui-${DateTime.now().millisecondsSinceEpoch}.sqlite'),
      );
      final s = AppServices(db, root);
      final watch = Stopwatch()..start();
      await s.models.ensureBundled();
      final installMs = watch.elapsedMilliseconds;
      expect(await s.models.verify(), true);
      await File(
        '${s.models.directory.path}/tokens.txt',
      ).writeAsString('deliberately damaged QA copy');
      expect(await s.models.verify(), false);
      await s.models.ensureBundled();
      expect(await s.models.verify(), true);
      await tester.pumpWidget(
        LiquidGlassWidgets.wrap(
          child: MeetingApp(home: OfflineWorkspacePage(services: s)),
        ),
      );
      Future<void> settle() async {
        await tester.pump(const Duration(milliseconds: 300));
        await Future<void>.delayed(const Duration(milliseconds: 400));
        await tester.pump(const Duration(milliseconds: 300));
      }

      Future<void> tap(Finder f) async {
        if (f.evaluate().isEmpty) {
          await tester.scrollUntilVisible(
            f,
            300,
            scrollable: find.byType(Scrollable).last,
            maxScrolls: 20,
          );
        }
        await tester.ensureVisible(f);
        await settle();
        await tester.tap(f);
        await settle();
      }

      await settle();
      expect(find.text('开始会议'), findsOneWidget);
      await tap(find.text('多人会议'));
      expect(find.byType(MeetingPreparationPage), findsOneWidget);
      expect(find.textContaining('逐字稿与纪要对所选成员可见'), findsOneWidget);
      await tester.pageBack();
      await settle();
      await tap(find.text('会议室'));
      expect(find.byType(MeetingPreparationPage), findsOneWidget);
      await tester.pageBack();
      await settle();
      await tap(find.byKey(const Key('phone-new-meeting')));
      expect(find.text('个人记录，仅自己可见'), findsOneWidget);
      await tester.enterText(
        find.byKey(const Key('meeting-title')),
        '新版离线界面验收',
      );
      await tap(find.byKey(const Key('start-prepared-meeting')));
      for (
        var i = 0;
        i < 60 && find.byType(OfflineMeetingPage).evaluate().isEmpty;
        i++
      ) {
        await settle();
      }
      expect(find.byType(OfflineMeetingPage), findsOneWidget);
      final id = s.session.activeId!;
      await tap(find.text('暂停收音'));
      expect(s.session.muted, true);
      await tap(find.text('继续收音'));
      expect(s.session.muted, false);
      await tap(find.text('个人笔记'));
      await tap(find.text('添加笔记'));
      await tester.enterText(find.byType(TextField), '个人观察，不自动分享');
      await tap(find.text('保存'));
      expect(find.text('个人观察，不自动分享'), findsOneWidget);
      await tap(find.text('结束会议'));
      await tap(find.text('结束并保存'));
      for (var i = 0; i < 60 && s.session.active; i++) {
        await settle();
      }
      expect(s.session.active, false);
      expect(
        (await LocalMeetingRepository(db).get(id))!.state,
        RecordingState.saved,
      );
      await tester.pageBack();
      await settle();
      await tap(find.text('会议').last);
      await tester.enterText(find.byKey(const Key('meeting-search')), '新版离线');
      await settle();
      await tap(find.text('新版离线界面验收').last);
      expect(find.byType(OfflineMeetingPage), findsOneWidget);
      await tap(find.text('个人笔记'));
      expect(find.text('个人观察，不自动分享'), findsOneWidget);
      expect(tester.takeException(), isNull);
      debugPrint(
        'MOBILE_QA_UNIFIED_REPORT ${jsonEncode({'bundledInstallMs': installMs, 'bundledModelRepair': true, 'threeTabs': true, 'samePreparation': true, 'offlineRecordPauseStop': true, 'privateNotesRetained': true, 'searchAndReopen': true, 'physicalArmPhoneTested': false})}',
      );
      await tester.pumpWidget(const SizedBox());
      await settle();
      s.box.dispose();
      s.session.dispose();
      await db.close();
    },
    timeout: const Timeout(Duration(minutes: 6)),
  );
}
