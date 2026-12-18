"""Compatibility for immutable, genuine pre-fix AWS observer queues."""
import hashlib,json,unittest
from lib import skillbuilder_companion as companion,study_activity
import test_companion as fixtures

class LegacyAwsStateTests(unittest.TestCase):
 def setUp(self):
  self.f=fixtures.CompanionTests();self.f.setUp();self.c=self.f.c;self.addCleanup(self.f.fixed.stop)
 def tearDown(self):self.f.tearDown()
 def test_legacy_native_playing_seek_and_buffer_states_are_preserved_and_retry_safe(self):
  events=[self.f.event(0,0),self.f.event(1,5),self.f.event(2,10,'seek',playing=True,position=300),self.f.event(3,15,position=300),self.f.event(4,20,position=305),self.f.event(5,25,'buffering',playing=True,position=310),self.f.event(6,30,'buffering',playing=True,position=310),self.f.event(7,35,position=310),self.f.event(8,40,position=315),self.f.event(9,45,'pause',playing=False,position=320)]
  response=self.f.send(events);self.assertEqual(set(response['saved_event_ids']),{e['id'] for e in events})
  rows=[json.loads(r['payload_json']) for r in self.c.execute('SELECT payload_json FROM companion_events ORDER BY sequence')]
  self.assertTrue(rows[2]['playing']);self.assertTrue(rows[5]['playing']);self.assertTrue(rows[6]['playing'])
  self.assertEqual(rows[2]['position'],300);self.assertEqual(rows[2]['reason'],'seek')
  intervals=[(r['start_at']-self.f.base.timestamp(),r['end_at']-self.f.base.timestamp()) for r in self.c.execute('SELECT start_at,end_at FROM companion_intervals ORDER BY start_at')]
  self.assertEqual(intervals,[(0,5),(15,20),(20,25),(35,40),(40,45)])
  self.assertEqual(study_activity.summary(self.c)['studySeconds'],25)
  self.f.send(events);self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0],10);self.assertEqual(study_activity.summary(self.c)['studySeconds'],25)
  altered={**events[2],'playing':False};self.f.assert_error(409,lambda:self.f.send([altered]))
 def test_legacy_buffer_state_never_counts_stall_when_position_does_not_advance(self):
  events=[self.f.event(0,0),self.f.event(1,5,'buffering',playing=True,position=0),self.f.event(2,10,'buffering',playing=True,position=0),self.f.event(3,15,position=0),self.f.event(4,20,'finish',playing=False,position=5)]
  self.f.send(events);self.assertEqual(study_activity.summary(self.c)['studySeconds'],5)
 def test_terminal_true_remains_invalid_and_atomic_for_aws_and_youtube(self):
  for source in ({'url':'https://skillbuilder.aws/renderer/','title':'AWS'}, {'url':'https://www.youtube.com/watch?v=AbCdEf12_-3','title':'YT'}):
   for reason in ('pause','hidden','pagehide','ended','finish'):
    with self.subTest(source=source,reason=reason):
     self.f.assert_error(400,lambda:self.f.send([self.f.event(0,0,source=source),self.f.event(1,5,reason,source=source,playing=True)]))
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0],0)
 def test_youtube_unsupported_true_and_reading_true_remain_strict(self):
  source={'url':'https://www.youtube.com/watch?v=AbCdEf12_-3','title':'YT'}
  for reason in ('seek','buffering'):
   self.f.assert_error(400,lambda:self.f.send([self.f.event(0,0,source=source),self.f.event(1,5,reason,source=source,playing=True)]))
   self.f.assert_error(400,lambda:self.f.send([self.f.event(0,0,mode='reading',position=None,playing=False),self.f.event(1,5,reason,mode='reading',position=None,playing=True)]))
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0],0)
 def test_legacy_compatibility_does_not_weaken_workspace_epoch(self):
  events=[self.f.event(0,0),self.f.event(1,5,'seek',playing=True)]
  self.f.assert_error(409,lambda:self.f.send(events,epoch='stale'))
  self.assertEqual(self.c.execute('SELECT count(*) FROM companion_events').fetchone()[0],0)
