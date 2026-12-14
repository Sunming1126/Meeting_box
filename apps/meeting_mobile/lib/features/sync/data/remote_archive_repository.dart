import 'dart:convert';
import '../../../core/network/box_connection.dart';
import '../../../core/storage/preferences_store.dart';

/// Account-scoped, read-only copies never enter the local editing/upload queue.
class RemoteArchiveRepository {
  RemoteArchiveRepository(this.preferences, this.scope);
  final PreferencesStore preferences;
  final String scope;
  String get _key => 'remote.archive:$scope';
  Future<List<Map<String, dynamic>>> cachedList() async {
    final data = await preferences.get(_key);
    return data == null
        ? []
        : (jsonDecode(data) as List)
              .map((e) => Map<String, dynamic>.from(e as Map))
              .toList();
  }

  Future<Map<String, dynamic>?> cached(String remoteId) async {
    final data = await preferences.get('$_key:$remoteId');
    return data == null ? null : jsonDecode(data) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> refresh(BoxEndpoint endpoint) async {
    if (endpoint.scope != scope) throw StateError('请连接原盒子和账号');
    final rows = await endpoint.api.call('/api/v2/meetings') as List;
    await preferences.set(_key, jsonEncode(rows));
    return rows.map((e) => Map<String, dynamic>.from(e as Map)).toList();
  }

  Future<Map<String, dynamic>> fetch(
    BoxEndpoint endpoint,
    String remoteId,
  ) async {
    if (endpoint.scope != scope) throw StateError('请连接原盒子和账号');
    final path = '/api/v2/meetings/$remoteId';
    final detail = Map<String, dynamic>.from(
      await endpoint.api.call(path) as Map,
    );
    final snapshots = <String, dynamic>{};
    for (final job in detail['summaries'] as List) {
      final sid = job['sourceSnapshotId'] as String;
      if (!snapshots.containsKey(sid)) {
        snapshots[sid] = await endpoint.api.call('$path/snapshots/$sid');
      }
    }
    detail['snapshots'] = snapshots;
    await preferences.set('$_key:$remoteId', jsonEncode(detail));
    return detail;
  }
}
