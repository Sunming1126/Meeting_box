import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import '../../../../app/coordinators/workspace_controller.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../../../shared/widgets/reference_ui.dart';
import '../../domain/meeting_list_entry.dart';
import '../widgets/meeting_entry_tile.dart';
import 'meeting_preparation_page.dart';

class WorkspaceHomeTab extends StatelessWidget {
  const WorkspaceHomeTab({
    super.key,
    required this.controller,
    required this.prepare,
    required this.join,
    required this.open,
    required this.showAll,
    required this.resume,
  });
  final WorkspaceController controller;
  final void Function(MeetingIntent) prepare;
  final VoidCallback join, showAll, resume;
  final void Function(MeetingListEntry) open;
  @override
  Widget build(BuildContext context) {
    final s = controller.services;
    final now = DateTime.now();
    const weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'];
    final active =
        s.session.active ||
        controller.legacy.recording ||
        controller.legacy.ending;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 110),
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 4),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('今天', style: referenceTitle),
                    const SizedBox(height: 5),
                    Text(
                      '${now.month}月${now.day}日 ${weekdays[now.weekday - 1]}',
                      style: const TextStyle(
                        fontSize: 14,
                        color: meetingSecondary,
                      ),
                    ),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  SizedBox(
                    height: 30,
                    child: TextButton(
                      onPressed: join,
                      style: TextButton.styleFrom(
                        padding: EdgeInsets.zero,
                        minimumSize: const Size(76, 30),
                      ),
                      child: const Text('加入会议', style: TextStyle(fontSize: 16)),
                    ),
                  ),
                  const SizedBox(height: 5),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 5,
                    ),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(18),
                      border: Border.all(
                        color: const Color(0xffe7e7ed),
                        width: .5,
                      ),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 7,
                          height: 7,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: s.box.connected
                                ? const Color(0xff25bf35)
                                : const Color(0xffa4a4ad),
                          ),
                        ),
                        const SizedBox(width: 6),
                        Text(
                          s.box.connected ? '设备已连接' : '设备未连接',
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        AppSurface(
          padding: const EdgeInsets.fromLTRB(18, 22, 18, 0),
          child: Column(
            children: [
              const MeetingWave(),
              const SizedBox(height: 15),
              Text(
                active ? '会议进行中' : '开始会议',
                style: const TextStyle(
                  fontSize: 25,
                  fontWeight: FontWeight.w700,
                  height: 1.3,
                  color: Colors.black,
                ),
              ),
              const SizedBox(height: 3),
              const Text(
                '录音与文字自动保存',
                style: TextStyle(fontSize: 15, color: meetingSecondary),
              ),
              const SizedBox(height: 16),
              Semantics(
                label: active ? '返回当前会议' : '开始会议',
                button: true,
                child: Container(
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    boxShadow: [
                      BoxShadow(
                        color: meetingBlue.withValues(alpha: .16),
                        blurRadius: 12,
                        offset: const Offset(0, 4),
                      ),
                    ],
                  ),
                  child: SizedBox.square(
                    dimension: 80,
                    child: FilledButton(
                      key: const Key('phone-new-meeting'),
                      onPressed: active
                          ? resume
                          : () => prepare(MeetingIntent.personal),
                      style: FilledButton.styleFrom(
                        shape: const CircleBorder(),
                        backgroundColor: meetingBlue,
                        padding: EdgeInsets.zero,
                      ),
                      child: Icon(
                        active
                            ? CupertinoIcons.waveform
                            : CupertinoIcons.mic_fill,
                        size: 37,
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 18),
              const Divider(height: 1, thickness: .5, color: Color(0xffe5e5ec)),
              SizedBox(
                height: 72,
                child: Row(
                  children: [
                    Expanded(
                      child: _shortcut(
                        CupertinoIcons.person_2,
                        '多人会议',
                        '邀请成员',
                        () => prepare(MeetingIntent.group),
                      ),
                    ),
                    Container(
                      height: 44,
                      width: .5,
                      color: const Color(0xffe5e5ec),
                    ),
                    Expanded(
                      child: _shortcut(
                        CupertinoIcons.placemark,
                        '会议室',
                        '选择共享空间',
                        () => prepare(MeetingIntent.room),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(4, 19, 4, 9),
          child: Row(
            children: [
              const Text(
                '最近会议',
                style: TextStyle(
                  fontSize: 21,
                  fontWeight: FontWeight.w700,
                  color: Colors.black,
                ),
              ),
              const Spacer(),
              TextButton(
                onPressed: showAll,
                style: TextButton.styleFrom(
                  minimumSize: const Size(0, 30),
                  padding: EdgeInsets.zero,
                ),
                child: const Text('查看全部', style: TextStyle(fontSize: 14)),
              ),
            ],
          ),
        ),
        if (controller.entries.isEmpty)
          const AppSurface(
            padding: EdgeInsets.symmetric(vertical: 22, horizontal: 16),
            child: Center(
              child: Text(
                '暂无会议',
                style: TextStyle(fontSize: 14, color: meetingSecondary),
              ),
            ),
          )
        else
          AppSurface(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Column(
              children: [
                for (final e in controller.entries.take(2)) ...[
                  if (e != controller.entries.first)
                    const Divider(height: 1, thickness: .5, indent: 48),
                  MeetingEntryTile(
                    entry: e,
                    compact: true,
                    onTap: () => open(e),
                  ),
                ],
              ],
            ),
          ),
      ],
    );
  }

  Widget _shortcut(
    IconData icon,
    String title,
    String subtitle,
    VoidCallback action,
  ) => InkWell(
    onTap: action,
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, size: 28, color: meetingBlue),
          const SizedBox(width: 10),
          Flexible(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  subtitle,
                  style: const TextStyle(fontSize: 12, color: meetingSecondary),
                ),
              ],
            ),
          ),
        ],
      ),
    ),
  );
}
