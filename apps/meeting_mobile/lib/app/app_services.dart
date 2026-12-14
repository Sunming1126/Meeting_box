import 'dart:io';
import 'package:path_provider/path_provider.dart';
import '../core/audio/native_audio_bridge.dart';
import '../core/storage/app_database.dart';
import '../core/storage/preferences_store.dart';
import '../core/network/box_connection.dart';
import '../core/models/model_download_service.dart';
import '../core/models/model_manifest.dart';
import '../features/meetings/data/local_meeting_repository.dart';
import '../features/sync/application/sync_coordinator.dart';
import 'coordinators/meeting_session_coordinator.dart';

class AppServices {
  AppServices(this.db, this.root) {
    box = BoxConnection(Recorder(), PreferencesStore(db));
    models = ModelDownloadService(
      Directory('${root.path}/asr_models/$phoneModelVersion'),
    );
    session = MeetingSessionCoordinator(db, models);
    sync = SyncCoordinator(db, box);
  }
  final AppDatabase db;
  final Directory root;
  late final BoxConnection box;
  late final ModelDownloadService models;
  late final MeetingSessionCoordinator session;
  late final SyncCoordinator sync;
  static Future<AppServices> open() async {
    final root = await getApplicationSupportDirectory();
    await root.create(recursive: true);
    final db = AppDatabase.file(File('${root.path}/meetings.sqlite'));
    await LocalMeetingRepository(db).recoverInterrupted();
    return AppServices(db, root);
  }
}
