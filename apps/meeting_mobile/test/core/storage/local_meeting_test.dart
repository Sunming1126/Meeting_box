import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/transcription/domain/recognition_mode.dart';

void main() {
  test(
    'offline meeting and immutable transcript survive reopening; repeated audio does not duplicate',
    () async {
      final directory = await Directory.systemTemp.createTemp('offline-db-');
      final file = File('${directory.path}/meetings.sqlite');
      var db = AppDatabase.file(file);
      var meetings = LocalMeetingRepository(db);
      var transcript = TranscriptRepository(db);
      final meeting = await meetings.create('离线记录');
      final segment = await transcript.append(
        meeting.id,
        0,
        16000,
        '预算上限3000元。',
      );
      final repeated = await transcript.append(
        meeting.id,
        0,
        16000,
        '预算上限3000元。',
      );
      expect(repeated.id, segment.id);
      expect((await meetings.get(meeting.id))!.revision, 1);
      expect((await db.rows('SELECT * FROM outbox')).length, 1);
      await expectLater(
        transcript.append(meeting.id, 0, 16000, '预算5000元。'),
        throwsStateError,
      );
      await db.close();
      db = AppDatabase.file(file);
      meetings = LocalMeetingRepository(db);
      transcript = TranscriptRepository(db);
      expect((await transcript.list(meeting.id)).single.rawText, '预算上限3000元。');
      await meetings.recoverInterrupted();
      expect(
        (await meetings.get(meeting.id))!.state,
        RecordingState.interrupted,
      );
      expect((await transcript.list(meeting.id)).single.id, segment.id);
      await db.close();
      await directory.delete(recursive: true);
    },
  );

  test(
    'transcript, revision and sync intent roll back together on failed transaction',
    () async {
      final db = AppDatabase.memory();
      final meetings = LocalMeetingRepository(db);
      final transcript = TranscriptRepository(db);
      final meeting = await meetings.create('事务验证');
      await expectLater(
        db.transaction(() async {
          await transcript.append(meeting.id, 0, 16000, '明确先完成测试。');
          throw StateError('simulated interrupted write');
        }),
        throwsStateError,
      );
      expect((await meetings.get(meeting.id))!.revision, 0);
      expect(await transcript.list(meeting.id), isEmpty);
      expect(await db.rows('SELECT * FROM outbox'), isEmpty);
      await transcript.append(meeting.id, 0, 16000, '明确先完成测试。');
      expect((await transcript.list(meeting.id)).length, 1);
      await db.close();
    },
  );
}
