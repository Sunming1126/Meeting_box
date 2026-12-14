import 'package:flutter/material.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../application/legacy_meeting_controller.dart';
import '../../../summary/presentation/pages/legacy_summary_page.dart';

/// Secondary recognition setting uses the existing durable upload coordinator.
class BoxRecordingPage extends StatelessWidget {
  const BoxRecordingPage({super.key, required this.controller});
  final MeetingController controller;
  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: controller,
    builder: (context, _) {
      final c = controller;
      return Scaffold(
        backgroundColor: meetingBackground,
        appBar: AppBar(title: Text(c.current?['title'] as String? ?? '会议记录')),
        body: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            AppSurface(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    c.recording
                        ? '正在记录'
                        : c.ending
                        ? '正在保存录音'
                        : '会议已保存',
                    style: const TextStyle(
                      fontSize: 28,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(c.message),
                  if (c.error.isNotEmpty) Text(c.error),
                  const SizedBox(height: 24),
                  if (c.recording)
                    Row(
                      children: [
                        Expanded(
                          child: OutlinedButton(
                            onPressed: c.toggleMic,
                            child: Text(c.muted ? '继续收音' : '暂停收音'),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: FilledButton(
                            onPressed: () async {
                              final end = await showDialog<bool>(
                                context: context,
                                builder: (ctx) => AlertDialog(
                                  title: const Text('结束会议？'),
                                  content: const Text('录音上传完成后自动生成总结。'),
                                  actions: [
                                    TextButton(
                                      onPressed: () =>
                                          Navigator.pop(ctx, false),
                                      child: const Text('继续记录'),
                                    ),
                                    FilledButton(
                                      onPressed: () => Navigator.pop(ctx, true),
                                      child: const Text('结束并总结'),
                                    ),
                                  ],
                                ),
                              );
                              if (end == true) await c.end();
                            },
                            child: const Text('结束会议'),
                          ),
                        ),
                      ],
                    ),
                  if (c.ending)
                    OutlinedButton(
                      onPressed: c.busy || c.pumping ? null : c.end,
                      child: const Text('重试完成上传'),
                    ),
                  if (!c.recording && !c.ending && c.current != null)
                    FilledButton(
                      onPressed: () => Navigator.push(
                        context,
                        MaterialPageRoute<void>(
                          builder: (_) =>
                              SummaryPage(controller: c, meeting: c.current!),
                        ),
                      ),
                      child: const Text('查看会议总结'),
                    ),
                ],
              ),
            ),
            const SectionHeading('逐字稿'),
            if (c.segments.isEmpty)
              const AppSurface(child: Text('开始说话，识别完成的字幕会显示在这里。')),
            for (final row in c.segments)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: AppSurface(child: SelectableText('${row['text']}')),
              ),
          ],
        ),
      );
    },
  );
}
