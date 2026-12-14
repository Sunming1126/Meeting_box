import 'dart:async';

import 'package:flutter/cupertino.dart' show CupertinoIcons;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:qr_flutter/qr_flutter.dart';

import 'package:meeting_mobile/meeting.dart';

import 'package:meeting_mobile/features/groups/presentation/widgets/group_widgets.dart';

class OrganizationPage extends StatefulWidget {
  const OrganizationPage({
    super.key,
    required this.api,
    this.onboarding = false,
  });
  final MeetingApi api;
  final bool onboarding;

  @override
  State<OrganizationPage> createState() => _OrganizationPageState();
}

class _OrganizationPageState extends State<OrganizationPage> {
  Doc? org;
  bool loading = true;
  String error = '';

  @override
  void initState() {
    super.initState();
    unawaited(load());
  }

  Future<void> load({String? path, Doc? data}) async {
    setState(() {
      loading = true;
      error = '';
    });
    try {
      final result = await widget.api.call(
        path ?? '/api/organizations',
        json: data,
      );
      if (mounted) setState(() => org = result);
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<String?> input(String label, {bool numeric = false}) {
    var value = '';
    return showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(label),
        content: TextField(
          autofocus: true,
          maxLength: numeric ? 6 : 60,
          keyboardType: numeric ? TextInputType.number : TextInputType.text,
          inputFormatters: numeric
              ? [FilteringTextInputFormatter.digitsOnly]
              : null,
          onChanged: (text) => value = text,
          onSubmitted: (text) => Navigator.pop(context, text),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('取消'),
          ),
          if (numeric)
            TextButton(
              onPressed: () async {
                final code = await Navigator.of(context).push<String>(
                  MaterialPageRoute(
                    builder: (_) => const OrganizationScanner(),
                  ),
                );
                if (context.mounted && code != null) {
                  Navigator.pop(context, code);
                }
              },
              child: const Text('扫码加入'),
            ),
          FilledButton(
            onPressed: () => Navigator.pop(context, value),
            child: const Text('确认'),
          ),
        ],
      ),
    );
  }

  Future<void> change(bool join) async {
    final value = await input(join ? '输入 6 位邀请码' : '组织名称', numeric: join);
    if (!mounted || value == null) return;
    await load(
      path: join ? '/api/organizations/join' : '/api/organizations',
      data: {join ? 'code' : 'name': value},
    );
  }

  @override
  Widget build(BuildContext context) {
    final organization = org;
    return Scaffold(
      appBar: AppBar(
        title: const Text('组织'),
        automaticallyImplyLeading: !widget.onboarding,
        actions: [
          if (widget.onboarding)
            IconButton(
              tooltip: '关闭',
              onPressed: () => Navigator.pop(context),
              icon: const Icon(CupertinoIcons.xmark),
            ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          if (loading) const LinearProgressIndicator(),
          if (error.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 16),
              child: Text(error),
            ),
          if (!loading && organization == null) ...[
            const Text(
              '与同事一起开会',
              style: TextStyle(fontSize: 31, fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: () => change(false),
              icon: const Icon(CupertinoIcons.plus),
              label: const Text('发起组织'),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: () => change(true),
              icon: const Icon(CupertinoIcons.person_add),
              label: const Text('加入组织'),
            ),
          ],
          if (organization != null) ...[
            Text(
              organization['name'],
              style: const TextStyle(fontSize: 31, fontWeight: FontWeight.w700),
            ),
            if (organization['code'] case String code) ...[
              const SizedBox(height: 24),
              Center(
                child: QrImageView(
                  data: 'boxmeeting:organization:$code',
                  size: 152,
                  backgroundColor: Colors.white,
                ),
              ),
              const SizedBox(height: 8),
              Center(
                child: Text(
                  code,
                  style: const TextStyle(
                    fontSize: 26,
                    letterSpacing: 5,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              TextButton(
                onPressed: () {
                  Clipboard.setData(ClipboardData(text: code));
                  ScaffoldMessenger.of(
                    context,
                  ).showSnackBar(const SnackBar(content: Text('邀请码已复制')));
                },
                child: const Text('复制邀请码'),
              ),
            ],
            const SizedBox(height: 20),
            const Text(
              '组织成员',
              style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
            ),
            for (final member in records(organization['members']))
              ListTile(
                leading: MemberAvatar(name: member['name'], small: true),
                title: Text(member['name']),
                subtitle: Text(member['account']),
                trailing: member['account'] == organization['owner']
                    ? const Text('创建者')
                    : null,
              ),
          ],
        ],
      ),
    );
  }
}

class OrganizationScanner extends StatefulWidget {
  const OrganizationScanner({super.key});

  @override
  State<OrganizationScanner> createState() => _OrganizationScannerState();
}

class _OrganizationScannerState extends State<OrganizationScanner> {
  bool done = false;
  final controller = MobileScannerController(formats: [BarcodeFormat.qrCode]);

  @override
  void dispose() {
    unawaited(controller.dispose());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('扫描组织二维码')),
    body: MobileScanner(
      controller: controller,
      onDetect: (capture) {
        if (done) return;
        for (final barcode in capture.barcodes) {
          final match = RegExp(
            r'^(?:boxmeeting:organization:)?([0-9]{6})$',
          ).firstMatch(barcode.rawValue ?? '');
          if (match != null) {
            done = true;
            Navigator.pop(context, match[1]);
            break;
          }
        }
      },
    ),
  );
}
