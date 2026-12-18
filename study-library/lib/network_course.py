"""Private, source-paired Network+ course. Personal activity is never exam mastery."""
import copy,hashlib,json,uuid
from pathlib import Path
from . import api_logic,study_clock,transcript_notebook as notebook,transcript_checks as clock
from .api_logic import ApiError
from . import network_workspace
COURSE_ID='network-n10-009-personal'
IMPORT_ID='network-course-sources-20261116-v1'
CATALOG=Path(__file__).resolve().parents[1]/'sources/personal_courses/network-n10-009.json'
def encode(value):return notebook.encode(value)
def catalog(conn):
 row=conn.execute('SELECT catalog_json FROM network_course_imports WHERE id=?',(IMPORT_ID,)).fetchone()
 if not row:raise ApiError(503,'The personal Network+ course has not been imported yet')
 return json.loads(row[0])
def unit(conn,key):
 result=next((u for u in catalog(conn)['units'] if u['id']==key),None)
 if not result:raise ApiError(404,'Unknown Network+ topic')
 return result
def progress(conn):
 row=conn.execute('SELECT * FROM personal_course_progress WHERE course_id=?',(COURSE_ID,)).fetchone()
 return {'revision':row['revision'] if row else 0,'state':json.loads(row['state_json']) if row else {'cursor':'intro','completed':[],'drafts':{},'checklists':{}},'updated_at':row['updated_at'] if row else None,'evidence':'self_reported_personal_course_activity'}
def serialize_session(row):
 if not row:return None
 return {'id':row['id'],'unit_id':row['unit_id'],'status':row['status'],'revision':row['revision'],'active_seconds':clock.effective(row),'running':bool(row['running_since']) and (clock.now()-clock.parse(row['last_seen_at'])).total_seconds()<=clock.HEARTBEAT_HORIZON,'started_at':row['started_at'],'finished_at':row['finished_at']}
def get_course(conn):
 from . import network_watch,study_activity
 from . import guided_readings
 display=guided_readings.enrich(copy.deepcopy(catalog(conn)));assets={row['video_id']:json.loads(row['metadata_json']) for row in conn.execute('SELECT video_id,metadata_json FROM network_video_assets')};runtime=0
 for u in display['units']:
  for v in u['videos']:
   original=v.get('durationSeconds',0);measured=assets.get(v['videoId'],{}).get('durationSeconds')
   if measured is not None:
    v['publishedDurationSeconds']=original;v['durationSeconds']=round(measured);v['durationBasis']='verified_hosted_media';runtime+=measured
   else:runtime+=original
 if assets:display['publishedVideoSeconds']=display.get('videoSeconds');display['videoSeconds']=round(runtime)
 return {'watch_summary':network_watch.summary(conn),'study_summary':study_activity.course_summary(conn),'course':display,'progress':progress(conn),'session':serialize_session(conn.execute("SELECT * FROM network_course_sessions WHERE status='active'").fetchone()),'tracked_seconds':conn.execute("SELECT COALESCE(sum(active_seconds),0) FROM network_course_sessions WHERE status='finished'").fetchone()[0]}

def transcript(conn,video_id):
 row=conn.execute('SELECT metadata_json,transcript FROM network_course_video_sources WHERE video_id=?',(video_id,)).fetchone()
 if not row:raise ApiError(404,'Video transcript not found')
 return {**json.loads(row[0]),'text':row['transcript']}
def _public(conn,identity,payload,stamp):
 conn.execute('INSERT OR IGNORE INTO shared_learning_updates VALUES (?,?,?,?)',(identity,IMPORT_ID,encode(payload),stamp))
