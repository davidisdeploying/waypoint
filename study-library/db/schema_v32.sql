-- Private publisher transcript versions and immutable request aliases only.
CREATE TABLE IF NOT EXISTS companion_transcripts (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL, source_url TEXT NOT NULL,
 lesson_title TEXT NOT NULL, video_key TEXT NOT NULL, text TEXT NOT NULL,
 sha256 TEXT NOT NULL, word_count INTEGER NOT NULL, char_count INTEGER NOT NULL,
 observed_at TEXT NOT NULL, saved_at TEXT NOT NULL, language TEXT NOT NULL,
 extractor TEXT NOT NULL CHECK(extractor='rise-accordion-v1'),
 UNIQUE(epoch,source_url,video_key,sha256)
);
CREATE TABLE IF NOT EXISTS companion_transcript_requests (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL,
 transcript_id TEXT NOT NULL REFERENCES companion_transcripts(id),
 request_sha256 TEXT NOT NULL, saved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS companion_transcript_latest ON companion_transcripts(epoch,observed_at,saved_at);
CREATE INDEX IF NOT EXISTS companion_transcript_request_day ON companion_transcript_requests(saved_at);
