# Review the concept behind an answer

After a lesson check or random mixed review is finished, each question shows its matching original book excerpt(s) and video lesson(s). Missed answers emphasize “Review this exact concept”; correct answers offer the same source access. Review links select the video without autoplay, or render only the exact question-relevant EPUB heading range. The saved result is addressable with `?attempt=<id>` so explicit return links, reload and browser Back preserve the original score and feedback.

## Source identity

Completed-question presentation derives from that attempt's saved `catalog_json`, not the current question head. Newer questions already contain exact book anchors. `sources/personal_courses/question-review-anchors.json` adds reviewed supplemental locators for the 52 older questions without changing their question objects or database versions. An override is used only when both the prompt and original source references match exactly, including mixed-review `source_question_id`. It also narrows older all-topic video references to the relevant video.

There are 256 current questions, 257 video references and 260 exact book references. The orientation question about Waypoint checklist semantics links related exam-readiness guidance and explicitly identifies that limitation; the book does not document application behavior. Video links select a real lesson, not an invented synchronized timestamp.

The private endpoint `GET /api/network-course/review/{attempt}/questions/{question}/readings/{index}` requires a completed saved attempt and an included question. It resolves only that question's source mapping, checks the selected videos against the admitted course, and reuses the pinned original EPUB hash/member/heading/title checks and sanitized range renderer. Publisher quiz blocks and unrelated next sections stay excluded. Missing, stale or invalid review context fails closed without a normal-course reading/player substituted as the requested source. Full-book browsing remains in Library.

Active checks expose no source metadata or answers. No question catalog, bank head, score, assessment time, workspace epoch, source import, public summary, or learner-history row is rewritten. Source GETs create no evidence and do not start timers. Existing watch/focus/assessment controls retain their explicit-action contracts.

## Deployment and recovery

No schema migration or source admission is required. Back up both SQLite stores through supported scripts, rehearse on disposable copies, render every locator against the real book, and verify private/public boundaries. Synthetic failed answers and completed checks must stay on QA copies. Build a new immutable release from the scoped commit and replace the full generated `frontend/dist`; the repository contains an older tracked dist and must not be shipped without rebuilding. Service worker shell revision is 12.

Code rollback restores the preceding four runtime pins and restarts the units; no database restore is required or appropriate. Preserve all genuine learning done after deployment. Never restore retired pre-reset material to undo this interface.

Contextual AI chat is a separate proposed feature described in `LESSON-CHAT-DESIGN.md`; these review links do not enable inference or save chat messages.
