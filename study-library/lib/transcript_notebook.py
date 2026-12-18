"""Preserved learner transcripts, anchored images, and ungraded retrieval attempts."""
import copy
import hashlib
import json
import re
from pathlib import Path
from .api_logic import ApiError, now_iso
from . import waypoint_state, api_logic, network_workspace


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(value).hexdigest()


def _payloads(conn, table):
    return [json.loads(r['payload_json']) for r in conn.execute(f'SELECT payload_json FROM {table} ORDER BY id')]


def overview(conn, query='', certification=None):
    scoped=[];import_ids=set()
    for row in conn.execute('SELECT id,import_id,payload_json FROM transcript_lessons ORDER BY id'):
        value=json.loads(row['payload_json'])
        if network_workspace.lesson_allowed(conn,row['id']) and network_workspace.certification_matches(row['id'],value,certification):
            scoped.append(value);import_ids.add(row['import_id'])
    lesson_ids={l['id'] for l in scoped}
    q=str(query).strip().casefold()[:200]
    lessons=[l for l in scoped if not q or q in (l.get('title','')+' '+l.get('summary','')+' '+l.get('transcript','')).casefold()]
    imports=[json.loads(r['manifest_json']) for r in conn.execute('SELECT id,manifest_json FROM transcript_imports ORDER BY imported_at DESC') if r['id'] in import_ids]
    latest=imports[0] if imports else {}
    events=[]
    for row in conn.execute('SELECT id,import_id,payload_json FROM transcript_study_events ORDER BY id'):
        if row['import_id'] not in import_ids:continue
        event=json.loads(row['payload_json'])
        report=conn.execute('SELECT r.payload_json FROM transcript_time_reports r JOIN shared_learning_updates u ON u.id=r.update_id WHERE u.import_id=? LIMIT 1',(row['import_id'],)).fetchone()
        event['reported_time']=json.loads(report[0]) if report else None;events.append(event)
    completed=[r for r in conn.execute("SELECT * FROM transcript_checks WHERE status='completed' ORDER BY finished_at DESC") if r['lesson_id'] in lesson_ids and all(identity in lesson_ids for identity in json.loads(r['catalog_json']).get('lesson_ids',[r['lesson_id']]))]
    latest_check={k:completed[0][k] for k in ('id','lesson_id','result_json','active_seconds','finished_at')} if completed else None
    attempts=sum(1 for r in conn.execute('SELECT p.lesson_id FROM transcript_attempts a JOIN transcript_prompts p ON p.id=a.prompt_id') if r[0] in lesson_ids)
    return {'lessons':[{k:l[k] for k in ('id','title','certification','domain','learning_status')} for l in lessons],
            'events':events,'asset_count':sum(1 for r in conn.execute('SELECT lesson_id FROM transcript_media') if r[0] in lesson_ids),
            'check_count':len(completed),'latest_check':latest_check,'attempt_count':attempts,'understanding':'not_assessed',
            'completed_count':sum(l['learning_status'].startswith('completed_') for l in scoped),
            'attachments':[{'id':r['id'],**json.loads(r['payload_json'])} for r in conn.execute('SELECT id,import_id,payload_json FROM transcript_attachments ORDER BY id') if r['import_id'] in import_ids],
            'next_action':latest.get('next_action'),'study_plan':latest.get('study_plan')}


