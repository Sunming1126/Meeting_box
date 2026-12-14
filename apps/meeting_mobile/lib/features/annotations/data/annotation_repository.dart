import 'dart:convert';
import '../../../core/storage/app_database.dart';
import '../../../core/types/entity_id.dart';
import '../../meetings/data/local_meeting_repository.dart';

class AnnotationRepository {
  AnnotationRepository(this.db);
  final AppDatabase db;
  Future<String> _actor(String meeting) async =>
      (await LocalMeetingRepository(db).get(meeting))!.ownerScope;
  Future<Set<String>> stars(String meeting) async => (await db.rows(
    'SELECT b.segment_id FROM bookmarks b JOIN segments s ON s.id=b.segment_id WHERE s.meeting_id=? AND b.actor=?',
    [meeting, await _actor(meeting)],
  )).map((r) => r['segment_id'] as String).toSet();
  Future<List<Map<String, Object?>>> notes(String meeting) async => db.rows(
    'SELECT * FROM notes WHERE meeting_id=? AND actor=? ORDER BY id',
    [meeting, await _actor(meeting)],
  );
  Future<void> toggleStar(String meeting, String segment) =>
      db.transaction(() async {
        final found = await db.rows(
          'SELECT id FROM segments WHERE meeting_id=? AND id=?',
          [meeting, segment],
        );
        if (found.isEmpty) throw StateError('原句不存在');
        final actor = await _actor(meeting);
        if ((await stars(meeting)).contains(segment)) {
          await db.customStatement(
            'DELETE FROM bookmarks WHERE actor=? AND segment_id=?',
            [actor, segment],
          );
        } else {
          await db.customStatement(
            'INSERT INTO bookmarks(actor,segment_id) VALUES(?,?)',
            [actor, segment],
          );
        }
        await _changed(meeting);
      });
  Future<String> saveNote(
    String meeting,
    String text, {
    String? id,
    int? expectedRevision,
  }) => db.transaction(() async {
    if (text.trim().isEmpty) throw ArgumentError('笔记不能为空');
    final actor = await _actor(meeting);
    final key = id ?? entityId();
    final previous = await db.rows(
      'SELECT * FROM notes WHERE id=? AND meeting_id=? AND actor=?',
      [key, meeting, actor],
    );
    if (id != null &&
        (previous.isEmpty || previous.single['revision'] != expectedRevision)) {
      throw StateError('笔记已修改，请重新打开');
    }
    await db.customStatement(
      'INSERT INTO notes(id,meeting_id,actor,text,revision) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET text=excluded.text,revision=excluded.revision',
      [
        key,
        meeting,
        actor,
        text.trim(),
        previous.isEmpty ? 1 : (previous.single['revision'] as int) + 1,
      ],
    );
    await _changed(meeting);
    return key;
  });
  Future<void> deleteNote(String meeting, String id, int revision) =>
      db.transaction(() async {
        final rows = await notes(meeting);
        if (!rows.any((r) => r['id'] == id && r['revision'] == revision)) {
          throw StateError('笔记已修改');
        }
        await db.customStatement(
          'DELETE FROM notes WHERE id=? AND meeting_id=? AND actor=?',
          [id, meeting, await _actor(meeting)],
        );
        await _changed(meeting);
      });
  Future<void> _changed(String meeting) async {
    final rows = await db.rows(
      "SELECT COALESCE(MAX(revision),0) n FROM outbox WHERE meeting_id=? AND kind='annotations'",
      [meeting],
    );
    final revision = (rows.single['n'] as int) + 1;
    final bookmarks = (await stars(meeting)).toList()..sort();
    await db.customStatement(
      'INSERT INTO outbox(operation_id,meeting_id,revision,kind,payload_json) VALUES(?,?,?,?,?)',
      [
        entityId(),
        meeting,
        revision,
        'annotations',
        jsonEncode({
          'bookmarks': bookmarks,
          'notes': (await notes(
            meeting,
          )).map((r) => {'id': r['id'], 'text': r['text']}).toList(),
        }),
      ],
    );
  }
}
