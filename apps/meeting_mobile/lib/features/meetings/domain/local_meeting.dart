import '../../transcription/domain/recognition_mode.dart';

class LocalMeeting {
  const LocalMeeting({
    required this.id,
    required this.title,
    required this.createdMs,
    required this.mode,
    required this.state,
    required this.ownerScope,
    required this.revision,
    required this.saveAudio,
    required this.processedSamples,
    this.audioPath,
    this.timezoneMinutes = 480,
    this.error = '',
  });
  final String id, title, ownerScope, error;
  final int createdMs, revision, processedSamples;
  final RecognitionMode mode;
  final RecordingState state;
  final bool saveAudio;
  final String? audioPath;
  final int timezoneMinutes;

  factory LocalMeeting.fromRow(Map<String, Object?> r) => LocalMeeting(
    id: r['id'] as String,
    title: r['title'] as String,
    createdMs: r['created_ms'] as int,
    mode: RecognitionMode.values.byName(r['mode'] as String),
    state: RecordingState.values.byName(r['state'] as String),
    ownerScope: r['owner_scope'] as String,
    revision: r['revision'] as int,
    saveAudio: r['save_audio'] == 1,
    processedSamples: r['processed_samples'] as int,
    audioPath: r['audio_path'] as String?,
    timezoneMinutes: (r['timezone_minutes'] as int?) ?? 480,
    error: r['error'] as String,
  );
}
