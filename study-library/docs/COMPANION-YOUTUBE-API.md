# YouTube Companion backend

The private Companion extends its existing bounded observation/capture contract to exact HTTPS `www.youtube.com/watch` URLs with exactly one valid 11-character `v` value. Other query parameters and fragments are removed before storage or hashing. Duplicate `v`, userinfo (including empty userinfo), explicit ports, other hosts, Shorts, search and embed paths are rejected. AWS admission and saved request hashes retain their prior behavior.

Source input remains `{url,title}`; provider is derived after URL validation. Titles, canonical URLs, timestamped source text and playback positions stay private. Public visit labels use fixed YouTube/AWS labels and existing interval union. Provider selection does not prove video semantics or attention; eligibility/ad filtering comes from the client, and the server still enforces bounded clocks, progress/rate and interruption rules.

## Private transcript APIs

Small intake remains `POST /api/companion/transcripts`: AWS limits remain 200,000 characters/400,000 UTF-8 bytes. Small YouTube intake uses the same limit, extractor `youtube-transcript-panel-v1`, and `video_key = SHA256(canonical watch URL UTF-8)`. Source and extractor cannot cross providers. Exact publisher text/hash are retained; no inference, time, completion or catalog association is created.

`POST /api/companion/transcripts/chunks` accepts the small route's fields plus `chunk_index` (zero-based), `chunk_count`, `chunk_sha256`, `full_char_count` and `full_byte_count`; `text` is the current chunk and `sha256` is the exact full-text SHA256. This route is YouTube only. The gateway prefix is `/api/v2/study/companion/transcripts/chunks`.

- One UUID identifies the immutable complete request across all chunks. Source/title/video key/full hash/observed timestamp/language/extractor/counts must match across retries. Request UUIDs cannot be reused across AWS, small YouTube or staged intake formats.
- Each chunk is nonempty, at most 48,000 UTF-8 bytes, split at Unicode code-point boundaries. At most 128 chunks; full text at most 2,000,000 Unicode code points and 4 MiB UTF-8. JavaScript clients should use `Array.from(text).length` for declared character count.
- Chunks may arrive out of order. Exact retries are idempotent. Changed content at an existing index or changed upload metadata returns 409. An incomplete ACK is `{saved_transcript_id,chunk_index,complete:false}` and must not delete the whole queued transcript.
- No canonical source or daily-resource count is admitted until all chunks exist and exact concatenated text, full SHA256, character count and byte count agree. Final admission and the request ledger are atomic. Completion ACK adds `complete:true` and canonical `transcript` summary. Final duplicate retries return the same canonical summary; a different request UUID with identical source/video/content deduplicates through its own immutable alias.
- Active epoch and CSRF/service authentication apply to every mutation. Stale generations return 409 and retain old immutable staging. Exact retries are free. No staging data is automatically deleted.

Intake quotas are shared across providers: 100 new canonical versions and 500 new request UUIDs per server UTC day; pending uploads reserve a request slot. Staged uploads additionally allow 20 new uploads per UTC day, at most 32 unfinished uploads and 64 MiB declared unfinished bytes globally, including old quarantined generations. Existing uploads may finish after daily new-upload quota is reached. A 429 response retains the local queue. Physical completed staging is retained for immutable replay; pending capacity excludes admitted requests.

Schema 33 adds four tables: `companion_youtube_transcripts`, `companion_youtube_transcript_requests`, `companion_transcript_uploads`, and `companion_transcript_chunks`. Original AWS canonical/request tables, their CHECK/FK definitions and every existing row remain unchanged. GET overview/detail unions canonical providers privately and excludes full text from summary queries. Chunk staging never appears as an admitted transcript.

## Public resource counts

`GET /api/learning-timeline` adds `daily_resources:[{study_date,slides_saved,transcripts_saved}]`. These are raw private saved-candidate counts by actual `captured_at`/`observed_at` Central date, not delayed upload date. All current-epoch captures count, including pending/kept/dismissed; canonical source versions count once across request aliases. Incomplete chunks do not count. Only the 366 most recent resource dates are returned; study visit history is not truncated. No IDs, titles, URLs, images, source text or inferred understanding are included. A resource-only date creates no synthetic study update or duration.

## Verification boundary

Focused tests cover source/provider identity, legacy AWS preservation, exact additive migration and active FK policy, long Unicode/out-of-order/retry/dedup/hash/count mismatch, concurrent finalization, quotas, reset quarantine, ad-ineligible timing exclusion, private HTTP auth/CSRF and metadata-only reads, no GET writes, and Central daily-resource bounds. Server hash validation proves exact accepted bytes, not completeness of a client DOM extraction; extraction completeness and actual browser acceptance require separate client evidence.

## Legacy AWS queue compatibility

Older genuine AWS video observers may have recorded `playing:true` during `seek` or `buffering`, reflecting the native `paused:false` property. Intake preserves those immutable observations rather than rewriting their playing flag or discarding the queue. Terminal events still require `playing:false`; reading and YouTube unsupported states remain strict. Existing interval reason guards exclude incoming seek and every interval beginning in seek/buffering, so no seek jump or stalled gap gains time. A buffering boundary can still close only measured advancing playback before the stall. Epoch, clock, source, immutable replay and rate/progress bounds are unchanged.
