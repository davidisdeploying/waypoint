# Transcript lessons, shared study updates, and the BSAIIO journey

Implemented 2026-11-11 UTC (2026-11-10 Central). This private Waypoint feature stores learner-supplied
course transcripts and screenshots in the existing Study Library database. It is supplementary study
material, distinct from compiler-approved certification packs and assessed mastery.

## Storage and evidence

The schema 21 foundation adds `transcript_imports`, `transcript_lessons`, `transcript_media`, `transcript_links`,
`transcript_prompts`, `transcript_attempts`, `transcript_study_events`, `transcript_attachments`,
`shared_learning_updates`, and `education_plan_history`. Existing online SQLite backups include every
new table, original/cropped PNG BLOB, and supporting attachment. No separate database is a source of truth.

Original transcripts remain exact strings with SHA-256 digests. Figure anchors use Python Unicode
code-point offsets; the reader uses `Array.from` before slicing to preserve these offsets. Original
screenshots, crop geometry, source dimensions, actual input hashes, previous preview hashes, and cropped
PNG hashes are retained. Deterministic crops do not regenerate or repair diagrams. A subtitle already
covering source material remains visible in its crop. Desktop-only captures are supporting attachments,
not lesson evidence.

Completion requires an explicit learner report or identified completion evidence. Receiving a transcript,
opening a lesson, elapsed wall-clock span, and a saved practice answer do not establish mastery. Filename
capture times retain their timezone basis; observed spans never become active minutes. The initial import
records an observed 1,039-second window with active duration NULL and exact completion time unknown.
It inserts no `study_sessions`, guided sessions, mastery, assessment, lab, or retention evidence.

Practice answers are append-only, ungraded, and idempotent by request ID. Guidance is omitted from lesson
GETs until a genuine answer exists for that prompt. No learner code is executed.

## Interfaces

Private gateway prefix: `/api/v2/study/`; Study Library prefix: `/api/`.

- `GET transcript-notebook[?q=...]`: bounded lesson search, preserved activity and source attachments.
- `GET transcript-notebook/lessons/<id>`: source text, summaries, qualifications, images and questions.
- `GET transcript-notebook/media/<id>/{crop|original}`: PNG bytes from the database.
- `GET transcript-notebook/attachments/<id>`: original supporting attachment, behind the private boundary.
- `POST transcript-notebook/prompts/<id>/attempts`: answer plus stable `request_id`; existing origin,
  service-authentication and CSRF checks apply. Reusing an ID with different content receives 409.
- `GET learning-timeline`: the explicitly prepared, allowlisted public summary projection.

The public `waypointjourney` hostname allows the learning-timeline GET and explicitly selected crop GETs alongside the four existing
read endpoints. All public POSTs remain blocked. Notebook APIs, transcripts, unselected/original images, original documents,
practice guidance and answers remain blocked on that hostname. The public projection contains only date,
summary, lesson titles, topic labels, completion/diagram counts, unassessed understanding and an optional
bounded observation caveat. It never copies an arbitrary source payload into a public response.

The public and private journeys render the same `DegreeJourney` component. Public status badges are
read-only; the private page retains the existing revisioned credential controls. The public study timeline
refreshes every 20 seconds. Importing a new authorized lesson update adds one durable timeline card.

## Repeatable lesson intake

When David sends a lesson name, transcript and screenshots, preserve all received source material, analyze
only complete multipart transcripts, create deterministic diagram crops, and associate them by exact text.
Store clarifications beside the unchanged source. Establish study date, capture-time basis, and whether
completion was actually reported. Retain unknown active time and unassessed understanding.

Prepare a private bundle with `records.json`, PNG originals/crops and optional supporting attachments.
The JSON follows the existing structured lesson export and adds `import_id`, per-transcript hashes,
relative `original_path`/`crop_path`, crop hashes, and `public_updates`. The supported CLI requires a shared summary by default; `--private-only` is an explicit exception. Public updates are concise,
explicitly prepared summaries under David's authorization to share study achievements with Edgar; never
include raw source documents or answers. Future summaries may describe receipt or study without claiming
completion. A public record's completion count is derived from supported lesson statuses.

1. Inspect current source/runtime and current learner evidence. Back up both existing SQLite stores using
   their supported online backup scripts. Rehearse new imports against a backup copy first.
