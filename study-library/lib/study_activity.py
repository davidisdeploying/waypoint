"""Exact interval union for first-party timers/playback; legacy evidence remains intact."""
from datetime import datetime,timedelta,timezone
import hashlib
from . import study_clock

def ts(value):
 parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
 if parsed.tzinfo is None:parsed=parsed.replace(tzinfo=timezone.utc)
 return parsed.timestamp()
def merge(windows):
 result=[]
 for start,end in sorted(windows):
  if end<=start:continue
  if result and start<=result[-1][1]:result[-1][1]=max(end,result[-1][1])
  else:result.append([start,end])
 return result
def seconds(windows):return sum(b-a for a,b in merge(windows))
def split_days(start,end):
 zone=study_clock.study_zone()
 while start<end:
  local=datetime.fromtimestamp(start,timezone.utc).astimezone(zone);next_day=datetime.combine(local.date()+timedelta(days=1),datetime.min.time(),zone).timestamp();stop=min(end,next_day)
  yield local.date().isoformat(),start,stop
  start=stop

def timer_windows(conn,kind=None):
 result=[]
 for typ,table,owner,events in [('network','network_course_sessions','session_id','network_course_session_events'),('assessment','transcript_checks','check_id','transcript_check_events')]:
  if kind and typ!=kind:continue
  by_id={}
  for e in conn.execute('SELECT '+owner+',action,created_at FROM '+events+' ORDER BY '+owner+',revision'):
   key=e[owner];prior=by_id.get(key);now=ts(e['created_at'])
   running=prior[1] if prior else False
   if prior and running:
    elapsed=max(0,now-prior[0]);credited=min(40,int(elapsed))
    if credited:result.append((prior[0],prior[0]+credited))
    if elapsed>40:running=False
   if e['action'] in ('start','resume'):running=True
   if e['action'] in ('pause','finish','submit'):running=False
   by_id[key]=(now,running)
 if not kind or kind=='guided':result.extend((r['start_at'],r['end_at']) for r in conn.execute("SELECT s.start_at,s.end_at FROM study_clock_segments s JOIN guided_study_sessions g ON s.owner_id=CAST(g.id AS TEXT) WHERE s.owner_type='guided' AND g.deleted_at IS NULL AND g.status!='abandoned'"))
 return result

def record_guided(conn,row,end):
 if row['tracking_state']!='running' or not row['resumed_at']:return
 begin=ts(row['resumed_at']);finish=end.timestamp() if isinstance(end,datetime) else ts(end)
 if finish<=begin:return
 identity=hashlib.sha256(f"guided:{row['id']}:{begin}:{finish}".encode()).hexdigest()
 conn.execute('INSERT OR IGNORE INTO study_clock_segments VALUES (?,?,?,?,?)',(identity,'guided',str(row['id']),begin,finish))

def enabled(conn):
 from . import network_workspace
 active=network_workspace.config(conn)
 return bool(conn.execute('SELECT 1 FROM network_watch_sessions LIMIT 1').fetchone() or (active and conn.execute('SELECT 1 FROM companion_events WHERE epoch=? LIMIT 1',(active['epoch'],)).fetchone()))
def summary(conn,since=None):
 from . import skillbuilder_companion
 windows=timer_windows(conn);watch=[(r['start_at'],r['end_at']) for r in conn.execute('SELECT start_at,end_at FROM network_watch_intervals')];external=skillbuilder_companion.windows(conn);combined=merge(windows+watch+external);days={}
 for a,b in combined:
  for day,lo,hi in split_days(a,b):days[day]=days.get(day,0)+(hi-lo)
 owned=set()
 for table in ('network_course_sessions','transcript_checks','guided_study_sessions'):
  for row in conn.execute('SELECT * FROM '+table):
   if table=='guided_study_sessions' and (row['deleted_at'] or row['status']=='abandoned'):continue
   if row['history_session_id'] is not None:owned.add(row['history_session_id'])
   # Legacy guided timers lack segment history. Keep their known seconds as prior measured evidence.
   if table=='guided_study_sessions' and row['active_seconds']>0:
    measured=seconds([(r['start_at'],r['end_at']) for r in conn.execute("SELECT s.start_at,s.end_at FROM study_clock_segments s JOIN guided_study_sessions g ON s.owner_id=CAST(g.id AS TEXT) WHERE s.owner_type='guided' AND g.deleted_at IS NULL AND g.status!='abandoned' AND owner_id=?",(str(row['id']),))]);remainder=max(0,row['active_seconds']-measured)
    day=study_clock.local_date(row['started_at']).isoformat();days[day]=days.get(day,0)+remainder
 reported=0
 for row in conn.execute('SELECT id,occurred_at,duration_minutes FROM study_sessions'):
  if row['id'] in owned:continue
  day=study_clock.local_date(row['occurred_at']).isoformat();value=row['duration_minutes']*60;days[day]=days.get(day,0)+value;reported+=value
 cutoff=str(since)[:10] if since else None
 if cutoff:days={d:s for d,s in days.items() if d>=cutoff}
 return {'studySeconds':round(sum(days.values()),3),'watchSeconds':round(seconds(watch),3),'timerSeconds':round(seconds(windows),3),'companionSeconds':round(seconds(external),3),'overlapSeconds':round(seconds(watch)+seconds(windows)+seconds(external)-seconds(combined),3),'reportedLegacySeconds':reported,'byDay':{d:round(s,3) for d,s in sorted(days.items())},'basis':'legacy_reported_time_plus_union_of_first_party_activity','historyRowsRewritten':False}

def course_summary(conn):
 watch=[(r['start_at'],r['end_at']) for r in conn.execute('SELECT start_at,end_at FROM network_watch_intervals')];focus=timer_windows(conn,'network')
 return {'studySeconds':round(seconds(watch+focus),3),'focusSeconds':round(seconds(focus),3),'overlapSeconds':round(seconds(watch)+seconds(focus)-seconds(watch+focus),3)}