def lesson(conn, lesson_id):
    if not network_workspace.lesson_allowed(conn,lesson_id):raise ApiError(410,'This lesson belongs to a retired course')
    row = conn.execute('SELECT payload_json FROM transcript_lessons WHERE id=?', (lesson_id,)).fetchone()
    if not row:
        raise ApiError(404, 'Lesson not found')
    item = json.loads(row['payload_json'])
    item['objectives'] = json.loads(item['objectives_json'])
    item['clarifications'] = json.loads(item['clarifications_json'])
    item['media'] = []
    for row in conn.execute('SELECT m.id, m.payload_json, l.start_char, l.end_char, l.anchor_quote FROM transcript_media m JOIN transcript_links l ON l.asset_id=m.id WHERE m.lesson_id=? ORDER BY l.start_char, m.id', (lesson_id,)):
        a = json.loads(row['payload_json'])
        a.update(start_char=row['start_char'], end_char=row['end_char'], anchor_quote=row['anchor_quote'],
                 crop_url=f"/api/v2/study/transcript-notebook/media/{row['id']}/crop",
                 original_url=f"/api/v2/study/transcript-notebook/media/{row['id']}/original")
        item['media'].append(a)
    latest=conn.execute("SELECT id,result_json,active_seconds,finished_at FROM transcript_checks WHERE lesson_id=? AND status='completed' AND COALESCE(json_extract(catalog_json,'$.mode'),'lesson')<>'mixed' ORDER BY finished_at DESC LIMIT 1",(lesson_id,)).fetchone()
    item['latest_check']=dict(latest) if latest else None
    item['prompts'] = []
    for row in conn.execute('SELECT id,payload_json FROM transcript_prompts WHERE lesson_id=? ORDER BY id', (lesson_id,)):
        p = json.loads(row['payload_json'])
        # The teaching guidance is server-side until the learner submits an answer.
        prompt = {'id': p['id'], 'prompt': p['prompt']}
        prompt['attempts'] = [dict(a) for a in conn.execute('SELECT id,answer,created_at FROM transcript_attempts WHERE prompt_id=? ORDER BY id', (p['id'],))]
        if prompt['attempts']:
            prompt['answer_guidance'] = p['answer_guidance']
        item['prompts'].append(prompt)
    return item


def media(conn, asset_id, variant):
    column = {'original':'original_png', 'crop':'cropped_png'}.get(variant)
    if not column:
        raise ApiError(404, 'Image not found')
    row = conn.execute(f'SELECT {column},lesson_id FROM transcript_media WHERE id=?', (asset_id,)).fetchone()
    if row and not network_workspace.lesson_allowed(conn,row['lesson_id']):raise ApiError(410,'This image belongs to a retired course')
    if not row:
        raise ApiError(404, 'Image not found')
    return row[0]


def save_attempt(conn, prompt_id, body):
    network_workspace.require_epoch(conn, body)
    answer = body.get('answer')
    request_id = body.get('request_id')
    if not isinstance(answer, str) or not answer.strip() or len(answer) > 20000:
        raise ApiError(400, 'Write an answer of 1 to 20,000 characters')
    if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9-]{8,100}', request_id):
        raise ApiError(400, 'A stable request_id is required')
    row = conn.execute('SELECT payload_json,lesson_id FROM transcript_prompts WHERE id=?', (prompt_id,)).fetchone()
    if not row:
        raise ApiError(404, 'Question not found')
    if not network_workspace.lesson_allowed(conn,row['lesson_id']):
        raise ApiError(410, 'This question belongs to a retired course')
    conn.execute('BEGIN IMMEDIATE')
    try:
        existing = conn.execute('SELECT prompt_id,answer FROM transcript_attempts WHERE request_id=?', (request_id,)).fetchone()
        if existing and (existing['prompt_id'] != prompt_id or existing['answer'] != answer):
            raise ApiError(409, 'This request already saved a different answer')
        if not existing:
            conn.execute('INSERT INTO transcript_attempts(prompt_id,request_id,answer,created_at) VALUES (?,?,?,?)', (prompt_id,request_id,answer,now_iso()))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {'saved': True, 'understanding': 'not_assessed', 'answer_guidance': json.loads(row[0])['answer_guidance']}


