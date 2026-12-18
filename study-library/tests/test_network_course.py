import json,unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from lib import db,network_course as course,transcript_notebook as notebook,transcript_checks as checks,api_logic,daily_sessions
class NetworkCourseTests(unittest.TestCase):
 def setUp(self):
  self.c=db.connect(':memory:');db.init_db(self.c)
  cat=json.loads(course.CATALOG.read_text());self.c.execute('INSERT INTO network_course_imports VALUES (?,?,?,?,?)',(course.IMPORT_ID,'fixture',json.dumps(cat),87,'2026-11-16T00:00:00Z'))
  self.c.execute('INSERT INTO transcript_imports VALUES (?,?,?,?)',(course.IMPORT_ID,'fixture','2026-11-16T00:00:00Z','{}'))
  self.u=cat['units'][1];self.c.execute('INSERT INTO transcript_lessons VALUES (?,?,?)',(self.u['lessonId'],course.IMPORT_ID,json.dumps({'id':self.u['lessonId'],'title':self.u['title'],'learning_status':'not_started_understanding_not_assessed','transcript':'immutable','transcript_sha256':'fixture'})));self.c.commit()
 def tearDown(self):self.c.close()
 def test_get_does_not_create_progress_or_study(self):
  self.assertEqual(course.get_course(self.c)['progress']['revision'],0)
  self.assertEqual(self.c.execute('select count(*) from personal_course_progress').fetchone()[0],0)
  self.assertEqual(self.c.execute('select count(*) from study_sessions').fetchone()[0],0)
 def test_completion_requires_real_input_and_is_conflict_safe(self):
  body={'unit_id':self.u['id'],'expected_revision':0,'action':'complete','draft':'My explanation','checks':[]}
  with self.assertRaises(api_logic.ApiError):course.save_progress(self.c,body)
  body['checks']=list(range(len(self.u['checklist'])))
  a=course.save_progress(self.c,body);self.assertEqual(a['progress']['state']['completed'],[self.u['id']])
  with self.assertRaises(api_logic.ApiError):course.save_progress(self.c,body)
  body['expected_revision']=1;course.save_progress(self.c,body)
  self.assertEqual(self.c.execute('select count(*) from shared_learning_updates').fetchone()[0],1)
  self.assertEqual(self.c.execute('select count(*) from study_sessions').fetchone()[0],0)
  event=notebook.shared_timeline(self.c)['updates'][0];self.assertEqual(event['completed_lessons'],1);self.assertNotIn('timing',event)
  self.assertNotIn('My explanation',json.dumps(event));self.assertEqual(event['featured_diagrams'],[])
  self.assertEqual(self.c.execute('select count(*) from personal_course_progress where course_id=?',('zelda-programming',)).fetchone()[0],0)
 def test_time_caps_gaps_pauses_and_finishes_idempotently(self):
  at=datetime(2026,11,16,18,0,tzinfo=timezone.utc)
  with patch.object(checks,'now',return_value=at):s=course.start_session(self.c,self.u['id'])
  with patch.object(checks,'now',return_value=at+timedelta(seconds=20)):s=course.mutate_session(self.c,s['id'],{'action':'heartbeat','expected_revision':s['revision']})
  with patch.object(checks,'now',return_value=at+timedelta(seconds=120)):s=course.mutate_session(self.c,s['id'],{'action':'pause','expected_revision':s['revision']})
  self.assertEqual(s['active_seconds'],60)
  first=s;self.assertEqual(first['status'],'finished')
  with patch.object(checks,'now',return_value=at+timedelta(seconds=180)):s=course.start_session(self.c,self.u['id'])
  self.assertNotEqual(s['id'],first['id'])
  with patch.object(checks,'now',return_value=at+timedelta(seconds=200)):s=course.mutate_session(self.c,s['id'],{'action':'finish','expected_revision':s['revision']})
  self.assertEqual(s['active_seconds'],20)
  course.mutate_session(self.c,s['id'],{'action':'finish','expected_revision':s['revision']})
  self.assertEqual(self.c.execute('select count(*) from study_sessions').fetchone()[0],1)
  self.assertEqual(self.c.execute('select duration_minutes from study_sessions').fetchone()[0],1)
  events=notebook.shared_timeline(self.c)['updates'];self.assertEqual(len(events),2);self.assertEqual(sum(e['active_duration_seconds'] for e in events),80);self.assertTrue(all(e['completed_lessons']==0 for e in events));self.assertTrue(all(e['timing']['tracked']['basis']=='first_party_uninterrupted_visit' for e in events))
 def test_timer_conflicts_cannot_double_count_checks_or_guided_sessions(self):
  s=course.start_session(self.c,self.u['id'])
  with self.assertRaises(api_logic.ApiError):daily_sessions.start(self.c,25,{})
  with self.assertRaises(api_logic.ApiError):checks.start_catalog(self.c,self.u['lessonId'],{'id':'test','title':'test','scope':'practice','questions':[]})
  with self.assertRaises(api_logic.ApiError):course.start_session(self.c,'1.2')
  with self.assertRaises(api_logic.ApiError):course.mutate_session(self.c,s['id'],{'action':'heartbeat','expected_revision':0})
 def test_scope_and_question_catalog_match_all_units(self):
  cat=course.catalog(self.c);self.assertEqual(len(cat['units']),26);self.assertEqual(sum(len(u['videos']) for u in cat['units']),87)
  self.assertEqual(len({v['videoId'] for u in cat['units'] for v in u['videos']}),87)
  self.assertEqual({u['id'] for u in cat['units'] if u['id']!='intro'},{f'{d}.{i}' for d,n in [(1,8),(2,4),(3,5),(4,3),(5,5)] for i in range(1,n+1)})
  for u in cat['units']:
   qs=checks.load_catalog(u['lessonId']);self.assertEqual(len(qs['questions']),6 if u['id']=='intro' else 10);self.assertTrue(u['readings'])

 def test_display_duration_uses_measured_asset_and_preserves_published_catalog(self):
  original=course.catalog(self.c);intro=original['units'][0]['videos'][0];before=self.c.execute('select catalog_json from network_course_imports').fetchone()[0]
  self.c.execute('insert into network_course_video_sources values (?,?,?,?,?)',(intro['videoId'],course.IMPORT_ID,'{}','fixture','fixture'));self.c.execute('insert into network_video_assets values (?,?,?,?,?)',(intro['videoId'],'a'*64,'b'*64,json.dumps({'durationSeconds':459.244263}),'fixture'));self.c.commit()
  actual=course.get_course(self.c)['course'];video=actual['units'][0]['videos'][0];self.assertEqual(video['durationSeconds'],459);self.assertEqual(video['publishedDurationSeconds'],450);self.assertEqual(video['durationBasis'],'verified_hosted_media');self.assertEqual(course.catalog(self.c)['units'][0]['videos'][0]['durationSeconds'],450);self.assertEqual(self.c.execute('select catalog_json from network_course_imports').fetchone()[0],before)
  self.assertEqual(self.c.execute('select count(*) from personal_course_progress').fetchone()[0],0);self.assertEqual(self.c.execute('select count(*) from network_watch_events').fetchone()[0],0)

 def test_completion_requires_material_review_but_not_writing_and_retains_old_drafts(self):
  saved=course.save_progress(self.c,{'unit_id':self.u['id'],'expected_revision':0,'action':'save','draft':'Private historical note','checks':[]})
  result=course.save_progress(self.c,{'unit_id':self.u['id'],'expected_revision':1,'action':'complete','checks':list(range(len(self.u['videos'])+1))})
  self.assertEqual(result['progress']['state']['drafts'][self.u['id']],'Private historical note')
  self.assertEqual(result['progress']['state']['completed'],[self.u['id']])
  public=json.dumps(notebook.shared_timeline(self.c));self.assertNotIn('Private historical note',public);self.assertNotIn('practical task',public)
