import 'package:flutter/material.dart';
import '../../domain/summary_snapshot.dart';

class EvidenceSnapshotPage extends StatefulWidget {
  const EvidenceSnapshotPage({
    super.key,
    required this.summary,
    required this.segmentId,
  });
  final SummarySnapshot summary;
  final String segmentId;
  @override
  State<EvidenceSnapshotPage> createState() => _EvidenceSnapshotPageState();
}

class _EvidenceSnapshotPageState extends State<EvidenceSnapshotPage> {
  final target = GlobalKey();
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final ctx = target.currentContext;
      if (ctx != null) Scrollable.ensureVisible(ctx, alignment: .25);
    });
  }

  @override
  Widget build(BuildContext context) {
    final rows = widget.summary.snapshot['segments'] as List;
    final valid = rows.any((r) => r['id'] == widget.segmentId);
    return Scaffold(
      appBar: AppBar(title: Text('总结原文 · 版本${widget.summary.sourceRevision}')),
      body: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Padding(
              padding: EdgeInsets.all(20),
              child: Text('这是该次总结实际使用的原文快照。引用有效不代表AI结论已核实。'),
            ),
            if (!valid) const Text('该证据未提供有效原句'),
            for (final row in rows)
              Container(
                key: row['id'] == widget.segmentId ? target : null,
                color: row['id'] == widget.segmentId
                    ? Colors.amber.shade100
                    : null,
                padding: const EdgeInsets.all(18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${((row['startSample'] as int) / 16000).toStringAsFixed(1)}s',
                    ),
                    SelectableText(row['text'] as String),
                    if (row['text'] != row['rawText'])
                      Text(
                        '原始识别：${row['rawText']}',
                        style: const TextStyle(color: Colors.grey),
                      ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
