import base64
import copy
import hashlib
import json
import sqlite3
import struct
import unittest
import uuid
import zlib
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from lib import db, skillbuilder_companion as companion, study_activity, study_visits, transcript_notebook, network_course
from lib.api_logic import ApiError


def png(width=2, height=2, pixels=None):
    def chunk(kind, content):
        return struct.pack('>I', len(content))+kind+content+struct.pack('>I', zlib.crc32(kind+content)&0xffffffff)
    pixels = pixels if pixels is not None else (b'\x00'+b'\xff\x00\x00\xff'*width)*height
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))+chunk(b'IDAT', zlib.compress(pixels))+chunk(b'IEND', b'')


class CompanionTests(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(':memory:'); db.init_db(self.c)
        self.c.execute("INSERT INTO learning_workspace VALUES(1,'cloud-practitioner','epoch','2026-11-01T00:00:00Z')"); self.c.commit()
        self.base = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
        self.fixed = patch.object(companion, 'now', return_value=self.base+timedelta(hours=1)); self.fixed.start(); self.addCleanup(self.fixed.stop)
        self.device, self.visit, self.clock = [str(uuid.uuid4()) for _ in range(3)]

    def tearDown(self):
        self.c.close()

    def event(self, seq, sec, reason=None, **overrides):
        value = {'id': str(uuid.uuid4()), 'device_id': self.device, 'visit_id': self.visit, 'clock_id': self.clock, 'sequence': seq, 'recorded_at': (self.base+timedelta(seconds=sec)).isoformat(), 'mono_ms': sec*1000, 'source': {'url': 'https://skillbuilder.aws/renderer/?actor=PRIVATE_TOKEN', 'title': 'PRIVATE LESSON TITLE'}, 'mode': 'video', 'reason': reason or ('start' if seq == 0 else 'sample'), 'playing': True, 'eligible': True, 'position': sec, 'rate': 1}
        value.update(overrides)
        return value

    def send(self, events, epoch='epoch'):
        return companion.ingest(self.c, {'workspaceEpoch': epoch, 'events': events})

    def assert_error(self, code, operation):
        with self.assertRaises(ApiError) as raised:
            operation()
        self.assertEqual(raised.exception.status, code)

    def body(self, event, blob=None):
        image = blob or png()
        return {'workspaceEpoch': 'epoch', 'id': str(uuid.uuid4()), 'visit_id': event['visit_id'], 'event_id': event['id'], 'sha256': hashlib.sha256(image).hexdigest(), 'png_base64': base64.b64encode(image).decode(), 'captured_at': event['recorded_at']}

    def test_immutable_retries_reorder_offline_and_canonical_source(self):
        events = [self.event(i, i*5) for i in range(4)]
        self.send([events[0], events[2], events[3]]); self.assertEqual(study_activity.summary(self.c)['companionSeconds'], 5)
        self.send([events[1]]); self.assertEqual(study_activity.summary(self.c)['studySeconds'], 15)
        self.send(events); self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0], 4)
        self.assertEqual(study_activity.summary(self.c)['studySeconds'], 15)
        stored = self.c.execute('SELECT payload_json FROM companion_events LIMIT 1').fetchone()[0]
        self.assertNotIn('PRIVATE_TOKEN', stored)
        self.assertEqual(json.loads(stored)['source']['url'], 'https://skillbuilder.aws/renderer/')
        bad = copy.deepcopy(events[1]); bad['position'] = 2
        before = self.c.total_changes
        self.assert_error(409, lambda: self.send([bad])); self.assertEqual(self.c.total_changes, before)

    def test_entire_batch_conflict_rolls_back_new_events_and_visit(self):
        first = self.event(0, 0); self.send([first])
        new = self.event(1, 5); conflict = {**first, 'position': 4}
        self.assert_error(409, lambda: self.send([new, conflict]))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0], 1)
        duplicate_sequence = {**first, 'id': str(uuid.uuid4())}
        self.assert_error(409, lambda: self.send([duplicate_sequence]))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0], 1)

    def test_wrong_or_missing_epoch_never_acknowledges_or_records(self):
        event = self.event(0, 0)
        for epoch in ('old', None):
            self.assert_error(409, lambda: self.send([event], epoch))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0], 0)
        event['recorded_at'] = '2026-10-01T00:00:00Z'
        self.assert_error(409, lambda: self.send([event]))

    def test_url_admission_allows_only_actual_skillbuilder_views_and_strips_tokens(self):
        valid = ['https://skillbuilder.aws/learn/course/123?token=private', 'https://skillbuilder.aws/learning-plan/abc?token=private', 'https://skillbuilder.aws/cds/12345678-1234-1234-1234-123456789abc/index.html#/lessons/opaque_safe-ID']
        for url in valid:
            self.assertNotIn('?', companion._source({'url': url, 'title': 'lesson'})['url'])
        self.assertTrue(companion._source({'url': valid[-1], 'title': 'lesson'})['url'].endswith('#/lessons/opaque_safe-ID'))
        invalid = ['https://auth.skillbuilder.aws/login', 'https://skillbuilder.aws/parseAuth?token=private', 'https://skillbuilder.aws.evil.test/learn/a', 'https://evil.test/learn/a', 'http://skillbuilder.aws/learn/a', 'https://user:pass@skillbuilder.aws/learn/a', 'https://skillbuilder.aws:444/learn/a', 'https://skillbuilder.aws/login']
        for url in invalid:
            with self.subTest(url=url):
                self.assert_error(400, lambda: companion._source({'url': url, 'title': 'lesson'}))

    def test_clock_source_and_sequence_identity_are_frozen_and_order_checked(self):
        first = self.event(0, 0); self.send([first])
        for changes in ({'clock_id': str(uuid.uuid4())}, {'device_id': str(uuid.uuid4())}, {'source': {'url': 'https://skillbuilder.aws/learn/other', 'title': 'other'}}, {'mono_ms': 20000}, {'recorded_at': '2026-11-30T18:00:05'}):
            bad = self.event(1, 5, **changes)
            self.assert_error(400 if 'recorded_at' in changes else 409, lambda: self.send([bad]))
        self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0], 1)
        future = self.event(1, 5, recorded_at='2027-01-01T00:00:00Z')
        self.assert_error(400, lambda: self.send([future]))
        nan = self.event(1, 5, position=float('nan'))
        self.assert_error(400, lambda: self.send([nan]))

    def test_playback_progress_rates_pauses_buffering_seek_and_gap_bound(self):
        events = [self.event(0, 0), self.event(1, 5), self.event(2, 10, 'buffering', playing=False, eligible=False), self.event(3, 15), self.event(4, 20), self.event(5, 25, 'seek', playing=False, position=300), self.event(6, 30, position=300), self.event(7, 35, position=305), self.event(8, 55, position=325), self.event(9, 60, 'pause', playing=False, position=330)]
        self.send(events)
        self.assertEqual(study_activity.summary(self.c)['companionSeconds'], 25)
        self.assert_error(409, lambda: self.send([self.event(10, 65)]))
        # Paused observation never gains a tail and a replay never changes totals.
        self.send(events); self.assertEqual(study_activity.summary(self.c)['studySeconds'], 25)

    def test_equal_timestamp_bounded_crash_close_adds_no_tail(self):
        first, sample = self.event(0, 0), self.event(1, 5)
        close = self.event(2, 5, 'pagehide', playing=False, eligible=False)
        self.send([first, sample, close]); self.assertEqual(study_activity.summary(self.c)['studySeconds'], 5)
        overview = companion.overview(self.c); self.assertFalse(overview['visits'][0]['ongoing']); self.assertEqual(overview['visits'][0]['end_reason'], 'pagehide')

    def test_reading_is_explicit_inferred_and_no_video_or_mastery_claim(self):
        self.send([self.event(i, i*5, mode='reading', position=None, playing=False) for i in range(3)])
        visit = companion.overview(self.c)['visits'][0]
        self.assertEqual(visit['reading_seconds'], 10); self.assertEqual(visit['video_seconds'], 0); self.assertTrue(visit['inferred_reading'])
        card = transcript_notebook.shared_timeline(self.c)['updates'][0]
        self.assertEqual(card['completed_lessons'], 0); self.assertEqual(card['understanding'], 'not_assessed'); self.assertIn('inferred', card['observation_note']); self.assertNotIn('Network+',card['topics']);self.assertEqual(card['visit']['evidence'],'browser_companion_observation')
        serialized = json.dumps(card)
        for private in ('PRIVATE LESSON', 'PRIVATE_TOKEN', 'renderer', self.device, self.visit):
            self.assertNotIn(private, serialized)

    def test_pause_return_visits_and_missing_gap_split_public_cards(self):
        self.send([self.event(0, 0), self.event(1, 5), self.event(2, 10, 'pause', playing=False)])
        self.visit, self.clock = str(uuid.uuid4()), str(uuid.uuid4())
        self.send([self.event(0, 3600), self.event(1, 3605), self.event(2, 3610, 'finish', playing=False)])
        cards = transcript_notebook.shared_timeline(self.c)['updates']
        self.assertEqual([c['active_duration_seconds'] for c in cards], [10, 10])
        self.assertTrue(all(study_activity.ts(c['visit']['ended_at'])-study_activity.ts(c['visit']['started_at']) <= 10 for c in cards))
        self.assertEqual(study_activity.summary(self.c)['studySeconds'], 20)

    def test_overlap_with_existing_focus_and_watch_counts_once_and_keeps_raw_rows(self):
        self.c.execute('INSERT INTO network_course_imports VALUES(?,?,?,?,?)', (network_course.IMPORT_ID, 'fixture', network_course.CATALOG.read_text(), 87, 'fixture'))
        unit = json.loads(network_course.CATALOG.read_text())['units'][1]
        self.c.execute("INSERT INTO network_course_sessions(id,unit_id,status,revision,active_seconds,last_seen_at,started_at,finished_at) VALUES('original',?,'finished',3,20,?,?,?)", (unit['id'], self.base.isoformat(), self.base.isoformat(), self.base.isoformat()))
        for revision, sec, action in [(1, 0, 'start'), (2, 10, 'heartbeat'), (3, 20, 'finish')]:
            self.c.execute('INSERT INTO network_course_session_events(session_id,revision,action,payload_json,created_at) VALUES(?,?,?,?,?)', ('original', revision, action, '{}', (self.base+timedelta(seconds=sec)).isoformat()))
        self.c.commit(); original = [tuple(r) for r in self.c.execute('SELECT * FROM network_course_sessions')]
        before_cards = study_visits.project(self.c)['updates']; self.assertEqual(before_cards, study_visits.project(self.c)['updates'])
        self.send([self.event(0, 5), self.event(1, 10), self.event(2, 15, 'finish', playing=False)])
        summary = study_activity.summary(self.c); self.assertEqual(summary['studySeconds'], 20); self.assertEqual(summary['companionSeconds'], 10); self.assertEqual(summary['overlapSeconds'], 10)
        cards = study_visits.project(self.c)['updates']; self.assertEqual(len(cards), 1); self.assertEqual(cards[0]['active_duration_seconds'], 20)
        self.assertEqual([tuple(r) for r in self.c.execute('SELECT * FROM network_course_sessions')], original)
        self.assertEqual(self.c.execute('SELECT count(*) FROM study_sessions').fetchone()[0], 0)

    def test_png_capture_idempotency_private_review_and_original_bytes(self):
        event = self.event(0, 0, playing=False); self.send([event]); body = self.body(event)
        saved = companion.save_capture(self.c, body)['capture']; self.assertEqual(saved['status'], 'pending'); self.assertEqual(saved['revision'], 0)
        self.assertEqual(companion.save_capture(self.c, body)['capture'], saved)
        self.assertEqual(companion.image(self.c, saved['id']), png())
        kept = companion.review_capture(self.c, saved['id'], {'workspaceEpoch': 'epoch', 'expected_revision': 0, 'status': 'kept'})['capture']; self.assertEqual(kept['revision'], 1)
        self.assertEqual(companion.review_capture(self.c, saved['id'], {'workspaceEpoch': 'epoch', 'expected_revision': 0, 'status': 'kept'})['capture'], kept)
        self.assert_error(409, lambda: companion.review_capture(self.c, saved['id'], {'workspaceEpoch': 'epoch', 'expected_revision': 0, 'status': 'dismissed'}))
        self.assertEqual(companion.overview(self.c, 'pending')['captures'], []); self.assertEqual(companion.overview(self.c, 'kept')['capture_counts']['kept'], 1)
        self.assertEqual(transcript_notebook.shared_timeline(self.c)['updates'], [])
        self.assert_error(404, lambda: transcript_notebook.shared_media(self.c, saved['id']))
        self.assertEqual(companion.image(self.c, saved['id']), png())

    def test_capture_requires_source_epoch_hash_size_and_contemporaneous_event(self):
        event = self.event(0, 0); body = self.body(event)
        self.assert_error(404, lambda: companion.save_capture(self.c, body)); self.send([event])
        for changes, status in [({'workspaceEpoch': 'old'}, 409), ({'sha256': '0'*64}, 400), ({'png_base64': '!'}, 400), ({'captured_at': (self.base+timedelta(minutes=2)).isoformat()}, 400), ({'visit_id': str(uuid.uuid4())}, 404)]:
            self.assert_error(status, lambda: companion.save_capture(self.c, {**body, **changes}))
        saved = companion.save_capture(self.c, body)['capture']
        self.assert_error(409, lambda: companion.save_capture(self.c, {**body, 'captured_at': (self.base+timedelta(seconds=1)).isoformat()}))
        self.c.execute("UPDATE learning_workspace SET epoch='new'"); self.c.commit()
        self.assertEqual(companion.overview(self.c)['captures'], [])
        self.assert_error(404, lambda: companion.image(self.c, saved['id']))

    def test_png_parser_rejects_crc_dimensions_trailing_truncation_and_inflation_bomb(self):
        self.assertEqual(companion._png(png()), (2, 2))
        broken = bytearray(png()); broken[-1] ^= 1
        for blob in (bytes(broken), png()+b'extra', png()[:-2], png(2561, 1), png(1, 1441), png(1, 1, b'\x00'*1000000), b'notpng'):
            self.assert_error(400, lambda: companion._png(blob))
        self.assert_error(413, lambda: companion._png(b'x'*700001))

    def test_gap_splits_private_and_public_visits_without_inventing_return_time(self):
        self.send([self.event(0,0),self.event(1,5),self.event(2,3600),self.event(3,3605,'finish',playing=False)])
        visits=companion.overview(self.c)['visits'];self.assertEqual(len(visits),2);self.assertEqual([v['active_seconds'] for v in visits],[5,5]);self.assertEqual(visits[1]['end_reason'],'heartbeat_gap')
        cards=transcript_notebook.shared_timeline(self.c)['updates'];self.assertEqual([c['active_duration_seconds'] for c in cards],[5,5]);self.assertTrue(all(study_activity.ts(c['visit']['ended_at'])-study_activity.ts(c['visit']['started_at'])==5 for c in cards))

    def test_hidden_terminal_credits_only_observed_prior_playback_and_no_background_tail(self):
        self.send([self.event(0,0),self.event(1,5,'hidden',playing=False,eligible=False)])
        self.assertEqual(study_activity.summary(self.c)['studySeconds'],5)
        self.assert_error(409,lambda:self.send([self.event(2,10)]))
        self.assertEqual(study_activity.summary(self.c)['studySeconds'],5)

    def test_new_epoch_hides_old_external_projection_but_keeps_immutable_history(self):
        self.send([self.event(0,0),self.event(1,5,'finish',playing=False)])
        before=[tuple(r) for r in self.c.execute('SELECT * FROM companion_events')]
        self.c.execute("UPDATE learning_workspace SET epoch='new'");self.c.commit()
        self.assertEqual(companion.windows(self.c),[]);self.assertEqual(companion.runs(self.c),[]);self.assertEqual(study_activity.summary(self.c)['studySeconds'],0);self.assertEqual(transcript_notebook.shared_timeline(self.c)['updates'],[])
        self.assertEqual([tuple(r) for r in self.c.execute('SELECT * FROM companion_events')],before)

    def test_adjacent_explicit_external_visits_do_not_merge(self):
        self.send([self.event(0,0),self.event(1,5,'pause',playing=False)])
        self.visit,self.clock=str(uuid.uuid4()),str(uuid.uuid4())
        self.send([self.event(0,5),self.event(1,10,'finish',playing=False)])
        cards=transcript_notebook.shared_timeline(self.c)['updates'];self.assertEqual(len(cards),2);self.assertEqual([c['active_duration_seconds'] for c in cards],[5,5]);self.assertEqual(study_activity.summary(self.c)['studySeconds'],10)

    def test_pending_filter_reaches_older_unreviewed_image_beyond_recent_kept(self):
        event=self.event(0,0);self.send([event]);body=self.body(event);companion.save_capture(self.c,body)
        row=self.c.execute('SELECT * FROM companion_captures').fetchone();columns=list(row.keys())
        for index in range(101):
            values=dict(row);values.update(id=str(uuid.uuid4()),status='kept',captured_at=(self.base+timedelta(seconds=index+1)).isoformat())
            self.c.execute('INSERT INTO companion_captures VALUES('+','.join('?' for _ in columns)+')',tuple(values[key] for key in columns))
        self.c.commit();self.assertEqual(len(companion.overview(self.c)['captures']),100)
        filtered=companion.overview(self.c,'pending');self.assertEqual([c['id'] for c in filtered['captures']],[body['id']]);self.assertEqual(filtered['capture_counts'],{'pending':1,'kept':101,'dismissed':0})

    def test_equal_time_observation_and_rate_bounds_never_create_extra_time(self):
        self.send([self.event(0,0,rate=2),self.event(1,0,rate=2),self.event(2,5,position=10,rate=2),self.event(3,10,position=100,rate=2),self.event(4,15,'finish',playing=False,position=110,rate=2)])
        self.assertEqual(study_activity.summary(self.c)['studySeconds'],10)

    def test_overview_never_reads_png_blobs_and_caps_derived_visits(self):
        events=[self.event(index,index*20) for index in range(101)]
        self.send(events[:100]);self.send(events[100:]);companion.save_capture(self.c,self.body(events[0]))
        def deny_png(action,table,column,*unused):
            return sqlite3.SQLITE_DENY if action==sqlite3.SQLITE_READ and table=='companion_captures' and column=='png' else sqlite3.SQLITE_OK
        self.c.set_authorizer(deny_png)
        try:
            overview=companion.overview(self.c);self.assertEqual(len(overview['visits']),100);self.assertEqual(len(overview['captures']),1)
            self.assertEqual(overview['visits'][0]['started_at'],companion._stamp(self.base+timedelta(seconds=2000)))
        finally:self.c.set_authorizer(None)

    def test_gets_are_read_only_and_capture_status_does_not_change_source_hash(self):
        event = self.event(0, 0); self.send([event]); body = self.body(event); companion.save_capture(self.c, body)
        before = self.c.total_changes
        for _ in range(3):
            companion.overview(self.c); companion.image(self.c, body['id']); study_visits.project(self.c); study_activity.summary(self.c)
        self.assertEqual(self.c.total_changes, before)


