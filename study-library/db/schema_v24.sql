-- Original lesson-review bank, separate from compiler-approved certification questions.
CREATE TABLE IF NOT EXISTS lesson_review_questions (
 bank_id TEXT PRIMARY KEY, question_key TEXT NOT NULL,
 lesson_id TEXT NOT NULL REFERENCES transcript_lessons(id),
 source_question_id TEXT NOT NULL, catalog_id TEXT NOT NULL, catalog_version INTEGER NOT NULL,
 payload_json TEXT NOT NULL, content_sha256 TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(question_key,content_sha256)
);
CREATE TABLE IF NOT EXISTS lesson_review_heads (
 question_key TEXT PRIMARY KEY, bank_id TEXT NOT NULL REFERENCES lesson_review_questions(bank_id)
);
