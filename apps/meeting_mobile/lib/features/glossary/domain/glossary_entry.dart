class GlossaryEntry {
  const GlossaryEntry({
    required this.id,
    required this.canonical,
    required this.variants,
    required this.category,
    required this.note,
    required this.enabled,
    required this.revision,
  });
  final String id, canonical, category, note;
  final List<String> variants;
  final bool enabled;
  final int revision;
}

class CorrectionPreview {
  const CorrectionPreview(
    this.segmentId,
    this.revision,
    this.before,
    this.after,
    this.entries,
  );
  final String segmentId, before, after;
  final int revision;
  final List<GlossaryEntry> entries;
}
