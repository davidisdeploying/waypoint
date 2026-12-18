# Field Guide interface

The Network+ workspace uses a reading-first Field Guide layout with glass-inspired navigation and session controls. Original book pages, diagrams and long text use opaque surfaces. This is a CSS web material, not native Apple Liquid Glass refraction.

## Navigation and study

- **Read** opens the real Network+ course. Its collapsible contents retains all 26 topics. Each selected video has one Watch → Read → Check path with a reviewed concept bridge. Read shows only its exact mapped original EPUB excerpts, without a whole-book chooser. Transcript and captured frames remain optional video aids; narrow screens use the same sequence.
- **Recall** opens the existing randomized original question bank. Topic and mixed checks retain their existing scored-result, explanation and active-time behavior.
- **Journal** opens the actual learning timeline first. Degree and certification planning is retained in an accessible, initially closed disclosure. The external Journey uses the same read-only timeline and plan, without private controls.
- Contents, Library, Notebook and Settings remain available as secondary navigation. Library retains the full-screen original EPUB reader and book search.

## Evidence and measurement

The redesign changes no API, schema, reset epoch, assessment grading, telemetry queue or permission contract. Opening a topic or switching companions does not start a study timer or video playback. Study timing still starts explicitly, pauses on hidden views and before review navigation, and uses the existing bounded heartbeats. Video playback retains the existing player, event queue, pause/buffering/seeking/speed handling and deduplicated total-time calculation. Existing notes are preserved privately, but the course no longer requires exercises or written reflections. Material-review checklists autosave and remain self-reported, separate from scored assessments and certification status.

Guided readings use reviewed original EPUB heading ranges and the existing sanitizer/image path. A missing or mismatched locator fails visibly; it never substitutes a full chapter or Markdown. Publisher Cram Quiz/Saver blocks are excluded from guided excerpts. Full-book navigation and its pagination/independent display preferences remain in Library. See GUIDED-COURSE.md for exact mapping, versioned question admission and evidence-preservation details.

## Journal visits and timing

The timeline records uninterrupted visits rather than combining a day or topic. Pausing or leaving ends a visit; returning starts a separate entry. Each entry shows its own Central start/end range, active time and the recorded video, focus or check activity. Video/focus/check intervals overlapping within a visit are counted once in that entry. Buffering and seeking do not create visits; switching from Watch to Read can retain the same explicitly running focus visit. Manual video pause and leaving stop the visit. Returning does not silently resume focus time.

Saved events reconstruct earlier visits without rewriting original rows, scores or totals. Explicit pause/leave boundaries and bounded heartbeat gaps separate old runs; unconfirmed exit boundaries are labeled approximate. Both calendar dates are retained across midnight. An exact book excerpt is named only when its validated page context was recorded; older focus logs name the topic and do not claim a specific passage was read. Check attempts can span visits while preserving the same answers and eventual score. Only a submitted result appears in the appropriate visit; active answer keys and private tutor text stay private.

Older reported or screenshot-only records retain their distinct labels and provenance. Screenshot windows never become active time. Source summaries and precise timing remain available in Session details. Positive completions and selected diagrams remain; zero counters and unassessed placeholders are omitted. No example sessions become learner evidence. The compact cards first deployed in9babf4c remain, with visits providing the actual boundaries requested afterward.

## Appearance and access

Settings offers System, Paper, Warm and Night. Glass controls have an opaque default fallback when backdrop filtering is unavailable. A device-local **Reduce transparency** setting persists at `waypoint:reduce-transparency:v1`; supported `prefers-reduced-transparency` and increased-contrast media preferences also select opaque controls. Reduced motion disables decorative transitions. Browser support for native transparency preferences varies; the explicit setting is available regardless.

The public Journey remains governed by the gateway's existing strict read-only projection and static/API allowlists. Books, full transcripts, videos, detailed answers and notes are private. No preview example sessions, scores or timers are bundled as learner evidence.

## Build and recovery

Build the committed React source with `npm run build` in `frontend`. Replace the complete `frontend/dist` in a new immutable service-code release with that fresh build: the historical tracked dist is not the current runtime artifact. The service worker cache is version 15. Preserve supported online backups of both stores before promotion. The four existing user services use the same release, with their existing database/media paths and credentials. Rollback is a code-pin operation to the preceding immutable release; this visual change requires no database restore or migration. Retired pre-reset history must not be restored to undo an interface change.
