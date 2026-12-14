import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import '../app_services.dart';
import '../../core/storage/preferences_store.dart';
import '../../features/meetings/application/legacy_meeting_controller.dart';
import '../../features/meetings/data/local_meeting_repository.dart';
import '../../features/meetings/domain/meeting_list_entry.dart';
import '../../features/sync/data/remote_archive_repository.dart';

class WorkspaceController extends ChangeNotifier {
  WorkspaceController(this.services, {MeetingController? legacy})
    : legacy = legacy ?? MeetingController(requireAccount: true) {
    this.legacy.addListener(changed);
    services.box.addListener(changed);
    services.session.addListener(changed);
  }
  final AppServices services;
  final MeetingController legacy;
  List<MeetingListEntry> entries = [];
  List<Map<String, dynamic>> groups = [];
  bool refreshing = false, disposed = false;
  String error = '';
  Timer? timer;
  String? _loadedScope;
  String get _identity =>
      '${services.box.localOwnerScope}|${legacy.base}|${legacy.account}';
  String? _publishedIdentity;
  Future<void> init() async {
    try {
      await legacy.init();
    } catch (e) {
      error = '$e';
    }
    await refresh();
    if (disposed) return;
    timer = Timer.periodic(
      const Duration(seconds: 12),
      (_) => unawaited(refresh()),
    );
  }

  void changed() {
    if (disposed) return;
    if (_publishedIdentity != null && _publishedIdentity != _identity) {
      entries = [];
      groups = [];
    }
    notifyListeners();
  }

  Future<void> refresh() async {
    if (refreshing || disposed) return;
    refreshing = true;
    error = '';
    try {
      await services.box.refresh();
      await services.sync.run();
      final legacyScope = '${legacy.base}|${legacy.account}';
      if (_loadedScope != legacyScope) groups = [];
      _loadedScope = legacyScope;
      if (legacy.connected && legacy.account.isNotEmpty) {
        try {
          await legacy.refresh();
          final result = await legacy.api.call('/api/groups') as List;
          groups = result
              .map((e) => Map<String, dynamic>.from(e as Map))
              .toList();
        } catch (e) {
          error = '部分盒子记录刷新失败：$e';
        }
      } else {
        groups = [];
      }
      await reload();
    } catch (e) {
      error = '刷新暂未完成：$e';
    } finally {
      refreshing = false;
      changed();
    }
  }

