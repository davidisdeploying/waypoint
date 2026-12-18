import copy,json,os,tempfile,threading,time,unittest,urllib.request,urllib.error
from datetime import datetime,timezone
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import app
from lib import db,network_course,network_watch,network_workspace,transcript_checks,lesson_review_bank,waypoint_state,transcript_notebook
from lib.api_logic import ApiError
import test_network_watch as fixtures
import test_waypoint_state as state_fixtures
import test_network_course as course_fixtures

class NetworkWorkspacePolicyTests(unittest.TestCase):
 def setUp(self):
  self.fixture=fixtures.NetworkWatchTests();self.fixture.setUp();self.c=self.fixture.c;self.epoch='network-reset-fixture';self.reset=self.fixture.base+50
  self.c.execute("INSERT INTO learning_workspace VALUES(1,'network-only',?,?)",(self.epoch,datetime.fromtimestamp(self.reset,timezone.utc).isoformat()));self.c.commit()
 def tearDown(self):self.fixture.tearDown()
 def test_stale_and_prereset_queue_is_acknowledged_without_any_evidence(self):
  events=[self.fixture.event(0,10,0,'play'),self.fixture.event(1,70,0,'play',workspaceEpoch='old'),self.fixture.event(2,10,0,'play',workspaceEpoch=self.epoch)]
  result=self.fixture.send(events);self.assertEqual(set(result['savedEventIds']),{e['eventId'] for e in events});self.assertEqual(result['discardReason'],'workspace_reset')
  for table in ('network_watch_devices','network_watch_sessions','network_watch_events','network_watch_intervals'):self.assertEqual(self.c.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
 def test_current_epoch_and_mixed_queue_records_only_new_events(self):
  old=self.fixture.event(0,10,0,'play');fresh=[self.fixture.event(0,60,0,'play',session='d'*32,workspaceEpoch=self.epoch),self.fixture.event(1,70,10,'finish',session='d'*32,workspaceEpoch=self.epoch,playing=False)]
  result=self.fixture.send([old]+fresh);self.assertEqual(result['discardedEventIds'],[old['eventId']]);self.assertEqual(len(result['savedEventIds']),3);self.assertEqual(network_watch.summary(self.c)['watchSeconds'],10);self.fixture.send([old]+fresh);self.assertEqual(network_watch.summary(self.c)['watchSeconds'],10);self.assertEqual(self.c.execute('SELECT count(*) FROM network_watch_events').fetchone()[0],2)
 def test_missing_epoch_fences_progress_session_check_and_state(self):
  for operation in (lambda:network_course.save_progress(self.c,{'unit_id':'1.1','action':'save','expected_revision':0,'draft':'old','checks':[]}),lambda:network_course.start_session(self.c,'1.1'),lambda:transcript_checks.start_review(self.c,{'count':3}),lambda:app.h_waypoint_state_post(None,self.c,{},None,{'state':state_fixtures.valid_state(),'expected_revision':0})):
   with self.assertRaises(ApiError) as error:operation()
   self.assertEqual(error.exception.status,409)
  self.assertEqual(self.c.execute('SELECT count(*) FROM network_course_sessions').fetchone()[0],0);self.assertEqual(self.c.execute('SELECT count(*) FROM personal_course_progress').fetchone()[0],0)
 def test_deleted_old_timer_ids_do_not_recreate_rows(self):
  for operation in (lambda:network_course.mutate_session(self.c,'b'*32,{'action':'heartbeat','expected_revision':1}),lambda:transcript_checks.mutate(self.c,'c'*32,{'action':'heartbeat','expected_revision':1})):
   with self.assertRaises(ApiError) as error:operation()
   self.assertEqual(error.exception.status,404)
 def test_retired_catalog_cannot_seed_even_if_lesson_row_remains(self):
  self.c.execute('UPDATE network_course_imports SET catalog_json=? WHERE id=?',(network_course.CATALOG.read_text(),network_course.IMPORT_ID));self.c.commit()
  self.c.execute("INSERT INTO transcript_imports VALUES('retired','sha','2026-11-01T00:00:00Z','{}')");self.c.execute("INSERT INTO transcript_lessons VALUES('clf-c02-d1-l2','retired','{}')");self.c.commit();lesson_review_bank.sync_catalogs(self.c);db.init_db(self.c);self.assertEqual(self.c.execute('SELECT count(*) FROM lesson_review_heads').fetchone()[0],0)
  with self.assertRaises(ApiError) as error:transcript_checks.overview(self.c,'clf-c02-d1-l2')
  self.assertEqual(error.exception.status,410)
 def test_state_get_uses_real_workspace_and_state_write_preserves_marker(self):
  state=state_fixtures.valid_state();state['certs'][0].update(id='netplus',name='Network+',code='N10-009');waypoint_state.save(self.c,state,0)
  _,envelope=app.h_waypoint_state_get(None,self.c,{},None,None);self.assertEqual(envelope['state']['networkWorkspace'],network_workspace.config(self.c));state=envelope['state'];state['networkWorkspace']['resetAt']='tampered'
  _,saved=app.h_waypoint_state_post(None,self.c,{},None,{'state':state,'expected_revision':1,'workspaceEpoch':self.epoch});self.assertEqual(saved['state']['networkWorkspace']['resetAt'],datetime.fromtimestamp(self.reset,timezone.utc).isoformat())
 def test_old_aws_activation_is_retired(self):
  with self.assertRaises(ApiError) as error:transcript_notebook.activate_aws_journey(self.c)
  self.assertEqual(error.exception.status,410)

class NetworkOnlyHttpTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=self.tmp.name+'/policy.db';c=db.connect(self.path);db.init_db(c);c.execute("INSERT INTO learning_workspace VALUES(1,'network-only','fresh','2026-11-16T00:00:00Z')");c.commit();c.close();self.patch=patch.dict(os.environ,{'STUDY_LIBRARY_DB':self.path});self.patch.start();self.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.base='http://127.0.0.1:'+str(self.server.server_address[1])
 def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.patch.stop();self.tmp.cleanup()
 def call(self,path,body=None):
  headers={};data=None
  if body is not None:headers={'Content-Type':'application/json','X-CSRF-Token':app.CSRF_TOKEN};data=json.dumps(body).encode()
  req=urllib.request.Request(self.base+path,headers=headers,data=data)
  try:
   with urllib.request.urlopen(req) as response:return response.status,json.load(response)
  except urllib.error.HTTPError as error:return error.code,json.load(error)
 def test_old_autostart_and_retired_resources_are_blocked(self):
  for path in ('/api/dashboard','/api/daily-session','/api/mastery-map','/api/labs','/api/certification-packs/aplus','/api/personal-courses/zelda-programming','/api/transcript-notebook/lessons/clf-c02-d1-l2/checks','/'):
   self.assertEqual(self.call(path)[0],410,path)
  self.assertEqual(self.call('/api/daily-session',{})[0],410)
  self.assertEqual(self.call('/api/network-course/sessions',{'unit_id':'1.1'})[0],409)
 def test_live_learning_timeline_remains_readable(self):
  status,payload=self.call('/api/learning-timeline');self.assertEqual(status,200);self.assertEqual(payload['updates'],[])
  self.assertEqual(self.call('/api/learning-timeline/media/unknown')[0],404)
 def test_old_get_epoch_cannot_save_after_reset_even_when_revision_returns_to_zero(self):
  c=db.connect(self.path);c.execute('INSERT INTO network_course_imports VALUES(?,?,?,?,?)',(network_course.IMPORT_ID,'fixture',network_course.CATALOG.read_text(),87,'fixture'));c.commit();c.close()
  status,loaded=self.call('/api/network-course');self.assertEqual(status,200);self.assertEqual(loaded['workspaceEpoch'],'fresh');self.assertEqual(loaded['progress']['revision'],0)
  c=db.connect(self.path);c.execute("UPDATE learning_workspace SET epoch='new-reset'");c.commit();c.close()
  self.assertEqual(self.call('/api/network-course/progress',{'unit_id':'1.1','expected_revision':0,'action':'save','draft':'old','checks':[],'workspaceEpoch':loaded['workspaceEpoch']})[0],409)
  c=db.connect(self.path);self.assertEqual(c.execute('SELECT count(*) FROM personal_course_progress').fetchone()[0],0);c.close()
 def test_csrf_reports_workspace_generation(self):
  code,payload=self.call('/api/csrf-token');self.assertEqual(code,200);self.assertEqual(payload['workspaceEpoch'],'fresh')

class CurrentWorkspaceWritesTests(unittest.TestCase):
 def setUp(self):
  self.fixture=course_fixtures.NetworkCourseTests();self.fixture.setUp();self.c=self.fixture.c;self.u=self.fixture.u;self.epoch='fresh-fixture'
  self.c.execute("INSERT INTO learning_workspace VALUES(1,'network-only',?,'2026-11-16T00:00:00Z')",(self.epoch,));self.c.commit()
 def tearDown(self):self.fixture.tearDown()
 def test_current_epoch_can_save_focus_and_complete_assessment_while_stale_writes_fail(self):
  body={'unit_id':self.u['id'],'expected_revision':0,'action':'save','draft':'New reflection','checks':[],'workspaceEpoch':self.epoch}
  self.assertEqual(network_course.save_progress(self.c,body)['progress']['revision'],1)
  session=network_course.start_session(self.c,self.u['id'],body)
  with self.assertRaises(ApiError) as error:network_course.mutate_session(self.c,session['id'],{'action':'pause','expected_revision':1,'workspaceEpoch':'old'})
  self.assertEqual(error.exception.status,409)
  session=network_course.mutate_session(self.c,session['id'],{'action':'pause','expected_revision':1,'workspaceEpoch':self.epoch})
  self.assertFalse(session['running'])
  catalog=transcript_checks.load_catalog(self.u['lessonId']);check=transcript_checks.start(self.c,self.u['lessonId'],body)
  for question in catalog['questions']:
   check=transcript_checks.mutate(self.c,check['id'],{'action':'answer','expected_revision':check['revision'],'question_id':question['id'],'choice':question['correct'],'workspaceEpoch':self.epoch})
  check=transcript_checks.mutate(self.c,check['id'],{'action':'submit','expected_revision':check['revision'],'workspaceEpoch':self.epoch})
  self.assertEqual(check['result']['correct'],len(catalog['questions']))
  self.assertEqual(self.c.execute('SELECT count(*) FROM transcript_checks').fetchone()[0],1)
