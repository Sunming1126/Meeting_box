import 'dart:convert';
import '../../../core/storage/app_database.dart';
import '../../../core/types/entity_id.dart';
import '../domain/glossary_entry.dart';

class GlossaryRepository {
  GlossaryRepository(this.db);
  final AppDatabase db;
  Future<List<GlossaryEntry>> list() async =>
      (await db.rows('SELECT * FROM glossary ORDER BY canonical,id'))
          .map(
            (r) => GlossaryEntry(
              id: r['id'] as String,
              canonical: r['canonical'] as String,
              variants: List<String>.from(
                jsonDecode(r['variants_json'] as String) as List,
              ),
              category: r['category'] as String,
              note: r['note'] as String,
              enabled: r['enabled'] == 1,
              revision: r['revision'] as int,
            ),
          )
          .toList();
  Future<void> save({
    String? id,
    required String canonical,
    required List<String> variants,
    String category = '行业词',
    String note = '',
    bool enabled = true,
    int? expectedRevision,
  }) => db.transaction(() async {
    canonical = canonical.trim();
    variants = variants
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty && s != canonical)
        .toSet()
        .toList();
    if (canonical.isEmpty || variants.isEmpty) {
      throw ArgumentError('请填写正确词和至少一个明确错词');
    }
    final entries = await list();
    final old = entries.where((e) => e.id == id).firstOrNull;
    if (id != null && old?.revision != expectedRevision) {
      throw StateError('词条已修改');
    }
    if (enabled) {
      for (final other in entries.where((e) => e.id != id && e.enabled)) {
        if (other.canonical != canonical &&
            variants.any(other.variants.contains)) {
          throw StateError('同一错词对应多个正确词，请先解决冲突');
        }
      }
    }
    await db.customStatement(
      'INSERT INTO glossary(id,canonical,variants_json,category,note,enabled,revision) VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET canonical=excluded.canonical,variants_json=excluded.variants_json,category=excluded.category,note=excluded.note,enabled=excluded.enabled,revision=excluded.revision',
      [
        id ?? entityId(),
        canonical,
        jsonEncode(variants),
        category,
        note,
        enabled ? 1 : 0,
        (old?.revision ?? 0) + 1,
      ],
    );
  });
  Future<void> remove(String id) =>
      db.customStatement('DELETE FROM glossary WHERE id=?', [id]);
}
