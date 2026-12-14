import 'dart:convert';
import '../../../core/storage/app_database.dart';
import '../../../core/types/entity_id.dart';
import '../../meetings/data/local_meeting_repository.dart';
import '../../transcript/data/transcript_repository.dart';
import '../domain/summary_snapshot.dart';
import '../domain/transcript_snapshot.dart';

class SummaryRepository {
  SummaryRepository(this.db);
  final AppDatabase db;
  Future<SummarySnapshot> request(String meetingId) => db.transaction(() async {
    final meeting = (await LocalMeetingRepository(db).get(meetingId))!;
    final source = TranscriptSnapshot(
      await TranscriptRepository(db).list(meetingId),
    );
    if (source.segments.isEmpty ||
        !source.segments.any((s) => s.text.trim().isNotEmpty)) {
      throw StateError('没有可总结的文字');
    }
    final previous = await list(meetingId);
    for (final old in previous) {
      if (old.sourceHash == source.hash &&
          ['pending', 'queued', 'running'].contains(old.state)) {
        return old;
      }
    }
    final id = entityId();
    await db.customStatement(
      'INSERT INTO summaries(id,meeting_id,source_revision,source_hash,snapshot_json,state,created_ms) VALUES(?,?,?,?,?,?,?)',
      [
        id,
        meetingId,
        meeting.revision,
        source.hash,
        source.encoded,
        'pending',
        DateTime.now().millisecondsSinceEpoch,
      ],
    );
    await db.customStatement(
      'DELETE FROM outbox WHERE meeting_id=? AND revision=? AND kind=?',
      [meetingId, meeting.revision, 'summary'],
    );
    await db.customStatement(
      'INSERT INTO outbox(operation_id,meeting_id,revision,kind,payload_json) VALUES(?,?,?,?,?)',
      [
        id,
        meetingId,
        meeting.revision,
        'summary',
        jsonEncode({'requestId': id}),
      ],
    );
    return (await list(meetingId)).firstWhere((s) => s.id == id);
  });
  Future<List<SummarySnapshot>> list(String meetingId) async => (await db.rows(
    'SELECT * FROM summaries WHERE meeting_id=? ORDER BY created_ms DESC,id DESC',
    [meetingId],
  )).map(_fromRow).toList();
  SummarySnapshot _fromRow(Map<String, Object?> row) {
    final body = row['content_json'] == null
        ? <String, dynamic>{}
        : jsonDecode(row['content_json'] as String) as Map<String, dynamic>;
    return SummarySnapshot(
      id: row['id'] as String,
      meetingId: row['meeting_id'] as String,
      sourceRevision: row['source_revision'] as int,
      sourceHash: row['source_hash'] as String,
      snapshot:
          jsonDecode(row['snapshot_json'] as String) as Map<String, dynamic>,
      state: row['state'] as String,
      remoteId: row['remote_id'] as String?,
      remoteSnapshotId: row['remote_snapshot_id'] as String?,
      summary: body['summary'] as String? ?? '',
      error: row['error'] as String,
      items: (body['items'] as List? ?? [])
          .map((e) => SummaryItem.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList(),
    );
  }

  Future<void> update(
    String id,
    Map<String, dynamic> response, {
    String? snapshotId,
  }) => db.customStatement(
    'UPDATE summaries SET state=?,content_json=?,error=?,remote_id=?,remote_snapshot_id=COALESCE(?,remote_snapshot_id) WHERE id=?',
    [
      response['state'],
      response['content'] == null ? null : jsonEncode(response['content']),
      response['error'] ?? '',
      response['id'],
      snapshotId,
      id,
    ],
  );
}
