const schemaV1 = <String>[
  '''CREATE TABLE meetings (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, created_ms INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('phone','box')), state TEXT NOT NULL,
    owner_scope TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
    save_audio INTEGER NOT NULL DEFAULT 1, processed_samples INTEGER NOT NULL DEFAULT 0,
    audio_path TEXT, error TEXT NOT NULL DEFAULT '')''',
  '''CREATE TABLE segments (
    id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id),
    start_sample INTEGER NOT NULL, end_sample INTEGER NOT NULL,
    raw_text TEXT NOT NULL, created_revision INTEGER NOT NULL,
    UNIQUE(meeting_id,start_sample,end_sample),
    CHECK(start_sample >= 0 AND end_sample > start_sample))''',
  '''CREATE TABLE transcript_edits (
    operation_id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id),
    segment_id TEXT NOT NULL REFERENCES segments(id), revision INTEGER NOT NULL,
    text TEXT NOT NULL, source TEXT NOT NULL, correction_id TEXT,
    created_ms INTEGER NOT NULL, UNIQUE(meeting_id,revision))''',
  '''CREATE TABLE bookmarks (
    actor TEXT NOT NULL, segment_id TEXT NOT NULL REFERENCES segments(id),
    PRIMARY KEY(actor,segment_id))''',
  '''CREATE TABLE notes (
    id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id),
    actor TEXT NOT NULL, text TEXT NOT NULL, revision INTEGER NOT NULL)''',
  '''CREATE TABLE summaries (
    id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id),
    source_revision INTEGER NOT NULL, source_hash TEXT NOT NULL,
    snapshot_json TEXT NOT NULL, content_json TEXT, state TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '', created_ms INTEGER NOT NULL)''',
  '''CREATE TABLE remote_bindings (
    meeting_id TEXT PRIMARY KEY REFERENCES meetings(id), box_id TEXT NOT NULL,
    owner_scope TEXT NOT NULL, remote_id TEXT NOT NULL, ack_revision INTEGER NOT NULL,
    UNIQUE(box_id,owner_scope,remote_id))''',
  '''CREATE TABLE outbox (
    operation_id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id),
    revision INTEGER NOT NULL, kind TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
    payload_json TEXT NOT NULL, error TEXT NOT NULL DEFAULT '',
    UNIQUE(meeting_id,revision,kind))''',
  '''CREATE TABLE glossary (
    id TEXT PRIMARY KEY, canonical TEXT NOT NULL, variants_json TEXT NOT NULL,
    category TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL,
    revision INTEGER NOT NULL)''',
  '''CREATE TABLE correction_records (
    id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id),
    segment_id TEXT NOT NULL REFERENCES segments(id), entry_id TEXT NOT NULL,
    rule_revision INTEGER NOT NULL, before_text TEXT NOT NULL, after_text TEXT NOT NULL,
    edit_operation_id TEXT NOT NULL REFERENCES transcript_edits(operation_id))''',
  '''CREATE TABLE preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)''',
  'CREATE INDEX segments_meeting_time ON segments(meeting_id,start_sample)',
  'CREATE INDEX edits_segment_revision ON transcript_edits(segment_id,revision)',
  'CREATE INDEX outbox_pending ON outbox(state,meeting_id,revision)',
];
