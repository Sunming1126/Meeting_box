import 'package:flutter/services.dart';
import '../types/legacy_document.dart';
import '../types/entity_id.dart';

class Recorder {
  static const methods = MethodChannel('localmeeting/device');
  static const events = EventChannel('localmeeting/audio');
  static final _audio = events.receiveBroadcastStream().map(
    (e) => e as Uint8List,
  );
  final String owner = entityId();
  Stream<Uint8List> get audio => _audio;
  Future<void> start() => methods.invokeMethod('start', {'owner': owner});
  Future<void> startLive() =>
      methods.invokeMethod('start', {'shortFrames': true, 'owner': owner});
  Future<void> startOffline(String meetingId) => methods.invokeMethod('start', {
    'shortFrames': true,
    'owner': owner,
    'archiveId': meetingId,
  });
  Future<String> archivePath(String meetingId) async => (await methods
      .invokeMethod<String>('archivePath', {'meetingId': meetingId}))!;
  Future<void> stop() => methods.invokeMethod('stop', {'owner': owner});
  Future<Doc> settings() async =>
      Map<String, dynamic>.from(await methods.invokeMethod('settings'));
  Future<void> save(String base) =>
      methods.invokeMethod('save', {'base': base});
  Future<void> saveAccount(String account, String token) =>
      methods.invokeMethod('saveAccount', {'account': account, 'token': token});
  Future<void> mute(bool value) => methods.invokeMethod('mute', value);
  Future<List<String>> discover() async =>
      List<String>.from(await methods.invokeMethod('discover'));
}