  Future<void> reload() async {
    final identity = _identity;
    final scope = services.box.localOwnerScope;
    final rows = (await LocalMeetingRepository(
      services.db,
    ).list()).where((m) => m.ownerScope == 'local' || m.ownerScope == scope);
    final merged = <MeetingListEntry>[];
    for (final m in rows) {
      final summaries = await services.db.rows(
        'SELECT state,content_json FROM summaries WHERE meeting_id=? ORDER BY created_ms DESC,id DESC LIMIT 1',
        [m.id],
      );
      final stars = await services.db.rows(
        'SELECT 1 FROM bookmarks b JOIN segments s ON s.id=b.segment_id WHERE s.meeting_id=? AND b.actor=? LIMIT 1',
        [m.id, m.ownerScope],
      );
      final text = await services.db.rows(
        'SELECT raw_text AS text FROM segments WHERE meeting_id=? UNION ALL SELECT text FROM transcript_edits WHERE meeting_id=? UNION ALL SELECT text FROM notes WHERE meeting_id=? AND actor=?',
        [m.id, m.id, m.id, m.ownerScope],
      );
      final done = summaries.isNotEmpty && summaries.first['state'] == 'done';
      final content =
          summaries.isNotEmpty && summaries.first['content_json'] != null
          ? jsonDecode(summaries.first['content_json'] as String) as Map
          : null;
      merged.add(
        MeetingListEntry(
          id: m.id,
          title: m.title,
          createdMs: m.createdMs,
          source: MeetingSource.phone,
          status: m.state.name == 'recording'
              ? '记录中'
              : done
              ? '已总结'
              : m.state.name == 'interrupted'
              ? '已中断'
              : '待总结',
          data: {
            'starred': stars.isNotEmpty,
            'pendingSummary': !done && m.state.name != 'recording',
            'durationSeconds': m.processedSamples ~/ 16000,
            'preview': content?['summary'] as String? ?? '',
            'searchText': text.map((r) => r['text']).join(' '),
          },
        ),
      );
    }
    final bound = <String>{};
    if (scope != null) {
      final bindings = await services.db.rows(
        'SELECT remote_id FROM remote_bindings WHERE owner_scope=?',
        [scope],
      );
      bound.addAll(bindings.map((b) => b['remote_id'] as String));
      final repo = RemoteArchiveRepository(
        PreferencesStore(services.db),
        scope,
      );
      var remote = await repo.cachedList();
      try {
        if (services.box.endpoint != null) {
          remote = await repo.refresh(services.box.endpoint!);
        }
      } catch (e) {
        error = '正在显示已缓存的会议：$e';
      }
      for (final r in remote) {
        final cached = await repo.cached(r['id'] as String);
        final summaries = cached?['summaries'] as List? ?? [];
        final done = summaries.any((j) => j['state'] == 'done');
        final annotations = cached?['annotations'] as Map?;
        final segments = cached?['segments'] as List? ?? [];
        final notes = annotations?['notes'] as List? ?? [];
        final preview = summaries.isEmpty
            ? ''
            : (summaries.first['content'] as Map?)?['summary'] as String? ?? '';
        merged.add(
          MeetingListEntry(
            id: r['id'] as String,
            title: '${r['title']}',
            createdMs: (r['createdMs'] as num?)?.toInt() ?? 0,
            source: MeetingSource.archive,
            status: done
                ? '已总结'
                : cached == null
                ? '已同步'
                : '待总结',
            data: {
              ...r,
              'starred': (annotations?['bookmarks'] as List? ?? []).isNotEmpty,
              'pendingSummary': cached != null && !done,
              'preview': preview,
              'searchText': [
                ...segments.map((s) => '${s['text']} ${s['rawText']}'),
                ...notes.map((n) => '${n['text']}'),
              ].join(' '),
            },
          ),
        );
      }
    }
    // Never retain group rows across account/box switches.
    if (legacy.account.isNotEmpty &&
        legacy.connected &&
        legacy.base == services.box.base &&
        legacy.account == services.box.account) {
      for (final r in legacy.history) {
        merged.add(
          MeetingListEntry(
            id: '${r['id']}',
            title: '${r['title']}',
            createdMs: _time(r),
            source: MeetingSource.box,
            status: r['state'] == 'recording'
                ? '记录中'
                : r['summary_state'] == 'done'
                ? '已总结'
                : '待总结',
            data: {
              ...r,
              'pendingSummary':
                  r['state'] != 'recording' && r['summary_state'] != 'done',
              'preview': r['summary'] as String? ?? '',
              'searchText': '${r['summary'] ?? ''} ${r['segments'] ?? ''}',
            },
          ),
        );
      }
      for (final r in groups) {
        merged.add(
          MeetingListEntry(
            id: '${r['id']}',
            title: '${r['title']}',
            createdMs: _time(r),
            source: MeetingSource.group,
            status: r['state'] == 'active'
                ? '共享中'
                : r['state'] == 'done'
                ? '已总结'
                : '待总结',
            data: r,
          ),
        );
      }
    }
    if (!disposed && identity == _identity) {
      _publishedIdentity = identity;
      entries = mergeMeetingEntries(merged, bound);
      changed();
    }
  }

  int _time(Map<String, dynamic> r) =>
      (((r['created'] ?? r['client_created'] ?? 0) as num) * 1000).toInt();
  @override
  void dispose() {
    disposed = true;
    timer?.cancel();
    services.box.removeListener(changed);
    services.session.removeListener(changed);
    legacy.removeListener(changed);
    legacy.dispose();
    super.dispose();
  }
}