class CompanionMigrationTests(unittest.TestCase):
    def test_schema31_changes_no_existing_data_and_reinitialization_is_idempotent(self):
        c = db.connect(':memory:'); db.init_db(c)
        for table in ('companion_captures', 'companion_intervals', 'companion_events', 'companion_visits'):
            c.execute('DROP TABLE '+table)
        c.execute("UPDATE schema_meta SET value='30' WHERE key='schema_version'")
        c.execute("INSERT INTO learning_workspace VALUES(1,'cloud-practitioner','frozen-epoch','2026-11-16T00:00:00Z')")
        c.execute("INSERT INTO transcript_imports VALUES('preserved','source-hash','source-time','{}')"); c.commit()
        before = {r[0]: [tuple(row) for row in c.execute('SELECT * FROM "'+r[0]+'"')] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'") if r[0] != 'schema_meta'}
        db.init_db(c); db.init_db(c)
        for table, rows in before.items():
            self.assertEqual([tuple(row) for row in c.execute('SELECT * FROM "'+table+'"')], rows, table)
        self.assertEqual(db.get_schema_version(c), '33'); self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0], 'ok'); self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(), [])
        c.close()


class CompanionHttpTests(unittest.TestCase):
    def setUp(self):
        import test_network_workspace_policy as http_fixtures
        self.helper=http_fixtures.NetworkOnlyHttpTests();self.helper.setUp()
    def tearDown(self):self.helper.tearDown()
    def test_private_routes_csrf_epochs_and_no_store_png(self):
        import app,urllib.request,urllib.error
        status,overview=self.helper.call('/api/companion');self.assertEqual(status,200);self.assertEqual(overview['workspaceEpoch'],'fresh')
        self.assertEqual(self.helper.call('/api/companion/events',{'workspaceEpoch':'old','events':[]})[0],409)
        req=urllib.request.Request(self.helper.base+'/api/companion/events',data=b'{}',headers={'Content-Type':'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
        self.assertEqual(error.exception.code,403)
        c=db.connect(self.helper.path);fixture=CompanionTests();fixture.setUp()
        try:
            event=fixture.event(0,0);body={'workspaceEpoch':'fresh','events':[event]}
            self.assertEqual(self.helper.call('/api/companion/events',body)[0],200)
            capture=fixture.body(event);capture['workspaceEpoch']='fresh';status,result=self.helper.call('/api/companion/captures',capture);self.assertEqual(status,200)
            with urllib.request.urlopen(self.helper.base+'/api/companion/captures/'+result['capture']['id']+'/image') as response:
                self.assertEqual(response.headers['Cache-Control'],'private, no-store');self.assertEqual(response.headers['Content-Type'],'image/png');self.assertEqual(response.read(),png())
            c.execute("UPDATE learning_workspace SET epoch='next'");c.commit()
            self.assertEqual(self.helper.call('/api/companion/captures/'+result['capture']['id']+'/image')[0],404)
        finally:fixture.fixed.stop();fixture.tearDown();c.close()
