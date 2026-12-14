import 'dart:async';

import 'package:flutter/material.dart';

import 'package:meeting_mobile/meeting.dart';

import 'package:meeting_mobile/features/groups/presentation/widgets/group_widgets.dart';
import 'package:meeting_mobile/features/groups/presentation/pages/organization_page.dart';

class GroupInvitePage extends StatefulWidget {
  const GroupInvitePage({super.key, required this.api, required this.account});
  final MeetingApi api;
  final String account;

  @override
  State<GroupInvitePage> createState() => _GroupInvitePageState();
}

class _GroupInvitePageState extends State<GroupInvitePage> {
  Doc? organization;
  final selected = <String>{};
  final title = TextEditingController();
  bool busy = true;
  String error = '';

  @override
  void initState() {
    super.initState();
    unawaited(load());
  }

  Future<void> load() async {
    try {
      final result = await widget.api.call('/api/organizations');
      if (mounted) setState(() => organization = result);
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> start() async {
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final room = await widget.api.call(
        '/api/groups',
        json: {
          'members': selected.toList(),
          'title': title.text,
          'client_created': DateTime.now().millisecondsSinceEpoch / 1000,
        },
      );
      if (mounted) Navigator.pop(context, room);
    } catch (e) {
      if (mounted) {
        setState(() {
          error = e.toString();
          busy = false;
        });
      }
    }
  }

  @override
  void dispose() {
    title.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final org = organization;
    final limit = org?['limit'] as int? ?? 1;
    return Scaffold(
      appBar: AppBar(title: const Text('发起小组会议')),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          if (busy) const LinearProgressIndicator(),
          if (error.isNotEmpty) Text(error),
          if (!busy && org == null)
            FilledButton(
              onPressed: () async {
                await Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => OrganizationPage(api: widget.api),
                  ),
                );
                if (mounted) await load();
              },
              child: const Text('发起或加入组织'),
            ),
          if (org != null) ...[
            TextField(
              controller: title,
              maxLength: 100,
              decoration: const InputDecoration(
                labelText: '会议主题（选填）',
                counterText: '',
              ),
            ),
            const SizedBox(height: 20),
            Text(
              '邀请成员   ${selected.length + 1}/$limit',
              style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
            ),
            for (final member in records(
              org['members'],
            ).where((m) => m['account'] != widget.account))
              CheckboxListTile(
                title: Text(member['name']),
                subtitle: Text(member['account']),
                secondary: MemberAvatar(name: member['name'], small: true),
                value: selected.contains(member['account']),
                onChanged:
                    busy ||
                        (selected.length >= limit - 1 &&
                            !selected.contains(member['account']))
                    ? null
                    : (checked) => setState(() {
                        if (checked == true) {
                          selected.add(member['account']);
                        } else {
                          selected.remove(member['account']);
                        }
                      }),
              ),
            const SizedBox(height: 18),
            FilledButton(
              onPressed: busy ? null : start,
              child: Text(selected.isEmpty ? '进入会议' : '发送邀请并进入会议'),
            ),
          ],
        ],
      ),
    );
  }
}
