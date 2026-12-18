CREATE TABLE IF NOT EXISTS network_course_imports (
 id TEXT PRIMARY KEY, course_sha256 TEXT NOT NULL, catalog_json TEXT NOT NULL, source_count INTEGER NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS network_course_video_sources (
 video_id TEXT PRIMARY KEY, import_id TEXT NOT NULL REFERENCES network_course_imports(id), metadata_json TEXT NOT NULL,
 transcript TEXT NOT NULL, transcript_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS network_course_sessions (
 id TEXT PRIMARY KEY, unit_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','finished')),
 revision INTEGER NOT NULL, active_seconds INTEGER NOT NULL DEFAULT 0, running_since TEXT, last_seen_at TEXT NOT NULL,
 started_at TEXT NOT NULL, finished_at TEXT, shared_update_id TEXT, history_session_id INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_network_course_session ON network_course_sessions(status) WHERE status='active';
CREATE TABLE IF NOT EXISTS network_course_session_events (
 id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES network_course_sessions(id), revision INTEGER NOT NULL,
 action TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(session_id,revision)
);
