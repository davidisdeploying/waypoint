"""Original lesson checks with revisioned answers and a bounded, pausable active timer."""
import json,uuid,math
from pathlib import Path
from datetime import datetime,timezone
from .api_logic import ApiError
from . import api_logic,study_clock,transcript_notebook as notebook,lesson_review_bank as bank,network_workspace
CATALOGS=Path(__file__).resolve().parents[1]/'sources/lesson_checks'
HEARTBEAT_HORIZON=40


def now():return datetime.now(timezone.utc)
def iso(value):return value.isoformat().replace('+00:00','Z')
def parse(value):return study_clock.parse_utc(value)
def load_catalog(lesson_id):
    # The caller's ID never becomes an unchecked filesystem path.
    path=next((p for p in CATALOGS.glob('*.json') if p.stem==lesson_id),None)
    if not path:raise ApiError(404,'A knowledge check has not been prepared for this lesson yet')
    return json.loads(path.read_text())
def effective(row,at=None):
    total=row['active_seconds']
    if row['running_since']:
        from datetime import timedelta
        horizon=parse(row['last_seen_at'])+timedelta(seconds=HEARTBEAT_HORIZON)
        total+=max(0,int((min(at or now(),horizon)-parse(row['running_since'])).total_seconds()))
    return total

def serialize(row):
    catalog=json.loads(row['catalog_json'])
    stale=bool(row['running_since'] and (now()-parse(row['last_seen_at'])).total_seconds()>HEARTBEAT_HORIZON)
    result={'id':row['id'],'lesson_id':row['lesson_id'],'title':catalog['title'],'scope':catalog['scope'],
            'mode':catalog.get('mode','lesson'),'status':row['status'],'revision':row['revision'],'answers':json.loads(row['answers_json']),
            'active_seconds':effective(row),'running':bool(row['running_since']) and not stale,
            'started_at':row['started_at'],'finished_at':row['finished_at'],
            'questions':[{k:q[k] for k in ('id','topic','prompt','options','lesson_id','lesson_title') if k in q} for q in catalog['questions']]}
    if row['status']=='completed':
        from . import question_review
        result['result']=json.loads(row['result_json'])
        for question, saved in zip(result['questions'], catalog['questions']):
            question['review_sources']=question_review.sources(saved, row['lesson_id'], row['id'])
    return result

def _ensure_active_lesson(conn,lesson_id):
    if not network_workspace.lesson_allowed(conn,lesson_id):raise ApiError(410,'This lesson belongs to a retired course')
    if network_workspace.is_restricted(conn) and not conn.execute('SELECT 1 FROM transcript_lessons WHERE id=?',(lesson_id,)).fetchone():raise ApiError(404,'Lesson not found')


def overview(conn,lesson_id):
    _ensure_active_lesson(conn,lesson_id)
    load_catalog(lesson_id)
    rows=conn.execute('SELECT * FROM transcript_checks WHERE lesson_id=? ORDER BY started_at DESC',(lesson_id,)).fetchall()
    return {'active':next((serialize(r) for r in rows if r['status']=='active' and json.loads(r['catalog_json']).get('mode')!='mixed'),None),
            'recent':[serialize(r) for r in rows if r['status']=='completed' and json.loads(r['catalog_json']).get('mode')!='mixed'][:5],
            'question_count':len(load_catalog(lesson_id)['questions'])}

def get(conn,identity):
    row=conn.execute('SELECT * FROM transcript_checks WHERE id=?',(identity,)).fetchone()
    if not row:raise ApiError(404,'Knowledge check not found')
    _ensure_active_lesson(conn,row['lesson_id'])
    for lesson_id in json.loads(row['catalog_json']).get('lesson_ids',[]):_ensure_active_lesson(conn,lesson_id)
    return serialize(row)

def review_overview(conn,certification=None):
    allowed={r['lesson_id'] for r in bank.candidates(conn,certification=certification)}
    rows=[r for r in conn.execute('SELECT * FROM transcript_checks ORDER BY started_at DESC') if r['lesson_id'] in allowed and all(lesson in allowed for lesson in json.loads(r['catalog_json']).get('lesson_ids',[r['lesson_id']]))]
    return {**bank.describe(conn,certification),'active':next((serialize(r) for r in rows if r['status']=='active'),None),
            'recent':[serialize(r) for r in rows if r['status']=='completed' and json.loads(r['catalog_json']).get('mode')=='mixed'][:5]}

def start_review(conn,body):
    network_workspace.require_epoch(conn,body)
    catalog=bank.draw(conn,body.get('count',5),body.get('lesson_id'),body.get('certification'))
    return start_catalog(conn,catalog['lesson_ids'][0],catalog,body)

def start(conn,lesson_id,body=None):
    _ensure_active_lesson(conn,lesson_id)
    return start_catalog(conn,lesson_id,load_catalog(lesson_id),body)

