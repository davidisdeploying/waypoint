import hashlib,json,unittest,uuid
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from lib import db,network_course as course,network_watch as watch,study_activity,study_visits,transcript_notebook as notebook,transcript_checks as checks
from lib.api_logic import ApiError

class VisitTests(unittest.TestCase):
 def setUp(self):
  self.c=db.connect(':memory:');db.init_db(self.c);self.base=datetime(2026,11,16,18,0,tzinfo=timezone.utc);self.cat=json.loads(course.CATALOG.read_text());self.u=self.cat['units'][1];self.video=self.u['videos'][0]['videoId']
  self.c.execute('INSERT INTO network_course_imports VALUES(?,?,?,?,?)',(course.IMPORT_ID,'fixture',json.dumps(self.cat),87,'fixture'));self.c.execute('INSERT INTO transcript_imports VALUES(?,?,?,?)',(course.IMPORT_ID,'fixture','fixture','{}'))
  self.c.execute('INSERT INTO transcript_lessons VALUES(?,?,?)',(self.u['lessonId'],course.IMPORT_ID,json.dumps({'title':self.u['title']})));self.c.commit()
  self.at=patch.object(study_visits,'now',return_value=(self.base+timedelta(days=1)).timestamp());self.at.start();self.addCleanup(self.at.stop)
 def tearDown(self):self.c.close()
 def stamp(self,s):return (self.base+timedelta(seconds=s)).isoformat().replace('+00:00','Z')
 def focus(self,events,identity='focus',published=False):
  first,last=events[0][0],events[-1][0];shared='net-course-session-'+identity if published else None
  self.c.execute("INSERT INTO network_course_sessions(id,unit_id,status,revision,active_seconds,last_seen_at,started_at,finished_at,shared_update_id) VALUES (?,?,'finished',?,0,?,?,?,?)",(identity,self.u['id'],len(events),self.stamp(last),self.stamp(first),self.stamp(last),shared))
  for n,(sec,action,payload) in enumerate(events,1):self.c.execute('INSERT INTO network_course_session_events(session_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)',(identity,n,action,json.dumps(payload),self.stamp(sec)))
  if published:self.public(shared,'network_study',100)
  self.c.commit()
 def public(self,identity,kind,seconds,featured=None):
  value={'id':identity,'activity_type':kind,'study_date':'2026-11-16','title':'Legacy recorded study','summary':'Recorded source','completed_lessons':0,'active_duration_seconds':seconds,'featured_diagrams':featured or [],'diagram_count':len(featured or []),'topics':['Network+'],'lesson_titles':[self.u['title']],'understanding':'not_assessed'}
  self.c.execute('INSERT INTO shared_learning_updates VALUES(?,?,?,?)',(identity,course.IMPORT_ID,json.dumps(value),self.stamp(0)));self.c.commit()
 def video_events(self,events,session='c'*32,video_id=None):
  video_id=video_id or self.video
  self.c.execute('INSERT OR IGNORE INTO network_course_video_sources VALUES(?,?,?,?,?)',(video_id,course.IMPORT_ID,'{}','fixture','sha'));self.c.execute('INSERT OR IGNORE INTO network_video_assets VALUES(?,?,?,?,?)',(video_id,'a'*64,'b'*64,json.dumps({'durationSeconds':1000}),'fixture'));self.c.commit()
  normalized=[]
  for n,(sec,pos,reason,state) in enumerate(events):
   normalized.append({'eventId':hashlib.md5((session+str(n)).encode()).hexdigest(),'sessionId':session,'deviceId':'a'*32,'videoId':video_id,'sequence':n,'recordedAt':self.stamp(sec),'monoMs':sec*1000,'position':pos,'rate':1,'playing':True,'buffering':False,'seeking':False,'visible':True,'pip':False,'fullscreen':False,'reason':reason,**state})
  watch.ingest(self.c,{'deviceId':'a'*32,'device':{},'events':normalized})
 def total(self):return study_activity.seconds(study_activity.timer_windows(self.c)+[(r['start_at'],r['end_at']) for r in self.c.execute('SELECT start_at,end_at FROM network_watch_intervals')])
 def visits(self):return study_visits.project(self.c)['updates']
 def assert_total(self,cards):self.assertAlmostEqual(sum(c['active_duration_seconds'] for c in cards),self.total(),places=3)

 def test_old_pause_resume_runs_are_separate_no_rewrite_or_daily_bucket(self):
  self.focus([(0,'start',{}),(20,'pause',{}),(3600,'resume',{}),(3620,'finish',{})],published=True)
  before=self.c.total_changes;cards=self.visits();self.assertEqual([c['active_duration_seconds'] for c in cards],[20,20]);self.assert_total(cards);self.assertEqual(before,self.c.total_changes)
  self.assertEqual(len(notebook.shared_timeline(self.c)['updates']),2)
  self.assertEqual(self.c.execute('SELECT count(*) FROM shared_learning_updates').fetchone()[0],1)
  self.assertEqual([c['id'] for c in cards],[c['id'] for c in self.visits()])
  self.assertFalse(any('excerpt_heading' in a for c in cards for a in c['activities']))

 def test_stale_gap_keeps_only_canonical_40_seconds_and_labels_unknown_boundary(self):
  self.focus([(0,'start',{}),(15,'heartbeat',{}),(10000,'resume',{}),(10010,'finish',{})])
  cards=self.visits();self.assertEqual([c['active_duration_seconds'] for c in cards],[10,55]);self.assert_total(cards)
  old=cards[-1];self.assertEqual(old['visit']['end_reason'],'heartbeat_timeout');self.assertTrue(old['timing']['tracked']['approximate'])
  self.assertEqual(old['visit']['ended_at'],self.stamp(55))

 def test_overlap_watch_and_focus_unions_once_natural_video_end_does_not_cut(self):
  self.focus([(0,'start',{}),(30,'heartbeat',{}),(60,'heartbeat',{}),(90,'heartbeat',{}),(120,'finish',{})])
  self.video_events([(15,0,'play',{}),(30,15,'sample',{}),(45,30,'ended',{'playing':False})])
  cards=self.visits();self.assertEqual(len(cards),1);self.assertEqual(cards[0]['active_duration_seconds'],120);self.assert_total(cards)
  self.assertEqual({a['kind'] for a in cards[0]['activities']},{'focus','video'})
  self.assertEqual(next(a for a in cards[0]['activities'] if a['kind']=='video')['title'],self.u['videos'][0]['title'])

 def test_manual_pause_cuts_legacy_continuing_focus_and_discloses_unconfirmed_return(self):
  self.focus([(0,'start',{}),(30,'heartbeat',{}),(60,'heartbeat',{}),(90,'heartbeat',{}),(120,'finish',{})])
  self.video_events([(15,0,'play',{}),(30,15,'sample',{}),(45,30,'pause',{'playing':False})])
  cards=self.visits();self.assertEqual([c['active_duration_seconds'] for c in cards],[75,45]);self.assert_total(cards)
  self.assertTrue(cards[0]['visit']['unconfirmed_return']);self.assertTrue(cards[0]['timing']['tracked']['approximate']);self.assertIn('return was not recorded',cards[0]['observation_note'])

 def test_same_boundary_ack_delay_coalesces_only_validated_video_cause(self):
  for reason in ('video_pause','pause','finish','navigation','topic_change'):
   with self.subTest(reason=reason):
    self.c.execute('DELETE FROM network_course_session_events');self.c.execute('DELETE FROM network_course_sessions');self.c.commit()
    self.focus([(0,'start',{}),(30,'heartbeat',{}),(47,'finish',{'end_reason':reason,'boundary_video_id':self.video})])
    if not self.c.execute('SELECT 1 FROM network_watch_events').fetchone():self.video_events([(0,0,'play',{}),(30,30,'sample',{}),(45,45,'pause',{'playing':False})])
    cards=self.visits();self.assertEqual(len(cards),1);self.assertEqual(cards[0]['active_duration_seconds'],47);self.assert_total(cards)

 def test_boundary_different_video_and_distant_end_are_not_blindly_coalesced(self):
  other=self.cat['units'][2]['videos'][0]['videoId']
  self.focus([(0,'start',{}),(30,'heartbeat',{}),(47,'finish',{'end_reason':'video_pause','boundary_video_id':other})])
  self.video_events([(0,0,'play',{}),(30,30,'sample',{}),(45,45,'pause',{'playing':False})])
  self.assertEqual(len(self.visits()),2);self.assert_total(self.visits())

 def test_internal_video_unmount_finish_and_buffering_do_not_end_focus_visit(self):
  self.focus([(0,'start',{}),(30,'heartbeat',{}),(60,'heartbeat',{}),(90,'finish',{})])
  self.video_events([(0,0,'play',{}),(10,10,'waiting',{'buffering':True}),(20,10,'playing',{}),(30,20,'finish',{'playing':False})])
  self.assertEqual(len(self.visits()),1);self.assert_total(self.visits())

 def test_natural_pause_then_ended_is_not_misclassified_as_manual_pause(self):
  self.focus([(0,'start',{}),(30,'heartbeat',{}),(60,'heartbeat',{}),(90,'finish',{})])
  self.video_events([(0,0,'play',{}),(30,30,'pause',{'playing':False}),(30.001,30,'ended',{'playing':False})])
  self.assertEqual(len(self.visits()),1);self.assert_total(self.visits())

 def test_context_changes_log_only_real_reading_view_and_clear_for_review(self):
  context={'stage':'read','video_id':self.video,'reading_index':0}
  self.focus([(0,'start',{'context':context}),(15,'context',{'context':None}),(30,'finish',{})])
  cards=self.visits();reading=next(a for a in cards[0]['activities'] if a.get('stage')=='read');self.assertEqual(reading['active_seconds'],15);self.assertEqual(reading['title'],self.u['videos'][0]['title']);self.assertTrue(reading['excerpt_heading']);self.assert_total(cards)
  self.assertTrue(any('stage' not in a for a in cards[0]['activities']))

 def test_one_uninterrupted_visit_crosses_midnight_without_daily_splitting(self):
  self.base=datetime(2026,11,17,5,59,30,tzinfo=timezone.utc)
  self.focus([(0,'start',{}),(30,'heartbeat',{}),(60,'heartbeat',{}),(90,'heartbeat',{}),(120,'finish',{})])
  cards=self.visits();self.assertEqual(len(cards),1);self.assertEqual(cards[0]['study_date'],'2026-11-16');self.assert_total(cards)

 def test_completed_score_in_zero_second_final_visit_does_not_leak_to_earlier_run(self):
  identity='d'*32;catalog={'title':'Saved Network+ check','questions':[{'prompt':'PRIVATE QUESTION'}]};result={'correct':1,'total':1,'percent':100,'feedback':[{'explanation':'PRIVATE ANSWER'}]}
  diagram={'asset_id':'approved-crop','url':'/api/v2/study/learning-timeline/media/approved-crop','caption':'Published diagram'}
  self.public('check-'+identity,'knowledge_check',20,[diagram])
  self.c.execute("INSERT INTO transcript_checks(id,lesson_id,catalog_json,status,revision,answers_json,active_seconds,last_seen_at,started_at,finished_at,result_json,shared_update_id) VALUES (?,?,?,'completed',5,'{}',20,?,?,?,?,?)",(identity,self.u['lessonId'],json.dumps(catalog),self.stamp(40),self.stamp(0),self.stamp(40),json.dumps(result),'check-'+identity))
  for n,(sec,action) in enumerate([(0,'start'),(15,'heartbeat'),(20,'pause'),(40,'resume'),(40,'submit')],1):self.c.execute('INSERT INTO transcript_check_events(check_id,revision,action,payload_json,created_at) VALUES(?,?,?,?,?)',(identity,n,action,'{}',self.stamp(sec)))
  diagram={'asset_id':'approved-crop','url':'/api/v2/study/learning-timeline/media/approved-crop','caption':'Published diagram'}
  self.c.commit()
  cards=notebook.shared_timeline(self.c)['updates'];self.assertEqual([c['active_duration_seconds'] for c in cards],[0,20]);self.assertEqual(cards[0]['assessment']['correct'],1);self.assertNotIn('assessment',cards[1]);self.assertEqual(cards[0]['featured_diagrams'],[diagram]);self.assertNotIn('PRIVATE',json.dumps(cards));self.assert_total(cards)

 def test_submit_only_event_does_not_hide_unreconstructible_positive_record(self):
  identity='e'*32;self.public('check-'+identity,'knowledge_check',60)
  self.c.execute("INSERT INTO transcript_checks(id,lesson_id,catalog_json,status,revision,answers_json,active_seconds,last_seen_at,started_at,finished_at,result_json,shared_update_id) VALUES (?,?,?,'completed',1,'{}',60,?,?,?,?,?)",(identity,self.u['lessonId'],json.dumps({'title':'Saved check'}),self.stamp(60),self.stamp(0),self.stamp(60),json.dumps({'correct':1,'total':1,'percent':100}),'check-'+identity))
  self.c.execute('INSERT INTO transcript_check_events(check_id,revision,action,payload_json,created_at) VALUES(?,?,?,?,?)',(identity,1,'submit','{}',self.stamp(60)));self.c.commit()
  cards=notebook.shared_timeline(self.c)['updates'];self.assertEqual(len(cards),1);self.assertEqual(cards[0]['id'],'check-'+identity);self.assertEqual(cards[0]['active_duration_seconds'],60)

 def test_mixed_review_titles_all_saved_course_topics(self):
  identity='f'*32;other=self.cat['units'][2];catalog={'title':'Network+ random mixed review','mode':'mixed','lesson_ids':[self.u['lessonId'],other['lessonId']]}
  self.c.execute("INSERT INTO transcript_checks(id,lesson_id,catalog_json,status,revision,answers_json,active_seconds,last_seen_at,started_at,finished_at,result_json) VALUES (?,?,?,'completed',2,'{}',20,?,?,?,?)",(identity,self.u['lessonId'],json.dumps(catalog),self.stamp(20),self.stamp(0),self.stamp(20),json.dumps({'correct':1,'total':1,'percent':100})))
  for n,(sec,action) in enumerate([(0,'start'),(20,'submit')],1):self.c.execute('INSERT INTO transcript_check_events(check_id,revision,action,payload_json,created_at) VALUES(?,?,?,?,?)',(identity,n,action,'{}',self.stamp(sec)))
  self.c.commit();cards=self.visits();self.assertEqual(cards[0]['title'],'Network+ mixed review visit');self.assertEqual(cards[0]['lesson_titles'],[self.u['title'],other['title']]);self.assertEqual(cards[0]['activities'][0]['title'],catalog['title'])

 def test_unreconstructible_legacy_timed_record_is_not_hidden(self):
  self.public('legacy-import','knowledge_check',60)
  self.assertEqual(notebook.shared_timeline(self.c)['updates'][0]['active_duration_seconds'],60)

 def test_pause_finishes_row_and_new_start_is_distinct_and_idempotent(self):
  first_id=str(uuid.uuid4());body={'visit_id':first_id,'context':{'stage':'read','video_id':self.video,'reading_index':0}}
  with patch.object(checks,'now',return_value=self.base):first=course.start_session(self.c,self.u['id'],body)
  with patch.object(checks,'now',return_value=self.base+timedelta(seconds=20)):ended=course.mutate_session(self.c,first['id'],{'action':'pause','expected_revision':first['revision'],'end_reason':'pause'})
  self.assertEqual(ended['status'],'finished');self.assertEqual(ended['active_seconds'],20)
  self.assertEqual(course.start_session(self.c,self.u['id'],body)['id'],first['id'])
  with patch.object(checks,'now',return_value=self.base+timedelta(seconds=3600)):second=course.start_session(self.c,self.u['id'],{'visit_id':str(uuid.uuid4())})
  self.assertNotEqual(first['id'],second['id'])
  with patch.object(checks,'now',return_value=self.base+timedelta(seconds=3601)),self.assertRaises(ApiError):course.start_session(self.c,self.u['id'],{'visit_id':str(uuid.uuid4())})
  self.assertEqual(course.mutate_session(self.c,first['id'],{'action':'pause','expected_revision':1})['id'],first['id'])

 def test_recovery_closes_old_at_last_recorded_activity_without_away_credit(self):
  with patch.object(checks,'now',return_value=self.base):first=course.start_session(self.c,self.u['id'])
  with patch.object(checks,'now',return_value=self.base+timedelta(seconds=15)):first=course.mutate_session(self.c,first['id'],{'action':'heartbeat','expected_revision':first['revision']})
  before=study_activity.course_summary(self.c)['focusSeconds']
  with patch.object(checks,'now',return_value=self.base+timedelta(hours=12)):second=course.start_session(self.c,self.u['id'],{'visit_id':str(uuid.uuid4())})
  prior=self.c.execute('SELECT * FROM network_course_sessions WHERE id=?',(first['id'],)).fetchone();self.assertEqual(prior['finished_at'],self.stamp(15));self.assertEqual(prior['active_seconds'],15);self.assertNotEqual(first['id'],second['id']);self.assertEqual(before,study_activity.course_summary(self.c)['focusSeconds'])

 def test_invalid_context_or_boundary_video_is_rejected_without_new_evidence(self):
  with self.assertRaises(ApiError):course.start_session(self.c,self.u['id'],{'context':{'stage':'read','video_id':'bad','reading_index':0}})
  with patch.object(checks,'now',return_value=self.base):first=course.start_session(self.c,self.u['id'])
  with self.assertRaises(ApiError):course.mutate_session(self.c,first['id'],{'action':'finish','expected_revision':first['revision'],'boundary_video_id':'bad'})
  self.assertEqual(self.c.execute('SELECT count(*) FROM network_course_session_events').fetchone()[0],1)

if __name__=='__main__':unittest.main()
