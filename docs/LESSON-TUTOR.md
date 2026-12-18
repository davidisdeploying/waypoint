# Private contextual lesson tutor

The Network+ course includes an OpenAI lesson tutor beside Watch and Read. “Ask about this lesson” opens a desktop drawer or mobile sheet. Completed question feedback can open it with the exact question, saved explanation, paired excerpt and relevant video. Opening the tutor does not send a question or create a conversation. The first explicit Send saves the question and its immutable source context before inference.

## Conversations and sources

Chats remain attached to their original source context when the learner changes topics, videos, readings or review questions. “New chat about current lesson” starts a different context only when the learner sends. Saved chats are searchable by title, question and answer, with an optional topic filter. Reloading or closing the panel does not erase server-saved conversations. The panel polls pending turns; responses are displayed after validation and persistence, not as fabricated streaming text.

Context is assembled on the server from the admitted Network+ course, real selected video, reviewed exact original EPUB range and published untimed transcript. The packet retains original book SHA, source import/map revisions and locator identity. A completed-question context uses that attempt's saved question/feedback and supplemental review mapping. Active assessment answers and the full bank are never included. Caller-supplied arbitrary passages, URLs or anchors are not accepted.

The bounded packet is at most 30,000 characters, with one book excerpt and one relevant transcript. Actual source validation covers all 215 guided reading contexts: none of the book passages require truncation; eight contexts across three long videos have explicitly marked transcript truncation. The model must say when evidence is insufficient and cannot invent missing passages or synchronized timestamps. Citation IDs are constrained and validated against the packet; display links come from server source metadata. Model output renders as plain text, never raw HTML.

## Persistence and request lifecycle

Schema 29 adds `tutor_conversations` and `tutor_turns` to the existing private Study Library SQLite database. It changes no existing learning records, source versions or scoring. Conversations store immutable source snapshots and workspace epoch. Turns store request ID/hash, question, pending/completed/failed status, answer, validated citations, model, prompt revision, token usage, generation duration, timestamps and lease deadline. There is no stored private model reasoning or credential.

The POST commits before queuing one background request. A unique `(epoch, request_id)` plus request hash makes same-request retries idempotent; a changed payload with that ID is rejected. One live database lease prevents simultaneous API requests across processes. The lease lasts 180 seconds. Pending records whose lease has expired are presented as interrupted without GET-side writes; they are not automatically retried or rebilled. Failed answers remain clearly failed alongside the saved question. An explicit resend creates a new turn.

Default limits are 30 saved questions per UTC day, 40 turns per conversation, 2,000 characters per question, eight recent completed turns of history (at most 12,000 history characters), and 1,800 output tokens per request. These are application request limits, not an API-credit-balance display or a dollar spending guarantee. No automatic credit purchase or recharge is configured.

## OpenAI connection and privacy

The provider uses `gpt-6-luna` through the fixed `https://api.openai.com/v1/responses` endpoint, with Structured Outputs, no hosted tools, no redirect following and `store:false`. It uses no Codex CLI identity, fleet profile, shell, MCP tools or general filesystem access. Errors and incomplete/refused responses use safe categories; raw API errors are not saved or shown. `store:false` concerns response storage and does not assert zero provider retention.

David explicitly approved creating the selected Platform key and saving `OPENAI_API_KEY` to `~/waypoint/.env.local` on Tensor. The official secure connector/helper created and wrote it without plaintext appearing in tool output. The file is ignored by Git, regular, owned by David and mode 0600. The application reads it in memory through `WAYPOINT_TUTOR_ENV_FILE` (defaulting to that approved path); it does not export the key into process environment variables or bundle it into frontend assets. Never copy the key into Git, Vault artifacts, database backups, logs or browser forms. A credential is recovery material outside the code-release archive, not a source artifact.

The user supplied activation screenshots showing an $11 prorated grant and the next $100 grant on November 21, 2026. The connected benefit preview confirms an active monthly $100 link, with a current period boundary of November 21. The actual remaining balance is not queried by this app. Official subscription credits cover Responses API usage and exclude Codex API-key usage; no hosted Codex login is reused.

Tutor URLs remain within Waypoint's existing private `network-course` API prefix. Only the tutor-turn POST is added to the Network-only mutation policy. Edgar's public Journey allowlist is unchanged and does not expose conversation lists, messages, sources, usage or epochs. No raw Q&A public projection is added.

## Measurement and verification

Question/answer timestamps, token usage and generation duration are logged separately. Sending or receiving an answer does not award study minutes, mark a topic complete, change an assessment result or establish mastery. The existing explicit study timer and playback interval-union contracts remain responsible for focused study time; generation latency is not added as a separate study interval.

Rehearse schema migration and real API questions only on disposable database copies. Verify idempotent retry, follow-up context, reload/search recovery, citation navigation, epoch isolation, pending/failure handling, private/public boundaries, mobile layout and existing-history parity. Production verification is read-only. Preserve original book/video/bank hashes and back up both SQLite stores through supported scripts before promotion.

Rollback restores the preceding immutable code pins, retaining the additive tutor tables and all genuine later learning/chat records. Do not restore a database to revert this interface. Older code may label its known schema as 28 while leaving new tables intact; use the prior code only as a temporary rollback and requalify schema metadata when returning to tutor code. Never resurrect retired A+/Cloud Practitioner records.

Official implementation references: [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create), [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [subscription API credits](https://developers.openai.com/api/docs/guides/chatgpt-api-credits).
