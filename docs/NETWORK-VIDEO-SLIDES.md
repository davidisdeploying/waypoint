# Private Network+ video captures

The private personal course stores per-video, timestamped slide-state captures from the 87 N10-009 videos.
Full-frame JPEGs retain original diagrams and creator attribution. Source bytes and derived frame hashes,
video identity, actual duration/resolution, timestamps and detector provenance are retained. Captures are
source material, not learner activity, understanding, certification readiness or WGU credit.

## Acquisition and processing

David approved AllInSaver's July 20, 2026 binding Terms at action time on November 16. Use the normal browser
UI, submitting only the public source URLs from the reviewed course catalog. Verify returned video titles;
save the actual browser download path, then verify media duration/resolution and SHA-256. Do not use hidden
service APIs, bypass authentication/DRM, grant new permissions, make purchases or install downloader software.
A different agreement/CAPTCHA/security change needs its own applicable confirmation. No new acceptance is
needed for ordinary subsequent downloads under the already approved AllInSaver agreement.

Downloads transfer to Tensor through the configured SSH mesh. Persist the local/remote matching-hash receipt
before removing a completed local copy; Tensor keeps the recoverable source bytes. An unrelated older
Downloads/videoplayback.mp4 was excluded by metadata validation and never admitted as a source.
CPU ffmpeg keyframe sampling compares visual changes while masking only the speaker region during analysis.
The saved full images retain that region and all attribution. Stable clusters have at least two sampled
keyframes; brief states are retained as separately labeled candidates. OCR supports search, is automatically
derived and can contain errors. No claim of exhaustive capture of every animation or unique slide is made.
The complete original videos remain the reference for material missed by automated detection.

## Durable private intake

Schema 27 adds network_slide_imports and network_video_frames. Each frozen frame row stores JPEG bytes,
SHA-256, source-video identity/hash, timestamp and metadata, including OCR. Frames reference existing
network_course_video_sources. The supported study-library/scripts/import_network_slides.py --database ...
--input-root ... validates complete 87-video catalog coverage, actual source duration/resolution, each
frame identity/timestamp/hash, bounded JPEG size/dimensions and contained input paths. Metadata and byte
validation finish before an atomic transaction. Identical import IDs are idempotent; changed manifests must
use a reviewed new identity. Prior frame rows and all learning evidence remain immutable.

Before production intake, use both application-supported online backups, rehearse on a disposable Study
Library backup, compare every prior table fingerprint except schema metadata, check DB/FKs, verify private
media and public route rejection, run appropriate tests/build, then promote an immutable code overlay.
Never replace the live database with a disposable QA database. A source import creates no timers, progress,
assessment attempts, completion, study history, shared Journey cards, or degree-plan revisions.

Bounded derivative JPEGs/provenance/receipts are private Waypoint files artifacts with SHA manifests. Large
original videos are retained as regenerable Tensor-local runtime source cache, not replicated to the
space-constrained MacBook via Vault files. That cache is not a new canonical evidence store or an expansion
of the scheduled DB backup contract; the authoritative saved frame pixels and metadata are in Study Library
and its existing verified DB backups. Record the exact source-cache path in the deployment/session receipt.
No NAS/GPU processing, public full-source sharing or external message is part of this operation.

## Private UI and API

Within each video, Explore slide captures opens a lazy private gallery with stable captures by default,
searchable OCR text, a toggle for all short/transition candidates, full-size image links and YouTube links
seeking to the real captured moment. The gallery does not start a timer or mark a video watched.
GET /api/network-course/videos/{video_id}/frames returns private metadata, never image BLOBs in JSON.
GET /api/network-course/frames/{32hexid} returns an image/jpeg BLOB with existing response hardening.
Both routes stay blocked on the public Journey host; no public allowlist changes. Existing course, notes,
timers, checks, book readings and bounded Journey projection rules remain unchanged.

For UI rollback, restore only the previous gateway immutable pin while keeping schema/data and compatible
backends, then record a scoped control correction. Do not restore an old DB over new genuine learner work.
Full rollback of schema/media is a separate reviewed recovery action, never a reason to erase learning.

## Hosted playback and activity tracking

All 87 verified videos are registered separately by source SHA-256 and compatible H.264/AAC playback SHA,
size, duration and resolution. `study-library/scripts/import_network_media.py --database ... --input-root ...`
validates the complete catalog and actual immutable files before registration. The input is the same
slides-import.json used for frame intake. Original videos live in the Tensor work source cache; compatible
read-only faststart MP4s live at `/data/primary/scalar/active/apps/waypoint/media/network-course-videos`.
Neither MP4 cache is inside Git or the existing DB-backup payload. They can be regenerated; do not claim
independent video backup. Frame JPEG pixels and provenance are in SQLite and its normal supported backups.

