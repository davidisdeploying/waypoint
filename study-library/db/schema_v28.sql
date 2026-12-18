-- Explicit user-selected active learning workspace and reset generation.
CREATE TABLE IF NOT EXISTS learning_workspace (
 id INTEGER PRIMARY KEY CHECK(id=1),
 mode TEXT NOT NULL CHECK(mode='network-only'),
 epoch TEXT NOT NULL,
 reset_at TEXT NOT NULL
);
