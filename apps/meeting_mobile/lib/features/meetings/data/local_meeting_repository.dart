import 'dart:convert';
import '../../../core/storage/app_database.dart';
import '../../../core/types/entity_id.dart';
import '../../transcription/domain/recognition_mode.dart';
import '../domain/local_meeting.dart';

class LocalMeetingRepository {
  LocalMeetingRepository(this.db);
  final AppDatabase db;
  Future<LocalMeeting> create(
    String title, {
    String ownerScope = 'local',
    RecognitionMode mode = RecognitionMode.phone,
    bool saveAudio = true,
  }) async {
    final id = entityId();
    await db.customStatement(
      'INSERT INTO meetings(id,title,created_ms,mode,state,owner_scope,save_audio,timezone_minutes) VALUES(?,?,?,?,?,?,?,?)',
      [
        id,
        title.trim().isEmpty ? '未命名会议' : title.trim(),
        DateTime.now().millisecondsSinceEpoch,
        mode.name,
        RecordingState.recording.name,
        ownerScope,
        saveAudio ? 1 : 0,
        DateTime.now().timeZoneOffset.inMinutes,
      ],
    );
    return (await get(id))!;
  }

  Future<LocalMeeting?> get(String id) async {
    final rows = await db.rows('SELECT * FROM meetings WHERE id=?', [id]);
    return rows.isEmpty ? null : LocalMeeting.fromRow(rows.single);
  }

  Future<List<LocalMeeting>> list() async => (await db.rows(
    'SELECT * FROM meetings ORDER BY created_ms DESC,id',
  )).map(LocalMeeting.fromRow).toList();

  Future<void> setAudio(String id, String path) => db.customStatement(
    'UPDATE meetings SET audio_path=? WHERE id=?',
    [path, id],
  );
  Future<void> setState(String id, RecordingState state, {String error = ''}) =>
      db.customStatement('UPDATE meetings SET state=?,error=? WHERE id=?', [
        state.name,
        error,
        id,
      ]);

  Future<void> recoverInterrupted() => db.customStatement(
    "UPDATE meetings SET state='interrupted',error='上次录音已中断，已保存的音频和文字可恢复' WHERE state IN ('recording','processing')",
  );

  /// Text changes and their durable sync intent share one SQLite transaction.
  Future<int> nextRevision(String id) async {
    await db.customStatement(
      'UPDATE meetings SET revision=revision+1 WHERE id=?',
      [id],
    );
    final meeting = (await get(id))!;
    await db.customStatement(
      'INSERT INTO outbox(operation_id,meeting_id,revision,kind,payload_json) VALUES(?,?,?,?,?)',
      [
        entityId(),
        id,
        meeting.revision,
        'transcript',
        jsonEncode({'revision': meeting.revision}),
      ],
    );
    return meeting.revision;
  }
}
