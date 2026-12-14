import '../../../core/storage/app_database.dart';
import '../../../core/types/entity_id.dart';
import '../../meetings/data/local_meeting_repository.dart';
import '../domain/transcript_segment.dart';

class TranscriptRepository {
  TranscriptRepository(this.db) : meetings = LocalMeetingRepository(db);
  final AppDatabase db;
  final LocalMeetingRepository meetings;

  Future<String?> latestEdit(String segmentId) async {
    final rows = await db.rows(
      'SELECT operation_id FROM transcript_edits WHERE segment_id=? ORDER BY revision DESC LIMIT 1',
      [segmentId],
    );
    return rows.isEmpty ? null : rows.single['operation_id'] as String;
  }

  Future<String> edit(
    String meetingId,
    String segmentId,
    String text, {
    required int expectedRevision,
    String source = 'manual',
    String? correctionId,
  }) => db.transaction(() async {
    if (text.trim().isEmpty || text.length > 16000) {
      throw ArgumentError('文字不能为空或超过16000字');
    }
    final segment = (await list(
      meetingId,
    )).firstWhere((s) => s.id == segmentId);
    if (segment.revision != expectedRevision) {
      throw StateError('该句已被修改，请重新查看后保存');
    }
    final revision = await meetings.nextRevision(meetingId);
    final operation = entityId();
    await db.customStatement(
      'INSERT INTO transcript_edits(operation_id,meeting_id,segment_id,revision,text,source,correction_id,created_ms) VALUES(?,?,?,?,?,?,?,?)',
      [
        operation,
        meetingId,
        segmentId,
        revision,
        text.trim(),
        source,
        correctionId,
        DateTime.now().millisecondsSinceEpoch,
      ],
    );
    return operation;
  });

  Future<void> undo(String operation) => db.transaction(() async {
    final row = (await db.rows(
      'SELECT * FROM transcript_edits WHERE operation_id=?',
      [operation],
    )).single;
    final meeting = row['meeting_id'] as String;
    final segment = row['segment_id'] as String;
    final revision = row['revision'] as int;
    final current = (await list(meeting)).firstWhere((s) => s.id == segment);
    if (current.revision != revision) throw StateError('该句已有后续修改，不能覆盖后续内容');
    final previous = (await list(
      meeting,
      atRevision: revision - 1,
    )).firstWhere((s) => s.id == segment);
    await edit(
      meeting,
      segment,
      previous.text,
      expectedRevision: revision,
      source: 'undo',
    );
  });

  Future<TranscriptSegment> append(
    String meetingId,
    int start,
    int end,
    String text,
  ) => db.transaction(() async {
    final existing = await db.rows(
      'SELECT * FROM segments WHERE meeting_id=? AND start_sample=? AND end_sample=?',
      [meetingId, start, end],
    );
    if (existing.isNotEmpty) {
      if (existing.single['raw_text'] != text) {
        throw StateError('相同音频区间的原始识别结果冲突');
      }
      return (await list(
        meetingId,
      )).firstWhere((s) => s.id == existing.single['id']);
    }
    if (start < 0 || end <= start || text.trim().isEmpty) {
      throw ArgumentError('无效转写区间或空文字');
    }
    final revision = await meetings.nextRevision(meetingId);
    final id = entityId();
    await db.customStatement(
      'INSERT INTO segments(id,meeting_id,start_sample,end_sample,raw_text,created_revision) VALUES(?,?,?,?,?,?)',
      [id, meetingId, start, end, text, revision],
    );
    await db.customStatement(
      'UPDATE meetings SET processed_samples=MAX(processed_samples,?) WHERE id=?',
      [end, meetingId],
    );
    return (await list(meetingId)).firstWhere((s) => s.id == id);
  });

  Future<List<TranscriptSegment>> list(
    String meetingId, {
    int? atRevision,
  }) async {
    final revision = atRevision ?? (await meetings.get(meetingId))!.revision;
    return (await db.rows(
      '''SELECT s.*,
      COALESCE((SELECT text FROM transcript_edits e WHERE e.segment_id=s.id AND e.revision<=? ORDER BY revision DESC LIMIT 1),s.raw_text) effective_text,
      COALESCE((SELECT revision FROM transcript_edits e WHERE e.segment_id=s.id AND e.revision<=? ORDER BY revision DESC LIMIT 1),s.created_revision) effective_revision
      FROM segments s WHERE s.meeting_id=? AND s.created_revision<=? ORDER BY s.start_sample,s.id''',
      [revision, revision, meetingId, revision],
    )).map(TranscriptSegment.fromRow).toList();
  }
}
