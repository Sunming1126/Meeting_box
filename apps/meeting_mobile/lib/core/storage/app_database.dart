import 'dart:io';
import 'package:drift/drift.dart';
import 'package:drift/native.dart';
import 'migrations/schema_v1.dart';
import 'migrations/schema_v2.dart';

/// SQL is versioned explicitly; feature repositories own their typed mappings.
class AppDatabase extends GeneratedDatabase {
  AppDatabase(super.executor);
  factory AppDatabase.file(File file) => AppDatabase(NativeDatabase(file));
  factory AppDatabase.memory() => AppDatabase(NativeDatabase.memory());

  @override
  int get schemaVersion => 2;
  @override
  Iterable<TableInfo> get allTables => const [];
  @override
  MigrationStrategy get migration => MigrationStrategy(
    onCreate: (_) async {
      for (final statement in [...schemaV1, ...schemaV2]) {
        await customStatement(statement);
      }
    },
    onUpgrade: (_, from, to) async {
      if (from == 1 && to == 2) {
        for (final statement in schemaV2) {
          await customStatement(statement);
        }
      } else {
        throw StateError('不支持数据库迁移 $from → $to');
      }
    },
    beforeOpen: (_) async => customStatement('PRAGMA foreign_keys = ON'),
  );

  Future<List<Map<String, Object?>>> rows(
    String sql, [
    List<Object?> args = const [],
  ]) async {
    final variables = args
        .map(
          (v) => switch (v) {
            int() => Variable<int>(v),
            double() => Variable<double>(v),
            String() => Variable<String>(v),
            null => const Variable<String>(null),
            _ => throw ArgumentError(
              'Unsupported SQL argument ${v.runtimeType}',
            ),
          },
        )
        .toList();
    return (await customSelect(
      sql,
      variables: variables,
    ).get()).map((r) => r.data).toList();
  }
}
