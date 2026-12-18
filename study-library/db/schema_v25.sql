-- Official educational source documents remain private, independent of shared plan projections.
CREATE TABLE IF NOT EXISTS education_evaluations (
 id TEXT PRIMARY KEY, pdf_sha256 TEXT NOT NULL UNIQUE, source_pdf BLOB NOT NULL,
 record_json TEXT NOT NULL, created_at TEXT NOT NULL
);
