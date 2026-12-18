"""Immutable first-party playback telemetry, including idempotent delayed mobile sync."""
import hashlib,json,math,re,time
from datetime import datetime,timezone
from .api_logic import ApiError
from . import network_course,study_clock,study_activity,network_workspace
REASONS={'play','playing','pause','seeking','seeked','ratechange','waiting','stalled','sample','visibility','fullscreen','pip','ended','finish','pagehide','buffered'}
def stamp():return datetime.now(timezone.utc).isoformat()
def epoch(value):
 try:
  parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
  if parsed.tzinfo is None:raise ValueError('Timezone required')
  return parsed.timestamp()
 except (ValueError,TypeError,AttributeError):raise ApiError(400,'Invalid playback timestamp')
def number(v,lo,hi):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not lo<=v<=hi:raise ApiError(400,'Invalid playback measurement')
 return float(v)
def uid(v):
 if not isinstance(v,str) or not re.fullmatch(r'[a-f0-9]{32}',v):raise ApiError(400,'Invalid telemetry identity')
 return v

def merge(ranges):
 out=[]
 for a,b in sorted(ranges):
  if b<=a:continue
  if out and a<=out[-1][1]+.0001:out[-1][1]=max(b,out[-1][1])
  else:out.append([a,b])
 return out
def length(ranges):return sum(b-a for a,b in merge(ranges))

def _rebuild(conn,session_id):
 rows=conn.execute('SELECT * FROM network_watch_events WHERE session_id=? ORDER BY sequence',(session_id,)).fetchall();events=[json.loads(r['payload_json']) for r in rows];first,last=events[0],events[-1];total=media=reconstructed=0.;intervals=[]
 for a,b in zip(events,events[1:]):
  if b['sequence']!=a['sequence']+1:continue
  if not a['playing'] or a['buffering'] or a['seeking'] or not(a['visible'] or a['pip'] or a['fullscreen']):continue
  dt=(b['monoMs']-a['monoMs'])/1000;wall=epoch(b['recordedAt'])-epoch(a['recordedAt']);reconcile=False
  if wall>dt+2 and (a['pip'] or a['fullscreen']):dt=wall;reconcile=True
  if not 0<dt<=43200:continue
  end=b.get('beforeSeekPosition',b['position']) if b['reason']=='seeking' else b['position'];delta=end-a['position']
  if delta<=0 or delta>dt*a['rate']+max(1,dt*.05):continue
  active=min(dt,delta/a['rate']);start=epoch(a['recordedAt']);finish=start+active
  if active<=0:continue
  reconstructed_flag=reconcile or dt>15
  total+=active;media+=delta;reconstructed+=active if reconstructed_flag else 0
  intervals.append((session_id+':'+str(a['sequence'])+':'+str(b['sequence']),session_id,first['videoId'],start,finish,a['position'],end,int(reconstructed_flag)))
 complete=len(events)==last['sequence']+1 and first['sequence']==0
 status='finished' if complete and last['reason'] in ('ended','finish','pagehide') else 'paused' if complete and not last['playing'] else 'recording' if complete else 'syncing'
 meta={'eventCount':len(events),'lastSequence':last['sequence'],'contiguous':complete,'lastPosition':last['position'],'lastReason':last['reason'],'deviceId':first['deviceId']}
 conn.execute('INSERT INTO network_watch_sessions VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET last_recorded_at=excluded.last_recorded_at,watch_seconds=excluded.watch_seconds,media_seconds=excluded.media_seconds,reconstructed_seconds=excluded.reconstructed_seconds,status=excluded.status,metadata_json=excluded.metadata_json',(session_id,first['videoId'],first['deviceId'],first['recordedAt'],last['recordedAt'],total,media,reconstructed,status,json.dumps(meta)))
 conn.executemany('INSERT OR IGNORE INTO network_watch_intervals VALUES (?,?,?,?,?,?,?,?)',intervals)