def import_bundle(conn, root):
    """Offline local admin interface; validate completely before the atomic insert."""
    root = Path(root).resolve()
    raw = (root/'records.json').read_bytes()
    data = json.loads(raw)
    if network_workspace.is_restricted(conn) and (not data.get('lessons') or any(not network_workspace.lesson_allowed(conn,l.get('id','')) for l in data['lessons'])):
        raise ApiError(410, 'This workspace accepts Network+ lessons only')
    import_id = data['import_id']
    if not re.fullmatch(r'[a-z0-9-]{1,100}', import_id):
        raise ValueError('Invalid import id')
    bundle_hash = digest(raw)
    existing = conn.execute('SELECT sha256 FROM transcript_imports WHERE id=?', (import_id,)).fetchone()
    if existing:
        if existing[0] != bundle_hash:
            raise ValueError('Import identity already contains different records; preserve it and use a new identity')
        return {'import_id': import_id, 'status': 'already_imported', 'sha256': bundle_hash}
    lessons = {l['id']: l for l in data['lessons']}
    if len(lessons) != len(data['lessons']):
        raise ValueError('Duplicate lessons')
    for l in lessons.values():
        if digest(l['transcript'].encode()) != l['transcript_sha256']:
            raise ValueError('Transcript hash mismatch')
        json.loads(l['objectives_json']); json.loads(l['clarifications_json'])
        if 'understanding_not_assessed' not in l['learning_status']:
            raise ValueError('Imported attendance cannot establish understanding')
    links = {a['asset_id']:a for a in data['media_transcript_links']}
    assets = []
    for a in data['media_assets']:
        anchor = links[a['id']]
        text = lessons[a['lesson_id']]['transcript']
        if anchor['lesson_id'] != a['lesson_id'] or text[anchor['start_char']:anchor['end_char']] != anchor['anchor_quote']:
            raise ValueError('Transcript anchor mismatch')
        blobs = []
        for field,hash_field in [('original_path','source_sha256'),('crop_path','crop_sha256')]:
            path = (root/a[field]).resolve()
            if root not in path.parents or not path.is_file() or path.stat().st_size > 20_000_000:
                raise ValueError('Invalid media path or size')
            blob = path.read_bytes()
            if not blob.startswith(b'\x89PNG\r\n\x1a\n') or digest(blob) != a[hash_field]:
                raise ValueError('PNG checksum mismatch')
            blobs.append(blob)
        assets.append((a,blobs))
    if len(links) != len(assets):
        raise ValueError('Every media link needs an asset')
    for e in data['study_events']:
        if e['active_duration_seconds'] is not None:
            raise ValueError('Screenshot observations do not establish active time')
        # Remove dead scratch-path references from the imported derivative, keep the source export separately.
        evidence = json.loads(e['evidence_json'])
        for a in evidence.get('screenshots',[]):
            a.pop('crop', None)
        e['evidence_json'] = encode(evidence)
    attachments=[]
    for a in data.get('attachments',[]):
        path=(root/a['path']).resolve()
        if root not in path.parents or not path.is_file() or path.stat().st_size>20_000_000:
            raise ValueError('Invalid attachment path or size')
        blob=path.read_bytes()
        if digest(blob)!=a['sha256']:raise ValueError('Attachment checksum mismatch')
        attachments.append((a,blob))
    public_updates=[]
    for update in data.get('public_updates',[]):
        # Build an allowlisted projection instead of copying arbitrary source dictionaries to the public API.
        ids=update['lesson_ids']
        if not isinstance(ids,list) or not ids or any(i not in lessons for i in ids):raise ValueError('Invalid public lesson links')
        title=update['title']; summary=update['summary']; topics=update['topics']
        if not isinstance(title,str) or len(title)>200 or not isinstance(summary,str) or len(summary)>1200:
            raise ValueError('Public summary exceeds bounds')
        if not isinstance(topics,list) or len(topics)>12 or any(not isinstance(t,str) or len(t)>120 for t in topics):
            raise ValueError('Invalid public topics')
        from datetime import date
        study_date=date.fromisoformat(update['study_date']).isoformat()
        completed=sum(lessons[i]['learning_status'].startswith('completed_') for i in ids)
        public_updates.append(dict(id=update['id'],study_date=study_date,title=title,summary=summary,topics=topics,
            completed_lessons=completed,lesson_titles=[lessons[i]['title'] for i in ids],
            diagram_count=sum(a['lesson_id'] in ids for a,_ in assets),understanding='not_assessed',active_duration_seconds=None,
            observation_note=update.get('observation_note','')[:300]))
    manifest = {k:data.get(k) for k in ('next_action','next_action_basis','study_plan','metadata')}
    manifest['original_waypoint_state'] = waypoint_state.get(conn)
    conn.execute('BEGIN IMMEDIATE')
    try:
        conn.execute('INSERT INTO transcript_imports VALUES (?,?,?,?)', (import_id,bundle_hash,now_iso(),encode(manifest)))
        for l in lessons.values():
            conn.execute('INSERT INTO transcript_lessons VALUES (?,?,?)', (l['id'],import_id,encode(l)))
        for a,blobs in assets:
            conn.execute('INSERT INTO transcript_media VALUES (?,?,?,?,?)', (a['id'],a['lesson_id'],encode(a),*blobs))
            link = links[a['id']]
            conn.execute('INSERT INTO transcript_links VALUES (?,?,?,?,?)', (a['id'],a['lesson_id'],link['start_char'],link['end_char'],link['anchor_quote']))
        for p in data['review_prompts']:
            conn.execute('INSERT INTO transcript_prompts VALUES (?,?,?)', (p['id'],p['lesson_id'],encode(p)))
        for e in data['study_events']:
            conn.execute('INSERT INTO transcript_study_events VALUES (?,?,?)', (e['id'],import_id,encode(e)))
        for a,blob in attachments:
            conn.execute('INSERT INTO transcript_attachments VALUES (?,?,?,?)',(a['id'],import_id,encode({k:v for k,v in a.items() if k!='path'}),blob))
        for update in public_updates:
            source_update=next(u for u in data['public_updates'] if u['id']==update['id'])
            update['featured_diagrams']=_checked_featured(conn,import_id,source_update.get('featured_diagrams',[]))
            conn.execute('INSERT INTO shared_learning_updates VALUES (?,?,?,?)',(update['id'],import_id,encode(update),now_iso()))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {'status':'imported','import_id':import_id,'sha256':bundle_hash,'lessons':len(lessons),'assets':len(assets)}


