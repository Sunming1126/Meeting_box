import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/app/app_services.dart';
import 'package:meeting_mobile/app/coordinators/workspace_controller.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/annotations/data/annotation_repository.dart';
import 'package:meeting_mobile/features/summary/data/summary_repository.dart';
import 'package:meeting_mobile/features/transcription/domain/recognition_mode.dart';

void main() {
  test(
    'reference list indexes real stars, notes and summary state without including another account',
    () async {
      final db = AppDatabase.memory();
      final s = AppServices(db, Directory.systemTemp);
      final controller = WorkspaceController(s);
      final repo = LocalMeetingRepository(db);
      final own = await repo.create('产品周会');
      final segment = await TranscriptRepository(
        db,
      ).append(own.id, 0, 16000, '上线日期未定');
      await AnnotationRepository(db).toggleStar(own.id, segment.id);
      await AnnotationRepository(db).saveNote(own.id, '私人的检索词');
      await repo.setState(own.id, RecordingState.saved);
      await repo.create('不属于当前账号', ownerScope: 'another-box|someone');
      await controller.reload();
      expect(controller.entries.length, 1);
      expect(controller.entries.single.starred, true);
      expect(controller.entries.single.pendingSummary, true);
      expect(controller.entries.single.searchText, contains('私人的检索词'));
      expect(controller.entries.single.searchText, contains('上线日期未定'));
      final job = await SummaryRepository(db).request(own.id);
      await SummaryRepository(db).update(job.id, {
        'id': 'qa',
        'state': 'done',
        'content': {'summary': '先完成测试'},
      });
      await controller.reload();
      expect(controller.entries.single.status, '已总结');
      expect(controller.entries.single.pendingSummary, false);
      expect(controller.entries.single.preview, '先完成测试');
      controller.dispose();
      s.box.dispose();
      s.session.dispose();
      await db.close();
    },
  );
}
