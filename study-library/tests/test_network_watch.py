import json,time,unittest
from datetime import datetime,timezone
from lib import db,network_watch as watch,network_course as course,study_activity,network_media
from lib.api_logic import ApiError
class NetworkWatchTests(unittest.TestCase):
 def setUp(self):
  self.c=db.connect(':memory:');db.init_db(self.c);self.vid='AYgXr1dynKU';self.device='a'*32;self.session='b'*32;self.base=time.time()-600
  cat={'units':[{'id':'1.1','objective':'1.1','title':'OSI layers','videos':[{'videoId':self.vid}]}]};self.c.execute('INSERT INTO network_course_imports VALUES (?,?,?,?,?)',(course.IMPORT_ID,'fixture',json.dumps(cat),1,'fixture'));self.c.execute('INSERT INTO network_course_video_sources VALUES (?,?,?,?,?)',(self.vid,course.IMPORT_ID,'{}','source','fixture'));self.c.execute('INSERT INTO network_video_assets VALUES (?,?,?,?,?)',(self.vid,'a'*64,'b'*64,json.dumps({'durationSeconds':600,'byteSize':100}), 'fixture'));self.c.commit()
 def tearDown(self):self.c.close()
 def event(self,n,sec,pos,reason='sample',session=None,**extra):
  sid=session or self.session;e={'eventId':hex(int(sid,16)+n)[2:].zfill(32),'sessionId':sid,'deviceId':self.device,'videoId':self.vid,'sequence':n,'recordedAt':datetime.fromtimestamp(self.base+sec,timezone.utc).isoformat(),'monoMs':sec*1000,'position':pos,'rate':1,'reason':reason,'playing':True,'buffering':False,'seeking':False,'visible':True,'pip':False,'fullscreen':False};return {**e,**extra}
 def send(self,events):return watch.ingest(self.c,{'deviceId':self.device,'device':{'name':'fixture'},'events':events})
 def test_speed_seek_pause_visibility_and_repeat_are_distinct(self):
  events=[self.event(0,0,0,'play',rate=2),self.event(1,5,10,rate=2),self.event(2,6,300,'seeking',rate=2,beforeSeekPosition=12,seeking=True),self.event(3,6.1,300,'seeked',rate=2),self.event(4,11.1,310,'pause',rate=2,playing=False),self.event(5,20,310,'visibility',playing=False,visible=False),self.event(6,30,310,'finish',playing=False,visible=False)]
  self.send(events);s=watch.summary(self.c,self.vid);self.assertAlmostEqual(s['watchSeconds'],11,places=2);self.assertEqual(s['uniqueContentSeconds'],22)
  replay='c'*32;self.send([self.event(0,40,0,'play',session=replay),self.event(1,50,10,'ended',session=replay,playing=False)]);s=watch.summary(self.c,self.vid);self.assertEqual(s['repeatContentSeconds'],10);self.assertEqual(s['uniqueContentSeconds'],22);self.assertEqual(s['watchSeconds'],21)
 def test_delayed_out_of_order_sync_and_duplicate_events_do_not_double_count(self):
  events=[self.event(0,0,0,'play'),self.event(1,5,5),self.event(2,10,10),self.event(3,15,15,'finish',playing=False)]
  self.send([events[0],events[2],events[3]]);self.assertEqual(watch.summary(self.c)['watchSeconds'],5);self.send([events[1]]);self.assertEqual(watch.summary(self.c)['watchSeconds'],15);self.send(events);self.assertEqual(watch.summary(self.c)['watchSeconds'],15);self.assertEqual(self.c.execute('select count(*) from network_watch_events').fetchone()[0],4)
  with self.assertRaises(ApiError):self.send([{**events[1],'position':6}])
  public=watch.shared_updates(self.c);self.assertEqual(len(public),1);self.assertEqual(public[0]['completed_lessons'],0);self.assertNotIn(self.device,json.dumps(public));self.assertEqual(self.c.execute('select count(*) from study_sessions').fetchone()[0],0)
 def test_background_and_buffering_gaps_are_not_credited(self):
  self.send([self.event(0,0,0,'play'),self.event(1,5,5,'waiting',buffering=True),self.event(2,15,5,'playing'),self.event(3,20,10,'visibility',visible=False),self.event(4,30,20,'visibility'),self.event(5,35,25,'finish',playing=False)])
  self.assertEqual(watch.summary(self.c)['watchSeconds'],15)
 def test_study_union_deduplicates_other_timer_and_preserves_history(self):
  self.c.execute("INSERT INTO network_course_sessions(id,unit_id,status,revision,active_seconds,last_seen_at,started_at,finished_at) VALUES ('focus','1.1','finished',5,120,'x','x','x')")
  for n,sec in enumerate((0,30,60,90,120),1):self.c.execute('INSERT INTO network_course_session_events(session_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)',('focus',n,'start' if n==1 else 'finish' if n==5 else 'heartbeat','{}',datetime.fromtimestamp(self.base+sec,timezone.utc).isoformat()))
  self.c.commit();self.send([self.event(0,15,0,'play'),self.event(1,45,30,'ended',playing=False)]);result=study_activity.summary(self.c);self.assertEqual(result['studySeconds'],120);self.assertEqual(result['overlapSeconds'],30)
 def test_media_ranges_cover_safari_seeking_and_invalid_requests(self):
  self.assertEqual(network_media.byte_range('bytes=0-1',100,'etag'),(206,0,1));self.assertEqual(network_media.byte_range('bytes=-10',100,'etag'),(206,90,99));self.assertEqual(network_media.byte_range('bytes=90-',100,'etag'),(206,90,99));self.assertEqual(network_media.byte_range('bytes=100-',100,'etag')[0],416);self.assertEqual(network_media.byte_range('bytes=0-1,5-6',100,'etag')[0],416);self.assertEqual(network_media.byte_range('bytes=0-1',100,'etag','different')[0],200)

 def test_naive_clock_is_rejected_without_partial_evidence(self):
  event=self.event(0,0,0,'play');event['recordedAt']=event['recordedAt'].replace('+00:00','')
  with self.assertRaises(ApiError):self.send([event])
  self.assertEqual(self.c.execute('select count(*) from network_watch_events').fetchone()[0],0)
 def test_journey_splits_playback_at_central_midnight(self):
  self.base=datetime(2026,11,14,5,59,55,tzinfo=timezone.utc).timestamp()
  self.send([self.event(0,0,0,'play'),self.event(1,10,10,'finish',playing=False)])
  cards=watch.shared_updates(self.c);self.assertEqual([c['study_date'] for c in cards],['2026-11-13','2026-11-14']);self.assertEqual([c['active_duration_seconds'] for c in cards],[5,5])

 def test_stale_timer_heartbeat_ends_old_visit_and_requires_new_start(self):
  from unittest.mock import patch
  def at(delta):return patch.object(course.clock,'now',return_value=datetime.fromtimestamp(self.base+delta,timezone.utc))
  self.c.execute('INSERT INTO transcript_imports VALUES (?,?,?,?)',(course.IMPORT_ID,'fixture','2026-11-16T00:00:00Z','{}'));self.c.commit()
  with at(0):state=course.start_session(self.c,'1.1')
  with at(60):state=course.mutate_session(self.c,state['id'],{'action':'heartbeat','expected_revision':state['revision']})
  self.assertEqual(state['active_seconds'],0);self.assertFalse(state['running']);self.assertEqual(state['status'],'finished')
  with at(90):state=course.mutate_session(self.c,state['id'],{'action':'pause','expected_revision':state['revision']})
  self.assertEqual(state['active_seconds'],0);self.assertEqual(study_activity.course_summary(self.c)['focusSeconds'],0)
  old=state['id']
  with at(100):state=course.start_session(self.c,'1.1')
  self.assertNotEqual(state['id'],old)
  with at(110):state=course.mutate_session(self.c,state['id'],{'action':'pause','expected_revision':state['revision']})
  self.assertEqual(state['active_seconds'],10);self.assertEqual(study_activity.course_summary(self.c)['focusSeconds'],10)
 def test_deleted_guided_study_is_excluded_from_derived_totals(self):
  from unittest.mock import patch
  from lib import daily_sessions
  self.send([self.event(0,0,0,'play')])
  with patch.object(daily_sessions,'_utcnow',return_value=datetime.fromtimestamp(self.base+100,timezone.utc)):guided=daily_sessions.start(self.c,5,{'title':'Disposable deletion regression'})
  with patch.object(daily_sessions,'_utcnow',return_value=datetime.fromtimestamp(self.base+110,timezone.utc)):daily_sessions.finish(self.c,guided['id'])
  self.assertEqual(study_activity.summary(self.c)['studySeconds'],10)
  daily_sessions.delete_recorded(self.c,guided['id']);self.assertEqual(daily_sessions.history(self.c),[]);self.assertEqual(study_activity.summary(self.c)['studySeconds'],0)

 def test_abandon_end_without_recording_does_not_add_guided_time(self):
  from unittest.mock import patch
  from lib import daily_sessions
  self.send([self.event(0,0,0,'play')])
  with patch.object(daily_sessions,'_utcnow',return_value=datetime.fromtimestamp(self.base+100,timezone.utc)):guided=daily_sessions.start(self.c,5,{'title':'Disposable abandon regression'})
  with patch.object(daily_sessions,'_utcnow',return_value=datetime.fromtimestamp(self.base+110,timezone.utc)):daily_sessions.abandon(self.c,guided['id'])
  self.assertEqual(daily_sessions.history(self.c),[]);self.assertEqual(study_activity.summary(self.c)['studySeconds'],0)

 def test_measured_zero_guided_time_does_not_inherit_legacy_minute_rounding(self):
  from unittest.mock import patch
  from lib import daily_sessions
  self.send([self.event(0,0,0,'play')])
  with patch.object(daily_sessions,'_utcnow',return_value=datetime.fromtimestamp(self.base+100,timezone.utc)):
   guided=daily_sessions.start(self.c,5,{'title':'Disposable zero-duration regression'});finished=daily_sessions.finish(self.c,guided['id'])
  self.assertEqual(finished['active_seconds'],0);self.assertEqual(self.c.execute('select sum(duration_minutes) from study_sessions').fetchone()[0],1);self.assertEqual(study_activity.summary(self.c)['studySeconds'],0)

 def test_historical_offline_events_do_not_block_new_events_or_duplicate_credit(self):
  old=self.base;self.base-=91*86400;historical=[self.event(0,0,0,'play'),self.event(1,10,10,'finish',playing=False)];self.base=old;fresh=[self.event(0,0,10,'play',session='e'*32),self.event(1,10,20,'finish',session='e'*32,playing=False)]
  batch=historical+fresh;result=self.send(batch);self.assertEqual(len(result['savedEventIds']),4);self.assertEqual(watch.summary(self.c)['watchSeconds'],20);self.send(batch);self.assertEqual(watch.summary(self.c)['watchSeconds'],20);self.assertEqual(self.c.execute('select count(*) from network_watch_events').fetchone()[0],4)
 def test_future_clock_still_rejects_batch_without_partial_evidence(self):
  self.base=__import__('time').time()+180
  with self.assertRaises(ApiError):self.send([self.event(0,0,0,'play')])
  self.assertEqual(self.c.execute('select count(*) from network_watch_events').fetchone()[0],0)
