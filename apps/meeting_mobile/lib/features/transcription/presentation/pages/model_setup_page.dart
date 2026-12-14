import 'package:flutter/material.dart';
import '../../../../app/app_services.dart';
import '../../../../shared/widgets/app_surface.dart';

class ModelSetupPage extends StatefulWidget {
  const ModelSetupPage({super.key, required this.services});
  final AppServices services;
  @override
  State<ModelSetupPage> createState() => _ModelSetupPageState();
}

class _ModelSetupPageState extends State<ModelSetupPage> {
  bool busy = false;
  String message = '模型随安装包提供，无需联网下载。';
  @override
  void initState() {
    super.initState();
    check();
  }

  Future<void> check() async {
    final ready = await widget.services.models.verify();
    if (mounted) {
      setState(
        () => message = ready ? '模型完整，可离线使用' : '首次开始会议时会自动准备内置模型，也可在此提前准备。',
      );
    }
  }

  Future<void> install() async {
    setState(() {
      busy = true;
      message = '正在从安装包准备并校验模型…';
    });
    try {
      await widget.services.models.ensureBundled();
      if (mounted) setState(() => message = '模型完整，可离线使用');
    } catch (e) {
      if (mounted) setState(() => message = '$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: meetingBackground,
    appBar: AppBar(title: const Text('手机离线识别')),
    body: ListView(
      padding: const EdgeInsets.all(24),
      children: [
        AppSurface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Icon(Icons.graphic_eq, size: 48, color: meetingBlue),
              const SizedBox(height: 24),
              const Text(
                '手机离线识别',
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 16),
              Text(message, style: const TextStyle(height: 1.6)),
              const SizedBox(height: 24),
              if (busy) const LinearProgressIndicator(),
              FilledButton(
                onPressed: busy ? null : install,
                child: const Text('准备 / 修复内置模型'),
              ),
              TextButton(
                onPressed: busy ? null : check,
                child: const Text('重新校验'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        const Text(
          'SenseVoice INT8 + Silero VAD\n模型约 241MB，首次解压需额外空间。音频在手机本地识别，停顿后确认分段字幕。当前模型不提供逐字流式输出。',
          style: TextStyle(color: meetingSecondary, height: 1.8),
        ),
      ],
    ),
  );
}
