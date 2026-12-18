CREATE TABLE IF NOT EXISTS network_slide_imports (
 id TEXT PRIMARY KEY, manifest_sha256 TEXT NOT NULL, video_count INTEGER NOT NULL, frame_count INTEGER NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS network_video_frames (
 id TEXT PRIMARY KEY, video_id TEXT NOT NULL REFERENCES network_course_video_sources(video_id),
 import_id TEXT NOT NULL REFERENCES network_slide_imports(id), timestamp_seconds REAL NOT NULL CHECK(timestamp_seconds>=0),
 image_sha256 TEXT NOT NULL, image_jpeg BLOB NOT NULL, metadata_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS network_frames_video_time ON network_video_frames(video_id,timestamp_seconds);
CREATE TABLE IF NOT EXISTS network_video_assets (
 video_id TEXT PRIMARY KEY REFERENCES network_course_video_sources(video_id), source_sha256 TEXT NOT NULL,
 playback_sha256 TEXT NOT NULL, metadata_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS network_watch_devices (
 device_id TEXT PRIMARY KEY, metadata_json TEXT NOT NULL, first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS network_watch_events (
 event_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, video_id TEXT NOT NULL REFERENCES network_video_assets(video_id),
 device_id TEXT NOT NULL REFERENCES network_watch_devices(device_id), sequence INTEGER NOT NULL CHECK(sequence>=0),
 recorded_at TEXT NOT NULL, received_at TEXT NOT NULL, payload_json TEXT NOT NULL,
 UNIQUE(session_id,sequence)
);
CREATE INDEX IF NOT EXISTS network_watch_event_session ON network_watch_events(session_id,sequence);
CREATE TABLE IF NOT EXISTS network_watch_sessions (
 id TEXT PRIMARY KEY, video_id TEXT NOT NULL REFERENCES network_video_assets(video_id),device_id TEXT NOT NULL,
 started_at TEXT NOT NULL,last_recorded_at TEXT NOT NULL,watch_seconds REAL NOT NULL,media_seconds REAL NOT NULL,
 reconstructed_seconds REAL NOT NULL,status TEXT NOT NULL,metadata_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS network_watch_intervals (
 id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES network_watch_sessions(id),video_id TEXT NOT NULL,
 start_at REAL NOT NULL,end_at REAL NOT NULL,media_start REAL NOT NULL,media_end REAL NOT NULL,
 reconstructed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS network_watch_interval_time ON network_watch_intervals(start_at,end_at);
CREATE TABLE IF NOT EXISTS study_clock_segments (
 id TEXT PRIMARY KEY,owner_type TEXT NOT NULL,owner_id TEXT NOT NULL,start_at REAL NOT NULL,end_at REAL NOT NULL
);