def activate_aws_journey(conn):
    """Use the validated revisioned state interface; preserve previous learning and goals."""
    if network_workspace.is_restricted(conn):
        raise ApiError(410, 'Activate the current course through the governed workspace state update')
    envelope = waypoint_state.get(conn)
    if not envelope:
        raise ValueError('Journey must already be initialized')
    state = copy.deepcopy(envelope['state'])
    identity = 'aws-clf-c02'
    if any(c['id'] == identity for c in state['certs']):
        return {'status':'already_present','revision':envelope['revision']}
    for cert in state['certs']:
        if cert['status'] == 'studying':
            cert['status'] = 'paused'
    # Course length is a planning floor, not an exam-readiness claim. No fee or transfer award inferred.
    state['certs'].insert(0,dict(id=identity,order=0,kind='AWS',name='AWS Certified Cloud Practitioner',code='CLF-C02',price=0,clears='Transfer credit and exam fee unverified',cu=0,wlo=6.5,whi=10,status='studying',exam='',started='2026-11-10',estHoursLow=32.333,estHoursHigh=50,actualHours=None,**{'pass':''}))
    result = waypoint_state.save(conn,state,envelope['revision'])
    return {'status':'activated','revision':result['revision']}


def _checked_featured(conn, import_id, entries):
    if not isinstance(entries,list) or len(entries)>3:
        raise ApiError(400,'Choose at most three diagrams')
    result=[]; seen=set()
    for item in entries:
        asset_id=item.get('asset_id')
        row=conn.execute('SELECT m.payload_json FROM transcript_media m JOIN transcript_lessons l ON l.id=m.lesson_id WHERE m.id=? AND l.import_id=?',(asset_id,import_id)).fetchone()
        if not row or asset_id in seen:raise ApiError(400,'Unknown, duplicate or unrelated diagram')
        a=json.loads(row[0]);caption=item.get('caption',a['title'])
        if not isinstance(caption,str) or len(caption)>400:raise ApiError(400,'Invalid diagram caption')
        seen.add(asset_id)
        result.append({'asset_id':asset_id,'title':a['title'],'alt_text':a['alt_text'],'caption':caption,
                       'url':f'/api/v2/study/learning-timeline/media/{asset_id}'})
    return result


