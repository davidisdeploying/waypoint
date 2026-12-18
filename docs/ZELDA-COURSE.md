# The Hero's Path personal programming course

Task: `WAYPOINT-ZELDA-APP-1`, 2026-10-21. This is a private Waypoint course, separate from certification
packs, exam readiness, guided-session time, and mastery. It is accessible from the Waypoint header and at
`/v2/zelda`. Weeks 1–2 have 17 developed steps; Weeks 3–26 are explicitly marked curriculum previews.

## Content and interface

The canonical deployable course content is
`study-library/sources/personal_courses/zelda-programming.json`. It contains the 26-week map, readings,
worked examples, practice prompts, checklists, staged hints, and interactive-example identifiers.
`frontend/src/pages/ZeldaCourse.tsx` renders this content without executing learner code or HTML.
The forest, parchment, gold, and mountain theme is scoped to this course; existing Waypoint and EPUB
appearance preferences are unchanged. Lessons include keyboard-operable binary and gate demonstrations.

Draft text and checklists save after a 1.2-second pause while connected. Save point saves immediately.
Moving between lesson steps saves the current draft before updating the Continue cursor. A failed save
retains the current text. A stale revision blocks further writes until the learner reloads saved progress;
their local writing remains visible. Following an external link or closing the browser before a pending
save completes may leave unsaved changes, so the explicit Save point remains available.

Completion means the learner checked their practice checklist and explicitly recorded that step. It is
self-reported activity, not automatically graded work. The course does not run C, Python, or Scratch files.
Week 2 explains how to download an `.sb3` file; the notes can hold its filename or a project URL, not an
uploaded copy. No AI subscription, model call, external runtime, timer, or notification is required.

## API and persistent state

- Gateway GET `/api/v2/study/personal-courses/zelda-programming` maps to Study Library GET
  `/api/personal-courses/zelda-programming`. GET returns content and a default save point without inserting
  learner rows.
- Gateway POST `/api/v2/study/personal-courses/zelda-programming/progress` maps to Study Library POST at
  the equivalent path. It requires the existing private service boundary, CSRF token, and origin checks.
- Actions are `visit`, `save`, `hint`, and `complete`. Each includes a known available step key and
  `expected_revision`. Drafts are capped at 20,000 characters. Unavailable weeks cannot receive progress.
- Schema v20 adds `personal_course_progress` (current snapshot) and `personal_course_events` (append-only
  revision history) to the existing Study Library database. The existing online database backup includes
  both tables. There is no new database, credential, public endpoint, or authorization policy.
- A `BEGIN IMMEDIATE` transaction checks the revision, saves the snapshot and event together, and commits.
  A stale write receives HTTP 409. Invalid writes roll back and cannot partially replace an earlier draft.
- Existing tables and certification/timing evidence are untouched by course actions. The Zelda route uses
  its own shell and does not mount the certification session-presence component.

The public `waypointjourney` hostname cannot read or write these APIs. The private gateway's existing
allowlist blocks both methods. The service worker does not cache API calls; this release requires the
private service connection to load or save course state. It is not a fully offline course.

## Verification and release

Run the frontend tests, TypeScript check, production build, Study Library suite, gateway suite, and legacy
integration check. Rehearse v19→v20 against an online backup and compare every old table; only the schema
version metadata may change. Exercise autosave/reload, hints, completion, Continue, and conflict handling
against a disposable database, never by fabricating learner activity in production. Check desktop and
phone widths and verify that the public hostname is blocked.

Tensor deployment uses an immutable app code overlay under `/data/primary/scalar/service-code/`, with
tracked WorkingDirectory drop-ins in the primary-control repository. Gateway, Study Library, typed canary,
and book worker reference the same code generation. Preserve database paths, single-writer fences,
native interpreters, credentials, and private ingress. Restart the book worker only when its queue is idle.
Back up both databases immediately before release; deploy Study Library before the gateway. Record exact
source/control commits, assets, overlay path, restore commands, and evidence in the owning vault session.

Rollback by removing only this release's drop-ins, reloading systemd, and restarting the affected idle
Waypoint services to their previous code. Preserve the additive course tables and genuine post-release
work. Legacy code may report schema v19 after its initialization, but it must not delete the v20 tables.
Re-enabling this code reapplies the additive migration and restores its schema version. A database restore
is a separate decision because it can discard genuine activity recorded since the backup.
