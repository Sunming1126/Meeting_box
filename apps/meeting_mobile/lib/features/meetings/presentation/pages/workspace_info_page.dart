import 'dart:io';
import 'package:flutter/material.dart';
import '../../../../app/app_services.dart';
import '../../../../shared/widgets/app_surface.dart';

enum WorkspaceInfo { storage, privacy, about }

class WorkspaceInfoPage extends StatelessWidget {
  const WorkspaceInfoPage({
    super.key,
    required this.services,
    required this.type,
  });
  final AppServices services;
  final WorkspaceInfo type;
  Future<Map<String, Object>> statistics() async {
    final meetings = await services.db.rows(
      'SELECT COUNT(*) AS count FROM meetings',
    );
    final notes = await services.db.rows('SELECT COUNT(*) AS count FROM notes');
    var bytes = 0;
    if (await services.root.exists()) {
      await for (final file in services.root.list(
        recursive: true,
        followLinks: false,
      )) {
        if (file is File) bytes += await file.length();
      }
    }
    return {
      '会议记录': meetings.single['count']!,
      '个人笔记': notes.single['count']!,
      '本机数据': '${(bytes / 1048576).toStringAsFixed(1)} MB',
    };
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(switch (type) {
        WorkspaceInfo.storage => '存储与数据',
        WorkspaceInfo.privacy => '隐私设置',
        WorkspaceInfo.about => '关于',
      }),
    ),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (type == WorkspaceInfo.storage)
          FutureBuilder<Map<String, Object>>(
            future: statistics(),
            builder: (context, snapshot) => AppSurface(
              child: snapshot.hasError
                  ? const Text('暂时无法读取存储信息')
                  : !snapshot.hasData
                  ? const Center(child: CircularProgressIndicator())
                  : Column(
                      children: [
                        for (final e in snapshot.data!.entries)
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            title: Text(e.key),
                            trailing: Text('${e.value}'),
                          ),
                      ],
                    ),
            ),
          ),
        if (type == WorkspaceInfo.privacy)
          const AppSurface(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '个人记录',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
                ),
                SizedBox(height: 8),
                Text(
                  '录音与文字保存在本机。连接盒子后，已绑定的会议会同步到原盒子的本人账号。',
                  style: TextStyle(height: 1.7),
                ),
                SizedBox(height: 20),
                Text(
                  '共享会议',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
                ),
                SizedBox(height: 8),
                Text(
                  '仅受邀成员可访问共享内容。个人笔记不随共享逐字稿公开。',
                  style: TextStyle(height: 1.7),
                ),
              ],
            ),
          ),
        if (type == WorkspaceInfo.about)
          AppSurface(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text(
                  '盒子会议',
                  style: TextStyle(fontSize: 23, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 8),
                const Text('版本 1.6.0'),
                const SizedBox(height: 20),
                TextButton(
                  onPressed: () => showLicensePage(
                    context: context,
                    applicationName: '盒子会议',
                    applicationVersion: '1.6.0',
                  ),
                  child: const Text('开源许可'),
                ),
              ],
            ),
          ),
      ],
    ),
  );
}
