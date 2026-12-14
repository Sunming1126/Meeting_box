import 'dart:convert';
import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:meeting_mobile/core/audio/native_audio_bridge.dart';
import 'package:meeting_mobile/core/models/model_download_service.dart';
import 'package:meeting_mobile/core/models/model_manifest.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';
import 'package:meeting_mobile/features/transcription/data/phone_sensevoice_engine.dart';
import 'package:meeting_mobile/features/transcription/domain/asr_event.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'real SenseVoice/VAD on Android persists fixture transcript, flushes final speech and resumes without duplicates',
    (tester) async {
      final config = await Recorder().settings();
      final files = config['files'] as String;
      final models = ModelDownloadService(
        Directory('$files/asr_models/$phoneModelVersion'),
      );
      final fixture = Directory('$files/test-fixtures/asr');
      debugPrint('MOBILE_QA_STAGE_REQUEST');
      for (
        var i = 0;
        i < 120 && !await File('${fixture.path}/ready').exists();
        i++
      ) {
        await Future<void>.delayed(const Duration(milliseconds: 500));
      }
      expect(
        await File('${fixture.path}/ready').exists(),
        true,
        reason: 'host must stage the verified model and fixture',
      );
      expect(await models.verify(), true);
      final db = AppDatabase.file(File('$files/asr-fixture-test.sqlite'));
      final meetings = LocalMeetingRepository(db);
      final transcript = TranscriptRepository(db);
      final meeting = await meetings.create('手机端离线ASR合成音频验证');
      Future<void> decode(int resume) async {
        final engine = PhoneSenseVoiceEngine();
        final saved = engine.events.asyncMap((event) async {
          if (event is AsrSegment) {
            await transcript.append(
              meeting.id,
              event.startSample,
              event.endSample,
              event.text,
            );
          }
        }).drain<void>();
        try {
          await engine.start(
            models.directory.path,
            fixture.path,
            resumeSample: resume,
          );
          await engine.finish();
          await saved;
        } finally {
          await engine.dispose();
        }
      }

      final clock = Stopwatch()..start();
      await decode(0);
      clock.stop();
      final segments = await transcript.list(meeting.id);
      expect(segments.length, greaterThanOrEqualTo(4));
      expect(segments.map((s) => s.text).join(), contains('本地'));
      expect(segments.map((s) => s.text).join(), contains('云端'));
      expect(
        segments.last.startSeconds,
        greaterThan(27),
        reason: 'the last phrase must be returned by VAD flush',
      );
      await decode(segments.last.endSample);
      expect((await transcript.list(meeting.id)).length, segments.length);
      debugPrint(
        'MOBILE_QA_ASR_REPORT ${jsonEncode({'model': phoneModelVersion, 'engine': 'sherpa_onnx 2.0.3 Android x86_64 CPU', 'elapsedMs': clock.elapsedMilliseconds, 'segments': segments.map((s) => s.toJson()).toList(), 'tailFlushed': true, 'resumeDeduplicated': true})}',
      );
      await db.close();
    },
    timeout: const Timeout(Duration(minutes: 3)),
  );
}
