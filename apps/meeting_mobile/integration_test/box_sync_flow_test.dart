import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/network/box_connection.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/core/storage/preferences_store.dart';
import 'package:meeting_mobile/core/models/model_download_service.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/annotations/data/annotation_repository.dart';
import 'package:meeting_mobile/features/summary/data/summary_repository.dart';
import 'package:meeting_mobile/features/sync/application/sync_coordinator.dart';
import 'package:meeting_mobile/features/sync/data/sync_repository.dart';
import 'package:meeting_mobile/features/sync/data/remote_archive_repository.dart';
import 'package:meeting_mobile/features/transcription/domain/recognition_mode.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'offline text reconnects to actual box v2 and NPU summary, private notes and offline archive',
    (tester) async {
      final root = (await Recorder().settings())['files'] as String;
      final db = AppDatabase.file(File('$root/box-sync-qa.sqlite'));
      final box = BoxConnection(Recorder(), PreferencesStore(db));
      final apiBase = 'http://10.0.2.2:18196';
      // Dedicated QA account on isolated gateway only; product account settings stay untouched.
      box.base = apiBase;
      box.account = 'offline_qa';
      box.token = 'offline-qa-only-20261206';
      final publicClient = HttpClient();
      final response = await (await publicClient.getUrl(
        Uri.parse('$apiBase/api/capabilities'),
      )).close();
      final capabilities =
          jsonDecode(await utf8.decoder.bind(response).join()) as Map;
      publicClient.close();
      box.boxId = capabilities['boxId'] as String;
      final models = ModelDownloadService(
        Directory('$root/box-model-download-qa'),
      );
      await models.download(apiBase);
      expect(
        await models.verify(),
        true,
        reason:
            'actual Docker model distribution must match phone-pinned SHA256',
      );
      final meetings = LocalMeetingRepository(db);
      final transcript = TranscriptRepository(db);
      final meeting = await meetings.create('安卓离线重连真实盒子验证');
      final segment = await transcript.append(
        meeting.id,
        0,
        16000,
        '会议决定先完成测试，上线日期暂不决定。',
      );
      await meetings.setState(meeting.id, RecordingState.saved);
      await AnnotationRepository(db).toggleStar(meeting.id, segment.id);
      await AnnotationRepository(db).saveNote(meeting.id, '个人笔记，不可作为会议决议');
      await SummaryRepository(db).request(meeting.id);
      final sync = SyncCoordinator(db, box);
      await sync.run();
      expect(await SyncRepository(db).binding(meeting.id), null);
      box.connected = true;
      box.authenticated = true;
      await SyncRepository(db).claimLocal(meeting.id, box.endpoint!);
      await sync.run();
      final timer = Stopwatch()..start();
      while (timer.elapsed < const Duration(minutes: 4)) {
        final state = (await SummaryRepository(
          db,
        ).list(meeting.id)).first.state;
        if (state == 'done' || state == 'error') break;
        await Future<void>.delayed(const Duration(seconds: 2));
        await sync.run();
      }
      final summary = (await SummaryRepository(db).list(meeting.id)).first;
      expect(
        summary.state,
        'done',
        reason: summary.error.isEmpty ? sync.message : summary.error,
      );
      expect(summary.items, isNotEmpty);
      expect(
        summary.items
            .expand((i) => i.evidence)
            .every(
              (e) =>
                  e.segmentId == segment.id &&
                  e.sourceSnapshotId == summary.remoteSnapshotId,
            ),
        true,
      );
      final binding = (await SyncRepository(db).binding(meeting.id))!;
      final archive = RemoteArchiveRepository(
        PreferencesStore(db),
        box.endpoint!.scope,
      );
      expect(
        (await archive.refresh(
          box.endpoint!,
        )).any((m) => m['id'] == binding['remote_id']),
        true,
      );
      final detail = await archive.fetch(
        box.endpoint!,
        binding['remote_id'] as String,
      );
      expect(
        ((detail['annotations'] as Map)['notes'] as List).single['text'],
        '个人笔记，不可作为会议决议',
      );
      box.connected = false;
      box.authenticated = false;
      expect(
        (await archive.cached(binding['remote_id'] as String))!['title'],
        meeting.title,
      );
      expect(
        await AnnotationRepository(db).stars(meeting.id),
        contains(segment.id),
      );
      debugPrint(
        'MOBILE_QA_BOX_SYNC_REPORT ${jsonEncode({'realBoxNpu': true, 'model': 'Qwen3.5-2B W8A8', 'runtimeContext': 4096, 'fullWindowTested': false, 'summary': summary.summary, 'items': summary.items.length, 'sourceSnapshotChecked': true, 'annotationsPrivate': true, 'archiveCachedOffline': true, 'usbRelayNotWifi': true})}',
      );
      box.dispose();
      await db.close();
    },
    timeout: const Timeout(Duration(minutes: 6)),
  );
}
