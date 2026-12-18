CREATE TABLE IF NOT EXISTS transcript_checks (
 id TEXT PRIMARY KEY, lesson_id TEXT NOT NULL REFERENCES transcript_lessons(id), catalog_json TEXT NOT NULL,
 answers_json TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL CHECK(status IN ('active','completed')),
 revision INTEGER NOT NULL DEFAULT 1, active_seconds INTEGER NOT NULL DEFAULT 0,
 running_since TEXT, last_seen_at TEXT, started_at TEXT NOT NULL, finished_at TEXT,
 result_json TEXT, history_session_id INTEGER REFERENCES study_sessions(id),
 shared_update_id TEXT UNIQUE REFERENCES shared_learning_updates(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_transcript_check ON transcript_checks((1)) WHERE status='active';
CREATE TABLE IF NOT EXISTS transcript_check_events (
 id INTEGER PRIMARY KEY, check_id TEXT NOT NULL REFERENCES transcript_checks(id), revision INTEGER NOT NULL,
 action TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(check_id,revision)
);