2. Execute the supported local admin importer from the admitted immutable runtime:
   `python3 study-library/scripts/import_transcript_bundle.py --database <exact-study-db> --bundle <private-bundle>`.
3. Verify every transcript hash, PNG hash, anchor, event, attachment and shared projection. Compare all
   unrelated evidence with the pre-import snapshot. Check the private reader and the public timeline.
4. Repeat the import once to prove `already_imported` and unchanged counts. Only then report live saving.
5. Archive a bounded source/crop set in the owning vault's `files/` with its manifest and update continuity.

An import ID is immutable. An identical retry is a no-op; changed records under the same identity fail.
Conflicting lesson/asset/prompt/event IDs roll back the transaction instead of replacing existing evidence.
The admin importer validates all hashes/anchors before writing. It imports logical records and rebuilds no
foreign FTS shadow tables. No incoming-file watcher, autonomous upload detector, scheduled lesson import,
or automatic assessment was installed. Each received package is processed by the active agent.

## Degree journey and transfer planning

`study-library/sources/education/bsaiio-202701.json` pins the official 40-course / 125-CU BSAIIO catalog and
seven certification-to-course mappings verified against WGU's rendered January 2027 transfer guidelines.
`update_degree_journey.py --database <exact-study-db>` applies the requested plan as one revisioned,
validated transaction and saves the previous complete state privately in `education_plan_history`.
Retries are no-ops. `paused` is an accepted credential status for preserved prior study.

The current plan starts with Cloud Practitioner on November 10, 2026, at one hour Monday–Friday (five hours
weekly). The other six candidates are Network+, Security+, AWS AI Practitioner, AWS CloudOps Engineer
Associate, Microsoft SC-300, and AZ-700. SC-300 and AZ-700 are accepted transfer alternatives, not advertised
included program certifications. Linux Essentials and optional NVIDIA NCA-AIIO are presented separately.
The new degree has no chosen enrollment date, and unknown certification study-hour estimates yield no
projected completion date. The weekday plan is stored in `degreePlan.studyPlan`; legacy A+ goal data remains
historical and is not silently rewritten into this plan.

The earlier 16-course / 48-CU AAS scenario is conditional. It projects 24 courses / 77 CU remaining, and
potentially 17 courses / 53 CU after seven distinct accepted certification courses (24 additional CU).
No estimated transfer is marked awarded, passed or completed. The previous official evaluation is for a
different program. Only WGU's new official BSAIIO evaluation establishes accepted credit and overlap.

## Release and rollback

Validate backend/gateway/frontend suites and TypeScript/build. Rehearse schema 20→21 and imports against an
online database copy, fingerprint every old evidence table, and prove idempotence. Browser QA uses a
separate database; never write test learner answers into production. Verify public hostname restrictions
and source/image rendering at desktop and phone widths.

Deploy through a new immutable `/data/primary/scalar/service-code/` overlay and tracked per-unit
WorkingDirectory drop-ins in Tensor's primary-control repository. Preserve existing interpreters,
credentials, fences, ingress, database paths and existing Zelda drop-ins. Pin gateway, Study Library,
typed canary and idle book worker to the same generation. Restart only after the book queue is idle.

Rollback removes only this release's drop-ins and restarts those units to the preceding immutable code.
Preserve additive tables and genuine post-release data. A database restore is a separate decision: it may
lose later learning. The dated vault session records exact commits, runtime paths, backup hashes and
restore commands. No GitHub push is part of this release.


## Featured diagrams and confirmed study times — follow-on 2026-11-11

David explicitly requested a few diagrams on each shared session card and clearer study duration/start/end.
He then confirmed continuous study from approximately 6:00 to 6:17 p.m. Central on November 10. This supports
17 approximate user-reported minutes, distinct from the original 17m19s screenshot-observation span.

Schema 22 adds append-only `shared_learning_update_presentations` and one idempotent
`transcript_time_reports` link per shared update. The original imported source/event and its NULL measured
active duration are preserved. The confirmed report records the actual user statement's normalized times,
approximation flag, source class and a linked 17-minute `study_sessions` history row. No assessment,
mastery or course-completion row is created by reporting time. Existing overlapping study time causes 409
for reconciliation rather than duplicate credit. Repeated identical curation is a no-op; a changed duration
requires an explicit correction path instead of silently rewriting learning history.