def save_progress(conn,payload):
 network_workspace.require_epoch(conn,payload)
 key=payload.get('unit_id');u=unit(conn,key);expected=payload.get('expected_revision');action=payload.get('action');draft=payload.get('draft');checks=payload.get('checks',[])
 if type(expected) is not int or expected<0 or action not in ('save','complete'):raise ApiError(400,'Invalid course action or revision')
 if draft is not None and (not isinstance(draft,str) or len(draft)>20000):raise ApiError(400,'Notes must be at most 20,000 characters')
 if not isinstance(checks,list) or any(type(i) is not int or not 0<=i<len(u['checklist']) for i in checks):raise ApiError(400,'Invalid checklist item')
 checks=sorted(set(checks))
 if action=='complete' and not set(range(len(u['videos'])+1)).issubset(checks):raise ApiError(400,'Review each video and its paired book passages first')
 conn.execute('BEGIN IMMEDIATE')
 try:
  old=progress(conn)
  if old['revision']!=expected:raise ApiError(409,'Another tab saved this course. Reload before saving again.')
  state=copy.deepcopy(old['state']);state['cursor']=key;draft=state['drafts'].get(key,'') if draft is None else draft;state['drafts'][key]=draft;state['checklists'][key]=checks;stamp=clock.iso(clock.now())
  if action=='complete' and key not in state['completed']:
   state['completed'].append(key)
   row=conn.execute('SELECT payload_json FROM transcript_lessons WHERE id=?',(u['lessonId'],)).fetchone();lesson=json.loads(row[0]);lesson['learning_status']='completed_self_reported_understanding_not_assessed'
   conn.execute('UPDATE transcript_lessons SET payload_json=? WHERE id=?',(encode(lesson),u['lessonId']))
   _public(conn,'net-course-complete-'+key.replace('.','-'),{'id':'net-course-complete-'+key.replace('.','-'),'activity_type':'network_completion','study_date':study_clock.local_date(stamp).isoformat(),'title':u['title']+' — topic completed','summary':f"Recorded self-reported review of the videos and their paired Exam Cram passages for Network+ topic {u['objective']}. Completion is self-reported; understanding is assessed separately.",'topics':['Network+',u['objective'],u['focus']],'completed_lessons':1,'diagram_count':0,'featured_diagrams':[],'understanding':'not_assessed','active_duration_seconds':None,'observation_note':'Topic completion recorded separately from timed study sessions.','lesson_titles':[u['title']]},stamp)
  revision=expected+1
  conn.execute('INSERT INTO personal_course_progress VALUES (?,?,?,?) ON CONFLICT(course_id) DO UPDATE SET revision=excluded.revision,state_json=excluded.state_json,updated_at=excluded.updated_at',(COURSE_ID,revision,encode(state),stamp))
  conn.execute('INSERT INTO personal_course_events(course_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)',(COURSE_ID,revision,action,encode({'unit_id':key,'draft':draft,'checks':checks}),stamp));conn.commit()
  return {'progress':progress(conn)}
 except Exception:conn.rollback();raise

def ensure_others_paused(conn):
 if conn.execute("SELECT 1 FROM transcript_checks WHERE status='active' AND running_since IS NOT NULL LIMIT 1").fetchone() or conn.execute("SELECT 1 FROM guided_study_sessions WHERE status='active' AND tracking_state='running' AND deleted_at IS NULL LIMIT 1").fetchone():raise ApiError(409,'Pause the other study or assessment timer first')
END_REASONS = {'pause','finish','hidden','pagehide','leave','video_pause','video_ended','navigation','return_recovery','heartbeat_timeout','assessment_start','topic_change','manual_pause','unmount','route_leave','reload'}

def _context(u, value):
 """Resolve client selectors to bounded trusted source labels; no arbitrary text."""
 if value is None:return None
 if not isinstance(value,dict) or set(value)-{'stage','video_id','reading_index'}:raise ApiError(400,'Invalid study context')
 stage=value.get('stage');video_id=value.get('video_id');reading_index=value.get('reading_index',0)
 if stage not in ('watch','read','check') or type(reading_index) is not int:raise ApiError(400,'Invalid study context')
 video=next((v for v in u['videos'] if v['videoId']==video_id),None)
 if not video:raise ApiError(400,'Study context video is outside this topic')
 from . import guided_readings
 step=next((s for s in guided_readings._guides().get(u['id'],{}).get('steps',[]) if s['videoId']==video_id),None)
 if not step or not 0<=reading_index<len(step['readings']):raise ApiError(400,'Study context excerpt is outside this lesson')
 reading=step['readings'][reading_index]
 return {'stage':stage,'video_id':video_id,'reading_index':reading_index,'video_title':video['title'],'excerpt_heading':reading['heading'],'stable_id':reading['stableId'],'anchor':reading['anchor'],'guide_import_id':guided_readings.GUIDE_IMPORT_ID}

def _event_payload(u, body, action, received=None):
 result={}
 if action=='context' or 'context' in body:result['context']=_context(u,body.get('context'))
 if action in ('pause','finish'):
  reason=body.get('end_reason');result['end_reason']=reason if reason in END_REASONS else action
 if 'boundary_video_id' in body:
  video_id=body['boundary_video_id']
  if not isinstance(video_id,str) or video_id not in {v['videoId'] for v in u['videos']}:raise ApiError(400,'Boundary video is outside this topic')
  result['boundary_video_id']=video_id
 if received:result['received_at']=received
 return result

