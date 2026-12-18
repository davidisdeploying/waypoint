import json,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from lib import db,lesson_review_bank as bank,transcript_checks as checks,transcript_notebook as notebook
from lib.api_logic import ApiError

class ReviewBankTests(unittest.TestCase):
 def setUp(self):
  self.c=db.connect(':memory:');db.init_db(self.c)
  self.c.execute("INSERT INTO transcript_imports VALUES ('i','hash','2026-11-11T01:30:00Z','{}')")
  for lid in ['clf-c02-d1-l1','clf-c02-d1-l2']:
   self.c.execute('INSERT INTO transcript_lessons VALUES (?,?,?)',(lid,'i',json.dumps({'id':lid,'title':lid,'certification':'CLF-C02','transcript':'Source','summary':'Summary','learning_status':'completed_user_report; understanding_not_assessed'})))
  self.c.commit();bank.sync_catalogs(self.c)
 def tearDown(self):self.c.close()
 def test_bank_persists_without_attempts_and_retries_do_not_duplicate(self):
  bank.sync_catalogs(self.c);self.assertEqual(bank.describe(self.c)['question_count'],11)
  self.assertEqual(self.c.execute('select count(*) from lesson_review_questions').fetchone()[0],11)
  self.assertEqual(self.c.execute('select count(*) from transcript_checks').fetchone()[0],0)
  before=self.c.total_changes;checks.review_overview(self.c);self.assertEqual(self.c.total_changes,before)
 def test_random_draw_is_distinct_scoped_and_shuffle_keeps_correct_answer(self):
  with patch.object(bank.secrets.SystemRandom,'sample',side_effect=lambda seq,k:list(reversed(seq))[:k]) as sample:
   catalog=bank.draw(self.c,20,'clf-c02-d1-l2','CLF-C02');sample.assert_called_once()
  self.assertEqual(len(catalog['questions']),8);self.assertEqual(len({q['id'] for q in catalog['questions']}),8)
  for q in catalog['questions']:
   saved=json.loads(self.c.execute('select payload_json from lesson_review_questions where bank_id=?',(q['bank_id'],)).fetchone()[0])
   self.assertEqual(q['options'][q['correct']],saved['options'][saved['correct']])
   self.assertEqual(q['lesson_id'],'clf-c02-d1-l2')
  for count in [0,21,True,'5']:
   with self.assertRaises(ApiError):bank.draw(self.c,count)
  with self.assertRaises(ApiError):bank.draw(self.c,5,certification='AIF-C01')
 def test_random_review_uses_frozen_questions_and_existing_timer_history(self):
  a=checks.start_review(self.c,{'count':20});self.assertEqual(len(a['questions']),11);self.assertEqual(a['mode'],'mixed')
  self.assertNotIn('correct',a['questions'][0]);self.assertTrue(a['questions'][0]['lesson_title'])
  self.assertEqual(checks.start_review(self.c,{'count':3})['id'],a['id'])
  self.assertIsNone(checks.overview(self.c,'clf-c02-d1-l1')['active'])
  catalog=json.loads(self.c.execute('select catalog_json from transcript_checks where id=?',(a['id'],)).fetchone()[0])
  for q in catalog['questions']:
   a=checks.mutate(self.c,a['id'],{'action':'answer','expected_revision':a['revision'],'question_id':q['id'],'choice':q['correct']})
  a=checks.mutate(self.c,a['id'],{'action':'submit','expected_revision':a['revision']});self.assertEqual(a['result']['correct'],11)
  public=notebook.shared_timeline(self.c)['updates'][0]
  self.assertEqual(public['activity_type'],'mixed_review');self.assertEqual(len(public['lesson_titles']),2)
  self.assertIsNotNone(public['timing']['tracked']);self.assertNotIn('answers',public)
  checks.mutate(self.c,a['id'],{'action':'submit','expected_revision':1})
  self.assertEqual(self.c.execute('select count(*) from shared_learning_updates').fetchone()[0],1)
  self.assertEqual(self.c.execute('select count(*) from objective_mastery').fetchone()[0],0)
 def test_question_changes_keep_old_versions_and_prior_attempt_catalog(self):
  a=checks.start_review(self.c,{'count':20});frozen=self.c.execute('select catalog_json from transcript_checks').fetchone()[0]
  with tempfile.TemporaryDirectory() as tmp:
   catalog=json.loads((bank.CATALOGS/'clf-c02-d1-l1.json').read_text());catalog['version']=2;catalog['questions'][0]['prompt']='Revised prompt'
   Path(tmp,'l1.json').write_text(json.dumps(catalog))
   with patch.object(bank,'CATALOGS',Path(tmp)):bank.sync_catalogs(self.c)
  self.assertEqual(bank.describe(self.c)['question_count'],11)
  self.assertEqual(self.c.execute('select count(*) from lesson_review_questions').fetchone()[0],14)
  self.assertEqual(self.c.execute('select catalog_json from transcript_checks').fetchone()[0],frozen)
  bank.sync_catalogs(self.c)
  heads=self.c.execute("select q.catalog_version from lesson_review_heads h join lesson_review_questions q on q.bank_id=h.bank_id where q.lesson_id='clf-c02-d1-l1'").fetchall()
  self.assertTrue(all(r[0]==2 for r in heads))
