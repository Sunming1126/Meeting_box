import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'app_surface.dart';

const referenceTitle = TextStyle(
  fontSize: 32,
  height: 1.2,
  fontWeight: FontWeight.w700,
  color: Color(0xff09090b),
  letterSpacing: -.8,
);

class SettingsRow extends StatelessWidget {
  const SettingsRow({
    super.key,
    required this.icon,
    required this.title,
    this.value,
    this.onTap,
    this.valueColor,
    this.trailing,
  });
  final IconData icon;
  final String title;
  final String? value;
  final VoidCallback? onTap;
  final Color? valueColor;
  final Widget? trailing;
  @override
  Widget build(BuildContext context) => InkWell(
    onTap: onTap,
    child: ConstrainedBox(
      constraints: const BoxConstraints(minHeight: 53),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Row(
          children: [
            Icon(icon, size: 23, color: const Color(0xff17171a)),
            const SizedBox(width: 14),
            Expanded(
              child: Text(
                title,
                style: const TextStyle(fontSize: 17, color: Color(0xff111114)),
              ),
            ),
            if (value != null)
              ConstrainedBox(
                constraints: BoxConstraints(
                  maxWidth: MediaQuery.sizeOf(context).width * .42,
                ),
                child: Text(
                  value!,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 16,
                    color: valueColor ?? meetingSecondary,
                  ),
                ),
              ),
            if (trailing != null)
              trailing!
            else if (onTap != null)
              const Padding(
                padding: EdgeInsets.only(left: 10),
                child: Icon(
                  CupertinoIcons.chevron_right,
                  size: 16,
                  color: meetingSecondary,
                ),
              ),
          ],
        ),
      ),
    ),
  );
}

class GroupedSettings extends StatelessWidget {
  const GroupedSettings({super.key, required this.children});
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => AppSurface(
    padding: const EdgeInsets.symmetric(horizontal: 16),
    child: Column(
      children: [
        for (var i = 0; i < children.length; i++) ...[
          if (i > 0)
            const Divider(height: 1, thickness: .5, color: Color(0xffe5e5ec)),
          children[i],
        ],
      ],
    ),
  );
}

/// Static identity mark, not a fabricated live microphone level.
class MeetingWave extends StatelessWidget {
  const MeetingWave({super.key, this.width = 220, this.height = 58});
  final double width, height;
  @override
  Widget build(BuildContext context) => SizedBox(
    width: width,
    height: height,
    child: CustomPaint(painter: _WavePainter()),
  );
}

class _WavePainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    const levels = [
      .04,
      .08,
      .14,
      .21,
      .3,
      .4,
      .3,
      .22,
      .16,
      .32,
      .5,
      .7,
      .9,
      1,
      .76,
      .57,
      .39,
      .24,
      .17,
      .26,
      .37,
      .44,
      .35,
      .24,
      .16,
      .1,
      .06,
    ];
    final gap = size.width / (levels.length - 1);
    for (var i = 0; i < levels.length; i++) {
      final center = 1 - ((i - 13).abs() / 14);
      final paint = Paint()
        ..color = meetingBlue.withValues(alpha: .25 + .75 * center.clamp(0, 1))
        ..strokeWidth = 2.4
        ..strokeCap = StrokeCap.round;
      canvas.drawLine(
        Offset(i * gap, size.height * (1 - levels[i]) / 2),
        Offset(i * gap, size.height * (1 + levels[i]) / 2),
        paint,
      );
    }
  }

  @override
  bool shouldRepaint(_WavePainter oldDelegate) => false;
}

String shortMeetingDate(int milliseconds) {
  final d = DateTime.fromMillisecondsSinceEpoch(milliseconds).toLocal();
  final now = DateTime.now();
  final day = DateTime(d.year, d.month, d.day);
  final delta = DateTime(now.year, now.month, now.day).difference(day).inDays;
  final clock =
      '${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';
  return delta == 0
      ? '今天 $clock'
      : delta == 1
      ? '昨天 $clock'
      : '${d.month}月${d.day}日 $clock';
}
