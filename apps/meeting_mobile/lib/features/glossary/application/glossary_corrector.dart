import '../../../core/storage/app_database.dart';
import '../../../core/types/entity_id.dart';
import '../../transcript/data/transcript_repository.dart';
import '../data/glossary_repository.dart';
import '../domain/glossary_entry.dart';

class GlossaryCorrector {
  GlossaryCorrector(this.db);
  final AppDatabase db;
  Future<List<CorrectionPreview>> preview(String meeting) async {
    final entries = (await GlossaryRepository(
      db,
    ).list()).where((e) => e.enabled).toList();
    final rules = <String, GlossaryEntry>{};
    for (final entry in entries) {
      for (final variant in entry.variants) {
        if (rules.containsKey(variant) &&
            rules[variant]!.canonical != entry.canonical) {
          throw StateError('词库存在冲突');
        }
        rules[variant] = entry;
      }
    }
    if (rules.isEmpty) return [];
    final keys = rules.keys.toList()
      ..sort((a, b) => b.length.compareTo(a.length));
    final pattern = RegExp(
      keys
          .map((s) {
            final escaped = RegExp.escape(s);
            return RegExp(r'^[A-Za-z0-9_]').hasMatch(s)
                ? '(?<![A-Za-z0-9_])$escaped(?![A-Za-z0-9_])'
                : escaped;
          })
          .join('|'),
    );
    final result = <CorrectionPreview>[];
    for (final segment in await TranscriptRepository(db).list(meeting)) {
      final matched = <GlossaryEntry>{};
      final text = segment.text.replaceAllMapped(pattern, (m) {
        final e = rules[m[0]]!;
        matched.add(e);
        return e.canonical;
      });
      if (text != segment.text) {
        result.add(
          CorrectionPreview(
            segment.id,
            segment.revision,
            segment.text,
            text,
            matched.toList(),
          ),
        );
      }
    }
    return result;
  }

  Future<String> apply(
    String meeting,
    List<CorrectionPreview> preview,
  ) => db.transaction(() async {
    final application = entityId();
    final current = await GlossaryRepository(db).list();
    for (final change in preview) {
      for (final rule in change.entries) {
        if (!current.any(
          (e) => e.id == rule.id && e.revision == rule.revision && e.enabled,
        )) {
          throw StateError('词库已变化，请重新预览');
        }
      }
      final operation = await TranscriptRepository(db).edit(
        meeting,
        change.segmentId,
        change.after,
        expectedRevision: change.revision,
        source: 'glossary',
        correctionId: application,
      );
      for (final rule in change.entries) {
        await db.customStatement(
          'INSERT INTO correction_records(id,meeting_id,segment_id,entry_id,rule_revision,before_text,after_text,edit_operation_id) VALUES(?,?,?,?,?,?,?,?)',
          [
            entityId(),
            meeting,
            change.segmentId,
            rule.id,
            rule.revision,
            change.before,
            change.after,
            operation,
          ],
        );
      }
    }
    return application;
  });
  Future<void> undo(String application) => db.transaction(() async {
    final rows = await db.rows(
      'SELECT operation_id FROM transcript_edits WHERE correction_id=? ORDER BY revision DESC',
      [application],
    );
    if (rows.isEmpty) throw StateError('纠错记录不存在');
    for (final row in rows) {
      await TranscriptRepository(db).undo(row['operation_id'] as String);
    }
  });
}
