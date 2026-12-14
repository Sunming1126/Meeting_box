import 'dart:convert';
import '../../../core/errors/meeting_request_error.dart';
import '../../../core/network/box_connection.dart';
import '../../../core/storage/app_database.dart';
import '../../meetings/data/local_meeting_repository.dart';
import '../../transcription/domain/recognition_mode.dart';
import '../../summary/data/summary_repository.dart';
import '../data/sync_repository.dart';

class SyncCoordinator {
  SyncCoordinator(this.db, this.box, {this.onChanged});
  final AppDatabase db;
  final BoxConnection box;
  final void Function()? onChanged;
  bool busy = false;
  String message = '';
  Future<void> run({String? onlyMeeting}) async {
    final endpoint = box.endpoint;
    if (busy || endpoint == null) return;
    busy = true;
    try {
      for (final meeting in await LocalMeetingRepository(db).list()) {
        if (onlyMeeting != null && meeting.id != onlyMeeting) continue;
        if (meeting.ownerScope != endpoint.scope ||
            meeting.state != RecordingState.saved) {
          continue;
        }
        final conflicts = await db.rows(
          "SELECT 1 FROM outbox WHERE meeting_id=? AND state='conflict' LIMIT 1",
          [meeting.id],
        );
        if (conflicts.isNotEmpty) continue;
        try {
          await _syncMeeting(endpoint, meeting.id);
        } catch (e) {
          final conflict = e is MeetingRequestError && e.status == 409;
          await SyncRepository(
            db,
          ).error(meeting.id, e.toString(), conflict: conflict);
          message = conflict ? '版本冲突，已保留本地修改，未覆盖盒子' : '同步暂未完成，数据仍在本机：$e';
        }
      }
    } finally {
      busy = false;
      onChanged?.call();
    }
  }

  Future<void> _syncMeeting(BoxEndpoint endpoint, String id) async {
    final repo = SyncRepository(db);
    final meetings = LocalMeetingRepository(db);
    var meeting = (await meetings.get(id))!;
    var binding = await repo.binding(id);
    if (binding == null) {
      final remote = Map<String, dynamic>.from(
        await endpoint.api.call(
          '/api/v2/meetings/import',
          json: {
            'clientMeetingId': id,
            'title': meeting.title,
            'createdMs': meeting.createdMs,
            'timezoneMinutes': meeting.timezoneMinutes,
          },
        ),
      );
      if ((remote['clientRevision'] as int) > 0) {
        throw StateError('盒子已有该会议的其他版本，请保留本机记录并核对远端');
      }
      await repo.bind(id, endpoint, remote);
      binding = (await repo.binding(id))!;
    }
    if (binding['box_id'] != endpoint.boxId ||
        binding['owner_scope'] != endpoint.scope) {
      throw StateError('请连接原盒子和原账号');
    }
    final path = '/api/v2/meetings/${binding['remote_id']}';
    // Finish previously persisted request bodies before creating a newer revision's batch.
    Future<void> drain() async {
      final completedRevisions = <int>{};
      for (final batch in await repo.pendingBatches(id)) {
        final response =
            await endpoint.api.call(
                  '$path/transcript-batches',
                  json: jsonDecode(batch['payload_json'] as String),
                )
                as Map;
        await repo.acknowledgeBatch(
          id,
          batch['revision'] as int,
          batch['batch_index'] as int,
          response['serverRevision'] as int,
        );
        completedRevisions.add(batch['revision'] as int);
      }
      for (final revision in completedRevisions) {
        final remaining = await db.rows(
          'SELECT 1 FROM sync_batches WHERE meeting_id=? AND revision=? AND acknowledged=0 LIMIT 1',
          [id, revision],
        );
        if (remaining.isEmpty) await repo.acknowledgeTranscript(id, revision);
      }
    }

    await drain();
    binding = (await repo.binding(id))!;
    meeting = (await meetings.get(id))!;
    if ((binding['ack_revision'] as int) < meeting.revision) {
      await repo.prepareBatches(
        id,
        meeting.revision,
        binding['server_revision'] as int,
      );
      await drain();
    }
    final summaries = SummaryRepository(db);
    for (final summary in await summaries.list(id)) {
      if (summary.state == 'pending') {
        final current = (await meetings.get(id))!;
        if (current.revision != summary.sourceRevision) {
          await db.customStatement(
            "UPDATE summaries SET state='superseded',error='原文已修改，请重新生成当前版本' WHERE id=?",
            [summary.id],
          );
          await db.customStatement(
            "UPDATE outbox SET state='acknowledged' WHERE operation_id=?",
            [summary.id],
          );
          continue;
        }
        binding = (await repo.binding(id))!;
        final segments = summary.snapshot['segments'] as List;
        final sealed =
            await endpoint.api.call(
                  '$path/seal',
                  json: {
                    'operationId': syncOperationId(
                      '$id/${summary.sourceRevision}/seal/${summary.sourceHash}',
                    ),
                    'baseServerRevision': binding['server_revision'],
                    'clientRevision': summary.sourceRevision,
                    'segmentCount': segments.length,
                    'contentHash': summary.sourceHash,
                  },
                )
                as Map;
        final response = Map<String, dynamic>.from(
          await endpoint.api.call(
            '$path/summaries',
            json: {
              'sourceSnapshotId': sealed['snapshotId'],
              'contentHash': summary.sourceHash,
              'requestId': summary.id,
            },
          ),
        );
        await summaries.update(
          summary.id,
          response,
          snapshotId: sealed['snapshotId'] as String,
        );
        await db.customStatement(
          "UPDATE outbox SET state='acknowledged',error='' WHERE operation_id=?",
          [summary.id],
        );
      } else if (['queued', 'running'].contains(summary.state) &&
          summary.remoteId != null) {
        final response = Map<String, dynamic>.from(
          await endpoint.api.call('$path/summaries/${summary.remoteId}'),
        );
        await summaries.update(summary.id, response);
      }
    }
    await _annotations(endpoint, path, id);
    message = '文字已同步到盒子';
  }

  Future<void> _annotations(
    BoxEndpoint endpoint,
    String path,
    String id,
  ) async {
    final key = 'annotations.ack:$id';
    final stored = await db.rows('SELECT value FROM preferences WHERE key=?', [
      key,
    ]);
    var revision = stored.isEmpty
        ? 0
        : int.parse(stored.single['value'] as String);
    for (final row in await db.rows(
      "SELECT * FROM outbox WHERE meeting_id=? AND kind='annotations' AND state='pending' ORDER BY revision",
      [id],
    )) {
      final payload = Map<String, dynamic>.from(
        jsonDecode(row['payload_json'] as String) as Map,
      );
      if (!payload.containsKey('operationId')) {
        payload['operationId'] = row['operation_id'];
        payload['baseAnnotationRevision'] = revision;
        await db.customStatement(
          'UPDATE outbox SET payload_json=? WHERE operation_id=?',
          [jsonEncode(payload), row['operation_id']],
        );
      }
      final response =
          await endpoint.api.call('$path/annotations', json: payload) as Map;
      revision = response['annotationRevision'] as int;
      await db.transaction(() async {
        await db.customStatement(
          'INSERT INTO preferences(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
          [key, '$revision'],
        );
        await db.customStatement(
          "UPDATE outbox SET state='acknowledged',error='' WHERE operation_id=?",
          [row['operation_id']],
        );
      });
    }
  }
}
