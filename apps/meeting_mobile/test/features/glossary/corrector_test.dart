import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/glossary/data/glossary_repository.dart';
import 'package:meeting_mobile/features/glossary/application/glossary_corrector.dart';

void main() {
  test(
    'explicit longest rules, token boundaries, no chains, immutable source and atomic safe undo',
    () async {
      final db = AppDatabase.memory();
      final glossary = GlossaryRepository(db);
      await glossary.save(canonical: '张伟', variants: ['张为'], category: '人名');
      await glossary.save(canonical: '盒子会议', variants: ['box']);
      await glossary.save(canonical: '另一词', variants: ['张伟']);
      await expectLater(
        glossary.save(canonical: '张威', variants: ['张为']),
        throwsStateError,
      );
      final m = await LocalMeetingRepository(db).create('纠错');
      final transcript = TranscriptRepository(db);
      await transcript.append(m.id, 0, 16000, '张为使用box，不替换boxer。');
      await transcript.append(m.id, 16000, 32000, '张为负责周五测试');
      final corrector = GlossaryCorrector(db);
      final preview = await corrector.preview(m.id);
      expect(preview.first.after, '张伟使用盒子会议，不替换boxer。');
      final application = await corrector.apply(m.id, preview);
      expect((await transcript.list(m.id)).first.rawText, '张为使用box，不替换boxer。');
      final first = (await transcript.list(m.id)).first;
      await transcript.edit(
        m.id,
        first.id,
        '后续人工修改',
        expectedRevision: first.revision,
      );
      await expectLater(corrector.undo(application), throwsStateError);
      expect((await transcript.list(m.id)).last.text, '张伟负责周五测试');
      expect((await transcript.list(m.id)).first.text, '后续人工修改');
      await db.close();
    },
  );
}