`curate_shared_update.py --database <db> --update-id <id> --presentation <json> --expected-revision <n>`
versions up to three chosen crops and optional explicit user-reported timing. Future import bundles supply
`public_updates[].featured_diagrams` with `asset_id` and a bounded `caption`. The supported CLI requires
choices for new shared cards with supplied images; previously admitted legacy bundles remain idempotent.
A deliberately private-only bundle must omit public updates to prevent accidental publication.

Public GET `/api/v2/study/learning-timeline/media/<id>` returns a cropped PNG only if that asset is selected
in a current shared card presentation (or explicitly selected during its initial import). All other image
IDs return 404, including existing unselected lesson images. Original screenshot URLs and all notebook
APIs stay private. The gateway admits only this exact media path shape, never an arbitrary prefix or suffix;
public POSTs remain blocked. Summary API data includes the chosen captions/URLs and a timing object.

Both journeys render three prominent timing values (reported duration, start and end when available;
otherwise screenshot observations with active time unconfirmed) and a small gallery. The report is labeled
self-reported and approximate. Screenshot timing is still inspectable as separate evidence. The private
learning log also shows the confirmed report. No times are inferred for a future session without evidence.

## Timed original lesson knowledge checks — schema 23

The private lesson notebook now links directly to `/v2/lessons/<lesson-id>/check`. A readiness page explains
what happens and requires an explicit Start before creating any learner record or starting the timer.
Lesson 2 has eight original single-answer review questions; Lesson 1 has three overview questions. These
versioned catalogs live in `study-library/sources/lesson_checks/`; they are not official AWS exam items or
compiler-approved objective mastery evidence. The catalog is frozen with each attempt. Correct options and
explanations are withheld from active-attempt GET responses and are returned only after explicit submission.

Schema 23 adds `transcript_checks` and append-only `transcript_check_events`. Answers save with optimistic
revisions and serialized browser writes. One active lesson check is admitted at a time, and an already
running guided-session timer must be paused before starting a check. GET/list/result views create no
learner work. Invalid answers, stale writes and incomplete submission roll back. Repeated submission of
an already completed check returns the saved result without a second time/history/shared entry.

Active time uses server UTC timestamps, checkpointed answers and 20-second browser heartbeats. Explicit
pause/resume, tab visibility changes, navigation and page hide pause counting; five minutes without input
also pauses it. Missing heartbeats cap an open segment at the last acknowledgement plus 40 seconds, so a
closed browser or lost connection cannot bank hours. The visible timer also bounds its unacknowledged
increment. Resume never credits the intervening gap. Pauses can make start-to-finish wall time longer than
active assessment time; both are stored and displayed distinctly. This is bounded activity tracking, not a
claim that elapsed time establishes learning quality.

Finish requires every question answered and writes the scored result, private per-question explanations,
precise active seconds, optional whole-minute legacy study-history row, and one public-safe knowledge-check
summary atomically. Exact seconds remain in the attempt even for a check shorter than one minute; the
legacy integer-minute history is floored rather than inflated. No objective/mastery/readiness row changes.
The result describes performance on these original questions, not certified mastery or official readiness.
The notebook shows the latest recorded check result separately from watched lesson completion and freeform
reflection answers. Public cards show score, active time, Central start/end and already-approved relevant
crops, with no answers, answer key or detailed feedback. Existing study cards and the confirmed 17-minute
session are preserved. No deployment creates or completes a real assessment on David's behalf.

Private API paths under `/api/v2/study/transcript-notebook/`:
- `GET lessons/<id>/checks`: active check and recent completed results, no mutation.
- `POST lessons/<id>/checks`: explicitly start, or return the existing active check.
- `GET checks/<id>`: resume/result data; answer key only after completion.
- `POST checks/<id>`: `answer`, `heartbeat`, `pause`, `resume`, or `submit` plus `expected_revision`.
Existing service authentication, same-origin and CSRF protection apply. The public Journey host blocks
all these paths and all POSTs. Only the submitted summary uses the existing shared timeline interface.

## Growing original question bank and mixed review (schema 24)

`lesson_review_questions` stores immutable, hash-identified versions of reviewed single-choice lesson
questions, their lesson/source-question IDs, catalog version, choices, key and explanation. The
`lesson_review_heads` table identifies the current version of each logical lesson/question. These are
supplemental practice sources; the existing compiler-approved `question_bank` and mastery stay separate.

