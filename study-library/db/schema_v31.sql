-- Dedicated immutable external observations; no existing learning rows touched.
CREATE TABLE IF NOT EXISTS companion_visits (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL, device_id TEXT NOT NULL,
 clock_id TEXT NOT NULL, source_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS companion_events (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL,
 visit_id TEXT NOT NULL REFERENCES companion_visits(id),
 sequence INTEGER NOT NULL CHECK(sequence>=0), recorded_at TEXT NOT NULL,
 payload_json TEXT NOT NULL, payload_sha256 TEXT NOT NULL, received_at TEXT NOT NULL,
 UNIQUE(visit_id,sequence)
);
CREATE TABLE IF NOT EXISTS companion_intervals (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL,
 visit_id TEXT NOT NULL REFERENCES companion_visits(id),
 start_event_id TEXT NOT NULL REFERENCES companion_events(id),
 end_event_id TEXT NOT NULL REFERENCES companion_events(id),
 start_at REAL NOT NULL, end_at REAL NOT NULL CHECK(end_at>start_at),
 mode TEXT NOT NULL CHECK(mode IN ('video','reading'))
);
CREATE TABLE IF NOT EXISTS companion_captures (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL,
 visit_id TEXT NOT NULL REFERENCES companion_visits(id),
 event_id TEXT NOT NULL REFERENCES companion_events(id), sha256 TEXT NOT NULL,
 png BLOB NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','kept','dismissed')),
 revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0), captured_at TEXT NOT NULL,
 lesson_title TEXT NOT NULL, video_position REAL, request_sha256 TEXT NOT NULL,
 created_at TEXT NOT NULL, reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS companion_events_visit ON companion_events(visit_id,sequence);
CREATE INDEX IF NOT EXISTS companion_capture_queue ON companion_captures(epoch,status,captured_at);