Private asset metadata, streaming and watch endpoints are under `/api/network-course/` (gateway prefix
`/api/v2/study/`). Streaming supports GET/HEAD, single byte ranges, suffix ranges, If-Range and ETag.
The gateway streams bounded chunks instead of loading a full MP4 into memory. Unknown/missing sources
fail closed. Public Journey rejects all video, slide and raw watch routes and all POSTs.

The native player opens without autoplay or evidence creation. Explicit Play starts a playback session.
On metadata load, the last server-saved position for that video resumes across devices without autoplay.
First-party events include media/frame position, monotonic/server-anchored UTC clock, rate, play/pause,
seek boundaries, buffering/stalls, visibility, focus, fullscreen/PiP, buffered ranges and frame counters.
A random device ID and browser/viewport capability metadata distinguish clients; no microphone, camera,
location permission, third-party tracker or OS access is required. Attention is never asserted.

Events persist in IndexedDB (localStorage fallback) before transmission. Batches retry periodically and
on reconnect/pageshow; only acknowledged event IDs are removed. IDs and session sequence are immutable,
so retries and out-of-order arrivals cannot duplicate credit. Intervals require adjacent events; pending
sequence gaps are filled when delayed events arrive. Background/hidden playback is excluded unless native
PiP/fullscreen indicates eligible playback. Hidden ordinary playback pauses. Pauses, buffering and seek
jumps earn no time. Speed changes distinguish elapsed watch seconds from media seconds. Unique coverage
unions content positions; repeated content is reported separately. Long intervals reconciled from media
progress are labeled; browser termination can lose an unsampled tail. Local storage eviction can remove
unsynced evidence. No web app can prove human attention or observe activity after the OS suspends it.

Exact interval unions combine playback, course focus, assessment and new guided-timer segments for total
study duration. Overlapping intervals across timers/devices count once, while legacy reported minutes stay
intact as historical evidence. Old rows are never rewritten. Existing focus/assessment timers retain their
explicit controls and bounded heartbeat rules; reading outside Waypoint is not automatically observed.
The course shows watch time and combined focus/video time; private player shows coverage, repeated media
and sync status. Bounded day/topic playback summaries appear in Journey after real playback. No source
preparation or player-open action changes topic completion, mastery, certification status or degree credit.


## Independent audit correction — November 16

The initial API-only privacy checks missed arbitrary repository files served by the public static fallback.
Public static handling now permits only contained built V2 assets/shell and the approved report/favicon;
source catalogs/code, generic backend JS/CSS, and the hydrated daily-session endpoint are blocked. The
public state response uses an explicit nested display-field projection and excludes private log/course
notes, raw study summaries, source attachments and unknown fields. Private authenticated state stays intact.
The read-only weekly bar does not request private session details. Regression tests cover actual source
paths, traversal/HEAD, allowed assets and injected private nested content.


The tracking audit also reproduced stale-heartbeat replay overcounting, inclusion of soft-deleted guided
sessions and optional-localStorage errors blocking otherwise healthy IndexedDB. Timer interval replay now
mirrors the server's automatic stale pause until explicit Resume, excludes deleted or explicitly abandoned guided rows, and lets
either working durable store sync independently. If both stores fail, recording surfaces an error rather
than discarding events. Regression tests exercise actual timer/deletion APIs and durable-queue fallback.

Linked measured timer history uses exact seconds even when zero; legacy minimum-minute rows remain
unchanged but do not turn an explicitly measured zero-second session into one minute of derived time.


## Second independent verification — November 16

Valid historical offline playback events no longer expire after an arbitrary90days and block the retry
queue. Authenticated intake accepts nonnegative timezone-aware historical timestamps and retains the
future-clock limit; immutable identity/deduplication, media-state validation and source registration remain.
No old queued event is discarded or redated. Tests cover91-day-old+fresh batches, preserved timestamps,
replay and future-clock rejection. Clock claims still depend on the calibrated client telemetry.

Course runtime display now uses the verified hosted asset duration, rounded to seconds, and exposes the
original published duration separately. For the intro this corrects7:30 to7:39; total actual runtime rounds
to46,450seconds versus the original catalog46,477. Frozen source catalogs, hashes and learning rows are
unchanged. Public projection handles ID-list types before generic scalars, normalizes malformed lists to[],
and omits nonfinite numbers so strict JSON remains valid. This is a bounded projection, not a general
validator of all arbitrary administrator-authored course content. Current approved public state is unchanged.