def ingest(conn,body):
 device_id=uid(body.get('deviceId'));device=body.get('device',{});events=body.get('events')
 if not isinstance(device,dict) or len(json.dumps(device))>5000 or not isinstance(events,list) or not 1<=len(events)<=100:raise ApiError(400,'Invalid telemetry batch')
 workspace=network_workspace.config(conn);discarded=[]
 if workspace:
  current=[];reset_at=epoch(workspace['resetAt'])
  for e in events:
   if not isinstance(e,dict):raise ApiError(400,'Invalid playback event')
   uid(e.get('eventId'))
   if e.get('workspaceEpoch')!=workspace['epoch'] or epoch(e.get('recordedAt'))<reset_at:discarded.append(e['eventId'])
   else:current.append(e)
  events=current
  if not events:return {'savedEventIds':list(dict.fromkeys(discarded)),'discardedEventIds':list(dict.fromkeys(discarded)),'discardReason':'workspace_reset','sessions':[],'summary':summary(conn)}
 normalized=[];at=time.time();sessions={};batch_keys={}
 for event in events:
  if not isinstance(event,dict):raise ApiError(400,'Invalid playback event')
  e=dict(event);uid(e.get('eventId'));uid(e.get('sessionId'))
  if e.get('deviceId')!=device_id or e.get('reason') not in REASONS or type(e.get('sequence')) is not int or not 0<=e['sequence']<=1_000_000:raise ApiError(400,'Invalid playback sequence/reason')
  asset=conn.execute('SELECT metadata_json FROM network_video_assets WHERE video_id=?',(e.get('videoId'),)).fetchone()
  if not asset:raise ApiError(404,'Video is not registered for playback')
  asset=json.loads(asset[0]);number(e.get('position'),0,asset['durationSeconds']+2);number(e.get('monoMs'),0,10**13);number(e.get('rate'),.25,4)
  if 'beforeSeekPosition' in e:number(e['beforeSeekPosition'],0,asset['durationSeconds']+2)
  if not 0<=epoch(e.get('recordedAt'))<=at+120:raise ApiError(400,'Playback clock needs resynchronization')
  for key in ('playing','buffering','seeking','visible','pip','fullscreen'):
   if type(e.get(key)) is not bool:raise ApiError(400,'Invalid playback state')
  identity=(e['videoId'],device_id);old=sessions.setdefault(e['sessionId'],identity)
  if old!=identity:raise ApiError(409,'A playback session cannot change video or device')
  existing=conn.execute('SELECT video_id,device_id FROM network_watch_events WHERE session_id=? LIMIT 1',(e['sessionId'],)).fetchone()
  if existing and tuple(existing)!=identity:raise ApiError(409,'Playback identity is immutable')
  raw=json.dumps(e,sort_keys=True,separators=(',',':'))
  prior=conn.execute('SELECT event_id,payload_json FROM network_watch_events WHERE event_id=? OR (session_id=? AND sequence=?)',(e['eventId'],e['sessionId'],e['sequence'])).fetchone()
  if prior and (prior['event_id']!=e['eventId'] or prior['payload_json']!=raw):raise ApiError(409,'A saved playback event cannot be replaced')
  for key in (e['eventId'],e['sessionId']+':'+str(e['sequence'])):
   if key in batch_keys and batch_keys[key]!=raw:raise ApiError(409,'Conflicting events inside batch')
   batch_keys[key]=raw
  normalized.append((e,raw))
 conn.execute('BEGIN IMMEDIATE')
 try:
  now=stamp();conn.execute('INSERT INTO network_watch_devices VALUES (?,?,?,?) ON CONFLICT(device_id) DO UPDATE SET metadata_json=excluded.metadata_json,last_seen_at=excluded.last_seen_at',(device_id,json.dumps(device,sort_keys=True),now,now))
  for e,raw in normalized:
   prior=conn.execute('SELECT event_id,payload_json FROM network_watch_events WHERE event_id=? OR (session_id=? AND sequence=?)',(e['eventId'],e['sessionId'],e['sequence'])).fetchone()
   if prior and (prior['event_id']!=e['eventId'] or prior['payload_json']!=raw):raise ApiError(409,'A saved playback event cannot be replaced')
   identity=conn.execute('SELECT video_id,device_id FROM network_watch_events WHERE session_id=? LIMIT 1',(e['sessionId'],)).fetchone()
   if identity and tuple(identity)!=(e['videoId'],device_id):raise ApiError(409,'Playback identity is immutable')
   conn.execute('INSERT OR IGNORE INTO network_watch_events VALUES (?,?,?,?,?,?,?,?)',(e['eventId'],e['sessionId'],e['videoId'],device_id,e['sequence'],e['recordedAt'],now,raw))
  for session_id in sessions:_rebuild(conn,session_id)
  conn.commit()
 except Exception:conn.rollback();raise
 return {'savedEventIds':list(dict.fromkeys(discarded+[e['eventId'] for e,_ in normalized])),'discardedEventIds':list(dict.fromkeys(discarded)),'sessions':[dict(conn.execute('SELECT id,watch_seconds,media_seconds,reconstructed_seconds,status,metadata_json FROM network_watch_sessions WHERE id=?',(s,)).fetchone()) for s in sessions],'summary':summary(conn)}