def _finish_session(conn,row,at,reason,action='finish',payload=None,recovery=False):
 """Caller owns the transaction. Closing never rewrites prior events or answers."""
 received=clock.iso(at)
 if recovery:
  at=clock.parse(row['last_seen_at']);seconds=row['active_seconds']
 else:
  if row['running_since']:
   from datetime import timedelta
   limit=clock.parse(row['last_seen_at'])+timedelta(seconds=clock.HEARTBEAT_HORIZON)
   if at>limit:at=limit;reason='heartbeat_timeout'
  seconds=clock.effective(row,at)
 stamp=clock.iso(at);history=row['history_session_id'];shared='net-course-session-'+row['id'];u=unit(conn,row['unit_id'])
 if history is None and seconds>=60:history=api_logic.create_session(conn,row['started_at'],seconds//60,notes=f"Network+ focused visit: {u['title']}; exact focused seconds={seconds}; session={row['id']}",commit=False)['id']
 zone=study_clock.study_zone();local=lambda value:clock.parse(value).astimezone(zone).replace(tzinfo=None).isoformat(timespec='seconds')
 _public(conn,shared,{'id':shared,'activity_type':'network_study','study_date':study_clock.local_date(stamp).isoformat(),'title':'Network+ focused study: '+u['title'],'summary':f"Recorded focused study time for Network+ topic {u['objective']}. Specific reading and video activity are recorded separately when observed.",'topics':['Network+',u['objective']],'completed_lessons':0,'diagram_count':0,'featured_diagrams':[],'understanding':'not_assessed','active_duration_seconds':seconds,'observation_note':'','lesson_titles':[u['title']],'timing':{'timezone':'America/Chicago','observed_start_local':None,'observed_end_local':None,'observed_seconds':None,'reported':None,'tracked':{'start_local':local(row['started_at']),'end_local':local(stamp),'active_seconds':seconds,'basis':'in_app_course_timer','approximate':recovery or reason=='heartbeat_timeout'}}},stamp)
 event=dict(payload or {});event.update(end_reason=reason,received_at=received);revision=row['revision']+1
 conn.execute("UPDATE network_course_sessions SET status='finished',revision=?,active_seconds=?,running_since=NULL,last_seen_at=?,finished_at=?,shared_update_id=?,history_session_id=? WHERE id=?",(revision,seconds,stamp,stamp,shared,history,row['id']))
 conn.execute('INSERT INTO network_course_session_events(session_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)',(row['id'],revision,action,encode(event),stamp))
 return serialize_session(conn.execute('SELECT * FROM network_course_sessions WHERE id=?',(row['id'],)).fetchone())

def start_session(conn,key,body=None):
 body=body or {};network_workspace.require_epoch(conn,body);u=unit(conn,key);context=_context(u,body.get('context'));visit_id=body.get('visit_id')
 if visit_id is not None:
  try:visit_id=str(uuid.UUID(visit_id))
  except (ValueError,TypeError,AttributeError):raise ApiError(400,'Invalid study visit identity')
 conn.execute('BEGIN IMMEDIATE')
 try:
  network_workspace.require_epoch(conn,body)
  if visit_id:
   saved=conn.execute("SELECT s.* FROM network_course_session_events e JOIN network_course_sessions s ON s.id=e.session_id WHERE e.action='start' AND json_extract(e.payload_json,'$.visit_id')=? LIMIT 1",(visit_id,)).fetchone()
   if saved:
    if saved['unit_id']!=key:raise ApiError(409,'This visit identity already belongs to another topic')
    conn.rollback();return serialize_session(saved)
  old=conn.execute("SELECT * FROM network_course_sessions WHERE status='active'").fetchone();at=clock.now()
  if old:
   stale=not old['running_since'] or (at-clock.parse(old['last_seen_at'])).total_seconds()>clock.HEARTBEAT_HORIZON
   if stale:_finish_session(conn,old,at,'heartbeat_timeout' if old['running_since'] else 'return_recovery',recovery=True)
   elif old['unit_id']==key and not visit_id:conn.rollback();return serialize_session(old)
   else:raise ApiError(409,'Finish the active Network+ visit before starting another')
  clock.recover_stale(conn,at)
  ensure_others_paused(conn);identity=uuid.uuid4().hex;stamp=clock.iso(at)
  conn.execute("INSERT INTO network_course_sessions(id,unit_id,status,revision,running_since,last_seen_at,started_at) VALUES (?,?,'active',1,?,?,?)",(identity,key,stamp,stamp,stamp))
  event={'context':context}
  if visit_id:event['visit_id']=visit_id
  conn.execute('INSERT INTO network_course_session_events(session_id,revision,action,payload_json,created_at) VALUES (?,1,?,?,?)',(identity,'start',encode(event),stamp));conn.commit();return serialize_session(conn.execute('SELECT * FROM network_course_sessions WHERE id=?',(identity,)).fetchone())
 except Exception:conn.rollback();raise

def mutate_session(conn,identity,payload):
 action=payload.get('action');expected=payload.get('expected_revision')
 if action not in ('heartbeat','pause','resume','finish','context') or type(expected) is not int:raise ApiError(400,'Invalid session action')
 conn.execute('BEGIN IMMEDIATE')
 try:
  row=conn.execute('SELECT * FROM network_course_sessions WHERE id=?',(identity,)).fetchone()
  if not row:raise ApiError(404,'Session not found')
  network_workspace.require_epoch(conn,payload)
  if row['status']=='finished':conn.rollback();return serialize_session(row)
  if row['revision']!=expected:raise ApiError(409,'Another tab changed the timer. Reload saved progress.')
  at=clock.now();u=unit(conn,row['unit_id']);event=_event_payload(u,payload,action)
  stale=bool(row['running_since']) and (at-clock.parse(row['last_seen_at'])).total_seconds()>clock.HEARTBEAT_HORIZON
  recovery=payload.get('end_reason')=='return_recovery' or not row['running_since']
  if action in ('pause','finish') or stale or (action=='resume' and recovery):
   reason=event.get('end_reason','heartbeat_timeout' if stale else 'return_recovery')
   result=_finish_session(conn,row,at,reason,action='pause' if action=='pause' else 'finish',payload=event,recovery=recovery or (stale and action not in ('pause','finish')))
   conn.commit();return result
  seconds=clock.effective(row,at);stamp=clock.iso(at);revision=row['revision']+1
  conn.execute('UPDATE network_course_sessions SET revision=?,active_seconds=?,running_since=?,last_seen_at=? WHERE id=?',(revision,seconds,stamp,stamp,identity))
  conn.execute('INSERT INTO network_course_session_events(session_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)',(identity,revision,action,encode(event),stamp));conn.commit();return serialize_session(conn.execute('SELECT * FROM network_course_sessions WHERE id=?',(identity,)).fetchone())
 except Exception:conn.rollback();raise


def import_sources(conn,root):
 root=Path(root);source=json.loads((root/'transcript-sources.json').read_text());course=json.loads(CATALOG.read_text());sha=hashlib.sha256(encode(course).encode()).hexdigest()
 old=conn.execute('SELECT course_sha256 FROM network_course_imports WHERE id=?',(IMPORT_ID,)).fetchone()
 if old:
  if old[0]!=sha:raise ValueError('Course changed: use a reviewed new version')
  return {'status':'already_imported','videos':87,'units':26}
 if len(source)!=87 or len({v['videoId'] for v in source})!=87 or len(course['units'])!=26:raise ValueError('Course source counts mismatch')
 byid={v['videoId']:v for v in source}
 for u in course['units']:
  for v in u['videos']:
   original=byid[v['videoId']]
   if hashlib.sha256(original['text'].encode()).hexdigest()!=v['sha256'] or original['sha256']!=v['sha256'] or not original['url'].startswith('https://www.professormesser.com/network-plus/n10-009/n10-009-video/'):raise ValueError('Transcript provenance mismatch')
  for reading in u['readings']:
   row=conn.execute('SELECT b.source_epub_sha256 FROM sections s JOIN books b ON b.id=s.book_id WHERE s.stable_id=?',(reading['stableId'],)).fetchone()
   if not row or row[0]!=course['bookSha256']:raise ValueError('Book reading identity mismatch')
 notebook.import_bundle(conn,root/'bundle')
 from . import lesson_review_bank
 lesson_review_bank.sync_catalogs(conn,root/'bundle/lesson_checks')
 with conn:
  conn.execute('INSERT INTO network_course_imports VALUES (?,?,?,?,?)',(IMPORT_ID,sha,encode(course),len(source),clock.iso(clock.now())))
  for v in source:conn.execute('INSERT INTO network_course_video_sources VALUES (?,?,?,?,?)',(v['videoId'],IMPORT_ID,encode({k:value for k,value in v.items() if k!='text'}),v['text'],v['sha256']))
 return {'status':'imported','videos':len(source),'units':len(course['units']),'questions':52,'learner_activity_created':False}
