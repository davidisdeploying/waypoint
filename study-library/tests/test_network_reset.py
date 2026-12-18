"""Reset contracts plus optional integration against caller-supplied OFFLINE backups.

Set NETWORK_RESET_TEST_STUDY_BACKUP and NETWORK_RESET_TEST_LEGACY_BACKUP to supported
backup files. Tests copy them to temporary storage and never open a live DB for writes.
"""
import copy
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from lib import db, network_reset, lesson_review_bank

EXPECTED_NETWORK_QUESTIONS = sum(len(json.loads(p.read_text())['questions']) for p in lesson_review_bank.CATALOGS.glob('net-n10-009-*.json'))


class NetworkResetStateTests(unittest.TestCase):
    def test_planning_cleanup_preserves_official_awards_and_future_priorities(self):
        state = {'meta': {'name': 'Fixture', 'startDate': '2026-08-14', 'wguStartDate': ''},
                 'certs': [{'id': k, 'status': 'paused', 'started': '2026-11-10'} for k in ('aws-clf-c02', *network_reset.PLANNED_IDS)],
                 'courses': [{'code': 'D282', 'name': 'Cloud Foundations', 'status': 'done', 'cu': 3}],
                 'log': [{'id': 'old'}], 'studySummary': {'certification_id': 'aplus'}, 'obsoleteRootNote': 'A+ (Core 1 and Core 2) study',
                 'degreePlan': {'awardedCu': 51, 'evaluation': {'awardedCu': 51, 'studentField': None},
                    'certifications': [{'id': 'aws-clf-c02'}, {'id': 'netplus'}, {'id': 'aws-aif-c01'}],
                    'certificationStudyPlan': {'priorityOrder': list(network_reset.PLANNED_IDS),
                        'cloudPractitionerDecision': 'Cloud Practitioner is paused', 'pausedCredentialIds': ['aws-clf-c02']}}}
        frozen = copy.deepcopy(state); config = {'mode': 'network-only', 'epoch': 'fixture', 'resetAt': '2026-11-17T00:00:00Z'}
        new = network_reset._clean_state(state, config, '2026-11-16')
        self.assertEqual(state, frozen)
        self.assertEqual(new['courses'], frozen['courses'])
        self.assertEqual(new['degreePlan']['evaluation'], frozen['degreePlan']['evaluation'])
        self.assertEqual([c['id'] for c in new['certs']], list(network_reset.PLANNED_IDS))
        self.assertNotIn('aws-clf-c02', json.dumps(new))
        self.assertNotIn('Cloud Practitioner', json.dumps(new))
        self.assertEqual(new['meta']['startDate'], '2026-11-16')
        self.assertEqual(new['degreePlan']['studyPlan']['hoursPerWeek'], 5)
        self.assertEqual(new['degreePlan']['studyPlan']['minutesPerStudyDay'], 60)
        self.assertIsNone(new['studySummary'])


@unittest.skipUnless(os.environ.get('NETWORK_RESET_TEST_STUDY_BACKUP') and os.environ.get('NETWORK_RESET_TEST_LEGACY_BACKUP'),
                     'Offline supported-backup fixtures must be explicitly supplied')
class NetworkResetBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='waypoint-network-reset-')
        self.root = Path(self.tmp.name); self.study = self.root / 'study.db'; self.legacy = self.root / 'legacy.db'
        for key, target in [('NETWORK_RESET_TEST_STUDY_BACKUP', self.study), ('NETWORK_RESET_TEST_LEGACY_BACKUP', self.legacy)]:
            source = Path(os.environ[key]).resolve()
            self.assertTrue(source.is_file()); self.assertNotIn('/active/', str(source))
            shutil.copyfile(source, target)
        self.c = db.connect(self.study)

    def tearDown(self):
        self.c.close(); self.tmp.cleanup()

    def legacy_row(self):
        c = sqlite3.connect(self.legacy)
        try:
            return c.execute('SELECT revision,state_json FROM waypoint_state WHERE singleton_id=1').fetchone()
        finally:
            c.close()

    def test_inventory_is_default_and_changes_neither_store(self):
        before = network_reset._table_counts(self.c); legacy = self.legacy_row(); revision = self.c.execute('SELECT revision FROM waypoint_state').fetchone()[0]
        result = network_reset.reset_workspace(self.c, self.legacy)
        self.assertEqual(result['status'], 'dry_run'); self.assertFalse(result['databaseMutated'])
        self.assertEqual(before, network_reset._table_counts(self.c)); self.assertEqual(legacy, self.legacy_row())
        self.assertEqual(revision, self.c.execute('SELECT revision FROM waypoint_state').fetchone()[0])
        self.assertEqual(result['protectedSourceFingerprints']['network_video_frames']['rows'], 2130)

    def test_confirmed_reset_preserves_resources_and_does_not_reseed_old_lessons(self):
        db.init_db(self.c)
        self.c.execute('INSERT INTO personal_course_progress VALUES (?,?,?,?)',
                       (network_reset.COURSE_ID, 7, json.dumps({'cursor': '1.1', 'completed': [], 'drafts': {'1.1': 'old note'}, 'checklists': {}}), 'fixture'))
        self.c.commit()
        before = network_reset._protected(self.c)
        result = network_reset.reset_workspace(self.c, self.legacy, confirmed=True, study_date='2026-11-16')
        self.assertEqual(result['status'], 'applied'); self.assertEqual(result['networkProgressRevision'], 8)
        self.assertEqual(before, network_reset._protected(self.c))
        for table in ('study_sessions', 'transcript_checks', 'transcript_check_events', 'shared_learning_updates',
                      'transcript_media', 'education_plan_history', 'question_bank', 'diagnostic_scopes',
                      'certification_packs', 'certification_pack_builds', 'network_watch_events', 'personal_course_events'):
            self.assertEqual(self.c.execute('SELECT count(*) FROM '+table).fetchone()[0], 0, table)
        self.assertEqual(self.c.execute('SELECT count(*) FROM books').fetchone()[0], 1)
        self.assertEqual(self.c.execute('SELECT count(*) FROM sections').fetchone()[0], 42)
        self.assertEqual(self.c.execute('SELECT count(*) FROM sections_fts').fetchone()[0], 42)
        self.assertEqual(self.c.execute('SELECT count(*) FROM transcript_lessons').fetchone()[0], 26)
        self.assertEqual(self.c.execute('SELECT count(*) FROM lesson_review_heads').fetchone()[0], EXPECTED_NETWORK_QUESTIONS)
        self.assertEqual(self.c.execute('SELECT count(*) FROM education_evaluations').fetchone()[0], 1)
        manifest = json.loads(self.c.execute('SELECT manifest_json FROM transcript_imports').fetchone()[0])
        self.assertNotIn('original_waypoint_state', manifest)
        state = self.c.execute('SELECT revision,state_json FROM waypoint_state').fetchone()
        self.assertEqual(tuple(state), self.legacy_row()); self.assertNotIn('Cloud Practitioner', state['state_json'])
        self.assertEqual(json.loads(state['state_json'])['meta']['startDate'], '2026-11-16')
        db.init_db(self.c); db.init_db(self.c)
        self.assertEqual(self.c.execute('SELECT count(*) FROM lesson_review_heads').fetchone()[0], EXPECTED_NETWORK_QUESTIONS)
        self.assertEqual(self.c.execute('SELECT count(*) FROM transcript_lessons').fetchone()[0], 26)
        self.assertFalse(self.c.execute('PRAGMA foreign_key_check').fetchall())
        self.assertEqual(self.c.execute('PRAGMA quick_check').fetchone()[0], 'ok')

    def test_foreign_key_failure_rolls_back_both_stores(self):
        db.init_db(self.c)
        self.c.execute('CREATE TABLE fixture_reset_guard(book_id INTEGER REFERENCES books(id) ON DELETE RESTRICT)')
        self.c.execute('INSERT INTO fixture_reset_guard VALUES (1)'); self.c.commit()
        before = network_reset._table_counts(self.c); legacy = self.legacy_row(); canonical = tuple(self.c.execute('SELECT revision,state_json FROM waypoint_state').fetchone())
        with self.assertRaises(sqlite3.IntegrityError):
            network_reset.reset_workspace(self.c, self.legacy, confirmed=True, study_date='2026-11-16')
        self.assertEqual(before, network_reset._table_counts(self.c)); self.assertEqual(legacy, self.legacy_row())
        self.assertEqual(canonical, tuple(self.c.execute('SELECT revision,state_json FROM waypoint_state').fetchone()))

    def test_legacy_write_failure_rolls_back_already_updated_canonical_state(self):
        db.init_db(self.c)
        legacy = sqlite3.connect(self.legacy)
        legacy.execute("CREATE TRIGGER fixture_fail_legacy BEFORE UPDATE ON waypoint_state BEGIN SELECT RAISE(ABORT, 'fixture legacy write failure'); END")
        legacy.commit(); legacy.close()
        before = network_reset._table_counts(self.c); old_legacy = self.legacy_row()
        canonical = tuple(self.c.execute('SELECT revision,state_json FROM waypoint_state').fetchone())
        with self.assertRaises(sqlite3.IntegrityError):
            network_reset.reset_workspace(self.c, self.legacy, confirmed=True, study_date='2026-11-16')
        self.assertEqual(before, network_reset._table_counts(self.c))
        self.assertEqual(canonical, tuple(self.c.execute('SELECT revision,state_json FROM waypoint_state').fetchone()))
        self.assertEqual(old_legacy, self.legacy_row())
