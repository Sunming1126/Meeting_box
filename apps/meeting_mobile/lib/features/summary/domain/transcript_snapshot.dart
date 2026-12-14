import 'dart:convert';
import 'package:crypto/crypto.dart';
import '../../transcript/domain/transcript_segment.dart';

class TranscriptSnapshot {
  TranscriptSnapshot(Iterable<TranscriptSegment> source)
    : segments = List.unmodifiable(
        [...source]..sort((a, b) {
          final order = a.startSample.compareTo(b.startSample);
          return order != 0 ? order : a.id.compareTo(b.id);
        }),
      );
  final List<TranscriptSegment> segments;
  Map<String, Object?> toJson() => {
    'segments': segments.map((s) => s.toJson()).toList(),
  };
  String get encoded => jsonEncode(toJson());
  String get hash => sha256.convert(utf8.encode(encoded)).toString();
}
