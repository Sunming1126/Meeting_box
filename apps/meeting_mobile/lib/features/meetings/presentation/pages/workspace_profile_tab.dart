import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import '../../../../app/coordinators/workspace_controller.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../../../shared/widgets/reference_ui.dart';
import 'workspace_info_page.dart';

class WorkspaceProfileTab extends StatelessWidget {
  const WorkspaceProfileTab({
    super.key,
    required this.controller,
    required this.account,
    required this.device,
    required this.models,
    required this.glossary,
    required this.team,
  });
  final WorkspaceController controller;
  final VoidCallback account, device, models, glossary, team;
  void info(BuildContext context, WorkspaceInfo type) =>
      Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) =>
              WorkspaceInfoPage(services: controller.services, type: type),
        ),
      );
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.fromLTRB(16, 14, 16, 110),
    children: [
      const Padding(
        padding: EdgeInsets.symmetric(horizontal: 3),
        child: Text('我的', style: referenceTitle),
      ),
      const SizedBox(height: 20),
      Material(
        color: Colors.transparent,
        child: ListTile(
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 10,
            vertical: 3,
          ),
          leading: Container(
            width: 58,
            height: 58,
            decoration: const BoxDecoration(
              shape: BoxShape.circle,
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Color(0xffb6d6ff), Color(0xffdfebff)],
              ),
            ),
            child: const Icon(
              CupertinoIcons.person_fill,
              size: 38,
              color: meetingBlue,
            ),
          ),
          title: Text(
            controller.legacy.account.isEmpty
                ? '我的账户'
                : controller.legacy.displayName,
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600),
          ),
          subtitle: const Text(
            '个人空间',
            style: TextStyle(fontSize: 14, color: meetingSecondary),
          ),
          trailing: const Icon(
            CupertinoIcons.chevron_right,
            size: 17,
            color: meetingSecondary,
          ),
          onTap: account,
        ),
      ),
      const SizedBox(height: 20),
      GroupedSettings(
        children: [
          SettingsRow(
            icon: CupertinoIcons.rectangle,
            title: '会议设备',
            value: controller.services.box.connected ? '已连接' : '未连接',
            valueColor: controller.services.box.connected
                ? const Color(0xff18ad29)
                : meetingSecondary,
            onTap: device,
          ),
          SettingsRow(icon: CupertinoIcons.mic, title: '录音与转写', onTap: models),
          SettingsRow(
            icon: CupertinoIcons.book,
            title: '个人词库',
            onTap: glossary,
          ),
        ],
      ),
      const SizedBox(height: 20),
      GroupedSettings(
        children: [
          SettingsRow(
            icon: CupertinoIcons.person_2,
            title: '团队与群组',
            onTap: team,
          ),
          SettingsRow(
            icon: CupertinoIcons.cloud,
            title: '存储与数据',
            onTap: () => info(context, WorkspaceInfo.storage),
          ),
          SettingsRow(
            icon: CupertinoIcons.shield,
            title: '隐私设置',
            onTap: () => info(context, WorkspaceInfo.privacy),
          ),
          SettingsRow(
            icon: CupertinoIcons.info_circle,
            title: '关于',
            onTap: () => info(context, WorkspaceInfo.about),
          ),
        ],
      ),
      const SizedBox(height: 24),
      const AppSurface(
        padding: EdgeInsets.symmetric(horizontal: 18, vertical: 14),
        child: Row(
          children: [
            Icon(CupertinoIcons.waveform, size: 23, color: meetingSecondary),
            SizedBox(width: 14),
            Text(
              '语音模型已内置',
              style: TextStyle(fontSize: 14, color: meetingSecondary),
            ),
          ],
        ),
      ),
    ],
  );
}