The initial bank has 11 questions from the two AWS lesson catalogs. Existing freeform prompts/answers stay
in their original tables and are not silently converted into autograded multiple-choice questions.
Startup idempotently admits prepared source catalogs only for lessons already stored in the database.
A changed question must increment its catalog version; older installed catalogs cannot downgrade a newer
bank head. Old questions, check snapshots, answers, scores and timing remain intact.

For every future complete lesson package, prepare/review an original single-choice catalog using the
existing `sources/lesson_checks/*.json` format. Put it in the import bundle's `lesson_checks/` directory.
The supported `import_transcript_bundle.py` syncs these into the same live database after importing the
lesson. This supports intake without a separate application deploy. Repeat imports and startup sync do
not duplicate questions or create attempts. Missing lessons are skipped; invalid catalogs fail explicitly.
Verify the bank's lesson/count projection after intake and never claim question preparation is automatic
inference. The agent prepares and reviews each catalog as part of the requested lesson intake.

Private UI `/v2/lessons/review` shows saved question/lesson counts, certification and lesson filters, and
3/5/10/20-question choices. Explicit Start draws a uniform random sample without replacement, capped at
available questions; choices are shuffled with the correct index remapped. The exact selected questions,
order, choices, lesson provenance and keys freeze in the existing `transcript_checks.catalog_json`.
No questions repeat inside one review; questions can recur in later sessions for retrieval practice.

Private GET `/api/transcript-notebook/review-bank` is read-only and exposes counts, lesson labels and
private active/recent attempt projections, never bank answer keys. POST
`/api/transcript-notebook/review-bank/checks` accepts `count` (1–20), optional `lesson_id` and
`certification`, and creates/resumes an explicit mixed review. Original lesson checks and mixed reviews
share one-active-attempt protection, saved answers, revision checks, timer bounds and atomic Finish.
Detailed feedback appears after finishing. Mixed results share only score/time, studied lesson names,
topics and previously approved matching diagrams; all review-bank/check APIs remain blocked publicly.

Mixed reviews do not count as additional lesson completions or official mastery. Exact active seconds
are retained; the legacy whole-minute history continues to floor completed minutes. Finish is idempotent.
Previous attempts remain unchanged by new questions, corrections or catalog updates.

## Official transfer evaluation (schema 25)

An official evaluation is education evidence, not a study session or earned certification. The private
`education_evaluations` table stores the original PDF BLOB, SHA-256 and verified structured record. The
shared Journey receives only sanitized requirement statuses, aggregate awarded units, evaluation date,
and conditional future-transfer calculations. Student ID, source PDF, source hash and anticipated date
stay out of the shared state. An anticipated start date in a PDF does not set a confirmed enrollment date.

After checking all relevant PDF tables visually and reconciling 40 distinct course codes / 125 CU, prepare
a verified JSON record containing id, programCode=BSAIIO, evaluatedAt, pdfSha256, totalCu, awardedCu,
remainingCu, generalEducationAwardedCu, otherAwardedCu and 40 course records (code,cu,status). Status is
met/not_met/non_transferable. Optional private source metadata may include anticipatedStartDate. This is a
human-reviewed record; matching hashes verify provenance and do not automatically interpret a PDF.

Back up both existing SQLite stores, rehearse on a disposable backup, then use the local supported CLI:

```sh
python3 scripts/apply_official_evaluation.py --database /exact/live/study_library.db --record /private/verified-record.json --pdf /private/original.pdf
```

The command verifies PDF/hash, program, unique course inventory and totals, and preserves the prior Journey
in education_plan_history before a revisioned atomic application. Identical retries are idempotent;
conflicting document identities fail. All study answers, attempts, timing, question banks and mastery stay
unchanged. Met requirements are marked satisfied by official transfer credit, not as certifications passed.
Future certification scenarios exclude already-met course codes to prevent duplicate credit. Current
certification study goals and confirmed enrollment metadata are preserved.

## Reviewed certification study plan

