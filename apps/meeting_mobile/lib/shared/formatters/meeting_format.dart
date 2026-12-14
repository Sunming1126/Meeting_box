import 'package:meeting_mobile/core/types/legacy_document.dart';

String capacity(Doc? box, String available, String total) {
  if (box == null) return '—';
  String gib(num bytes) => (bytes / (1 << 30)).toStringAsFixed(1);
  return '${gib(box[available])} / ${gib(box[total])} GB';
}

String meetingState(Doc doc) => switch (doc['summary_state']) {
  'done' => '已总结',
  'running' => '总结中',
  'error' => '总结失败',
  _ => doc['state'] == 'recording' ? '未结束' : '已保存',
};

String stamp(num n) =>
    '${(n ~/ 60).toString().padLeft(2, '0')}:${(n.toInt() % 60).toString().padLeft(2, '0')}';

String date(num seconds) {
  final d = DateTime.fromMillisecondsSinceEpoch((seconds * 1000).toInt());
  return '${d.year}年${d.month}月${d.day}日  ${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';
}
