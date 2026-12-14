import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:meeting_mobile/app/theme/app_colors.dart';
import 'package:meeting_mobile/shared/formatters/meeting_format.dart';

Widget heading(String text) => Text(
  text,
  style: const TextStyle(
    fontSize: 34,
    height: 1.15,
    fontWeight: FontWeight.w700,
    letterSpacing: -0.8,
  ),
);

Widget badge(IconData icon, {bool large = false}) => Container(
  width: large ? 72 : 44,
  height: large ? 72 : 44,
  decoration: BoxDecoration(
    gradient: LinearGradient(
      colors: large
          ? const [Color(0xff64a9ff), blue]
          : const [Color(0xffe3edff), Color(0xffd8eaff)],
    ),
    borderRadius: BorderRadius.circular(large ? 23 : 14),
  ),
  child: Icon(icon, size: large ? 34 : 21, color: large ? Colors.white : blue),
);

Widget group(List<Widget> children) => Material(
  color: mist,
  borderRadius: BorderRadius.circular(20),
  clipBehavior: Clip.antiAlias,
  child: Column(
    children: [
      for (var i = 0; i < children.length; i++) ...[
        if (i > 0)
          const Divider(
            height: 1,
            indent: 16,
            endIndent: 16,
            color: Color(0xffdce5f1),
          ),
        children[i],
      ],
    ],
  ),
);

List<Widget> transcript(List segments) => [
  for (final s in segments)
    Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 54,
            child: Text(
              stamp(s['start']),
              style: const TextStyle(color: blue, fontSize: 13),
            ),
          ),
          Expanded(
            child: SelectableText(
              s['text'],
              style: const TextStyle(height: 1.5),
            ),
          ),
        ],
      ),
    ),
];

void copy(BuildContext context, String text) {
  Clipboard.setData(ClipboardData(text: text));
  ScaffoldMessenger.of(
    context,
  ).showSnackBar(const SnackBar(content: Text('已复制')));
}
