import 'dart:async';

import 'package:flutter/cupertino.dart' show CupertinoIcons;
import 'package:flutter/material.dart';
import 'package:flutter_markdown/flutter_markdown.dart';

import 'package:meeting_mobile/meeting.dart';

import 'package:meeting_mobile/features/groups/presentation/pages/group_recordings_page.dart';

class GroupResult extends StatelessWidget {
  const GroupResult({
    super.key,
    required this.api,
    required this.account,
    required this.room,
    required this.onRetry,
  });
  final MeetingApi api;
  final String account;
  final Doc room;
  final Future<void> Function() onRetry;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('小组会议详情'),
      actions: [
        IconButton(
          tooltip: '各成员录音与原文',
          icon: const Icon(CupertinoIcons.waveform),
          onPressed: () => Navigator.of(context).push(
            MaterialPageRoute(
              builder: (_) => GroupRecordings(api: api, room: room),
            ),
          ),
        ),
      ],
    ),
    body: ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          room['title'],
          style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 18),
        const Text(
          'AI 会议总结',
          style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 12),
        if (room['state'] == 'finishing' || room['state'] == 'closing') ...[
          const LinearProgressIndicator(),
          const SizedBox(height: 10),
          const Text('正在整理录音和生成纪要'),
        ] else if (room['state'] == 'error') ...[
          Text(room['error']),
          if (room['host'] == account)
            TextButton(
              onPressed: () async {
                try {
                  await onRetry();
                } catch (e) {
                  if (context.mounted) {
                    ScaffoldMessenger.of(
                      context,
                    ).showSnackBar(SnackBar(content: Text('$e')));
                  }
                }
              },
              child: const Text('重试总结'),
            ),
        ] else
          MarkdownBody(data: room['summary'], selectable: true),
      ],
    ),
  );
}
