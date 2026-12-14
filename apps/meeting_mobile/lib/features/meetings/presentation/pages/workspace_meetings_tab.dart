import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../../../shared/widgets/reference_ui.dart';
import '../../domain/meeting_list_entry.dart';
import '../widgets/meeting_entry_tile.dart';

class WorkspaceMeetingsTab extends StatefulWidget {
  const WorkspaceMeetingsTab({
    super.key,
    required this.entries,
    required this.open,
    this.create,
  });
  final List<MeetingListEntry> entries;
  final void Function(MeetingListEntry) open;
  final VoidCallback? create;
  @override
  State<WorkspaceMeetingsTab> createState() => _WorkspaceMeetingsTabState();
}

class _WorkspaceMeetingsTabState extends State<WorkspaceMeetingsTab> {
  String query = '';
  int filter = 0;
  String bucket(MeetingListEntry e) {
    final d = DateTime.fromMillisecondsSinceEpoch(e.createdMs).toLocal();
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final day = DateTime(d.year, d.month, d.day);
    if (day == today) return '今天';
    if (!day.isBefore(today.subtract(Duration(days: now.weekday - 1)))) {
      return '本周';
    }
    return '${d.year}年${d.month}月';
  }

  @override
  Widget build(BuildContext context) {
    final groups = <String, List<MeetingListEntry>>{};
    for (final e in widget.entries.where(
      (e) =>
          e.searchText.toLowerCase().contains(query.toLowerCase()) &&
          (filter == 0 ||
              filter == 1 && e.starred ||
              filter == 2 && e.pendingSummary),
    )) {
      groups.putIfAbsent(bucket(e), () => []).add(e);
    }
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 110),
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 3),
          child: Row(
            children: [
              const Text('会议', style: referenceTitle),
              const Spacer(),
              IconButton(
                tooltip: '新建会议',
                onPressed: widget.create,
                icon: const Icon(
                  CupertinoIcons.add,
                  color: meetingBlue,
                  size: 28,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),
        TextField(
          key: const Key('meeting-search'),
          onChanged: (v) => setState(() => query = v),
          decoration: InputDecoration(
            hintText: '搜索会议、原文和笔记',
            hintStyle: const TextStyle(fontSize: 15, color: meetingSecondary),
            prefixIcon: const Icon(
              CupertinoIcons.search,
              size: 21,
              color: meetingSecondary,
            ),
            isDense: true,
            contentPadding: const EdgeInsets.symmetric(vertical: 12),
            fillColor: const Color(0xffeaeaF0),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(14),
              borderSide: BorderSide.none,
            ),
          ),
        ),
        const SizedBox(height: 20),
        SizedBox(
          width: double.infinity,
          child: CupertinoSlidingSegmentedControl<int>(
            groupValue: filter,
            thumbColor: meetingBlue,
            backgroundColor: const Color(0xffeaeaF0),
            padding: const EdgeInsets.all(2),
            children: {
              for (var i = 0; i < 3; i++)
                i: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 7),
                  child: Text(
                    ['全部', '已标星', '待总结'][i],
                    style: TextStyle(
                      fontSize: 15,
                      color: filter == i
                          ? Colors.white
                          : const Color(0xff17171a),
                    ),
                  ),
                ),
            },
            onValueChanged: (v) {
              if (v != null) setState(() => filter = v);
            },
          ),
        ),
        if (groups.isEmpty)
          const Padding(
            padding: EdgeInsets.only(top: 32),
            child: Center(
              child: Text('暂无会议', style: TextStyle(color: meetingSecondary)),
            ),
          ),
        for (final group in groups.entries) ...[
          Padding(
            padding: const EdgeInsets.fromLTRB(3, 25, 0, 10),
            child: Text(
              group.key,
              style: const TextStyle(
                fontSize: 21,
                fontWeight: FontWeight.w700,
                color: Colors.black,
              ),
            ),
          ),
          AppSurface(
            padding: const EdgeInsets.symmetric(horizontal: 14),
            child: Column(
              children: [
                for (var i = 0; i < group.value.length; i++) ...[
                  if (i > 0) const Divider(height: 1, thickness: .5),
                  MeetingEntryTile(
                    entry: group.value[i],
                    onTap: () => widget.open(group.value[i]),
                  ),
                ],
              ],
            ),
          ),
        ],
      ],
    );
  }
}
