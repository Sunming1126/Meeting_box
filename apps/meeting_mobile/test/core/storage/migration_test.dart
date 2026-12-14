import 'dart:io';
import 'package:drift/drift.dart';
import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meeting_mobile/core/storage/app_database.dart';
import 'package:meeting_mobile/core/storage/migrations/schema_v1.dart';
import 'package:meeting_mobile/features/meetings/data/local_meeting_repository.dart';
import 'package:meeting_mobile/features/transcript/data/transcript_repository.dart';

class VersionOneDatabase extends AppDatabase {
  VersionOneDatabase(super.executor);
  @override
  int get schemaVersion => 1;
  @override
  MigrationStrategy get migration => MigrationStrategy(
    onCreate: (_) async {
      for (final sql in schemaV1) {
        await customStatement(sql);
      }
    },
  );
}

void main() {
  test(
    'v1 to v2 migration preserves meetings, immutable source and pending sync',
    () async {
      final directory = await Directory.systemTemp.createTemp(
        'schema-migrate-',
      );
      final file = File('${directory.path}/db.sqlite');
      final old = VersionOneDatabase(NativeDatabase(file));
      await old.customStatement(
        "INSERT INTO meetings(id,title,created_ms,mode,state,owner_scope,revision) VALUES('old','旧记录',1,'phone','saved','local',1)",
      );
      await old.customStatement(
        "INSERT INTO segments VALUES('segment','old',0,16000,'保留原文',1)",
      );
      await old.customStatement(
        "INSERT INTO outbox(operation_id,meeting_id,revision,kind,payload_json) VALUES('op','old',1,'transcript','{}')",
      );
      await old.close();
      final current = AppDatabase.file(file);
      expect((await LocalMeetingRepository(current).get('old'))!.title, '旧记录');
      expect(
        (await TranscriptRepository(current).list('old')).single.rawText,
        '保留原文',
      );
      expect(
        (await current.rows('SELECT * FROM outbox')).single['state'],
        'pending',
      );
      expect(await current.rows('SELECT * FROM sync_batches'), isEmpty);
      await current.close();
      await directory.delete(recursive: true);
    },
  );
}
