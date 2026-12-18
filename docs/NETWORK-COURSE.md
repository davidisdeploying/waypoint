# Personal Network+ course

The current reading-first interface and appearance controls are documented in [FIELD-GUIDE.md](FIELD-GUIDE.md).

## Guided course revision 2

The current course uses video-specific Watch → Read → Check lessons and exact original EPUB excerpts. Each of25exam topics has10original questions; orientation has6 (256 current question heads total). No exercises or written reflections are required. Original source import and learner history remain intact. Details and recovery: [GUIDED-COURSE.md](GUIDED-COURSE.md).

## Original v1 source import and retained timing contracts

The original source import for the private `/v2/network-plus` course pairs Professor Messer’s 87 N10-009 lessons with the imported Exam
Cram eighth-edition book. Sources: 87 publisher-published, untimed transcripts retrieved November 16,
2026; 26 topic units (orientation + 25 official objectives); 26 explicit book-heading links; 60 selected
private book diagram references; 52 original review questions. The pinned CompTIA document v4.0 hash was
verified from its official URL and matches the existing registry. This is a personal course, not a
published certification compiler pack or certification-readiness claim.

`study-library/sources/personal_courses/network-n10-009.json` is the deployable course catalog; original
questions live under sources/lesson_checks/net-n10-009-*.json. Full transcripts stay outside Git in the
private source artifact set and in schema-v26 network_course_video_sources. Each has URL, video ID,
retrieval time and SHA-256. The supported import_network_course.py --database ... --input-root ...
requires fresh supported online backups of both existing databases and a backup rehearsal. It validates
transcript hashes, original book identity and section references before source import. Duplicate imports
are idempotent and create no progress, timers, attendance, scores or shared achievements.

Private GET network-course returns the saved catalog/progress/current timer, with no creation side effects.
GET network-course/transcripts/{video_id} returns one attributed source transcript. POST
network-course/progress stores bounded notes/checklists with expected_revision. Completing requires all
checks and a reflection; it is self-reported activity, updates the corresponding notebook status and
publishes one bounded topic summary without notes, full transcripts or purchased diagrams. Repeated
completion cannot duplicate credit. The existing personal_course_progress/events tables use an isolated
course ID; Zelda state is unchanged.

POST network-course/sessions explicitly starts a focus timer. POST sessions/{id} accepts heartbeat,
pause, resume and finish with expected_revision. Heartbeats every 15 seconds have a 40-second server cap;
hidden/leaving pages pause; returning requires explicit Resume. This timer measures foreground focused
study, not verified attention or video runtime. Pause for breaks. Network, guided-study and lesson-check
timers cannot run together. Finishing atomically stores exact seconds, floor-whole-minute legacy history
when at least 60 seconds, and a public Journey timing card. Checks use the existing timed assessment
workflow, explanations withheld until Finish, and original questions join filtered random mixed review.
Topic completion, time and scores stay separate; none awards certification mastery or WGU credit.

Schema v26 adds imports, transcript sources, focus sessions and append-only session events. No old table
is deleted. All APIs and original book media remain blocked on the public Journey host. Only bounded
completion/time/score projections become public after the learner acts. No progress is fabricated while
preparing/importing the course. Back up/rehearse, verify hashes and untouched prior tables, run tests/build,
then use immutable runtime pins. Never test learner actions in production; use a disposable backup.

The private video galleries now use timestamped full-frame captures with original attribution and OCR
search. Stable states appear first; short/transition candidates remain available separately. Automated
capture is not an assurance that every animation or unique slide was recovered. No paid notes or paid
download products were acquired. See docs/NETWORK-VIDEO-SLIDES.md for the approved browser acquisition,
Tensor-local source cache, immutable schema-v27 BLOB intake, backups/rehearsal and privacy contract.

## Network-only fresh start

The November 16 explicit reset makes this the only active learning course, retires prior live A+/Cloud Practitioner content and history, and starts completion, practice and time at zero. Source availability and official academic credit remain separate. See [NETWORK-WORKSPACE-RESET.md](NETWORK-WORKSPACE-RESET.md) for preserved resources, epoch fences, supported operation and paired-store recovery. Future intake remains reviewed and Network+ only.
