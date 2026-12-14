import 'package:flutter/cupertino.dart' show CupertinoIcons;
import 'package:flutter/material.dart';

import 'package:meeting_mobile/meeting.dart';

import 'package:meeting_mobile/features/groups/presentation/widgets/group_widgets.dart';
import 'package:meeting_mobile/features/groups/presentation/pages/group_track_page.dart';

class GroupRecordings extends StatelessWidget {
  const GroupRecordings({super.key, required this.api, required this.room});
  final MeetingApi api;
  final Doc room;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('各成员录音与原文')),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        for (final member in records(room['members']).where((m) => m['joined']))
          ListTile(
            leading: MemberAvatar(name: member['name'], small: true),
            title: Text(member['name']),
            subtitle: Text(member['has_audio'] ? '录音与转写' : '暂无录音'),
            trailing: const Icon(CupertinoIcons.chevron_right, size: 17),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => GroupTrackPage(
                  api: api,
                  id: room['id'],
                  member: member,
                  segments: records(
                    room['segments'],
                  ).where((s) => s['account'] == member['account']).toList(),
                ),
              ),
            ),
          ),
      ],
    ),
  );
}
