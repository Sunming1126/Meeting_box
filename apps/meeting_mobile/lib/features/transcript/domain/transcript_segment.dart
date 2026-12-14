class TranscriptSegment {
  const TranscriptSegment({
    required this.id,
    required this.meetingId,
    required this.startSample,
    required this.endSample,
    required this.rawText,
    required this.text,
    required this.revision,
  });
  final String id, meetingId, rawText, text;
  final int startSample, endSample, revision;
  double get startSeconds => startSample / 16000;
  double get endSeconds => endSample / 16000;
  factory TranscriptSegment.fromRow(Map<String, Object?> r) =>
      TranscriptSegment(
        id: r['id'] as String,
        meetingId: r['meeting_id'] as String,
        startSample: r['start_sample'] as int,
        endSample: r['end_sample'] as int,
        rawText: r['raw_text'] as String,
        text: r['effective_text'] as String,
        revision: r['effective_revision'] as int,
      );
  Map<String, Object?> toJson() => {
    'id': id,
    'startSample': startSample,
    'endSample': endSample,
    'rawText': rawText,
    'text': text,
  };
}
