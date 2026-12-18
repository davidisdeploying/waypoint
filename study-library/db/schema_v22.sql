-- Append-only revisions of the deliberately public study-card presentation.
CREATE TABLE IF NOT EXISTS shared_learning_update_presentations (
 update_id TEXT NOT NULL REFERENCES shared_learning_updates(id),
 revision INTEGER NOT NULL CHECK(revision > 0),
 payload_json TEXT NOT NULL,
 created_at TEXT NOT NULL,
 PRIMARY KEY(update_id, revision)
);
CREATE TABLE IF NOT EXISTS transcript_time_reports (
 update_id TEXT PRIMARY KEY REFERENCES shared_learning_updates(id),
 history_session_id INTEGER NOT NULL REFERENCES study_sessions(id),
 payload_json TEXT NOT NULL,
 created_at TEXT NOT NULL
);
