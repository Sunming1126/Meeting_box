import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/annotations/data/annotation_repository.dart';

void main() {
  test(
    'review keeps raw and historical snapshot; stale edit and unsafe undo reject',
    () async {
      final db = AppDatabase.memory();
      final meeting = await LocalMeetingRepository(db).create('审阅测试');
      final repo = TranscriptRepository(db);
      final segment = await repo.append(meeting.id, 0, 16000, '张为负责测试');
      final annotations = AnnotationRepository(db);
      await annotations.toggleStar(meeting.id, segment.id);
      await repo.append(meeting.id, 16000, 32000, '下一句不阻塞前句编辑');
      final op = await repo.edit(
        meeting.id,
        segment.id,
        '张伟负责测试',
        expectedRevision: segment.revision,
      );
      expect(
        (await repo.list(meeting.id, atRevision: 1)).single.text,
        '张为负责测试',
      );
      expect((await repo.list(meeting.id)).first.rawText, '张为负责测试');
      expect(await annotations.stars(meeting.id), {segment.id});
      await expectLater(
        repo.edit(meeting.id, segment.id, '过期修改', expectedRevision: 1),
        throwsStateError,
      );
      await repo.undo(op);
      expect((await repo.list(meeting.id)).first.text, '张为负责测试');
      await expectLater(repo.undo(op), throwsStateError);
      expect((await db.rows('SELECT * FROM transcript_edits')).length, 2);
      await db.close();
    },
  );
  test(
    'personal notes and stars survive reopen; note versions protect later edits',
    () async {
      final directory = await Directory.systemTemp.createTemp(
        'meeting-review-',
      );
      final file = File('${directory.path}/db');
      var db = AppDatabase.file(file);
      final meeting = await LocalMeetingRepository(db).create('笔记');
      final segment = await TranscriptRepository(
        db,
      ).append(meeting.id, 0, 16000, '未决定上线日期');
      var repo = AnnotationRepository(db);
      await repo.toggleStar(meeting.id, segment.id);
      final note = await repo.saveNote(meeting.id, '个人提醒，不能写成会议决议');
      await repo.saveNote(meeting.id, '个人修改', id: note, expectedRevision: 1);
      await expectLater(repo.deleteNote(meeting.id, note, 1), throwsStateError);
      await db.close();
      db = AppDatabase.file(file);
      repo = AnnotationRepository(db);
      expect((await repo.notes(meeting.id)).single['text'], '个人修改');
      expect(await repo.stars(meeting.id), {segment.id});
      expect((await LocalMeetingRepository(db).get(meeting.id))!.revision, 1);
      await db.close();
      await directory.delete(recursive: true);
    },
  );
}