def set_shared_presentation(conn, update_id, payload, expected_revision):
    row=conn.execute('SELECT import_id FROM shared_learning_updates WHERE id=?',(update_id,)).fetchone()
    if not row:raise ApiError(404,'Study update not found')
    featured=_checked_featured(conn,row[0],payload.get('featured_diagrams',[]))
    reported=payload.get('reported_time')
    if reported is not None:
        from datetime import datetime
        if not isinstance(reported,dict) or reported.get('basis')!='user_report':
            raise ApiError(400,'Actual study time requires a user report')
        seconds=reported.get('active_seconds')
        if type(seconds) is not int or not 0<seconds<=86400:raise ApiError(400,'Invalid reported study duration')
        for key in ('start_local','end_local'):
            if reported.get(key) is not None:datetime.fromisoformat(reported[key])
        reported={k:reported.get(k) for k in ('start_local','end_local','active_seconds','basis','approximate')}
    prior_report=conn.execute('SELECT payload_json FROM transcript_time_reports WHERE update_id=?',(update_id,)).fetchone()
    if reported is None and prior_report:reported=json.loads(prior_report[0])
    selected={'featured_diagrams':featured,'reported_time':reported}
    encoded=encode(selected)
    conn.execute('BEGIN IMMEDIATE')
    try:
        previous=conn.execute('SELECT revision,payload_json FROM shared_learning_update_presentations WHERE update_id=? ORDER BY revision DESC LIMIT 1',(update_id,)).fetchone()
        revision=previous['revision'] if previous else 0
        if previous and previous['payload_json']==encoded:
            conn.rollback();return {'status':'already_applied','revision':revision}
        if type(expected_revision) is not int or expected_revision!=revision:
            raise ApiError(409,'Study card changed; reread the current presentation')
        if reported:
            previous_report=conn.execute('SELECT payload_json FROM transcript_time_reports WHERE update_id=?',(update_id,)).fetchone()
            if previous_report and previous_report[0]!=encode(reported):
                raise ApiError(409,'This session already has reported time; an explicit correction must preserve its history')
            if not previous_report:
                from datetime import datetime, timezone, timedelta
                from zoneinfo import ZoneInfo
                if not reported.get('start_local') or not reported.get('end_local'):
                    raise ApiError(400,'Reported time needs its start and end')
                begin=datetime.fromisoformat(reported['start_local']).replace(tzinfo=ZoneInfo('America/Chicago')).astimezone(timezone.utc)
                end=datetime.fromisoformat(reported['end_local']).replace(tzinfo=ZoneInfo('America/Chicago')).astimezone(timezone.utc)
                if end<=begin or reported['active_seconds']>(end-begin).total_seconds():raise ApiError(400,'Reported duration exceeds the reported window')
                overlap=conn.execute("SELECT count(*) FROM study_sessions WHERE julianday(occurred_at)<julianday(?) AND julianday(occurred_at,'+'||duration_minutes||' minutes')>julianday(?)",(end.isoformat(),begin.isoformat())).fetchone()[0]
                if overlap:raise ApiError(409,'Existing study time overlaps this report; reconcile it before adding minutes')
                minutes=reported['active_seconds']//60
                if minutes<1:raise ApiError(400,'History records whole study minutes; report at least one minute')
                history=api_logic.create_session(conn,begin.isoformat().replace('+00:00','Z'),minutes,
                    notes=f"User-reported {'approximate ' if reported.get('approximate') else ''}continuous study; {reported['start_local']} to {reported['end_local']} America/Chicago. Shared study update {update_id}. Not assessment evidence.",commit=False)
                conn.execute('INSERT INTO transcript_time_reports VALUES (?,?,?,?)',(update_id,history['id'],encode(reported),now_iso()))
        revision+=1
        conn.execute('INSERT INTO shared_learning_update_presentations VALUES (?,?,?,?)',(update_id,revision,encoded,now_iso()))
        conn.commit()
    except Exception:
        conn.rollback();raise
    return {'status':'applied','revision':revision,'featured_diagrams':len(featured)}


