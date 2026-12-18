-- Expand only the singleton policy constraint; retain its exact marker values.
BEGIN IMMEDIATE;
CREATE TABLE learning_workspace_v30 (
 id INTEGER PRIMARY KEY CHECK(id=1),
 mode TEXT NOT NULL CHECK(mode IN ('network-only','cloud-practitioner')),
 epoch TEXT NOT NULL,
 reset_at TEXT NOT NULL
);
INSERT INTO learning_workspace_v30 SELECT id,mode,epoch,reset_at FROM learning_workspace;
DROP TABLE learning_workspace;
ALTER TABLE learning_workspace_v30 RENAME TO learning_workspace;
COMMIT;
