-- Add YouTube intake without changing original AWS transcripts, CHECKs or FKs.
CREATE TABLE IF NOT EXISTS companion_youtube_transcripts (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL, source_url TEXT NOT NULL,
 lesson_title TEXT NOT NULL, video_key TEXT NOT NULL, text TEXT NOT NULL,
 sha256 TEXT NOT NULL, word_count INTEGER NOT NULL, char_count INTEGER NOT NULL,
 observed_at TEXT NOT NULL, saved_at TEXT NOT NULL, language TEXT NOT NULL,
 extractor TEXT NOT NULL CHECK(extractor='youtube-transcript-panel-v1'),
 UNIQUE(epoch,source_url,video_key,sha256)
);
CREATE TABLE IF NOT EXISTS companion_youtube_transcript_requests (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL,
 transcript_id TEXT NOT NULL REFERENCES companion_youtube_transcripts(id),
 request_sha256 TEXT NOT NULL, saved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS companion_transcript_uploads (
 id TEXT PRIMARY KEY, epoch TEXT NOT NULL, metadata_json TEXT NOT NULL,
 request_sha256 TEXT NOT NULL, upload_sha256 TEXT NOT NULL,
 chunk_count INTEGER NOT NULL CHECK(chunk_count BETWEEN 1 AND 128),
 full_char_count INTEGER NOT NULL CHECK(full_char_count BETWEEN 40 AND 2000000),
 full_byte_count INTEGER NOT NULL CHECK(full_byte_count BETWEEN 40 AND 4194304),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS companion_transcript_chunks (
 upload_id TEXT NOT NULL REFERENCES companion_transcript_uploads(id),
 chunk_index INTEGER NOT NULL CHECK(chunk_index BETWEEN 0 AND 127),
 chunk_sha256 TEXT NOT NULL, text TEXT NOT NULL,
 char_count INTEGER NOT NULL, byte_count INTEGER NOT NULL CHECK(byte_count BETWEEN 1 AND 48000),
 PRIMARY KEY(upload_id,chunk_index)
);
CREATE INDEX IF NOT EXISTS companion_youtube_transcript_latest ON companion_youtube_transcripts(epoch,observed_at,saved_at);
CREATE INDEX IF NOT EXISTS companion_youtube_transcript_request_day ON companion_youtube_transcript_requests(saved_at);
CREATE INDEX IF NOT EXISTS companion_transcript_upload_day ON companion_transcript_uploads(created_at);