def shared_timeline(conn):
    from . import study_visits,skillbuilder_companion
    visits=study_visits.project(conn)
    updates=[]
    rows=conn.execute('SELECT id,import_id,payload_json FROM shared_learning_updates ORDER BY json_extract(payload_json,\'$.study_date\') DESC, created_at DESC').fetchall()
    for row in rows:
        update=json.loads(row['payload_json'])
        presentation=conn.execute('SELECT revision,payload_json FROM shared_learning_update_presentations WHERE update_id=? ORDER BY revision DESC LIMIT 1',(row['id'],)).fetchone()
        selected=json.loads(presentation['payload_json']) if presentation else {}
        if row['id'] in visits['replaced_ids'] and not selected.get('reported_time'):continue
        update['presentation_revision']=presentation['revision'] if presentation else 0
        update['featured_diagrams']=selected.get('featured_diagrams',update.get('featured_diagrams',[]))
        event=conn.execute('SELECT payload_json FROM transcript_study_events WHERE import_id=? ORDER BY id LIMIT 1',(row['import_id'],)).fetchone()
        event=json.loads(event[0]) if event else {}
        if update.get('activity_type') not in ('knowledge_check','mixed_review','network_study','network_completion'):
            update['timing']={'observed_start_local':event.get('start_observed'),'observed_end_local':event.get('end_observed'),
                              'observed_seconds':event.get('observed_span_seconds'),'timezone':'America/Chicago',
                              'reported':selected.get('reported_time')}
        if selected.get('reported_time'):
            update['active_duration_seconds']=selected['reported_time']['active_seconds']
        updates.append(update)
    updates.extend(visits['updates'])
    updates.sort(key=lambda u:(u.get('visit',{}).get('started_at') or u['study_date'],u.get('id','')),reverse=True)
    return {'daily_resources':skillbuilder_companion.daily_resources(conn),'updates':updates,'total_lessons_completed':sum(u['completed_lessons'] for u in updates),'understanding':'not_assessed'}


def shared_media(conn,asset_id):
    # Admission is the current public presentation, never possession of an internal asset ID.
    admitted=any(a['asset_id']==asset_id for u in shared_timeline(conn)['updates'] for a in u.get('featured_diagrams',[]))
    if not admitted:raise ApiError(404,'Featured diagram not found')
    return media(conn,asset_id,'crop')


def attachment(conn, attachment_id):
    row=conn.execute('SELECT payload_json,content,import_id FROM transcript_attachments WHERE id=?',(attachment_id,)).fetchone()
    if not row:raise ApiError(404,'Attachment not found')
    if network_workspace.is_restricted(conn) and not any(network_workspace.lesson_allowed(conn,r[0]) for r in conn.execute('SELECT id FROM transcript_lessons WHERE import_id=?',(row['import_id'],))):raise ApiError(410,'This attachment belongs to a retired course')
    return json.loads(row[0]),row[1]
