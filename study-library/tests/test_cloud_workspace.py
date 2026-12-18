import json,sqlite3,unittest
from unittest.mock import patch
import app
from lib import db,network_workspace as ws,transcript_notebook as notebook,transcript_checks as checks,lesson_review_bank as bank,network_course
from lib.api_logic import ApiError
import test_network_workspace_policy as http_fixtures

class CloudWorkspaceTests(unittest.TestCase):
 def setUp(self):
  self.c=db.connect(':memory:');db.init_db(self.c);self.c.execute("INSERT INTO learning_workspace VALUES(1,'cloud-practitioner','same-epoch','2026-11-16T00:00:00Z')")
  self.ids=['clf-c02-d1-l1','clf-c02-d1-l2','net-n10-009-1-1','aplus-retired']
  for n,identity in enumerate(self.ids):
   imp='import-'+str(n);payload={'id':identity,'title':identity,'certification':'AWS Certified Cloud Practitioner' if n<2 else 'Network+' if n==2 else 'A+','domain':'concepts','learning_status':'completed_user_report; understanding_not_assessed','summary':'summary','transcript':'text','objectives_json':'[]','clarifications_json':'[]'}
   self.c.execute('INSERT INTO transcript_imports VALUES(?,?,?,?)',(imp,'sha','2026-11-01T00:00:00Z',json.dumps({'next_action':'next-'+identity,'study_plan':'plan-'+identity})))
   self.c.execute('INSERT INTO transcript_lessons VALUES(?,?,?)',(identity,imp,json.dumps(payload)))
   self.c.execute('INSERT INTO transcript_media VALUES(?,?,?,?,?)',('media-'+str(n),identity,'{}',b'original',b'crop'))
   self.c.execute('INSERT INTO transcript_study_events VALUES(?,?,?)',('event-'+str(n),imp,json.dumps({'id':'event-'+str(n)})))
   self.c.execute('INSERT INTO transcript_attachments VALUES(?,?,?,?)',('attachment-'+str(n),imp,'{"mime_type":"text/plain"}',b'text'))
   self.c.execute('INSERT INTO transcript_prompts VALUES(?,?,?)',('prompt-'+str(n),identity,json.dumps({'id':'prompt-'+str(n),'lesson_id':identity,'prompt':'question','answer_guidance':'private'})))
   self.c.execute('INSERT INTO transcript_attempts(prompt_id,request_id,answer,created_at) VALUES(?,?,?,?)',('prompt-'+str(n),'request-'+str(n),'answer','2026-11-01T00:00:00Z'))
  self.c.commit();bank.sync_catalogs(self.c)
 def tearDown(self):self.c.close()
 def test_actual_mode_and_scoped_notebook_counts_preserve_other_history(self):
  self.assertFalse(ws.is_network_only(self.c));self.assertTrue(ws.is_restricted(self.c));before=self.c.total_changes
  cloud=notebook.overview(self.c,certification='CLF-C02');self.assertEqual(len(cloud['lessons']),2);self.assertEqual(cloud['asset_count'],2);self.assertEqual(cloud['completed_count'],2);self.assertEqual(cloud['attempt_count'],2);self.assertEqual(len(cloud['events']),2);self.assertEqual(len(cloud['attachments']),2);self.assertTrue(cloud['next_action'].startswith('next-clf-c02'))
  self.assertEqual(len(notebook.overview(self.c,certification='N10-009')['lessons']),1);self.assertEqual(len(notebook.overview(self.c)['lessons']),3);self.assertEqual(before,self.c.total_changes)
  self.assertEqual(self.c.execute('SELECT count(*) FROM transcript_lessons').fetchone()[0],4)
 def test_cloud_bank_filter_and_active_history_are_certification_scoped(self):
  description=bank.describe(self.c,'CLF-C02');self.assertEqual(description['question_count'],11)
  draw=bank.draw(self.c,20,certification='CLF-C02');self.assertEqual(draw['certification_filter'],'CLF-C02');self.assertTrue(all(q['lesson_id'].startswith('clf-c02-') for q in draw['questions']))
  self.assertTrue(all('correct' not in q for q in checks.start_review(self.c,{'count':5,'certification':'CLF-C02','workspaceEpoch':'same-epoch'})['questions']))
  self.assertIsNone(checks.review_overview(self.c,'N10-009')['active']);self.assertIsNotNone(checks.review_overview(self.c,'CLF-C02')['active'])
 def test_current_epoch_can_answer_cloud_but_stale_write_does_not_change_history(self):
  attempt=checks.start(self.c,'clf-c02-d1-l2',{'workspaceEpoch':'same-epoch'});count=self.c.total_changes
  with self.assertRaises(ApiError) as err:checks.mutate(self.c,attempt['id'],{'action':'pause','expected_revision':1,'workspaceEpoch':'old'})
  self.assertEqual(err.exception.status,409);self.assertEqual(count,self.c.total_changes)
  saved=checks.mutate(self.c,attempt['id'],{'action':'pause','expected_revision':1,'workspaceEpoch':'same-epoch'});self.assertFalse(saved['running'])
  self.assertEqual(ws.config(self.c)['epoch'],'same-epoch')
 def test_retired_direct_ids_and_assets_remain_blocked(self):
  for call in [lambda:notebook.lesson(self.c,'aplus-retired'),lambda:notebook.media(self.c,'media-3','crop'),lambda:notebook.attachment(self.c,'attachment-3'),lambda:notebook.save_attempt(self.c,'prompt-3',{'answer':'text','request_id':'new-request','workspaceEpoch':'same-epoch'}),lambda:checks.overview(self.c,'aplus-retired')]:
   with self.assertRaises(ApiError) as err:call()
   self.assertEqual(err.exception.status,410)
  self.assertEqual(notebook.media(self.c,'media-1','crop'),b'crop')
 def test_filtered_completed_metadata_excludes_network_and_retired_results(self):
  for n,lesson in enumerate(self.ids):
   self.c.execute("INSERT INTO transcript_checks(id,lesson_id,catalog_json,status,revision,answers_json,active_seconds,last_seen_at,started_at,finished_at,result_json) VALUES (?,?,?,'completed',1,'{}',10,'a','a',?,?)",(str(n)*32,lesson,json.dumps({'lesson_ids':[lesson]}),'2026-11-0'+str(n+1)+'T00:00:00Z',json.dumps({'correct':n,'total':4,'percent':n*25})))
  self.c.commit();value=notebook.overview(self.c,certification='CLF-C02');self.assertEqual(value['check_count'],2);self.assertEqual(value['latest_check']['lesson_id'],'clf-c02-d1-l2')

