import 'package:flutter/material.dart';

import 'package:meeting_mobile/meeting.dart';

import 'package:meeting_mobile/features/groups/presentation/widgets/group_widgets.dart';

class GroupTranscript extends StatelessWidget {
  const GroupTranscript({super.key, required this.segments, this.live = false});
  final List<Doc> segments;
  final bool live;

  @override
  Widget build(BuildContext context) {
    if (segments.isEmpty) {
      return const Text('暂无转写', style: TextStyle(color: Colors.blueGrey));
    }
    return ListView.builder(
      reverse: live,
      shrinkWrap: !live,
      physics: live ? null : const NeverScrollableScrollPhysics(),
      itemCount: segments.length,
      itemBuilder: (_, i) {
        final item = segments[live ? segments.length - i - 1 : i];
        return Padding(
          padding: const EdgeInsets.only(bottom: 9),
          child: Text.rich(
            TextSpan(
              children: [
                TextSpan(
                  text: '${groupTime(item['start'])}  ${item['name']}  ',
                  style: const TextStyle(
                    color: groupBlue,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                TextSpan(text: item['text']),
              ],
            ),
          ),
        );
      },
    );
  }
}
