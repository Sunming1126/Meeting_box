import 'package:flutter/material.dart';
import '../../../../app/app_services.dart';
import '../../../../core/storage/preferences_store.dart';
import '../../../sync/data/remote_archive_repository.dart';
import '../../../summary/domain/summary_snapshot.dart';
import '../../../summary/presentation/widgets/local_summary_view.dart';

class RemoteArchivePage extends StatefulWidget {
  const RemoteArchivePage({
    super.key,
    required this.services,
    required this.scope,
  });
  final AppServices services;
  final String scope;
  @override
  State<RemoteArchivePage> createState() => _RemoteArchivePageState();
}

class _RemoteArchivePageState extends State<RemoteArchivePage> {
  List<Map<String, dynamic>> meetings = [];
  String status = '';
  bool busy = false;
  late final repo = RemoteArchiveRepository(
    PreferencesStore(widget.services.db),
    widget.scope,
  );
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    meetings = await repo.cachedList();
    if (mounted) setState(() {});
    final endpoint = widget.services.box.endpoint;
    if (endpoint == null) {
      if (mounted) setState(() => status = '离线缓存；连接原盒子后可刷新');
      return;
    }
    try {
      final rows = await repo.refresh(endpoint);
      if (mounted) setState(() => meetings = rows);
    } catch (e) {
      if (mounted) setState(() => status = '$e');
    }
  }

  Future<void> open(String id) async {
    if (busy) return;
    setState(() => busy = true);
    var detail = await repo.cached(id);
    try {
      final endpoint = widget.services.box.endpoint;
      if (endpoint != null) detail = await repo.fetch(endpoint, id);
    } catch (e) {
      status = '刷新失败，显示已缓存内容：$e';
    }
    if (mounted) {
      setState(() => busy = false);
      if (detail != null) {
        await Navigator.push(
          context,
          MaterialPageRoute<void>(
            builder: (_) => RemoteArchiveDetail(detail: detail!),
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(status.isEmpty ? '本机尚未缓存，请连接原盒子' : status)),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('盒子文字会议归档'),
      actions: [IconButton(onPressed: load, icon: const Icon(Icons.refresh))],
    ),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Text('同账号归档，可缓存后离线查看。录音保留在原采音手机；需要修改时请在原手机的本机会议中编辑。'),
        if (status.isNotEmpty) Text(status),
        if (busy) const LinearProgressIndicator(),
        for (final m in meetings)
          ListTile(
            title: Text(m['title'] as String),
            onTap: () => open(m['id'] as String),
          ),
      ],
    ),
  );
}

class RemoteArchiveDetail extends StatelessWidget {
  const RemoteArchiveDetail({super.key, required this.detail});
  final Map<String, dynamic> detail;
  @override
  Widget build(BuildContext context) {
    final snapshots = detail['snapshots'] as Map;
    final summaries = (detail['summaries'] as List).map((j) {
      final source = Map<String, dynamic>.from(
        snapshots[j['sourceSnapshotId']] as Map,
      );
      final content = j['content'] as Map?;
      return SummarySnapshot(
        id: j['id'] as String,
        meetingId: detail['id'] as String,
        sourceRevision: source['sourceRevision'] as int,
        sourceHash: source['contentHash'] as String,
        snapshot: source,
        state: j['state'] as String,
        remoteSnapshotId: j['sourceSnapshotId'] as String,
        items: ((content?['items'] as List?) ?? [])
            .map(
              (i) => SummaryItem.fromJson(Map<String, dynamic>.from(i as Map)),
            )
            .toList(),
        summary: content?['summary'] as String? ?? '',
        error: j['error'] as String? ?? '',
      );
    }).toList();
    final annotations = detail['annotations'] as Map?;
    return Scaffold(
      appBar: AppBar(title: Text(detail['title'] as String)),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          LocalSummaryView(
            summaries: summaries,
            currentRevision: detail['clientRevision'] as int,
          ),
          const Divider(),
          const Text('归档逐字稿'),
          for (final row in detail['segments'] as List)
            ListTile(
              title: SelectableText(row['text'] as String),
              subtitle: row['rawText'] == row['text']
                  ? null
                  : Text('原始识别：${row['rawText']}'),
            ),
          const Divider(),
          const Text('个人笔记'),
          for (final note in annotations?['notes'] as List? ?? [])
            ListTile(title: Text(note['text'] as String)),
        ],
      ),
    );
  }
}
