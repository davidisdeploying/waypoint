-- Supplemental transcripts are learner sources, never published exam packs or mastery.
CREATE TABLE IF NOT EXISTS transcript_imports (
 id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, imported_at TEXT NOT NULL, manifest_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_lessons (
 id TEXT PRIMARY KEY, import_id TEXT NOT NULL REFERENCES transcript_imports(id), payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_media (
 id TEXT PRIMARY KEY, lesson_id TEXT NOT NULL REFERENCES transcript_lessons(id), payload_json TEXT NOT NULL,
 original_png BLOB NOT NULL, cropped_png BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_links (
 asset_id TEXT PRIMARY KEY REFERENCES transcript_media(id), lesson_id TEXT NOT NULL REFERENCES transcript_lessons(id),
 start_char INTEGER NOT NULL, end_char INTEGER NOT NULL, anchor_quote TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_prompts (
 id TEXT PRIMARY KEY, lesson_id TEXT NOT NULL REFERENCES transcript_lessons(id), payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_attempts (
 id INTEGER PRIMARY KEY, prompt_id TEXT NOT NULL REFERENCES transcript_prompts(id), request_id TEXT NOT NULL UNIQUE,
 answer TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_study_events (
 id TEXT PRIMARY KEY, import_id TEXT NOT NULL REFERENCES transcript_imports(id), payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shared_learning_updates (
 id TEXT PRIMARY KEY, import_id TEXT NOT NULL REFERENCES transcript_imports(id), payload_json TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_attachments (
 id TEXT PRIMARY KEY, import_id TEXT NOT NULL REFERENCES transcript_imports(id), payload_json TEXT NOT NULL, content BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS education_plan_history (
 id TEXT PRIMARY KEY, prior_state_json TEXT NOT NULL, applied_revision INTEGER NOT NULL,
 source_json TEXT NOT NULL, created_at TEXT NOT NULL
);
