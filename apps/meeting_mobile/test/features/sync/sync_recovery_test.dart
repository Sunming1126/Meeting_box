import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/network/box_connection.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/core/storage/preferences_store.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/summary/data/summary_repository.dart';
import 'package:meeting_mobile/features/summary/domain/transcript_snapshot.dart';
import 'package:meeting_mobile/features/sync/application/sync_coordinator.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/transcript/domain/transcript_segment.dart';
import 'package:meeting_mobile/features/transcription/domain/recognition_mode.dart';

void main() {
  test(
    'Dart source snapshot fingerprint matches the Python protocol exactly',
    () {
      final source = TranscriptSnapshot([
        const TranscriptSegment(
          id: '11111111111111111111111111111111',
          meetingId: 'unused',
          startSample: 0,
          endSample: 16000,
          rawText: '预算上限3000元。',
          text: '预算上限3000元。',
          revision: 1,
        ),
      ]);
      expect(
        source.hash,
        'ec6783314dc266173e8b3c34137b8fb0a8e693c928a9828c88bebb1bffda3d07',
      );
    },
  );
  test(
    'lost server acknowledgement survives process restart with identical operation and source snapshot',
    () async {
      final dir = await Directory.systemTemp.createTemp('sync-recovery-');
      final file = File('${dir.path}/meetings.sqlite');
      var db = AppDatabase.file(file);
      final cache = <String, Map<String, dynamic>>{};
      var failed = false;
      var committed = 0;
      var requests = 0;
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      server.listen((request) async {
        final input =
            jsonDecode(await utf8.decoder.bind(request).join())
                as Map<String, dynamic>;
        var result = <String, dynamic>{};
        if (request.uri.path.endsWith('/import')) {
          result = {
            'id': '22222222222222222222222222222222',
            'boxId': 'box-a',
            'serverRevision': 0,
            'clientRevision': 0,
          };
        } else if (request.uri.path.endsWith('/transcript-batches')) {
          requests++;
          final op = input['operationId'] as String;
          if (!cache.containsKey(op)) {
            committed++;
            cache[op] = {
              'serverRevision': committed,
              'clientRevision': input['clientRevision'],
            };
          }
          if (!failed) {
            failed = true;
            request.response.statusCode = 503;
            result = {'error': 'simulated response loss after commit'};
          } else {
            result = cache[op]!;
          }
        } else if (request.uri.path.endsWith('/seal')) {
          result = {
            'snapshotId': '33333333333333333333333333333333',
            'contentHash': input['contentHash'],
          };
        } else if (request.uri.path.endsWith('/summaries')) {
          result = {
            'id': '44444444444444444444444444444444',
            'state': 'done',
            'content': {'summary': '先测试，日期未定', 'items': []},
            'error': '',
          };
        }
        request.response.headers.contentType = ContentType.json;
        request.response.write(jsonEncode(result));
        await request.response.close();
      });
      BoxConnection connection(AppDatabase db) =>
          BoxConnection(Recorder(), PreferencesStore(db))
            ..base = 'http://127.0.0.1:${server.port}'
            ..boxId = 'box-a'
            ..account = 'alice'
            ..token = 'synthetic-test-token'
            ..connected = true
            ..authenticated = true;
      var box = connection(db);
      final meeting = await LocalMeetingRepository(
        db,
      ).create('断网同步', ownerScope: box.endpoint!.scope);
      await TranscriptRepository(
        db,
      ).append(meeting.id, 0, 16000, '先完成测试，上线日期未定。');
      await LocalMeetingRepository(
        db,
      ).setState(meeting.id, RecordingState.saved);
      final summary = await SummaryRepository(db).request(meeting.id);
      await SyncCoordinator(db, box).run();
      expect(
        (await db.rows('SELECT * FROM sync_batches')).single['acknowledged'],
        0,
      );
      expect(
        (await db.rows('SELECT * FROM remote_bindings')).single['ack_revision'],
        0,
      );
      box.dispose();
      await db.close();
      db = AppDatabase.file(file);
      box = connection(db);
      await SyncCoordinator(db, box).run();
      expect(committed, 1);
      expect(requests, 2);
      expect(
        (await db.rows('SELECT * FROM sync_batches')).single['acknowledged'],
        1,
      );
      expect(
        (await db.rows('SELECT * FROM remote_bindings')).single['ack_revision'],
        1,
      );
      final restored = (await SummaryRepository(db).list(meeting.id)).single;
      expect(restored.id, summary.id);
      expect(restored.sourceHash, summary.sourceHash);
      expect(restored.state, 'done');
      expect(restored.remoteSnapshotId, '33333333333333333333333333333333');
      box.dispose();
      await db.close();
      await server.close(force: true);
      await dir.delete(recursive: true);
    },
  );
}
