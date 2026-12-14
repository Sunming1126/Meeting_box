const schemaV2 = <String>[
  'ALTER TABLE meetings ADD COLUMN timezone_minutes INTEGER NOT NULL DEFAULT 480',
  'ALTER TABLE meetings ADD COLUMN model_version TEXT',
  'ALTER TABLE remote_bindings ADD COLUMN server_revision INTEGER NOT NULL DEFAULT 0',
  'ALTER TABLE summaries ADD COLUMN remote_id TEXT',
  'ALTER TABLE summaries ADD COLUMN remote_snapshot_id TEXT',
  '''CREATE TABLE sync_batches (
    meeting_id TEXT NOT NULL REFERENCES meetings(id), revision INTEGER NOT NULL,
    batch_index INTEGER NOT NULL, payload_json TEXT NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(meeting_id,revision,batch_index))''',
];
