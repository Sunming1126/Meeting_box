import 'package:flutter/material.dart';
import '../../domain/transcript_segment.dart';

class LocalSegmentTile extends StatelessWidget {
  const LocalSegmentTile({
    super.key,
    required this.segment,
    required this.starred,
    required this.onStar,
    required this.onEdit,
    required this.onUndo,
    required this.onPlay,
    required this.playable,
  });
  final TranscriptSegment segment;
  final bool starred, playable;
  final VoidCallback onStar, onEdit, onUndo, onPlay;
  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Text(
                '${segment.startSeconds.toStringAsFixed(1)}–${segment.endSeconds.toStringAsFixed(1)}秒',
              ),
              const Spacer(),
              IconButton(
                tooltip: '标星',
                onPressed: onStar,
                icon: Icon(
                  starred ? Icons.star : Icons.star_border,
                  color: starred ? Colors.amber : null,
                ),
              ),
              IconButton(
                tooltip: '回听这句话',
                onPressed: playable ? onPlay : null,
                icon: const Icon(Icons.play_arrow),
              ),
            ],
          ),
          SelectableText(segment.text),
          if (segment.text != segment.rawText)
            Text(
              '原始识别：${segment.rawText}',
              style: const TextStyle(color: Colors.grey),
            ),
          Row(
            children: [
              TextButton(onPressed: onEdit, child: const Text('修改')),
              TextButton(onPressed: onUndo, child: const Text('撤销最近修改')),
            ],
          ),
        ],
      ),
    ),
  );
}