`sources/education/bsaiio-certification-plan-20261116.json` is the current user-selected recommendation.
The November 11 six-certification source is retained as history. The supported
`scripts/update_certification_study_plan.py --database /exact/live/study_library.db` requires both online
backups and a rehearsal. It validates unique unmet course mappings and computed milestone totals,
snapshots prior Journey state, advances the revision once and is idempotent by plan ID.

The current pre-enrollment sequence is Network+, Security+, AWS AI Practitioner, targeting late January,
late March/early April and mid-May 2027. Three accepted credentials could leave 20 courses / 63 CU;
official awards remain 17 courses / 51 CU, leaving 23 / 74 until an updated WGU evaluation.
July 1, 2027 is a proposed start, stored under certificationStudyPlan.enrollmentPlan, separately from
confirmed meta.wguStartDate. June 2029 / four terms is a working completion target, with five-term budget
cushion. Current per-term cost is $4,425 tuition + $200 resources; four terms $18,500, five $23,125.
Costs exclude pre-enrollment exams and other stated extras; rates may change. Five hours/week applies
before enrollment; the two-year completion target requires a greater weekly commitment.

CloudOps, SC-300 and AZ-700 remain preserved reference options, outside the three-certification transfer
scenario. Recommendations never mark a certification started or passed, alter course awards, add study
time or imply readiness. Cloud Practitioner remains paused with all evidence intact. Future official
evaluations remove stale recommendations for re-review. The sourceAttachment hash preserves provenance
without exposing the original evaluation or student ID. The report remains a dated snapshot.

## Mobile-readable share link for the degree-plan report

The standalone HTML handout is served at `https://waypointjourney.example.com/reports/degree-plan.html`.
Use this HTTPS link when sharing with Edgar or opening from a phone: a chat attachment preview may show
HTML source rather than execute/render the file. The report is a dated, self-contained public summary,
not a new database view. It includes no private PDF, student ID, answers, auth or backend requests.
`reports/degree-plan.html` is the tracked report source; its meta robots setting requests no indexing.
The existing gateway static handler serves it as text/html outside the PWA /v2/ scope. No API/auth changes
or new hosting service are needed. A report-only promotion can pin/restart only the gateway, preserving
its previous compiled SPA bundle and leaving backend units/data untouched. Keep source and installed
WorkingDirectory pins exact in release receipts and continuity.

## Private reference EPUB intake

Use `study-library/scripts/import_reference_book.py --database /exact/live/study_library.db --record
/private/import-record.json` only after supported online backups of both stores and a backup rehearsal.
The record pins slug, title, sourcePath/sourceSha256, convertedDir, certificationCode/examCode and provenance.
Inputs must be within waypoint-vault/files. The existing deterministic EPUB converter supplies INDEX.md,
conversion-report.json and hash-verified sections. Exact source/section hashes, safe paths and a governed
registry exam are required. A duplicate identical source returns already_imported; a changed source or
stored corpus fails closed for explicit revision review. New book sources are linked to the original EPUB.

Reference intake uses none-v1 objective parsing: it adds searchable book sections and registers exam metadata
only. It does not admit book objectives, create/publish a certification pack, import assessment questions,
start study sessions, award credit or alter learner evidence. Do not send this input to the legacy book worker,
which lacks a governed certification manifest in its current ingestion call. Original EPUB reading permits
only the existing configured/legacy career-vault files root and the owning waypoint-vault/files root;
resolved symlinks outside both remain rejected. Book APIs and full book material stay Access-protected,
not on the public Journey. Verify every source section/image in rehearsal and the actual private origin.

## Personal Network+ course

The private `/v2/network-plus` course pairs the imported Exam Cram with 87 Professor Messer video lessons
and publisher transcripts across orientation plus 25 official objectives. Source preparation is not learner
attendance. Schema v26 stores immutable-source identities/transcripts and bounded focus-session events;
the personal course progress ID is isolated from Zelda. The 52 original review questions join the existing
versioned random bank; they are not official exam questions. The supported source import is
scripts/import_network_course.py with reviewed private input-root, both online backups and rehearsal.
Full transcripts/book media stay private; learner completion, focus time and check scores publish only
bounded separate Journey summaries after explicit actions. See docs/NETWORK-COURSE.md for source hashing,
CAS/autosave, 40-second heartbeat cap, cross-timer exclusion, API boundaries, promotion and recovery rules.
The course remains separate from a published certification compiler pack and cannot award mastery/credit.
