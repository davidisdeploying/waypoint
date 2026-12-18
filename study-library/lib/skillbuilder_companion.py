"""Private, immutable Skill Builder observations and bounded derived intervals.

No learning evidence is created by a GET. Captures are private unless a future,
separately reviewed publication workflow is implemented.
"""
import base64
import binascii
import hashlib
import json
import math
import re
import sqlite3
import struct
import uuid
import unicodedata
import zlib
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, unquote, parse_qsl

from .api_logic import ApiError
from . import network_workspace, study_activity, study_clock

HORIZON = 15
MAX_IMAGE = 700000
MAX_EVENTS = 100
MAX_TRANSCRIPT_CHARS = 200000
MAX_TRANSCRIPT_BYTES = 400000
TRANSCRIPT_VERSION_LIMIT = 100
TRANSCRIPT_REQUEST_LIMIT = 500
TRANSCRIPT_COLUMNS = "id,lesson_title,source_url,video_key,sha256,word_count,char_count,observed_at,saved_at,language,extractor"
TERMINAL = {'pause', 'hidden', 'pagehide', 'ended', 'finish'}
REASONS = TERMINAL | {'start', 'sample', 'seek', 'buffering'}
PUBLIC_TITLE = 'AWS Skill Builder study visit'
YT_EXTRACTOR='youtube-transcript-panel-v1'
MAX_CHUNK_BYTES=48000
MAX_CHUNKS=128
MAX_FULL_CHARS=2000000
MAX_FULL_BYTES=4*1024*1024
UPLOAD_DAILY_LIMIT=20
PENDING_UPLOAD_LIMIT=32
PENDING_UPLOAD_BYTES=64*1024*1024
TRANSCRIPT_TABLES={'skill_builder':('companion_transcripts','companion_transcript_requests'),'youtube':('companion_youtube_transcripts','companion_youtube_transcript_requests')}


def now():
    return datetime.now(timezone.utc)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def _stamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def _uuid(value, name):
    try:
        parsed = str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise ApiError(400, 'Invalid '+name)
    if value != parsed:
        raise ApiError(400, name+' must be a canonical UUID')
    return parsed


