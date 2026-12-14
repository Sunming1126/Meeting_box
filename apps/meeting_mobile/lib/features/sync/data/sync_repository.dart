import 'dart:convert';
import 'package:crypto/crypto.dart';
import '../../../core/storage/app_database.dart';
import '../../../core/network/box_connection.dart';
import '../../meetings/data/local_meeting_repository.dart';
import '../../transcript/data/transcript_repository.dart';

String syncOperationId(String value) =>
    sha256.convert(utf8.encode(value)).toString().substring(0, 32);

class SyncRepository {
  SyncRepository(this.db);
  final AppDatabase db;
  Future<Map<String, Object?>?> binding(String id) async {
    final rows = await db.rows(
      'SELECT * FROM remote_bindings WHERE meeting_id=?',
      [id],
    );
    return rows.isEmpty ? null : rows.single;
  }

  Future<void> bind(
    String id,
    BoxEndpoint endpoint,
    Map<String, dynamic> remote,
  ) => db.customStatement(
    'INSERT INTO remote_bindings(meeting_id,box_id,owner_scope,remote_id,ack_revision,server_revision) VALUES(?,?,?,?,?,?)',
    [
      id,
      endpoint.boxId,
      endpoint.scope,
      remote['id'],
      0,
      remote['serverRevision'],
    ],
  );
  Future<void> claimLocal(
    String id,
    BoxEndpoint endpoint,
  ) => db.transaction(() async {
    final meeting = (await LocalMeetingRepository(db).get(id))!;
    if (meeting.ownerScope != 'local') throw StateError('只能选择尚未绑定的本机会议');
    if (await binding(id) != null) throw StateError('会议已绑定原盒子，不能更换目标');
    await db.customStatement('UPDATE meetings SET owner_scope=? WHERE id=?', [
      endpoint.scope,
      id,
    ]);
    await db.customStatement(
      'UPDATE bookmarks SET actor=? WHERE actor=? AND segment_id IN (SELECT id FROM segments WHERE meeting_id=?)',
      [endpoint.scope, 'local', id],
    );
    await db.customStatement(
      'UPDATE notes SET actor=? WHERE actor=? AND meeting_id=?',
      [endpoint.scope, 'local', id],
    );
  });
  Future<List<Map<String, Object?>>> pendingBatches(String id) => db.rows(
    'SELECT * FROM sync_batches WHERE meeting_id=? AND acknowledged=0 ORDER BY revision,batch_index',
    [id],
  );
  Future<void> prepareBatches(
    String id,
    int revision,
    int serverRevision,
  ) => db.transaction(() async {
    final existing = await db.rows(
      'SELECT 1 FROM sync_batches WHERE meeting_id=? AND revision=? LIMIT 1',
      [id, revision],
    );
    if (existing.isNotEmpty) return;
    final rows = await TranscriptRepository(db).list(id, atRevision: revision);
    final batches = <List<Map<String, Object?>>>[];
    var batch = <Map<String, Object?>>[];
    var bytes = 0;
    for (final segment in rows) {
      final row = segment.toJson();
      final length = utf8.encode(jsonEncode(row)).length;
      if (length > 100000) throw StateError('单段文字过长，请缩短修订后再同步');
      if (batch.isNotEmpty && (bytes + length > 48000 || batch.length >= 100)) {
        batches.add(batch);
        batch = [];
        bytes = 0;
      }
      batch.add(row);
      bytes += length;
    }
    if (batch.isNotEmpty) batches.add(batch);
    for (var i = 0; i < batches.length; i++) {
      final payload = {
        'operationId': syncOperationId('$id/$revision/$i'),
        'baseServerRevision': serverRevision + i,
        'clientRevision': revision,
        'segments': batches[i],
      };
      await db.customStatement(
        'INSERT INTO sync_batches(meeting_id,revision,batch_index,payload_json) VALUES(?,?,?,?)',
        [id, revision, i, jsonEncode(payload)],
      );
    }
  });
  Future<void> acknowledgeBatch(
    String id,
    int revision,
    int index,
    int serverRevision,
  ) => db.transaction(() async {
    await db.customStatement(
      'UPDATE sync_batches SET acknowledged=1 WHERE meeting_id=? AND revision=? AND batch_index=?',
      [id, revision, index],
    );
    await db.customStatement(
      'UPDATE remote_bindings SET server_revision=MAX(server_revision,?) WHERE meeting_id=?',
      [serverRevision, id],
    );
  });
  Future<void> acknowledgeTranscript(
    String id,
    int revision,
  ) => db.transaction(() async {
    await db.customStatement(
      'UPDATE remote_bindings SET ack_revision=MAX(ack_revision,?) WHERE meeting_id=?',
      [revision, id],
    );
    await db.customStatement(
      "UPDATE outbox SET state='acknowledged',error='' WHERE meeting_id=? AND kind='transcript' AND revision<=?",
      [id, revision],
    );
  });
  Future<void> error(
    String id,
    String error, {
    bool conflict = false,
  }) => db.customStatement(
    "UPDATE outbox SET error=?,state=? WHERE meeting_id=? AND state!='acknowledged'",
    [error, conflict ? 'conflict' : 'pending', id],
  );
}
