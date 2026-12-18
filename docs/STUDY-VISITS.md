# Network+ study visits

Journal records each supported uninterrupted visit, then presents one expandable recap per Central start date. This is a read-only view of existing focus, playback, and assessment events; no migration, history rewrite, or mastery inference is performed.

## Boundaries and accounting

- Focus Pause, Finish, leaving the topic, and hiding the page finish the owned focus row. A subsequent explicit Start creates a new row. Optional UUID `visit_id` makes Start retry-safe; a different fresh active visit conflicts rather than stopping another tab.
- Focus event `context` is either null or server-validated `{stage, video_id, reading_index}` for the selected unit. Context changes record only a view, never reading comprehension or completion. Null clears the prior view. Historical events without context remain generic focused study.
- Assessment attempts keep their answers across pauses. `visit_started` is a transient Start response ownership flag, never a persisted completion claim. Returning to an old attempt requires explicit pause/recovery then Resume.
- Canonical timer windows credit at most 40 seconds between running events. Explicit pause/finish/submit and gaps longer than 40 seconds separate runs. Recovery ends at the prior recorded timestamp, without crediting time away. GET requests never recover or mutate a timer.
- Manual playback pause, hidden visibility, and pagehide separate visits. Natural video end and video component finish end playback only, allowing uninterrupted reading to continue in the same focus visit. Buffering and seeking do not independently end focus.
- Overlapping focus, video and assessment intervals are unioned once. Canonical visit boundaries are never merged merely by date or topic; daily grouping is presentation only. A continuous visit across Central midnight remains one entry, dated by its start.
- A delayed focus end acknowledgement may coalesce a client playback boundary only for the same server-validated video, an explicitly compatible end reason, within the existing 40-second bound, and with no intervening focus start/resume. This preserves every canonical second while avoiding a network-latency tail entry. Unmatched old continuing focus after a playback boundary is labeled an unconfirmed return.

## Projection and privacy

`lib/study_visits.py:project` returns derived `study_session` cards and source shared-card IDs that it replaced. Original shared rows remain in the database. Unreconstructible legacy timed records and explicit reported-time overrides stay visible; genuine completion records remain separate. Scores appear only on their final submitted run, including a supported zero-second submit entry. Selected previously published diagrams follow that final result. Active assessment answers, raw feedback, and tutor conversations are never projected publicly.

Each card contains `visit.started_at` and `ended_at` in UTC, `timing.tracked` Central local times, unioned `active_duration_seconds`, and trusted `activities` with per-kind active seconds. Activity seconds can overlap; they must not be added to derive the total. Reading activities may include `excerpt_heading`; unknown historical views do not. Approximate or missing boundary evidence is disclosed in `observation_note`, `timing.tracked.approximate`, and `visit.unconfirmed_return`. Mixed reviews retain all saved trusted lesson titles without implying that only their first lesson was reviewed.

## Verification and rollback

Run the backend suite with `WAYPOINT_TUTOR_ENV_FILE=/nonexistent-waypoint-test-key python3 -m unittest discover -s tests` from `study-library`. The focused `test_study_visits.py` checks preservation, interval union, separate returns, recovery, zero-second scores, privacy, context validation, midnight continuity, and latency boundaries. Rehearse against disposable supported database copies; compare original row hashes and canonical `study_activity` union totals. No API credential or live provider call is required.

Rollback is source-only: restore the prior application revision and restart only the approved application services. No database migration or reverse data edit is needed. Later source rows remain intact.

## Daily Journey recaps (2026-11-30)

LearningTimeline groups the existing public-safe updates by study_date, newest day first, and refreshes every20seconds. Each date has one outer card; multiple visits are collapsed under Session details. A single-record day retains its full source detail. Daily measured totals add only the already overlap-unioned, disjoint study_session active_duration_seconds, never per-kind durations or broad legacy/reported/screenshot spans. Reported time stays separately labelled; a single report on a day without measured visits may be displayed as self-reported. Continuous overnight visits belong to their Central start date. A subsecond positive visit displays <1s rather than0s.

Summary work is deduplicated by kind/stage/title/excerpt and limited to5items; up to3saved check outcomes and3already-published unique diagrams appear. All original source records, uncertainty notes, checks, diagrams and individual visit ranges remain in expandable details. No raw Companion slides/transcripts or new source identities are admitted. No backend/schema/tracking/history change.


## Browser-source materials (2026-12-01)

Provider-aware Companion1.2.0 adds explicit selected-video YouTube observations without changing visit lifecycle or native interval union. Public titles remain fixed provider labels. Optional `daily_resources` date/count summaries join the existing daily presentation; a source-only day is Materials saved, not timed study. Raw candidate frames, video identities and captions remain private. See SKILL-BUILDER-COMPANION.md for source guards, long transcript transport, data preservation and update/recovery boundaries.
