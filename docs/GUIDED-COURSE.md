# Guided Network+ course revision 2

The personal course joins each of its87videos to specific original Exam Cram passages. Course topics remain the25official objective groups plus orientation. `guided-a.json` and `guided-b.json` contain reviewed concept bridges, key ideas and exact EPUB member/heading locators in the original video order. They contain no purchased book text or invented synchronized video timestamps.

## Learning flow

Each topic offers a selected paired lesson with Watch, Read and Check stages. Watch mounts only that real video player and keeps its transcript/frame gallery optional. Read requests only the mapped excerpt(s) for that video; excerpt navigation cannot browse unrelated book sections. Multi-video topics continue through the next paired lesson before the primary flow leads to the whole-topic check. The topic check remains available for review at any time and clearly covers the whole topic. The complete book remains in Library.

The course no longer renders practical exercises, writing prompts or margin-note fields. Existing private drafts are retained. Completing a topic requires the explicit self-reported material-review flags (video indices0..N-1 and reading flagN), with no reflection/practical requirement. Legacy extra checklist indices remain valid and historical data is not rewritten. Opening a stage, excerpt or player does not mark work complete or start a timer.

## Exact private reading

`GET /api/network-course/units/{unit}/steps/{videoId}/readings/{index}` resolves only a locator from the reviewed map. It checks that the video belongs to the topic, the index exists, the stable section belongs to the pinned original EPUB/member, and the real heading ID/title match. The EPUB hash is verified through the existing reader. Sanitization and private original-image routes are reused. The range ends at the next heading of equal/higher level or before a publisher Cram Quiz/Saver block. Missing mappings or source identity fail closed; no whole-book/whole-chapter/Markdown fallback is used. Larger but relevant real headings are retained when the source supplies no finer heading; duplicate nested ranges are excluded within a paired lesson.

These are reading matches, not synchronized video chapters or exhaustive coverage guarantees. The public Journey gateway does not allow this new private endpoint. No public projection/Access/credential policy changes occur.

## Database and questions

Startup idempotently admits the reviewed map as `network-course-guided-20261116-v2` in the existing `network_course_imports` table, including a content hash, source import ID and original EPUB hash. The original v1 import row/catalog hash and87published transcripts remain unchanged. A changed map requires a new immutable revision; concurrent same-hash admission is idempotent. This adds data, not a schema migration.

The26existing question catalogs advance to version2. Their original q1/q2 objects are unchanged;204new original questions produce256current heads (6orientation +25×10). The existing question-bank admission preserves prior versions and updates heads. New questions retain objective/video/book source references and explanations. Existing active/completed checks keep their saved catalog snapshot, answers, times and scores; a previous two-question score is not recalculated against the new set. New checks use the larger catalog; random mixed review draws from the current database heads.

## Measurement and recovery

The existing explicit focus clock, bounded15second heartbeats/40second stale cap, hidden/unmount pause, watch queue, workspace epoch and CAS checks remain. A timer begun in another topic identifies that earlier topic; the redesign never reassigns its time. Checklist save/review navigation retains old notes and pauses the timer before assessment. Completion, measured activity, check scores, certification status and official credit stay separate.

Rehearse startup and exact reading against disposable supported-backup copies before deploying. Expected database changes are only appended mapping/question versions and question heads. Genuine history, original sources, book/media, degree state and epochs must remain unchanged except any actual concurrent user actions. Build into a new immutable overlay, preserve both supported backups and prior pins, and verify live private/public canaries. Code rollback to Field Guide1d2efee needs no data restore; keep the newly admitted bank versions/mapping record and all later genuine activity. Never restore retired pre-reset content to revert this interface.


## Contextual private tutor

The selected video/exact excerpt and completed-question review can open a saved contextual OpenAI tutor. Source-bound chats, private Q&A/search, API usage, retries and measurement boundaries are documented in [LESSON-TUTOR.md](LESSON-TUTOR.md). This adds no automatic lesson completion or assessment credit.
