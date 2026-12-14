import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:meeting_mobile/app/app_services.dart';
import 'package:meeting_mobile/app/meeting_app.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/audio/audio_archive.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/offline_meeting_page.dart';
import 'package:meeting_mobile/features/meetings/presentation/pages/offline_workspace_page.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/annotations/data/annotation_repository.dart';
import 'package:meeting_mobile/features/summary/data/summary_repository.dart';
import 'package:meeting_mobile/features/transcription/domain/recognition_mode.dart';
import 'package:meeting_mobile/features/glossary/presentation/pages/glossary_page.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'Android real offline ASR recovery, review, glossary, evidence and sentence replay',
    (tester) async {
      final files = (await Recorder().settings())['files'] as String;
      final fixture = Directory('$files/test-fixtures/asr');
      final marker = File('${fixture.path}/ready-review');
      if (await marker.exists()) await marker.delete();
      debugPrint('MOBILE_QA_STAGE_REQUEST');
      for (var i = 0; i < 120 && !await marker.exists(); i++) {
        await Future<void>.delayed(const Duration(milliseconds: 500));
      }
      expect(await marker.exists(), true);
      final db = AppDatabase.file(File('$files/offline-review-qa.sqlite'));
      final s = AppServices(db, Directory(files));
      final meetings = LocalMeetingRepository(db);
      final transcript = TranscriptRepository(db);
      final annotations = AnnotationRepository(db);
      final meeting = await meetings.create('离线功能模拟器验收');
      await meetings.setAudio(meeting.id, fixture.path);
      await meetings.setState(meeting.id, RecordingState.interrupted);
      await s.session.recover(meeting.id);
      final rows = await transcript.list(meeting.id);
      expect(rows.length, greaterThanOrEqualTo(4));
      expect((await meetings.get(meeting.id))!.state, RecordingState.saved);
      final original = rows.first.text;
      final summary = (await SummaryRepository(db).list(meeting.id)).first;
      await SummaryRepository(db).update(summary.id, {
        'id': 'a' * 32,
        'state': 'done',
        'content': {
          'summary': '界面测试纪要（非盒子推理结果）',
          'items': [
            {
              'kind': 'info',
              'text': '讨论本地会议纪要',
              'evidence': [
                {'segmentId': rows.first.id, 'sourceSnapshotId': 'b' * 32},
              ],
            },
          ],
        },
      }, snapshotId: 'b' * 32);
      await tester.pumpWidget(
        MeetingApp(
          home: OfflineMeetingPage(services: s, meetingId: meeting.id),
        ),
      );
      Future<void> settle() async {
        await tester.pump(const Duration(milliseconds: 250));
        await Future<void>.delayed(const Duration(milliseconds: 300));
        await tester.pump(const Duration(milliseconds: 250));
      }

      Future<void> tap(Finder f) async {
        if (f.evaluate().isEmpty) {
          final scroll = find.byType(Scrollable).first;
          tester.state<ScrollableState>(scroll).position.jumpTo(0);
          await settle();
          if (f.evaluate().isEmpty) {
            await tester.scrollUntilVisible(
              f,
              300,
              scrollable: scroll,
              maxScrolls: 30,
            );
          }
        }
        await tester.ensureVisible(f);
        await settle();
        await tester.tap(f);
        await settle();
      }

      await settle();
      await tap(find.byTooltip('标星').first);
      expect(await annotations.stars(meeting.id), contains(rows.first.id));
      await tap(find.text('修改').first);
      await tester.enterText(find.byType(TextField), '今天讨论盒纸会议。');
      await tap(find.text('保存'));
      expect((await transcript.list(meeting.id)).first.rawText, original);
      await tap(find.text('个人笔记'));
      await tap(find.text('添加笔记'));
      await tester.enterText(find.byType(TextField), '个人提醒：不能当成会议决议');
      await tap(find.text('保存'));
      expect(
        (await annotations.notes(meeting.id)).single['text'],
        '个人提醒：不能当成会议决议',
      );
      final ctx = tester.element(find.byType(OfflineMeetingPage));
      Navigator.of(
        ctx,
      ).push(MaterialPageRoute<void>(builder: (_) => GlossaryPage(db: db)));
      await settle();
      await tap(find.byType(FloatingActionButton));
      await tester.enterText(find.byType(TextField).at(0), '盒子');
      await tester.enterText(find.byType(TextField).at(1), '盒纸');
      await tap(find.text('保存'));
      await tester.pageBack();
      await settle();
      await tap(find.text('逐字稿'));
      await tap(find.byTooltip('词库操作'));
      await tap(find.text('词库纠错预览'));
      expect(find.textContaining('→ 今天讨论盒子会议。'), findsOneWidget);
      await tap(find.text('应用纠错'));
      expect((await transcript.list(meeting.id)).first.text, '今天讨论盒子会议。');
      await tap(find.byTooltip('词库操作'));
      await tap(find.text('撤销最近词库纠错'));
      expect((await transcript.list(meeting.id)).first.text, '今天讨论盒纸会议。');
      await tap(find.byTooltip('回听这句话').first);
      final clip = File('${fixture.path}/replay.wav');
      expect(await clip.exists(), true);
      expect(
        await clip.length(),
        44 + (rows.first.endSample - rows.first.startSample) * 2,
      );
      await tap(find.byTooltip('停止回听'));
      await tap(find.text('AI 纪要'));
      await tap(find.text('查看原文 1'));
      expect(find.text(original), findsOneWidget);
      expect(find.text('今天讨论盒纸会议。'), findsNothing);
      await tester.pageBack();
      await settle();
      await tester.pumpWidget(const SizedBox());
      await settle();
      await tester.pumpWidget(
        MeetingApp(home: OfflineWorkspacePage(services: s)),
      );
      await settle();
      expect(find.text('开始会议'), findsOneWidget);
      expect(find.text(meeting.title), findsOneWidget);
      expect(await annotations.stars(meeting.id), contains(rows.first.id));
      final liveId = await s.session.begin('模拟器真实采音结束流程');
      await Future<void>.delayed(const Duration(seconds: 2));
      await s.session.stop();
      final live = (await meetings.get(liveId))!;
      expect(live.state, RecordingState.saved);
      expect(
        await AudioArchive(Directory(live.audioPath!)).sampleCount,
        greaterThan(16000),
      );
      debugPrint(
        'MOBILE_QA_REVIEW_REPORT ${jsonEncode({'segments': rows.length, 'realPhoneAsr': true, 'fixtureInjection': true, 'rawRetained': true, 'editStarNoteUi': true, 'glossaryPreviewApplyUndoUi': true, 'snapshotEvidenceUi': true, 'sentenceReplayUi': true, 'boxInferenceTested': false})}',
      );
      await tester.pumpWidget(const SizedBox());
      await settle();
      s.box.dispose();
      s.session.dispose();
      await db.close();
    },
    timeout: const Timeout(Duration(minutes: 5)),
  );
}
