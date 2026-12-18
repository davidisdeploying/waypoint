-- Private contextual tutor history. No existing learning evidence is rewritten.
CREATE TABLE IF NOT EXISTS tutor_conversations (
 id TEXT PRIMARY KEY,
 epoch TEXT NOT NULL,
 unit_id TEXT NOT NULL,
 video_id TEXT NOT NULL,
 title TEXT NOT NULL,
 context_json TEXT NOT NULL,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tutor_conversations_epoch_updated ON tutor_conversations(epoch,updated_at);
CREATE TABLE IF NOT EXISTS tutor_turns (
 id TEXT PRIMARY KEY,
 conversation_id TEXT NOT NULL REFERENCES tutor_conversations(id) ON DELETE CASCADE,
 epoch TEXT NOT NULL,
 request_id TEXT NOT NULL,
 request_sha256 TEXT NOT NULL,
 user_text TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','completed','failed','interrupted')),
 answer TEXT,
 citations_json TEXT,
 model TEXT,
 prompt_revision TEXT,
 usage_json TEXT,
 generation_ms INTEGER,
 error_code TEXT,
 created_at TEXT NOT NULL,
 completed_at TEXT,
 lease_until TEXT NOT NULL,
 UNIQUE(epoch,request_id)
);
CREATE INDEX IF NOT EXISTS tutor_turns_conversation_created ON tutor_turns(conversation_id,created_at,id);
CREATE INDEX IF NOT EXISTS tutor_turns_epoch_created ON tutor_turns(epoch,created_at);
CREATE INDEX IF NOT EXISTS tutor_turns_pending_lease ON tutor_turns(status,lease_until);
