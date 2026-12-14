import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import '../../../../shared/widgets/app_surface.dart';
import '../../../../shared/widgets/reference_ui.dart';
import '../../domain/meeting_list_entry.dart';

class MeetingEntryTile extends StatelessWidget {
  const MeetingEntryTile({
    super.key,
    required this.entry,
    required this.onTap,
    this.compact = false,
  });
  final MeetingListEntry entry;
  final VoidCallback onTap;
  final bool compact;
  @override
  Widget build(BuildContext context) => InkWell(
    key: ValueKey(entry.key),
    onTap: onTap,
    child: Padding(
      padding: EdgeInsets.symmetric(vertical: compact ? 10 : 15),
      child: Row(
        children: [
          Container(
            width: compact ? 38 : 43,
            height: compact ? 38 : 43,
            decoration: BoxDecoration(
              color: const Color(0xfff0f5ff),
              borderRadius: BorderRadius.circular(12),
            ),
            child: const Icon(
              CupertinoIcons.waveform,
              size: 25,
              color: meetingBlue,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  entry.title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w600,
                    color: Colors.black,
                  ),
                ),
                const SizedBox(height: 3),
                if (!compact && entry.preview.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 3),
                    child: Text(
                      entry.preview,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 13,
                        color: meetingSecondary,
                      ),
                    ),
                  ),
                if (compact)
                  Text.rich(
                    TextSpan(
                      children: [
                        TextSpan(
                          text: '${shortMeetingDate(entry.createdMs)} · ',
                          style: const TextStyle(color: meetingSecondary),
                        ),
                        TextSpan(
                          text: entry.status,
                          style: TextStyle(
                            color: entry.pendingSummary
                                ? const Color(0xffb36d12)
                                : meetingBlue,
                          ),
                        ),
                      ],
                    ),
                    style: const TextStyle(fontSize: 13),
                  )
                else
                  Text(
                    '${shortMeetingDate(entry.createdMs)}${entry.durationSeconds > 0 ? ' · ${(entry.durationSeconds / 60).ceil()}分钟' : ''}',
                    style: const TextStyle(
                      fontSize: 13,
                      color: meetingSecondary,
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          if (entry.starred && !compact)
            const Icon(
              CupertinoIcons.star_fill,
              size: 21,
              color: Color(0xffffab00),
            )
          else if (!compact)
            _status(),
          const SizedBox(width: 10),
          const Icon(
            CupertinoIcons.chevron_right,
            size: 15,
            color: meetingSecondary,
          ),
        ],
      ),
    ),
  );
  Widget _status() {
    final pending = entry.pendingSummary;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      decoration: BoxDecoration(
        color: pending ? const Color(0xfffff0d9) : const Color(0xffe7f1ff),
        borderRadius: BorderRadius.circular(5),
      ),
      child: Text(
        entry.status,
        style: TextStyle(
          fontSize: 11,
          color: pending ? const Color(0xffb36d12) : meetingBlue,
        ),
      ),
    );
  }
}
