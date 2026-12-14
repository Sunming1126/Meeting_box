import 'package:flutter/material.dart';
import '../../domain/summary_snapshot.dart';
import '../pages/evidence_snapshot_page.dart';

class LocalSummaryView extends StatelessWidget {
  const LocalSummaryView({
    super.key,
    required this.summaries,
    required this.currentRevision,
  });
  final List<SummarySnapshot> summaries;
  final int currentRevision;
  static const labels = {
    'decision': '决议',
    'proposal': '提议',
    'task': '待办',
    'open': '未决',
    'info': '信息',
  };
  static const states = {
    'pending': '待连接盒子',
    'queued': '排队中',
    'running': '生成中',
    'done': '已生成',
    'error': '生成失败',
    'superseded': '原文已更新',
  };
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      const Text('AI纪要草稿，请核对原文；个人笔记不会自动作为会议事实输入。'),
      if (summaries.isEmpty) const Text('暂无总结。结束会议后将等待盒子生成。'),
      for (final summary in summaries)
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  '原文版本 ${summary.sourceRevision} · ${states[summary.state] ?? '待处理'}',
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
                if (summary.sourceRevision != currentRevision)
                  const Text(
                    '原文已修改，此总结为旧版',
                    style: TextStyle(color: Colors.orange),
                  ),
                if (summary.state == 'pending') const Text('已保存，连接盒子后生成'),
                if (summary.error.isNotEmpty) Text(summary.error),
                if (summary.summary.isNotEmpty) SelectableText(summary.summary),
                for (final item in summary.items)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SelectableText(
                          '${labels[item.kind] ?? item.kind}：${item.text}',
                        ),
                        if (item.owner != null) Text('负责人：${item.owner}'),
                        if (item.dueRaw != null || item.due != null)
                          Text('时间：${item.due ?? item.dueRaw}'),
                        if (item.needsReview) const Text('需要人工核对'),
                        if (item.evidence.isEmpty) const Text('未提供原文证据'),
                        Wrap(
                          children: [
                            for (var i = 0; i < item.evidence.length; i++)
                              TextButton(
                                onPressed: () {
                                  final ref = item.evidence[i];
                                  final valid =
                                      (summary.snapshot['segments'] as List)
                                          .any(
                                            (r) => r['id'] == ref.segmentId,
                                          ) &&
                                      (ref.sourceSnapshotId == null ||
                                          ref.sourceSnapshotId ==
                                              summary.remoteSnapshotId);
                                  if (valid) {
                                    Navigator.push(
                                      context,
                                      MaterialPageRoute<void>(
                                        builder: (_) => EvidenceSnapshotPage(
                                          summary: summary,
                                          segmentId: ref.segmentId,
                                        ),
                                      ),
                                    );
                                  } else {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      const SnackBar(
                                        content: Text('证据版本或原句无效，无法定位'),
                                      ),
                                    );
                                  }
                                },
                                child: Text('查看原文 ${i + 1}'),
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
    ],
  );
}
