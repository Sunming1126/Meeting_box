enum MeetingSource { phone, archive, box, group }

/// IDs remain qualified by transport; equal titles never imply equal meetings.
class MeetingListEntry {
  const MeetingListEntry({
    required this.id,
    required this.title,
    required this.createdMs,
    required this.source,
    required this.status,
    this.data = const {},
  });
  final String id, title, status;
  final int createdMs;
  final MeetingSource source;
  final Map<String, dynamic> data;
  String get key => '${source.name}:$id';
  bool get starred => data['starred'] == true;
  bool get pendingSummary => data['pendingSummary'] == true || status == '待总结';
  String get preview => data['preview'] as String? ?? '';
  String get searchText => '$title $preview ${data['searchText'] ?? ''}';
  int get durationSeconds => (data['durationSeconds'] as num?)?.toInt() ?? 0;
  bool get shared => source == MeetingSource.group;
}

List<MeetingListEntry> mergeMeetingEntries(
  Iterable<MeetingListEntry> entries,
  Set<String> localRemoteIds,
) {
  final unique = <String, MeetingListEntry>{};
  for (final entry in entries) {
    if (entry.source == MeetingSource.archive &&
        localRemoteIds.contains(entry.id)) {
      continue;
    }
    unique[entry.key] = entry;
  }
  return unique.values.toList()
    ..sort((a, b) => b.createdMs.compareTo(a.createdMs));
}
