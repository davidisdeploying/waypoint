import json,unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from lib import db,transcript_checks as checks,transcript_notebook as notebook
from lib.api_logic import ApiError

class LessonCheckTests(unittest.TestCase):
 def setUp(self):
  self.conn=db.connect(':memory:');db.init_db(self.conn)
  self.conn.execute("INSERT INTO transcript_imports VALUES ('i','hash','2026-11-11T01:30:00Z','{}')")
  self.conn.execute('INSERT INTO transcript_lessons VALUES (?,?,?)',('clf-c02-d1-l2','i',json.dumps({'id':'clf-c02-d1-l2','title':'Cloud benefits','transcript':'Source','summary':'Summary','certification':'CLF-C02','domain':'Cloud Concepts','learning_status':'completed_user_report; understanding_not_assessed','objectives_json':'[]','clarifications_json':'[]'})))
  self.conn.commit();self.at=datetime(2026,11,11,1,30,tzinfo=timezone.utc)
  self.clock=patch('lib.transcript_checks.now',side_effect=lambda:self.at);self.clock.start()
 def tearDown(self):self.clock.stop();self.conn.close()
 def mutate(self,attempt,action,**extra):return checks.mutate(self.conn,attempt['id'],dict(action=action,expected_revision=attempt['revision'],**extra))
 def test_get_does_not_start_and_answer_key_is_hidden(self):
  self.assertIsNone(checks.overview(self.conn,'clf-c02-d1-l2')['active'])
  self.assertEqual(self.conn.execute('select count(*) from transcript_checks').fetchone()[0],0)
  a=checks.start(self.conn,'clf-c02-d1-l2')
  self.assertNotIn('correct',a['questions'][0]);self.assertNotIn('explanation',a['questions'][0])
  self.assertEqual(checks.start(self.conn,'clf-c02-d1-l2')['id'],a['id'])
 def test_pause_resume_hidden_tab_horizon_and_stale_revision(self):
  a=checks.start(self.conn,'clf-c02-d1-l2');self.at+=timedelta(seconds=20)
  a=self.mutate(a,'pause');self.assertEqual(a['active_seconds'],20)
  self.at+=timedelta(minutes=20);self.assertEqual(checks.get(self.conn,a['id'])['active_seconds'],20)
  a=self.mutate(a,'resume');self.at+=timedelta(minutes=10)
  stale=checks.get(self.conn,a['id']);self.assertEqual(stale['active_seconds'],60);self.assertFalse(stale['running'])
  a=self.mutate(a,'resume')
  with self.assertRaises(ApiError):self.mutate(dict(a,revision=a['revision']-1),'heartbeat')
 def test_grade_time_and_shared_summary_are_atomic_and_idempotent(self):
  a=checks.start(self.conn,'clf-c02-d1-l2');catalog=checks.load_catalog('clf-c02-d1-l2')
  with self.assertRaises(ApiError):self.mutate(a,'submit')
  for i,q in enumerate(catalog['questions']):
   self.at+=timedelta(seconds=10)
   a=self.mutate(a,'answer',question_id=q['id'],choice=(q['correct']+1)%4 if i==0 else q['correct'])
  a=self.mutate(a,'submit');self.assertEqual(a['result']['correct'],7);self.assertEqual(a['active_seconds'],80)
  self.assertEqual(self.mutate(a,'submit')['result']['correct'],7)
  self.assertEqual(self.conn.execute('select count(*) from study_sessions').fetchone()[0],1)
  self.assertEqual(self.conn.execute('select duration_minutes from study_sessions').fetchone()[0],1)
  self.assertEqual(self.conn.execute('select count(*) from objective_mastery').fetchone()[0],0)
  public=notebook.shared_timeline(self.conn)['updates'][0]
  self.assertEqual(public['assessment']['correct'],7)
  self.assertEqual(public['timing']['tracked']['active_seconds'],80)
  self.assertNotIn('answers',public);self.assertNotIn('feedback',public)
  self.assertEqual(self.conn.execute('select count(*) from shared_learning_updates').fetchone()[0],1)
  self.assertEqual(notebook.overview(self.conn)['check_count'],1)
 def test_invalid_answer_rolls_back_without_learner_evidence(self):
  a=checks.start(self.conn,'clf-c02-d1-l2')
  for body in [dict(question_id='unknown',choice=0),dict(question_id='vertical',choice=99),dict(question_id='vertical',choice=True)]:
   with self.assertRaises(ApiError):self.mutate(a,'answer',**body)
  self.assertEqual(checks.get(self.conn,a['id'])['answers'],{})
  self.assertEqual(self.conn.execute('select count(*) from study_sessions').fetchone()[0],0)
  self.assertEqual(self.conn.execute('select count(*) from shared_learning_updates').fetchone()[0],0)