def start_catalog(conn,lesson_id,catalog,body=None):
    network_workspace.require_epoch(conn,body)
    _ensure_active_lesson(conn,lesson_id)
    for source_id in catalog.get('lesson_ids',[]):_ensure_active_lesson(conn,source_id)
    if not conn.execute('SELECT 1 FROM transcript_lessons WHERE id=?',(lesson_id,)).fetchone():raise ApiError(404,'Lesson not found')
    conn.execute('BEGIN IMMEDIATE')
    try:
        current=conn.execute("SELECT * FROM transcript_checks WHERE status='active'").fetchone()
        if current:
            old=json.loads(current['catalog_json']);mixed=catalog.get('mode')=='mixed'
            if (old.get('mode')=='mixed')!=mixed or (not mixed and current['lesson_id']!=lesson_id) or (mixed and old.get('certification_filter') != catalog.get('certification_filter')):
                raise ApiError(409,'Resume and finish your active check first; open Mixed review to find it')
            conn.rollback();return {**serialize(current),'visit_started':False}
        if conn.execute("SELECT 1 FROM guided_study_sessions WHERE status='active' AND tracking_state='running' LIMIT 1").fetchone():
            raise ApiError(409,'Pause the other running study timer before starting this check')
        if conn.execute("SELECT 1 FROM network_course_sessions WHERE status='active' AND running_since IS NOT NULL LIMIT 1").fetchone():raise ApiError(409,'Pause the Network+ course timer first')
        identity=uuid.uuid4().hex;stamp=iso(now())
        conn.execute("INSERT INTO transcript_checks(id,lesson_id,catalog_json,status,revision,running_since,last_seen_at,started_at) VALUES (?,?,?,'active',1,?,?,?)",(identity,lesson_id,notebook.encode(catalog),stamp,stamp,stamp))
        conn.execute("INSERT INTO transcript_check_events(check_id,revision,action,payload_json,created_at) VALUES (?,1,'start','{}',?)",(identity,stamp))
        conn.commit();return {**get(conn,identity),'visit_started':True}
    except Exception:conn.rollback();raise


def recover_stale(conn,at):
    """Inside the caller transaction, stop stale check clocks at last evidence."""
    for row in conn.execute("SELECT * FROM transcript_checks WHERE status='active' AND running_since IS NOT NULL").fetchall():
        if (at-parse(row['last_seen_at'])).total_seconds()<=HEARTBEAT_HORIZON:continue
        revision=row['revision']+1;stamp=row['last_seen_at']
        conn.execute('UPDATE transcript_checks SET revision=?,running_since=NULL WHERE id=?',(revision,row['id']))
        conn.execute('INSERT INTO transcript_check_events(check_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)',(row['id'],revision,'pause',notebook.encode({'end_reason':'heartbeat_timeout','received_at':iso(at)}),stamp))


