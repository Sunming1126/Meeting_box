class EvidenceRef {
  const EvidenceRef(this.segmentId, this.sourceSnapshotId);
  final String segmentId;
  final String? sourceSnapshotId;
}

class SummaryItem {
  const SummaryItem({
    required this.kind,
    required this.text,
    required this.evidence,
    this.owner,
    this.due,
    this.dueRaw,
    this.needsReview = false,
  });
  final String kind, text;
  final String? owner, due, dueRaw;
  final bool needsReview;
  final List<EvidenceRef> evidence;
  factory SummaryItem.fromJson(Map<String, dynamic> row) => SummaryItem(
    kind: row['kind'] as String,
    text: row['text'] as String,
    owner: row['owner'] as String?,
    due: row['due'] as String?,
    dueRaw: row['dueRaw'] as String?,
    needsReview: row['needsReview'] == true,
    evidence: (row['evidence'] as List)
        .map(
          (e) => EvidenceRef(
            e['segmentId'] as String,
            e['sourceSnapshotId'] as String?,
          ),
        )
        .toList(),
  );
}

class SummarySnapshot {
  const SummarySnapshot({
    required this.id,
    required this.meetingId,
    required this.sourceRevision,
    required this.sourceHash,
    required this.snapshot,
    required this.state,
    required this.items,
    this.summary = '',
    this.error = '',
    this.remoteId,
    this.remoteSnapshotId,
  });
  final String id, meetingId, sourceHash, state, summary, error;
  final int sourceRevision;
  final Map<String, dynamic> snapshot;
  final List<SummaryItem> items;
  final String? remoteId, remoteSnapshotId;
}