class WorkspaceMigrationTests(unittest.TestCase):
 def test_v29_singleton_and_every_other_table_row_survive_idempotently(self):
  c=db.connect(':memory:');db.init_db(c)
  c.execute('DROP TABLE learning_workspace');c.executescript(db.SCHEMA_V28_PATH.read_text());c.execute("INSERT INTO learning_workspace VALUES(1,'network-only','untouched-epoch','2026-11-16T00:00:00Z')")
  c.execute("INSERT INTO transcript_imports VALUES('sentinel','fixed-sha','fixed-time','{}')");c.execute("UPDATE schema_meta SET value='29' WHERE key='schema_version'");c.commit()
  before={r[0]:[tuple(row) for row in c.execute('SELECT * FROM "'+r[0]+'"')] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'") if r[0] not in ('schema_meta','learning_workspace')}
  db.init_db(c);self.assertEqual(ws.config(c),{'mode':'network-only','epoch':'untouched-epoch','resetAt':'2026-11-16T00:00:00Z'});self.assertEqual(db.get_schema_version(c),'33')
  for table,rows in before.items():self.assertEqual([tuple(row) for row in c.execute('SELECT * FROM "'+table+'"')],rows,table)
  c.execute("UPDATE learning_workspace SET mode='cloud-practitioner'");c.commit();db.init_db(c);self.assertEqual(ws.config(c)['mode'],'cloud-practitioner');self.assertEqual(ws.config(c)['epoch'],'untouched-epoch');self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
  with self.assertRaises(sqlite3.IntegrityError):c.execute("UPDATE learning_workspace SET mode='aplus'")
  c.close()

class CloudHttpTests(unittest.TestCase):
 def setUp(self):
  http_fixtures.NetworkOnlyHttpTests.setUp(self);c=db.connect(self.path);c.execute("UPDATE learning_workspace SET mode='cloud-practitioner'");c.commit();c.close()
 def tearDown(self):http_fixtures.NetworkOnlyHttpTests.tearDown(self)
 call=http_fixtures.NetworkOnlyHttpTests.call
 def test_routes_do_not_reopen_legacy_engines_or_static_ui(self):
  for path in ('/api/dashboard','/api/daily-session','/api/mastery-map','/api/labs','/api/certification-packs/aplus','/api/personal-courses/zelda-programming','/','/index.html'):
   self.assertEqual(self.call(path)[0],410,path)
  for path in ('/api/transcript-notebook/lessons/clf-c02-d1-l2','/api/transcript-notebook/lessons/clf-c02-d1-l2/checks','/api/transcript-notebook/media/cloud/crop','/api/transcript-notebook/attachments/cloud'):
   self.assertEqual(self.call(path)[0],404,path)
  self.assertEqual(self.call('/api/transcript-notebook?certification=CLF-C02')[0],200)
  self.assertEqual(self.call('/api/transcript-notebook/lessons/aplus-retired')[0],410)