def _number(value, name, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ApiError(400, 'Invalid '+name)
    return value


def _utc(value, name):
    try:
        if not isinstance(value, str) or len(value) > 40:
            raise ValueError()
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if result.tzinfo is None or result.utcoffset().total_seconds() != 0:
            raise ValueError()
    except (ValueError, TypeError, OverflowError):
        raise ApiError(400, name+' must be a UTC timestamp')
    if result.timestamp() > now().timestamp()+120:
        raise ApiError(400, name+' is too far in the future')
    return result


def _provider(url):
    return 'youtube' if url.startswith('https://www.youtube.com/watch?') else 'skill_builder'


def _public_label(provider):
    return 'YouTube' if provider=='youtube' else 'AWS Skill Builder'


def _source(value):
    if not isinstance(value, dict) or set(value)-{'url', 'title'}:
        raise ApiError(400, 'Invalid source metadata')
    raw, title = value.get('url'), value.get('title')
    if not isinstance(raw, str) or len(raw) > 2000 or any(ord(c) < 32 for c in raw):
        raise ApiError(400, 'Invalid source URL')
    try:
        parsed = urlsplit(raw)
        if parsed.hostname=='www.youtube.com':
            videos=[v for k,v in parse_qsl(parsed.query,keep_blank_values=True) if k=='v']
            if parsed.scheme!='https' or parsed.username is not None or parsed.password is not None or parsed.port is not None or parsed.path!='/watch' or len(videos)!=1 or not re.fullmatch(r'[A-Za-z0-9_-]{11}',videos[0]):raise ValueError()
            canonical='https://www.youtube.com/watch?v='+videos[0]
        else:
            if parsed.scheme != 'https' or parsed.hostname != 'skillbuilder.aws' or parsed.username or parsed.password or parsed.port not in (None, 443):
                raise ValueError()
            path = parsed.path
            cds = re.fullmatch(r'/cds/[a-fA-F0-9-]{36}/index\.html', path)
            if not (path.startswith(('/learn/', '/learning-plan/')) or path in ('/renderer/', '/renderer') or cds):raise ValueError()
            if any(part in ('.','..') for part in unquote(path).split('/')) or '\\' in unquote(path) or re.search(r'%0[ad]|%5c', path, re.I):raise ValueError()
            fragment = parsed.fragment if cds and re.fullmatch(r'/lessons/[A-Za-z0-9_-]{1,200}', parsed.fragment) else ''
            canonical = urlunsplit(('https', 'skillbuilder.aws', path, '', fragment))
    except (ValueError, UnicodeError):
        raise ApiError(400, 'Source is not an admitted Skill Builder or YouTube watch page')
    if not isinstance(title, str) or not title.strip() or len(title) > 200 or any(ord(c) < 32 for c in title):raise ApiError(400, 'Invalid private source title')
    return {'url': canonical, 'title': title.strip()}


def _event(value, active):
    allowed = {'id', 'device_id', 'visit_id', 'clock_id', 'sequence', 'recorded_at', 'mono_ms', 'source', 'mode', 'reason', 'playing', 'eligible', 'position', 'rate'}
    if not isinstance(value, dict) or set(value) != allowed:
        raise ApiError(400, 'Invalid companion event fields')
    event = {name: _uuid(value[name], name) for name in ('id', 'device_id', 'visit_id', 'clock_id')}
    sequence = value['sequence']
    if type(sequence) is not int or not 0 <= sequence <= 1000000:
        raise ApiError(400, 'Invalid sequence')
    event.update(sequence=sequence, recorded_at=_stamp(_utc(value['recorded_at'], 'recorded_at')), mono_ms=_number(value['mono_ms'], 'mono_ms', 0, 1e12), source=_source(value['source']))
    if active and study_activity.ts(event['recorded_at']) < study_activity.ts(active['resetAt']):
        raise ApiError(409, 'This event predates the current workspace generation; keep it quarantined')
    mode, reason = value['mode'], value['reason']
    if mode not in ('video', 'reading') or reason not in REASONS:
        raise ApiError(400, 'Unknown companion mode or reason')
    if (sequence == 0) != (reason == 'start'):
        raise ApiError(400, 'A visit starts once at sequence zero')
    if type(value['playing']) is not bool or type(value['eligible']) is not bool:
        raise ApiError(400, 'playing and eligible must be boolean')
    position = value['position']
    if position is not None:
        position = _number(position, 'position', 0, 604800)
    if mode == 'reading' and (position is not None or value['playing']):
        raise ApiError(400, 'Reading observations do not claim video playback')
    if mode == 'video' and value['playing'] and position is None:
        raise ApiError(400, 'Playback needs an observed position')
    # Older AWS observers recorded native paused=false during seek/waiting.
    # Preserve that genuine queued flag; interval reason guards still exclude
    # unsupported seek/stall time. Terminal and new-provider states stay strict.
    legacy_aws_state=mode=='video' and _provider(event['source']['url'])=='skill_builder' and reason in {'seek','buffering'}
    if value['playing'] and (reason in TERMINAL or (reason in {'seek','buffering'} and not legacy_aws_state)):
        raise ApiError(400, 'A stopped event cannot report playing')
    event.update(mode=mode, reason=reason, playing=value['playing'], eligible=value['eligible'], position=position, rate=_number(value['rate'], 'rate', .25, 4))
    return event


def _epoch(conn, body=None):
    if body is not None:
        active = network_workspace.require_epoch(conn, body)
    else:
        active = network_workspace.config(conn)
    if not active:
        raise ApiError(409, 'Initialize the current learning workspace before connecting the companion')
    return active


def _events(conn, visit_id):
    return [json.loads(row[0]) for row in conn.execute('SELECT payload_json FROM companion_events WHERE visit_id=? ORDER BY sequence', (visit_id,))]


def _check_order(events):
    for previous, event in zip(events, events[1:]):
        if previous['reason'] in TERMINAL:
            raise ApiError(409, 'A paused or ended visit cannot resume; start a new visit')
        elapsed = (event['mono_ms']-previous['mono_ms'])/1000
        wall = study_activity.ts(event['recorded_at'])-study_activity.ts(previous['recorded_at'])
        if elapsed < 0 or wall < 0 or abs(elapsed-wall) > 1.25:
            raise ApiError(409, 'The visit clock changed; retain this queue and start a new visit')


def _interval(previous, event):
    delta = (event['mono_ms']-previous['mono_ms'])/1000
    wall = study_activity.ts(event['recorded_at'])-study_activity.ts(previous['recorded_at'])
    if event['sequence'] != previous['sequence']+1 or not 0 < delta <= HORIZON or not 0 < wall <= HORIZON or previous['mode'] != event['mode']:
        return None
    if not previous['eligible'] or (not event['eligible'] and event['reason'] not in TERMINAL | {'buffering'}) or previous['reason'] in TERMINAL | {'seek', 'buffering'} or event['reason'] == 'seek':
        return None
    credit = min(delta, wall)
    if event['mode'] == 'video':
        if not previous['playing'] or previous['position'] is None or event['position'] is None or previous['rate'] != event['rate']:
            return None
        progress = event['position']-previous['position']
        if not 0 < progress <= delta*previous['rate']+1:
            return None
        credit = min(credit, progress/previous['rate'])
    if credit <= 0:
        return None
    start = study_activity.ts(previous['recorded_at'])
    return start, start+credit, event['mode']


def ingest(conn, body):
    active = _epoch(conn, body)
    values = body.get('events')
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_EVENTS:
        raise ApiError(400, 'Send between 1 and 100 companion events')
    events = [_event(value, active) for value in values]
    conn.execute('BEGIN IMMEDIATE')
    try:
        _epoch(conn,body)
        for event in events:
            payload = encode(event); sha = hashlib.sha256(payload.encode()).hexdigest()
            old = conn.execute('SELECT epoch,payload_sha256 FROM companion_events WHERE id=?', (event['id'],)).fetchone()
            if old:
                if old['epoch'] != active['epoch'] or old['payload_sha256'] != sha:
                    raise ApiError(409, 'This event identity already contains a different immutable observation')
                continue
            visit = conn.execute('SELECT * FROM companion_visits WHERE id=?', (event['visit_id'],)).fetchone()
            if visit:
                if (visit['epoch'], visit['device_id'], visit['clock_id'], visit['source_json']) != (active['epoch'], event['device_id'], event['clock_id'], encode(event['source'])):
                    raise ApiError(409, 'Visit identity belongs to a different source or clock')
            else:
                conn.execute('INSERT INTO companion_visits VALUES(?,?,?,?,?,?)', (event['visit_id'], active['epoch'], event['device_id'], event['clock_id'], encode(event['source']), _stamp(now())))
            conn.execute('INSERT INTO companion_events VALUES(?,?,?,?,?,?,?,?)', (event['id'], active['epoch'], event['visit_id'], event['sequence'], event['recorded_at'], payload, sha, _stamp(now())))
        for visit_id in {event['visit_id'] for event in events}:
            ordered = _events(conn, visit_id); _check_order(ordered)
            for previous, event in zip(ordered, ordered[1:]):
                interval = _interval(previous, event)
                if interval:
                    identity = hashlib.sha256((previous['id']+':'+event['id']).encode()).hexdigest()
                    conn.execute('INSERT OR IGNORE INTO companion_intervals VALUES(?,?,?,?,?,?,?,?)', (identity, active['epoch'], visit_id, previous['id'], event['id'], *interval))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback(); raise ApiError(409, 'This visit sequence already contains a different event')
    except Exception:
        conn.rollback(); raise
    total = study_activity.seconds([(r[0], r[1]) for r in conn.execute('SELECT start_at,end_at FROM companion_intervals WHERE epoch=?', (active['epoch'],))])
    return {'saved_event_ids': [event['id'] for event in events], 'interval_seconds': round(total, 3)}


def windows(conn):
    active=network_workspace.config(conn)
    if not active:return []
    return [(r['start_at'], r['end_at']) for r in conn.execute('SELECT start_at,end_at FROM companion_intervals WHERE epoch=?',(active['epoch'],))]


def _visit_segments(conn, row):
    events = _events(conn, row['id'])
    intervals = [dict(r) for r in conn.execute('SELECT * FROM companion_intervals WHERE visit_id=? ORDER BY start_at', (row['id'],))]
    groups=[]
    for event in events:
        if not groups or groups[-1][-1]['reason'] in TERMINAL or (event['mono_ms']-groups[-1][-1]['mono_ms'])/1000 > HORIZON or study_activity.ts(event['recorded_at'])-study_activity.ts(groups[-1][-1]['recorded_at']) > HORIZON:
            groups.append([])
        groups[-1].append(event)
    result=[]
    for index, group in enumerate(groups):
        identities={e['id'] for e in group}
        selected=[r for r in intervals if r['start_event_id'] in identities and r['end_event_id'] in identities]
        first,last=group[0],group[-1];ended=last['reason'] in TERMINAL;fresh=0<=now().timestamp()-study_activity.ts(last['recorded_at'])<=HORIZON
        modes={e['mode'] for e in group};mode_seconds=lambda mode:round(study_activity.seconds([(r['start_at'],r['end_at']) for r in selected if r['mode']==mode]),3)
        result.append({'id':str(uuid.uuid5(uuid.UUID(row['id']),first['id'])),'source_visit_id':row['id'],'association_status':'unmatched','provider':_provider(json.loads(row['source_json'])['url']),'title':_public_label(_provider(json.loads(row['source_json'])['url']))+' study visit','lesson_title':json.loads(row['source_json'])['title'],'source_url':json.loads(row['source_json'])['url'],'started_at':first['recorded_at'],'ended_at':last['recorded_at'],'active_seconds':round(study_activity.seconds([(r['start_at'],r['end_at']) for r in selected]),3),'video_seconds':mode_seconds('video'),'reading_seconds':mode_seconds('reading'),'mode':next(iter(modes)) if len(modes)==1 else 'mixed','end_reason':last['reason'] if ended else 'heartbeat_gap' if index<len(groups)-1 else 'last_observed_activity','ongoing':not ended and fresh and index==len(groups)-1,'inferred_reading':'reading' in modes,'approximate':not ended,'_events':group,'_intervals':selected})
    return result


def _capture(row,conn):
    source=conn.execute("SELECT json_extract(payload_json,'$.source.url') FROM companion_events WHERE id=?",(row['event_id'],)).fetchone()
    url=source[0] if source else None
    return {key: row[key] for key in ('id', 'visit_id', 'event_id', 'sha256', 'width', 'height', 'status', 'revision', 'captured_at', 'lesson_title', 'video_position')} | {'provider':_provider(url) if url else 'unknown','source_url':url,'association_status':'unmatched','image_url': '/api/v2/study/companion/captures/'+row['id']+'/image'}


def overview(conn, capture_status="all"):
    active = _epoch(conn)
    if capture_status not in ("all","pending","kept","dismissed"):raise ApiError(400,"Unknown capture filter")
    visits = [visit for row in conn.execute('SELECT * FROM companion_visits WHERE epoch=? ORDER BY created_at DESC,id DESC LIMIT 100', (active['epoch'],)) for visit in _visit_segments(conn,row)]
    visits = [{k: v for k, v in visit.items() if not k.startswith('_')} for visit in visits]
    visits.sort(key=lambda v: (v['started_at'], v['id']), reverse=True)
    visits=visits[:100]
    captures = [_capture(r,conn) for r in conn.execute("SELECT id,visit_id,event_id,sha256,width,height,status,revision,captured_at,lesson_title,video_position FROM companion_captures WHERE epoch=? AND (?='all' OR status=?) ORDER BY captured_at DESC,id DESC LIMIT 100", (active['epoch'],capture_status,capture_status))]
    transcripts=[_transcript(row) for table,_ in TRANSCRIPT_TABLES.values() for row in conn.execute('SELECT '+TRANSCRIPT_COLUMNS+' FROM '+table+' WHERE epoch=? ORDER BY observed_at DESC,saved_at DESC,id DESC LIMIT 100',(active['epoch'],))]
    transcripts.sort(key=lambda item:(item['observed_at'],item['saved_at'],item['id']),reverse=True);transcripts=transcripts[:100]
    transcript_count=sum(conn.execute('SELECT count(*) FROM '+table+' WHERE epoch=?',(active['epoch'],)).fetchone()[0] for table,_ in TRANSCRIPT_TABLES.values())
    return {'transcripts':transcripts,'transcript_count':transcript_count,'visits': visits, 'captures': captures, 'capture_filter':capture_status,'capture_counts':{status:conn.execute('SELECT count(*) FROM companion_captures WHERE epoch=? AND status=?',(active['epoch'],status)).fetchone()[0] for status in ('pending','kept','dismissed')}, 'pending_count': conn.execute("SELECT count(*) FROM companion_captures WHERE epoch=? AND status='pending'", (active['epoch'],)).fetchone()[0], 'workspaceEpoch': active['epoch'], 'limits': {'event_batch': MAX_EVENTS, 'heartbeat_seconds': 5, 'max_interval_seconds': HORIZON, 'png_bytes': MAX_IMAGE, 'capture_default': 'private', 'transcript_chars':MAX_TRANSCRIPT_CHARS, 'transcript_utf8_bytes':MAX_TRANSCRIPT_BYTES, 'transcript_versions_per_utc_day':TRANSCRIPT_VERSION_LIMIT, 'transcript_requests_per_utc_day':TRANSCRIPT_REQUEST_LIMIT,'transcript_chunk_bytes':MAX_CHUNK_BYTES,'transcript_full_chars':MAX_FULL_CHARS,'transcript_full_bytes':MAX_FULL_BYTES,'transcript_chunks':MAX_CHUNKS}}


def _png(blob):
    if len(blob) > MAX_IMAGE:
        raise ApiError(413, 'Resize the PNG below 700000 bytes')
    if not blob.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ApiError(400, 'Capture must be a PNG')
    offset = 8; header = None; data = bytearray(); ended = False
    try:
        while offset < len(blob):
            length = struct.unpack('>I', blob[offset:offset+4])[0]; kind = blob[offset+4:offset+8]; begin = offset+8; end = begin+length
            if len(kind) != 4 or end+4 > len(blob) or length > MAX_IMAGE or zlib.crc32(blob[offset+4:end]) & 0xffffffff != struct.unpack('>I', blob[end:end+4])[0]:
                raise ValueError()
            content = blob[begin:end]
            if header is None and kind != b'IHDR':
                raise ValueError()
            if kind == b'IHDR':
                if header is not None or length != 13:
                    raise ValueError()
                header = struct.unpack('>IIBBBBB', content)
                width, height, depth, color, compression, filtering, interlace = header
                if not (1 <= width <= 2560 and 1 <= height <= 1440 and width*height <= 4000000 and depth == 8 and color in (2, 6) and compression == filtering == interlace == 0):
                    raise ValueError()
            elif kind == b'IDAT':
                data.extend(content)
            elif kind == b'IEND':
                if length or end+4 != len(blob):
                    raise ValueError()
                ended = True
            elif kind not in (b'PLTE',) and not kind[0] & 32:
                raise ValueError()
            offset = end+4
        if not ended or not data:
            raise ValueError()
        width, height, _, color, *_ = header; stride = width*(4 if color == 6 else 3)+1; expected = stride*height
        inflater = zlib.decompressobj(); pixels = inflater.decompress(data, expected+1)
        if len(pixels) != expected or not inflater.eof or inflater.unconsumed_tail or inflater.unused_data or any(pixels[i] > 4 for i in range(0, expected, stride)):
            raise ValueError()
    except (ValueError, struct.error, zlib.error, IndexError, TypeError):
        raise ApiError(400, 'Malformed or unsupported PNG capture')
    return width, height


def save_capture(conn, body):
    active = _epoch(conn, body)
    identity = _uuid(body.get('id'), 'id'); visit_id = _uuid(body.get('visit_id'), 'visit_id'); event_id = _uuid(body.get('event_id'), 'event_id')
    captured = _stamp(_utc(body.get('captured_at'), 'captured_at'))
    encoded = body.get('png_base64'); sha = body.get('sha256')
    if not isinstance(encoded, str) or len(encoded) > 4*((MAX_IMAGE+2)//3) or not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{64}', sha):
        raise ApiError(400, 'Invalid bounded PNG payload or hash')
    try:
        blob = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ApiError(400, 'Invalid PNG encoding')
    if hashlib.sha256(blob).hexdigest() != sha:
        raise ApiError(400, 'PNG hash does not match')
    width, height = _png(blob)
    context = {'visit_id': visit_id, 'event_id': event_id, 'sha256': sha, 'captured_at': captured}
    request_hash = hashlib.sha256(encode(context).encode()).hexdigest()
    conn.execute('BEGIN IMMEDIATE')
    try:
        _epoch(conn,body)
        event_row = conn.execute('SELECT * FROM companion_events WHERE id=? AND epoch=? AND visit_id=?', (event_id, active['epoch'], visit_id)).fetchone()
        if not event_row:
            raise ApiError(404, 'Sync the referenced visit event before its capture')
        event = json.loads(event_row['payload_json'])
        if abs(study_activity.ts(captured)-study_activity.ts(event['recorded_at'])) > 30:
            raise ApiError(400, 'Capture must reference a contemporaneous observed event')
        existing = conn.execute('SELECT * FROM companion_captures WHERE id=?', (identity,)).fetchone()
        if existing:
            if existing['epoch'] != active['epoch'] or existing['request_sha256'] != request_hash:
                raise ApiError(409, 'This capture identity already contains different immutable content')
            conn.rollback(); return {'capture': _capture(existing,conn)}
        day = _stamp(now())[:10]
        if conn.execute('SELECT count(*) FROM companion_captures WHERE substr(created_at,1,10)=?', (day,)).fetchone()[0] >= 100:
            raise ApiError(429, 'Daily capture limit reached; retain the pending local queue')
        conn.execute('INSERT INTO companion_captures VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (identity, active['epoch'], visit_id, event_id, sha, blob, width, height, 'pending', 0, captured, event['source']['title'], event['position'], request_hash, _stamp(now()), None))
        result = conn.execute('SELECT * FROM companion_captures WHERE id=?', (identity,)).fetchone(); conn.commit()
        return {'capture': _capture(result,conn)}
    except Exception:
        conn.rollback(); raise


def image(conn, identity):
    active = _epoch(conn)
    row = conn.execute('SELECT png FROM companion_captures WHERE id=? AND epoch=?', (identity, active['epoch'])).fetchone()
    if not row:
        raise ApiError(404, 'Private capture not found')
    return row[0]


def review_capture(conn, identity, body):
    active = _epoch(conn, body); status, revision = body.get('status'), body.get('expected_revision')
    if status not in ('kept', 'dismissed') or type(revision) is not int or revision < 0:
        raise ApiError(400, 'Choose kept or dismissed with a saved revision')
    conn.execute('BEGIN IMMEDIATE')
    try:
        _epoch(conn,body)
        row = conn.execute('SELECT * FROM companion_captures WHERE id=? AND epoch=?', (identity, active['epoch'])).fetchone()
        if not row:
            raise ApiError(404, 'Private capture not found')
        if row['revision'] != revision:
            if row['revision'] == revision+1 and row['status'] == status:
                conn.rollback(); return {'capture': _capture(row,conn)}
            raise ApiError(409, 'Capture review changed in another tab; reload it')
        if row['status'] != status:
            conn.execute('UPDATE companion_captures SET status=?,revision=revision+1,reviewed_at=? WHERE id=?', (status, _stamp(now()), identity))
        result = conn.execute('SELECT * FROM companion_captures WHERE id=?', (identity,)).fetchone(); conn.commit()
        return {'capture': _capture(result,conn)}
    except Exception:
        conn.rollback(); raise


def runs(conn):
    """Only trusted generic summaries enter Journal; no capture is admitted."""
    result = []
    active=network_workspace.config(conn)
    if not active:return result
    for row in conn.execute('SELECT * FROM companion_visits WHERE epoch=?',(active['epoch'],)):
        provider=_provider(json.loads(row['source_json'])['url']);label=_public_label(provider)
        unit={'id':'youtube' if provider=='youtube' else 'skillbuilder','lessonId':'','title':label,'objective':'YouTube' if provider=='youtube' else 'Skill Builder'}
        for visit in _visit_segments(conn,row):
            bucket=visit['_intervals']
            if not bucket:continue
            start, end = bucket[0]['start_at'], max(r['end_at'] for r in bucket)
            for mode in ('video', 'reading'):
                selected = [r for r in bucket if r['mode'] == mode]
                if not selected:
                    continue
                windows = [(r['start_at'], r['end_at']) for r in selected]
                result.append({'identity': 'companion:'+row['id']+':'+bucket[0]['id']+':'+mode, 'kind': 'video' if mode == 'video' else 'focus', 'owner': row['id'], 'unit': unit, 'title':label+(' video' if mode=='video' else ' reading view'), 'start': start, 'end': end, 'windows': windows, 'pieces': [{'start': a, 'end': b, 'context': None} for a, b in windows], 'approximate': visit['approximate'], 'ongoing': visit['ongoing'] and end == max((r['end_at'] for r in visit['_intervals']), default=end), 'end_reason': visit['end_reason'], 'companion': True, 'provider':provider,'inferred_reading': mode == 'reading'})
    return result


def _transcript(row, include_text=False):
    """Canonical private source summary, never a Journey or learning record."""
    result={key:row[key] for key in TRANSCRIPT_COLUMNS.split(',')}
    result['association_status']='unmatched';result['provider']=_provider(row['source_url'])
    if include_text:result['text']=row['text']
    return result


def _plain_text(text,chars,byte_limit,minimum=40):
    if not isinstance(text,str):raise ApiError(400,'Publisher transcript text is required')
    if len(text)>chars:raise ApiError(413,'Publisher transcript character limit exceeded')
    if len(text.strip())<minimum:raise ApiError(400,'Publisher transcript is too short')
    if any(unicodedata.category(c)=='Cs' or (unicodedata.category(c)=='Cc' and c not in '\t\n\r') for c in text):raise ApiError(400,'Publisher transcript contains invalid controls')
    try:raw=text.encode('utf-8')
    except UnicodeError:raise ApiError(400,'Invalid UTF-8 publisher transcript')
    if len(raw)>byte_limit:raise ApiError(413,'Publisher transcript UTF-8 byte limit exceeded')
    return raw


def _transcript_metadata(body,active):
    identity=_uuid(body['id'],'id');source=_source(body['source']);provider=_provider(source['url'])
    if any(unicodedata.category(c) in ('Cs','Cc') for c in source['url']+source['title']):raise ApiError(400,'Invalid transcript source metadata')
    sha=body['sha256'];video=body['video_key'];language=body['language']
    if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{64}',sha):raise ApiError(400,'Invalid transcript SHA256')
    if not isinstance(video,str) or not re.fullmatch('[a-f0-9]{64}',video):raise ApiError(400,'Invalid publisher video key')
    if provider=='youtube' and video!=hashlib.sha256(source['url'].encode()).hexdigest():raise ApiError(400,'YouTube video key must identify the canonical watch URL')
    if not isinstance(language,str) or len(language)>35 or any(unicodedata.category(c) in ('Cs','Cc') for c in language):raise ApiError(400,'Invalid transcript language')
    if body['extractor']!=('rise-accordion-v1' if provider=='skill_builder' else YT_EXTRACTOR):raise ApiError(400,'Extractor does not match the admitted source provider')
    observed=_stamp(_utc(body['observed_at'],'observed_at'))
    if study_activity.ts(observed)<study_activity.ts(active['resetAt']):raise ApiError(409,'Transcript observation predates the current workspace; retain the local queue')
    payload={'epoch':active['epoch'],'source':source,'video_key':video,'sha256':sha,'observed_at':observed,'language':language,'extractor':body['extractor']}
    return identity,payload,hashlib.sha256(encode(payload).encode('utf-8')).hexdigest()


def _transcript_input(body,active,chars=MAX_TRANSCRIPT_CHARS,byte_limit=MAX_TRANSCRIPT_BYTES):
    fields={'workspaceEpoch','id','source','video_key','text','sha256','observed_at','language','extractor'}
    if not isinstance(body,dict) or set(body)!=fields:raise ApiError(400,'Invalid publisher transcript fields')
    identity,payload,sha=_transcript_metadata(body,active);raw=_plain_text(body['text'],chars,byte_limit)
    if hashlib.sha256(raw).hexdigest()!=payload['sha256']:raise ApiError(400,'Transcript SHA256 does not match exact text')
    return identity,payload,body['text'],sha


def _request(conn,identity):
    for provider,(_,table) in TRANSCRIPT_TABLES.items():
        row=conn.execute('SELECT * FROM '+table+' WHERE id=?',(identity,)).fetchone()
        if row:return provider,row
    return None,None


def _canonical(conn,identity,epoch):
    for table,_ in TRANSCRIPT_TABLES.values():
        row=conn.execute('SELECT '+TRANSCRIPT_COLUMNS+' FROM '+table+' WHERE id=? AND epoch=?',(identity,epoch)).fetchone()
        if row:return row
    return None


def _request_count(conn,day,reserved=None):
    count=sum(conn.execute('SELECT count(*) FROM '+table+' WHERE substr(saved_at,1,10)=?',(day,)).fetchone()[0] for _,table in TRANSCRIPT_TABLES.values())
    # Pending uploads reserve one request slot; completed uploads are already in
    # their immutable request ledger. No unsynced row is deleted to free quota.
    count+=conn.execute('SELECT count(*) FROM companion_transcript_uploads u LEFT JOIN companion_youtube_transcript_requests r ON r.id=u.id WHERE r.id IS NULL AND substr(u.created_at,1,10)=? AND (? IS NULL OR u.id<>?)',(day,reserved,reserved)).fetchone()[0]
    return count


def _admit_transcript(conn,identity,payload,text,request_sha,reserved=None):
    provider=_provider(payload['source']['url']);table,ledger=TRANSCRIPT_TABLES[provider]
    old_provider,old=_request(conn,identity)
    if old:
        if old_provider!=provider or old['epoch']!=payload['epoch'] or old['request_sha256']!=request_sha:raise ApiError(409,'Transcript identity already contains different immutable content')
        row=_canonical(conn,old['transcript_id'],payload['epoch'])
        if not row:raise ApiError(409,'Saved transcript request has no current canonical version')
        return _transcript(row)
    saved=_stamp(now());day=saved[:10]
    if _request_count(conn,day,reserved)>=TRANSCRIPT_REQUEST_LIMIT:raise ApiError(429,'Daily transcript request limit reached; retain the queue')
    existing=conn.execute('SELECT '+TRANSCRIPT_COLUMNS+' FROM '+table+' WHERE epoch=? AND source_url=? AND video_key=? AND sha256=?',(payload['epoch'],payload['source']['url'],payload['video_key'],payload['sha256'])).fetchone()
    if existing:row=existing;canonical_id=row['id']
    else:
        if any(conn.execute('SELECT 1 FROM '+t+' WHERE id=?',(identity,)).fetchone() for t,_ in TRANSCRIPT_TABLES.values()):raise ApiError(409,'Canonical transcript identity already belongs to another source')
        count=sum(conn.execute('SELECT count(*) FROM '+t+' WHERE substr(saved_at,1,10)=?',(day,)).fetchone()[0] for t,_ in TRANSCRIPT_TABLES.values())
        if count>=TRANSCRIPT_VERSION_LIMIT:raise ApiError(429,'Daily new transcript version limit reached; retain the queue')
        canonical_id=identity
        conn.execute('INSERT INTO '+table+' VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(identity,payload['epoch'],payload['source']['url'],payload['source']['title'],payload['video_key'],text,payload['sha256'],len(text.split()),len(text),payload['observed_at'],saved,payload['language'],payload['extractor']))
        row=conn.execute('SELECT '+TRANSCRIPT_COLUMNS+' FROM '+table+' WHERE id=?',(identity,)).fetchone()
    conn.execute('INSERT INTO '+ledger+' VALUES(?,?,?,?,?)',(identity,payload['epoch'],canonical_id,request_sha,saved))
    return _transcript(row)


def save_transcript(conn,body):
    active=_epoch(conn,body);identity,payload,text,request_sha=_transcript_input(body,active)
    conn.execute('BEGIN IMMEDIATE')
    try:
        _epoch(conn,body)
        if conn.execute('SELECT 1 FROM companion_transcript_uploads WHERE id=?',(identity,)).fetchone():raise ApiError(409,'This immutable request uses chunked intake; continue its original upload')
        result=_admit_transcript(conn,identity,payload,text,request_sha);conn.commit()
        return {'saved_transcript_id':identity,'transcript':result}
    except sqlite3.IntegrityError:
        conn.rollback();raise ApiError(409,'Transcript identity already belongs to different content')
    except Exception:conn.rollback();raise


def get_transcript(conn,identity):
    active=_epoch(conn);_uuid(identity,'id')
    for table,_ in TRANSCRIPT_TABLES.values():
        row=conn.execute('SELECT '+TRANSCRIPT_COLUMNS+',text FROM '+table+' WHERE id=? AND epoch=?',(identity,active['epoch'])).fetchone()
        if row:return {'transcript':_transcript(row,include_text=True)}
    raise ApiError(404,'Private publisher transcript not found')


def save_transcript_chunk(conn,body):
    active=_epoch(conn,body)
    fields={'workspaceEpoch','id','source','video_key','text','sha256','observed_at','language','extractor','chunk_index','chunk_count','chunk_sha256','full_char_count','full_byte_count'}
    if not isinstance(body,dict) or set(body)!=fields:raise ApiError(400,'Invalid transcript chunk fields')
    identity,payload,request_sha=_transcript_metadata(body,active)
    if _provider(payload['source']['url'])!='youtube':raise ApiError(400,'Chunked intake is only for YouTube transcripts')
    index,count,chars,byte_count=(body[k] for k in ('chunk_index','chunk_count','full_char_count','full_byte_count'))
    if any(type(value) is not int for value in (index,count,chars,byte_count)) or not 1<=count<=MAX_CHUNKS or not 0<=index<count or not 40<=chars<=MAX_FULL_CHARS or not chars<=byte_count<=MAX_FULL_BYTES or byte_count>count*MAX_CHUNK_BYTES:raise ApiError(400,'Invalid bounded transcript chunk counts')
    raw=_plain_text(body['text'],MAX_CHUNK_BYTES,MAX_CHUNK_BYTES,minimum=0)
    if not raw:raise ApiError(400,'Transcript chunks cannot be empty')
    sha=body['chunk_sha256']
    if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{64}',sha) or hashlib.sha256(raw).hexdigest()!=sha:raise ApiError(400,'Chunk SHA256 does not match exact UTF-8 text')
    upload_sha=hashlib.sha256(encode({'payload':payload,'chunk_count':count,'full_char_count':chars,'full_byte_count':byte_count}).encode()).hexdigest()
    conn.execute('BEGIN IMMEDIATE')
    try:
        _epoch(conn,body)
        upload=conn.execute('SELECT * FROM companion_transcript_uploads WHERE id=?',(identity,)).fetchone();old_provider,request=_request(conn,identity)
        if request and (not upload or old_provider!='youtube' or request['epoch']!=active['epoch'] or request['request_sha256']!=request_sha):raise ApiError(409,'This request identity belongs to different immutable intake')
        if upload:
            if upload['epoch']!=active['epoch'] or upload['upload_sha256']!=upload_sha:raise ApiError(409,'Upload identity already binds different source, hash, or counts')
        else:
            saved=_stamp(now());day=saved[:10]
            pending=conn.execute('SELECT count(*),COALESCE(sum(u.full_byte_count),0) FROM companion_transcript_uploads u LEFT JOIN companion_youtube_transcript_requests r ON r.id=u.id WHERE r.id IS NULL').fetchone()
            daily=conn.execute('SELECT count(*) FROM companion_transcript_uploads WHERE substr(created_at,1,10)=?',(day,)).fetchone()[0]
            if daily>=UPLOAD_DAILY_LIMIT or pending[0]>=PENDING_UPLOAD_LIMIT or pending[1]+byte_count>PENDING_UPLOAD_BYTES or _request_count(conn,day)>=TRANSCRIPT_REQUEST_LIMIT:raise ApiError(429,'Bounded transcript staging limit reached; retain the local queue')
            conn.execute('INSERT INTO companion_transcript_uploads VALUES(?,?,?,?,?,?,?,?,?)',(identity,active['epoch'],encode(payload),request_sha,upload_sha,count,chars,byte_count,saved))
        prior=conn.execute('SELECT chunk_sha256,text FROM companion_transcript_chunks WHERE upload_id=? AND chunk_index=?',(identity,index)).fetchone()
        if prior:
            if prior['chunk_sha256']!=sha or prior['text']!=body['text']:raise ApiError(409,'This chunk index already contains different immutable content')
        else:
            totals=conn.execute('SELECT COALESCE(sum(char_count),0),COALESCE(sum(byte_count),0) FROM companion_transcript_chunks WHERE upload_id=?',(identity,)).fetchone()
            if totals[0]+len(body['text'])>chars or totals[1]+len(raw)>byte_count:raise ApiError(409,'Chunk totals exceed immutable declared full-text bounds')
            conn.execute('INSERT INTO companion_transcript_chunks VALUES(?,?,?,?,?,?)',(identity,index,sha,body['text'],len(body['text']),len(raw)))
        acknowledged={'saved_transcript_id':identity,'chunk_index':index,'complete':False}
        if request:
            row=_canonical(conn,request['transcript_id'],active['epoch']);acknowledged.update(complete=True,transcript=_transcript(row))
        else:
            pieces=conn.execute('SELECT text FROM companion_transcript_chunks WHERE upload_id=? ORDER BY chunk_index',(identity,)).fetchall()
            if len(pieces)==count:
                full=''.join(piece['text'] for piece in pieces);full_raw=_plain_text(full,MAX_FULL_CHARS,MAX_FULL_BYTES)
                if len(full)!=chars or len(full_raw)!=byte_count or hashlib.sha256(full_raw).hexdigest()!=payload['sha256']:raise ApiError(400,'Assembled transcript does not match immutable full counts and SHA256')
                result=_admit_transcript(conn,identity,payload,full,request_sha,reserved=identity);acknowledged.update(complete=True,transcript=result)
        conn.commit();return acknowledged
    except sqlite3.IntegrityError:
        conn.rollback();raise ApiError(409,'Transcript chunk identity conflict')
    except Exception:conn.rollback();raise


def daily_resources(conn):
    active=network_workspace.config(conn)
    if not active:return []
    days={}
    for column,table,stamp in [('slides_saved','companion_captures','captured_at'),('transcripts_saved','companion_transcripts','observed_at'),('transcripts_saved','companion_youtube_transcripts','observed_at')]:
        for row in conn.execute('SELECT '+stamp+' FROM '+table+' WHERE epoch=?',(active['epoch'],)):
            day=study_clock.local_date(row[0]).isoformat();item=days.setdefault(day,{'study_date':day,'slides_saved':0,'transcripts_saved':0});item[column]+=1
    return [days[day] for day in sorted(days,reverse=True)[:366]]