def mutate(conn,identity,body):
    action=body.get('action');expected=body.get('expected_revision')
    if action not in ('heartbeat','pause','resume','answer','submit'):raise ApiError(400,'Unknown check action')
    if type(expected) is not int:raise ApiError(400,'expected_revision is required')
    conn.execute('BEGIN IMMEDIATE')
    try:
        row=conn.execute('SELECT * FROM transcript_checks WHERE id=?',(identity,)).fetchone()
        if not row:raise ApiError(404,'Knowledge check not found')
        network_workspace.require_epoch(conn,body)
        _ensure_active_lesson(conn,row['lesson_id'])
        for source_id in json.loads(row['catalog_json']).get('lesson_ids',[]):_ensure_active_lesson(conn,source_id)
        if row['status']=='completed':
            conn.rollback();return serialize(row)
        if row['revision']!=expected:raise ApiError(409,'Another tab updated this check; reload its saved state')
        at=now();received=iso(at);end_reason=body.get('end_reason')
        if action=='pause' and end_reason=='return_recovery':at=parse(row['last_seen_at'])
        elif action=='pause' and row['running_since'] and (at-parse(row['last_seen_at'])).total_seconds()>HEARTBEAT_HORIZON:
            from datetime import timedelta
            at=parse(row['last_seen_at'])+timedelta(seconds=HEARTBEAT_HORIZON);end_reason='heartbeat_timeout'
        stamp=iso(at);seconds=effective(row,at);catalog=json.loads(row['catalog_json']);answers=json.loads(row['answers_json'])
        running=bool(row['running_since']) and (at-parse(row['last_seen_at'])).total_seconds()<=HEARTBEAT_HORIZON
        if action=='resume':
            if conn.execute("SELECT 1 FROM network_course_sessions WHERE status='active' AND running_since IS NOT NULL LIMIT 1").fetchone():raise ApiError(409,'Pause the Network+ course timer first')
            running=True
        if action in ('pause','submit'):running=False
        if action=='answer':
            q=next((q for q in catalog['questions'] if q['id']==body.get('question_id')),None)
            choice=body.get('choice')
            if not q or type(choice) is not int or not 0<=choice<len(q['options']):raise ApiError(400,'Choose a valid answer')
            answers[q['id']]=choice
        result=None;history_id=None;shared_id=None
        if action=='submit':
            if any(q['id'] not in answers for q in catalog['questions']):raise ApiError(400,'Answer every question before finishing')
            correct=sum(answers[q['id']]==q['correct'] for q in catalog['questions']);total=len(catalog['questions'])
            result={'correct':correct,'total':total,'percent':round(100*correct/total),'scope':'lesson_review',
                    'feedback':[{'question_id':q['id'],'topic':q['topic'],'correct':answers[q['id']]==q['correct'],
                                 'chosen':answers[q['id']],'expected':q['correct'],'explanation':q['explanation']} for q in catalog['questions']],
                    'caveat':'This original lesson check is evidence about these questions, not official exam readiness or certified mastery.'}
            # Exact active seconds stay in this attempt. The legacy history stores whole completed minutes.
            if seconds>=60:
                history=api_logic.create_session(conn,row['started_at'],seconds//60,notes=f"Active in-app lesson knowledge check: {catalog['title']}; pauses excluded; exact seconds={seconds}; check={identity}",commit=False)
                history_id=history['id']
            lesson=conn.execute('SELECT import_id,payload_json FROM transcript_lessons WHERE id=?',(row['lesson_id'],)).fetchone()
            title=json.loads(lesson['payload_json'])['title'];shared_id='check-'+identity
            mixed=catalog.get('mode')=='mixed'
            lesson_ids=catalog.get('lesson_ids',[row['lesson_id']])
            lesson_titles=[json.loads(conn.execute('SELECT payload_json FROM transcript_lessons WHERE id=?',(lid,)).fetchone()[0])['title'] for lid in lesson_ids]
            zone=study_clock.study_zone()
            begin=parse(row['started_at']).astimezone(zone).replace(tzinfo=None).isoformat(timespec='seconds')
            finish=at.astimezone(zone).replace(tzinfo=None).isoformat(timespec='seconds')
            # Reuse only crops already deliberately published for this lesson's import.
            shared=notebook.shared_timeline(conn)['updates']
            featured=[a for u in shared for a in u.get('featured_diagrams',[])]
            selected=[]
            for a in featured:
                if a['asset_id'] not in {s['asset_id'] for s in selected} and any(conn.execute('SELECT 1 FROM transcript_media WHERE id=? AND lesson_id=?',(a['asset_id'],lid)).fetchone() for lid in lesson_ids):selected.append(a)
                if len(selected)==3:break
            publication={'id':shared_id,'activity_type':'mixed_review' if mixed else 'knowledge_check','study_date':study_clock.local_date(stamp).isoformat(),
                         'title':catalog['title']+' completed','summary':f"Completed an original {'mixed review across '+str(len(lesson_ids))+' saved lessons' if mixed else 'review of '+title}. Result: {correct} of {total} questions correct. This is lesson-check evidence, not certification mastery.",
                         'topics':list(dict.fromkeys(q['topic'] for q in catalog['questions']))[:8],
                         'completed_lessons':0,'diagram_count':len(selected),'understanding':'course_check_recorded',
                         'active_duration_seconds':seconds,'observation_note':'','lesson_titles':lesson_titles,'featured_diagrams':selected,
                         'assessment':{'correct':correct,'total':total,'percent':result['percent']},
                         'timing':{'timezone':'America/Chicago','observed_start_local':None,'observed_end_local':None,'observed_seconds':None,'reported':None,
                                   'tracked':{'start_local':begin,'end_local':finish,'active_seconds':seconds,'basis':'in_app_timer','approximate':False}}}
            conn.execute('INSERT INTO shared_learning_updates VALUES (?,?,?,?)',(shared_id,lesson['import_id'],notebook.encode(publication),stamp))
        revision=row['revision']+1
        conn.execute('UPDATE transcript_checks SET answers_json=?,status=?,revision=?,active_seconds=?,running_since=?,last_seen_at=?,finished_at=?,result_json=?,history_session_id=?,shared_update_id=? WHERE id=?',
                     (notebook.encode(answers),'completed' if action=='submit' else 'active',revision,seconds,stamp if running else None,stamp,stamp if result else None,notebook.encode(result) if result else None,history_id,shared_id,identity))
        event={k:body[k] for k in ('question_id','choice') if k in body}
        if action=='pause':event.update(end_reason=end_reason if end_reason in ('return_recovery','heartbeat_timeout','hidden','pagehide','leave','navigation','pause','unmount') else 'pause',received_at=received)
        conn.execute('INSERT INTO transcript_check_events(check_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)',(identity,revision,action,notebook.encode(event),stamp))
        conn.commit();return get(conn,identity)
    except Exception:conn.rollback();raise