def summary(conn,video_id=None):
 where=' WHERE video_id=?' if video_id else '';params=(video_id,) if video_id else ()
 rows=conn.execute('SELECT start_at,end_at,media_start,media_end,video_id,reconstructed FROM network_watch_intervals'+where,params).fetchall();by_video={}
 for r in rows:by_video.setdefault(r['video_id'],[]).append((r['media_start'],r['media_end']))
 unique=sum(length(v) for v in by_video.values());played=sum(r['media_end']-r['media_start'] for r in rows)
 return {'watchSeconds':round(length([(r['start_at'],r['end_at']) for r in rows]),3),'uniqueContentSeconds':round(unique,3),'repeatContentSeconds':round(max(0,played-unique),3),'reconstructedSeconds':round(length([(r['start_at'],r['end_at']) for r in rows if r['reconstructed']]),3),'videosWithPlayback':len(by_video),'eventCount':conn.execute('SELECT count(*) FROM network_watch_events'+where,params).fetchone()[0],'measurement':'first_party_playback_activity','attentionClaim':False}

def shared_updates(conn):
 cat=network_course.catalog(conn);video_unit={v['videoId']:u for u in cat['units'] for v in u['videos']};groups={}
 for row in conn.execute('SELECT * FROM network_watch_intervals ORDER BY start_at'):
  u=video_unit.get(row['video_id'])
  if u:
   for d,begin,end in study_activity.split_days(row['start_at'],row['end_at']):
    part=dict(row);part.update(start_at=begin,end_at=end);groups.setdefault((d,u['id']),{'unit':u,'rows':[]})['rows'].append(part)
 updates=[]
 for (day,key),g in groups.items():
  rows=g['rows'];seconds=round(length([(r['start_at'],r['end_at']) for r in rows]));begin=min(r['start_at'] for r in rows);end=max(r['end_at'] for r in rows);u=g['unit'];zone=study_clock.study_zone();local=lambda t:datetime.fromtimestamp(t,timezone.utc).astimezone(zone).replace(tzinfo=None).isoformat(timespec='seconds')
  updates.append({'id':'net-video-'+day+'-'+key.replace('.','-'),'activity_type':'network_video_watch','study_date':day,'title':'Network+ video study: '+u['title'],'summary':'Recorded active video playback. Watch time and overlapping focus or assessment time count once in total study time. Video coverage and lesson completion remain separate.','topics':['Network+',u['objective']],'completed_lessons':0,'diagram_count':0,'featured_diagrams':[],'understanding':'not_assessed','active_duration_seconds':seconds,'observation_note':'First-party playback telemetry; brief browser interruptions may limit precision.','lesson_titles':[u['title']],'timing':{'timezone':'America/Chicago','observed_start_local':None,'observed_end_local':None,'observed_seconds':None,'reported':None,'tracked':{'start_local':local(begin),'end_local':local(end),'active_seconds':seconds,'basis':'in_app_video_playback','approximate':any(r['reconstructed'] for r in rows)}}})
 return updates
