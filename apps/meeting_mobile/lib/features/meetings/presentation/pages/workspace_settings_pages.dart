import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import '../../../../app/coordinators/workspace_controller.dart';
import '../../../../shared/widgets/app_surface.dart';

class WorkspaceAccountPage extends StatefulWidget {
  const WorkspaceAccountPage({super.key, required this.controller});
  final WorkspaceController controller;
  @override
  State<WorkspaceAccountPage> createState() => _WorkspaceAccountPageState();
}

class _WorkspaceAccountPageState extends State<WorkspaceAccountPage> {
  final account = TextEditingController(),
      password = TextEditingController(),
      name = TextEditingController();
  @override
  void dispose() {
    account.dispose();
    password.dispose();
    name.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: widget.controller.legacy,
    builder: (context, _) {
      final c = widget.controller.legacy;
      return Scaffold(
        backgroundColor: meetingBackground,
        appBar: AppBar(title: const Text('账号')),
        body: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            const Icon(
              CupertinoIcons.person_crop_circle,
              size: 64,
              color: meetingBlue,
            ),
            const SizedBox(height: 24),
            AppSurface(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (c.account.isNotEmpty) ...[
                    Text(
                      c.displayName,
                      style: const TextStyle(
                        fontSize: 24,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    Text(c.account),
                    const SizedBox(height: 24),
                    OutlinedButton(
                      onPressed: c.locked
                          ? null
                          : () async {
                              await c.logout();
                              await widget.controller.refresh();
                            },
                      child: const Text('退出账号'),
                    ),
                  ] else ...[
                    const Text(
                      '同步与多人协作',
                      style: TextStyle(
                        fontSize: 24,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      '个人记录无需登录。连接盒子后，使用原账号同步历史与生成总结。',
                      style: TextStyle(color: meetingSecondary, height: 1.6),
                    ),
                    const SizedBox(height: 24),
                    TextField(
                      key: const Key('account'),
                      controller: account,
                      decoration: const InputDecoration(labelText: '账号'),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      key: const Key('password'),
                      controller: password,
                      obscureText: true,
                      enableSuggestions: false,
                      decoration: const InputDecoration(labelText: '密码'),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: name,
                      decoration: const InputDecoration(labelText: '姓名（注册时选填）'),
                    ),
                    const SizedBox(height: 20),
                    FilledButton(
                      key: const Key('login'),
                      onPressed: c.connected && !c.busy
                          ? () async {
                              if (account.text.trim().isEmpty ||
                                  password.text.isEmpty) {
                                c.fail('请输入账号和密码');
                                return;
                              }
                              await c.login(
                                account.text.trim(),
                                password.text,
                                display: name.text.trim(),
                              );
                              if (c.account.isNotEmpty) {
                                password.clear();
                                await widget.controller.refresh();
                              }
                            }
                          : null,
                      child: Text(c.busy ? '正在连接…' : '登录 / 注册'),
                    ),
                  ],
                  if (!c.connected)
                    const Padding(
                      padding: EdgeInsets.only(top: 16),
                      child: Text('请连接盒子 Wi-Fi 后重试。'),
                    ),
                  if (c.error.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 16),
                      child: Text(
                        c.error,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
      );
    },
  );
}

class WorkspaceDevicePage extends StatefulWidget {
  const WorkspaceDevicePage({super.key, required this.controller});
  final WorkspaceController controller;
  @override
  State<WorkspaceDevicePage> createState() => _WorkspaceDevicePageState();
}

class _WorkspaceDevicePageState extends State<WorkspaceDevicePage> {
  late final address = TextEditingController(
    text: widget.controller.services.box.base,
  );
  bool busy = false;
  @override
  void dispose() {
    address.dispose();
    super.dispose();
  }

  Future<void> connect({bool automatic = false}) async {
    setState(() => busy = true);
    try {
      if (automatic) {
        await widget.controller.legacy.autoConnect();
      } else {
        await widget.controller.legacy.connect(address.text);
      }
      await widget.controller.refresh();
      if (widget.controller.legacy.connected) {
        await widget.controller.legacy.loadBox();
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: widget.controller,
    builder: (context, _) {
      final c = widget.controller;
      return Scaffold(
        backgroundColor: meetingBackground,
        appBar: AppBar(title: const Text('盒子与连接')),
        body: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            AppSurface(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Icon(
                    c.services.box.connected
                        ? CupertinoIcons.wifi
                        : CupertinoIcons.wifi_slash,
                    color: meetingBlue,
                    size: 48,
                  ),
                  const SizedBox(height: 20),
                  Text(c.services.box.message, textAlign: TextAlign.center),
                  const SizedBox(height: 24),
                  FilledButton(
                    onPressed: busy || c.legacy.locked
                        ? null
                        : () => connect(automatic: true),
                    child: const Text('自动查找盒子'),
                  ),
                  const SizedBox(height: 16),
                  TextField(
                    key: const Key('boxAddress'),
                    controller: address,
                    keyboardType: TextInputType.url,
                    decoration: const InputDecoration(
                      labelText: '手动地址',
                      hintText: 'http://192.168.50.1:8091',
                    ),
                  ),
                  const SizedBox(height: 12),
                  OutlinedButton(
                    key: const Key('connectConfirm'),
                    onPressed: busy || c.legacy.locked ? null : connect,
                    child: const Text('连接此地址'),
                  ),
                  if (busy) const LinearProgressIndicator(),
                  if (c.legacy.error.isNotEmpty) Text(c.legacy.error),
                ],
              ),
            ),
            const SizedBox(height: 20),
            const Text(
              '连接盒子 Wi-Fi 后会自动发现设备。没有盒子也可以录音和转写，AI 总结需要连接盒子。共享范围在会前单独选择。',
              style: TextStyle(color: meetingSecondary, height: 1.7),
            ),
          ],
        ),
      );
    },
  );
}
