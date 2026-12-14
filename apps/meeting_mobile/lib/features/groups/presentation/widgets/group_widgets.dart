import 'package:flutter/cupertino.dart' show CupertinoIcons;
import 'package:flutter/material.dart';

import 'package:meeting_mobile/meeting.dart';

const groupBlue = Color(0xff146bf0);
const groupSurface = Color(0xfff0f5fc);

List<Doc> records(Object? value) => (value as List).cast<Doc>();

String groupTime(num seconds) {
  final elapsed = seconds.toInt().clamp(0, 99999);
  return '${(elapsed ~/ 60).toString().padLeft(2, '0')}:${(elapsed % 60).toString().padLeft(2, '0')}';
}

class MemberAvatar extends StatelessWidget {
  const MemberAvatar({
    super.key,
    required this.name,
    this.small = false,
    this.muted,
    this.host = false,
  });
  final String name;
  final bool small, host;
  final bool? muted;

  @override
  Widget build(BuildContext context) {
    final label = name.trim();
    final color = Colors
        .primaries[name.hashCode.abs() % Colors.primaries.length]
        .shade700;
    return Stack(
      clipBehavior: Clip.none,
      children: [
        CircleAvatar(
          radius: small ? 19 : 31,
          backgroundColor: color.withValues(alpha: .10),
          foregroundColor: color,
          child: Text(
            label.isEmpty ? '?' : String.fromCharCode(label.runes.first),
            style: TextStyle(
              fontSize: small ? 16 : 25,
              fontWeight: FontWeight.w700,
            ),
          ),
        ),
        if (host)
          const Positioned(
            right: -2,
            top: -2,
            child: Icon(
              CupertinoIcons.star_circle_fill,
              color: groupBlue,
              size: 19,
            ),
          ),
        if (muted != null)
          Positioned(
            right: -3,
            bottom: -2,
            child: CircleAvatar(
              radius: 11,
              backgroundColor: Colors.white,
              child: Icon(
                muted!
                    ? CupertinoIcons.mic_slash_fill
                    : CupertinoIcons.mic_fill,
                size: 13,
                color: muted! ? Colors.black54 : groupBlue,
              ),
            ),
          ),
      ],
    );
  }
}
