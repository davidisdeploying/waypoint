# Cloud Practitioner workspace

The explicitly selected `learning_workspace.mode` can be `network-only` or `cloud-practitioner`. The Cloud mode makes restored genuine CLF-C02 lessons and checks available while retaining Network+ sources and history. It does not reactivate the legacy A+ planner, compiler, labs, daily-session engines, or Study Library static UI. Legacy book-job workers remain fenced for either restricted mode. No source restoration or course completion is performed by startup.

## Schema and state

Schema 30 atomically widens only the `learning_workspace` singleton constraint. It copies the exact existing id/mode/epoch/reset_at values through a temporary table, replaces that table, and updates the schema marker. Every learning, question, watch, tutor and plan row remains intact. Reinitialization is idempotent and preserves an already selected Cloud mode. Supported online backups must precede production application of the migration.

A deliberate current-course change uses the governed state update and mode marker. It retains the reset epoch and timestamp so valid Network playback queues keep their generation identity. State revision still advances, preventing an old page from overwriting the changed plan. Every learner write continues to require `workspaceEpoch`; all initialized-workspace GET envelopes retain that epoch. A mode marker cannot be changed through ordinary state JSON because the API overlays the authoritative database singleton.

Restoring historical sources is a separate selective operator action. It must compare exact pre-reset source rows and insert only missing Cloud-owned rows, verify conflicts, preserve all later Network work, and avoid whole-database rollback. The explicit operator-only selective tool is documented in docs/CLOUD-PROGRESS-RECOVERY.md; it is never invoked by startup and never synthesizes study or grades.

## Private API contract

- `GET /api/transcript-notebook?certification=CLF-C02` scopes lessons, completed count, import-associated events/manifest next action/study plan/attachments, media count, retrieval attempts, and completed check/latest metadata to Cloud lessons. `q` filters the displayed lesson list within that scope.
- `GET /api/transcript-notebook/review-bank?certification=CLF-C02` returns only that certification's available questions, lesson descriptors, active attempt and recent mixed checks. No correct answer is exposed on active questions.
- `POST /api/transcript-notebook/review-bank/checks` accepts `certification:'CLF-C02'` with count and workspaceEpoch. The saved mixed catalog retains its filter identity. An active check for another filter conflicts and is never silently adopted as the requested check.
- Aliases `CLF-C02` / `AWS Certified Cloud Practitioner` and `N10-009` / `Network+` / `CompTIA Network+` match trusted lesson ID families, independently of their original display label. Original labels remain unchanged.
- In Cloud mode the admitted transcript ID families are `clf-c02-*` and `net-n10-009-*`. Direct lesson, prompt, check, media and attachment access also checks this admission. Network-only mode continues to admit only Network lesson IDs. Unknown IDs fail closed; no caller-provided title or filesystem path becomes admission authority.

The existing public Journey projection remains separate. Genuine old Cloud scores use their original shared result cards when no Network visit mapping exists. Restoring Cloud is not permission to publish private answers, tutor Q&A, raw transcripts, or degree evidence outside existing visibility boundaries.

## Verification

Run `WAYPOINT_TUTOR_ENV_FILE=/nonexistent-waypoint-test-key python3 -m unittest discover -s tests` from `study-library`. Cloud coverage includes exact unrelated-row preservation through schema migration, idempotency, epoch fencing, certification-scoped metadata and active review, answer privacy, direct retired-ID protection, and HTTP legacy/static denial. Production verification and selective restoration are operator-owned; tests use disposable SQLite stores and never read the approved API key or call its provider.

Schema rollback must not restore an older database snapshot over later history. Retain schema 30's constraint and all learner rows; restore the previous code/current-mode/state only through a reviewed operator procedure. A source rollback alone does not undo an explicit selected-course state change.

## Navigation

The selected Cloud mode opens Cloud contents, Read/notebook and certification-scoped Recall. Counts, next lesson and latest result come from saved Cloud-only records. Library retains explicit Network+ course, original EPUB, notebook and practice links; selecting a resource does not reactivate or rewrite that credential. The Journey leads with the actual studying credential and labels the separate next credit recommendation. Personal study goals lacking an academic mapping render without inventing a course or additional transfer credit. SW16 refreshes the shell; the full frontend is rebuilt for each release.
