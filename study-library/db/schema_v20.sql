-- Personal courses are independent of certification evidence and study totals.
CREATE TABLE IF NOT EXISTS personal_course_progress (
    course_id TEXT PRIMARY KEY,
    revision INTEGER NOT NULL CHECK (revision > 0),
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS personal_course_events (
    id INTEGER PRIMARY KEY,
    course_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    action TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(course_id, revision)
);
