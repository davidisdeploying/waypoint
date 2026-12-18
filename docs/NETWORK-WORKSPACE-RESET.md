# Network-only learning workspace

Historical reset contract: David explicitly selected Cloud Practitioner again on November 30, 2026. See docs/CLOUD-WORKSPACE.md and docs/CLOUD-PROGRESS-RECOVERY.md for the preserving schema-30 mode and selective recovery. The earlier reset remains historical fact; do not rerun it to change the current certification.

David explicitly requested the November 16, 2026 removal of A+ and Cloud Practitioner live content and learning history, with a fresh start using only the Network+ course prepared that day. This documented reset is an intentional exception to normal history preservation; it does not authorize future unrequested deletion.

The active workspace uses schema 28. `learning_workspace` stores a mode, random reset epoch and UTC reset instant. Today, Study, practice and Library use the Network+ course. Retired planners, guided sessions, compiler jobs, legacy courses and static app entry points are unavailable in this mode. Original source templates remain in version control and offline rollback copies, outside the live learning workspace.

## Retained and reset data

Retain the Network+ certification/exam, Exam Cram original EPUB and 42 sections, 26 topic lessons, 87 source videos and complete published untimed transcripts, 87 hosted playback assets, 2,130 captured frames, and 52 original review questions. Saved materials are availability, not completion. Preserve the official academic evaluation and its awarded courses/CU; college credit is not certification evidence. The existing three future credential goals remain academic planning only.

Remove retired books, lessons, images, questions, compiler artifacts, session/check/retrieval history, shared achievement cards and cached learning summaries. Clear all learner progress, attempts, watch/focus intervals and course event history. Remove embedded old-state snapshots from retained import manifests. Reset both canonical and legacy Waypoint singleton envelopes with increased revisions; preserve the Network+ CAS revision fence. Do not replace the live database with a source export or QA database.

## Supported operation

Run the CLI with both exact database paths to inventory first:

```sh
python3 study-library/scripts/reset_network_workspace.py --help
```

The CLI defaults to a read-only dry run. A confirmed reset requires the explicit `--confirm-network-only-reset` switch and both stores. Take fresh application-supported backups of both SQLite stores first (`scripts/backup.py` and `study-library/scripts/backup.py`); keep them outside the Vault. Rehearse against copies, compare retained-content fingerprints, check SQLite integrity/foreign keys and reinitialize twice to verify retired catalogs do not return. Stop all four application/worker units before applying to production and restarting the validated immutable release. Multi-file SQLite WAL commits are not power-loss atomic; the verified backup pair is required recovery protection.

## Old devices and offline queues

Private GET responses, the CSRF response and asset metadata provide the current workspace epoch. The client binds its first loaded epoch and refuses a later change until a full refresh; obtaining a newer CSRF token cannot upgrade a stale draft. New state, study, progress and assessment mutations must include it. Old clients receive a refresh-required conflict rather than recreating retired state. Playback events carry the epoch individually: missing/old epochs and events predating the reset are acknowledged and discarded without creating device/session/event rows. This deletion is intentional for the requested fresh start; ordinary valid offline events in the current epoch remain retryable and idempotent.

Refresh old browser/PWA tabs after deployment. The service worker retires prior shell caches, but an offline browser cannot be remotely erased. Existing Git history, offline backups and canonical session archives are recovery/history records; this operation does not claim their destruction. Future lesson intake is Network+ only and still requires source validation and genuine learner evidence.

## Verification and recovery

Verify zero completions, attempts and measured time; no retired cards/content/routes; both singleton states agree; all protected Network+ hashes/counts and official evaluation remain intact. Test current-epoch mutations and stale-epoch rejection on disposable databases, without recording fake learner activity in production. Verify private/public privacy boundaries separately.

Prefer a forward fix after a fresh start. If rollback is explicitly needed, stop all four units, restore both exact pre-reset supported backup files together and restore their matching unit pins, then restart and verify integrity. Restoring the old stores intentionally restores the retired history and must not be a casual code rollback. Never restore an older release with the previously corrected public static exposure.
