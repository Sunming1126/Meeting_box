import 'app_database.dart';

class PreferencesStore {
  PreferencesStore(this.db);
  final AppDatabase db;
  Future<String?> get(String key) async {
    final rows = await db.rows('SELECT value FROM preferences WHERE key=?', [
      key,
    ]);
    return rows.isEmpty ? null : rows.single['value'] as String;
  }

  Future<void> set(String key, String value) => db.customStatement(
    'INSERT INTO preferences(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
    [key, value],
  );
}
