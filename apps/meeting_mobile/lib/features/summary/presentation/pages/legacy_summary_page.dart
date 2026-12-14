import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:flutter_markdown/flutter_markdown.dart';
import 'package:meeting_mobile/meeting.dart';
import 'package:meeting_mobile/shared/widgets/meeting_widgets.dart';
import 'package:meeting_mobile/shared/formatters/meeting_format.dart';

import 'package:meeting_mobile/features/playback/presentation/pages/legacy_recording_page.dart';

class SummaryPage extends StatelessWidget {
  const SummaryPage({
    super.key,
    required this.controller,
    required this.meeting,
  });
  final MeetingController controller;
  final Doc meeting;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: controller,
    builder: (context, _) {
      final c = controller;
      final doc = c.current?['id'] == meeting['id'] ? c.current! : meeting;
      final summary = doc['summary'] as String;
      return Scaffold(
        appBar: AppBar(
          title: const Text('会议详情'),
          actions: [
            IconButton(
              key: const Key('openRecording'),
              tooltip: '录音与原文',
              icon: const Icon(CupertinoIcons.waveform),
              onPressed: () => Navigator.of(context).push(
                CupertinoPageRoute<void>(
                  builder: (_) => RecordingPage(api: c.api, doc: doc),
                ),
              ),
            ),
            const SizedBox(width: 8),
          ],
        ),
        body: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            heading(doc['title']),
            const SizedBox(height: 8),
            Text(
              date(doc['created']),
              style: const TextStyle(color: Colors.blueGrey),
            ),
            const SizedBox(height: 22),
            Row(
              children: [
                const Expanded(
                  child: Text(
                    'AI 会议总结',
                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
                  ),
                ),
                if (summary.isNotEmpty)
                  IconButton(
                    tooltip: '复制总结',
                    onPressed: () => copy(context, summary),
                    icon: const Icon(CupertinoIcons.doc_on_doc),
                  ),
              ],
            ),
            if (doc['summary_state'] == 'running') ...[
              const LinearProgressIndicator(),
              const SizedBox(height: 10),
              Text('${doc['summary_progress']}'),
            ] else
              MarkdownBody(
                key: const Key('summaryText'),
                selectable: true,
                data: summary.isNotEmpty
                    ? summary
                    : doc['summary_state'] == 'error'
                    ? '${doc['error']}'
                    : '暂无会议总结',
              ),
            if (!c.locked && doc['state'] == 'recording')
              TextButton(onPressed: c.end, child: const Text('结束此会议并总结'))
            else if (!c.locked &&
                doc['summary_state'] != 'done' &&
                doc['summary_state'] != 'running' &&
                (doc['segments'] as List).isNotEmpty)
              TextButton(
                onPressed: () async {
                  try {
                    await c.summarize();
                  } catch (e) {
                    c.fail(e);
                  }
                },
                child: const Text('生成会议总结'),
              ),
            if (c.error.isNotEmpty) Text(c.error),
          ],
        ),
      );
    },
  );
}
