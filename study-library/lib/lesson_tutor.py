"""Private saved, source-bound tutor turns; no scoring, clock or public writes.

The HTTP mutation commits the question before scheduling one bounded API call.
Retries never schedule a saved request again. Leases fence concurrent processes;
expired pending records are presented as interrupted without GET-side writes.
"""
import hashlib
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from . import db, guided_readings, network_course, network_workspace, question_review
from .api_logic import ApiError

DAILY_LIMIT = 30
CONVERSATION_LIMIT = 40
MAX_QUESTION = 2000
LEASE_SECONDS = 180
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix='waypoint-tutor')


def now():
    return datetime.now(timezone.utc)


def iso(at=None):
    return (at or now()).isoformat().replace('+00:00', 'Z')


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def _provider():
    from . import tutor_provider
    return tutor_provider


def _epoch(conn):
    state = network_workspace.config(conn)
    if not state:
        raise ApiError(409, 'Open your current Network+ workspace before using the tutor')
    return state['epoch']


def status(conn):
    epoch = _epoch(conn)
    day = now().date().isoformat()+'T00:00:00Z'
    count = conn.execute('SELECT count(*) FROM tutor_turns WHERE epoch=? AND created_at>=?', (epoch, day)).fetchone()[0]
    provider = _provider().status()
    return {**provider, 'limits': {'daily_turns': DAILY_LIMIT, 'max_question_chars': MAX_QUESTION, 'max_conversation_turns': CONVERSATION_LIMIT}, 'today_turns': count}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _plain(html):
    parser = _Text()
    parser.feed(html)
    return re.sub(r'\s+', ' ', ' '.join(parser.parts)).strip()


def _bounded(text, length):
    if len(text) <= length:
        return text, False
    return text[:length].rsplit(' ', 1)[0], True


def build_context(conn, descriptor):
    if not isinstance(descriptor, dict):
        raise ApiError(400, 'Choose a video and its paired reading for this question')
    allowed = {'unit_id', 'video_id', 'reading_index', 'attempt_id', 'question_id', 'source_index'}
    if set(descriptor)-allowed:
        raise ApiError(400, 'Unsupported tutor context field')
    unit_id, video_id = descriptor.get('unit_id'), descriptor.get('video_id')
    course = network_course.catalog(conn)
    unit = next((u for u in course['units'] if u['id'] == unit_id), None)
    video = next((v for v in unit['videos'] if v['videoId'] == video_id), None) if unit else None
    if not unit or not video:
        raise ApiError(404, 'The selected video does not belong to this topic')
    review = any(k in descriptor for k in ('attempt_id', 'question_id', 'source_index'))
    question_context = None
    video_href = '/network-plus/'+unit_id+'?'+urlencode({'video': video_id, 'stage': 'watch'})
    if review:
        attempt_id, question_id = descriptor.get('attempt_id'), descriptor.get('question_id')
        index = descriptor.get('source_index', 0)
        if not isinstance(attempt_id, str) or not re.fullmatch('[a-f0-9]{32}', attempt_id) or not isinstance(question_id, str) or not re.fullmatch('[A-Za-z0-9_-]{1,128}', question_id) or type(index) is not int:
            raise ApiError(400, 'Invalid saved-question context')
        row = conn.execute('SELECT * FROM transcript_checks WHERE id=?', (attempt_id,)).fetchone()
        if not row or row['status'] != 'completed':
            raise ApiError(409, 'Finish the check before asking about its answer')
        catalog = json.loads(row['catalog_json'])
        question = next((q for q in catalog['questions'] if q['id'] == question_id), None)
        if not question or question.get('lesson_id', row['lesson_id']) != unit['lessonId']:
            raise ApiError(404, 'This saved question does not belong to the selected topic')
        metadata = question_review.sources(question, row['lesson_id'], attempt_id)
        selected = {parse_qs(urlsplit(v['href']).query).get('video', [None])[0] for v in metadata['videos']}
        if video_id not in selected or not 0 <= index < len(metadata['readings']):
            raise ApiError(404, 'This source is not linked to that saved question')
        reading = metadata['readings'][index]
        excerpt = question_review.reading(conn, attempt_id, question_id, index)
        book_href = reading['href']
        video_href = next(v['href'] for v in metadata['videos'] if parse_qs(urlsplit(v['href']).query).get('video', [None])[0] == video_id)
        answers = json.loads(row['answers_json'])
        feedback = next((f for f in json.loads(row['result_json'])['feedback'] if f['question_id'] == question_id), None)
        if not feedback:
            raise ApiError(503, 'This saved question feedback is unavailable')
        question_context = {'attempt_id': attempt_id, 'question_id': question_id, 'source_index': index, 'prompt': question['prompt'], 'submitted_answer': question['options'][answers[question_id]], 'expected_answer': question['options'][feedback['expected']], 'explanation': feedback['explanation']}
        if metadata.get('scope_note'):
            question_context['scope_note'] = metadata['scope_note']
    else:
        index = descriptor.get('reading_index', 0)
        if type(index) is not int:
            raise ApiError(400, 'Invalid paired reading index')
        step = next((s for s in guided_readings._guides().get(unit_id, {}).get('steps', []) if s['videoId'] == video_id), None)
        if not step or not 0 <= index < len(step['readings']):
            raise ApiError(404, 'This paired reading is unavailable')
        reading = step['readings'][index]
        excerpt = guided_readings.reading(conn, course, unit_id, video_id, index)
        book_href = '/network-plus/'+unit_id+'?'+urlencode({'video': video_id, 'stage': 'read', 'excerpt': index})
    transcript = network_course.transcript(conn, video_id)['text']
    book_text, book_truncated = _bounded(_plain(excerpt['html']), 12000)
    video_text, video_truncated = _bounded(transcript, 16000)
    if not book_text or not video_text:
        raise ApiError(503, 'The original lesson sources are unavailable')
    packet = {'unit_id': unit_id, 'video_id': video_id, 'reading_index': None if review else index, 'video_title': video['title'], 'reading_title': excerpt['title'], 'book_sha256': guided_readings.BOOK_SHA, 'course_import_id': network_course.IMPORT_ID, 'guide_import_id': guided_readings.GUIDE_IMPORT_ID, 'locator': {k: reading[k] for k in ('stableId', 'sourceMember', 'anchor', 'heading')}, 'descriptor': descriptor, 'sources': [
        {'id': 'book', 'kind': 'book', 'title': excerpt['title'], 'href': book_href, 'text': book_text, 'truncated': book_truncated},
        {'id': 'video', 'kind': 'video', 'title': video['title'], 'href': video_href, 'text': video_text, 'truncated': video_truncated, 'timing': 'published untimed transcript'},
    ]}
    if question_context:
        packet['question_context'] = question_context
    excess = len(encode(packet))-30000
    if excess > 0:
        source = packet['sources'][1]
        source['text'], source['truncated'] = _bounded(source['text'], max(500, len(source['text'])-excess-100))
    if len(encode(packet)) > 30000:
        raise ApiError(503, 'This lesson source packet exceeds the tutor context limit')
    return packet


def _visible_context(packet):
    return {k: v for k, v in packet.items() if k not in ('descriptor', 'sources')} | {'sources': [{k: v for k, v in source.items() if k != 'text'} for source in packet['sources']]}


def _turn(row, at=None):
    result = {k: row[k] for k in ('id', 'request_id', 'user_text', 'status', 'answer', 'model', 'prompt_revision', 'generation_ms', 'error_code', 'created_at', 'completed_at')}
    if result['status'] == 'pending' and row['lease_until'] <= iso(at):
        result['status'] = 'interrupted'
        result['error_code'] = 'interrupted'
    result['citations'] = json.loads(row['citations_json'] or '[]')
    result['usage'] = json.loads(row['usage_json']) if row['usage_json'] else None
    return result


def conversation(conn, identity):
    row = conn.execute('SELECT * FROM tutor_conversations WHERE id=? AND epoch=?', (identity, _epoch(conn))).fetchone()
    if not row:
        raise ApiError(404, 'Saved tutor conversation not found in this workspace')
    turns = conn.execute('SELECT * FROM tutor_turns WHERE conversation_id=? AND epoch=? ORDER BY created_at,id', (identity, row['epoch'])).fetchall()
    return {k: row[k] for k in ('id', 'title', 'unit_id', 'video_id', 'created_at', 'updated_at')} | {'context': _visible_context(json.loads(row['context_json'])), 'turns': [_turn(t) for t in turns]}


def conversations(conn, search='', unit_id=None):
    if not isinstance(search, str) or len(search) > 200:
        raise ApiError(400, 'Search must be at most 200 characters')
    if unit_id and (not isinstance(unit_id, str) or not re.fullmatch(r'intro|[1-5]\.[1-8]', unit_id)):
        raise ApiError(400, 'Invalid topic filter')
    match = '%'+search.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')+'%'
    rows = conn.execute("SELECT c.* FROM tutor_conversations c WHERE c.epoch=? AND (? IS NULL OR c.unit_id=?) AND (c.title LIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM tutor_turns t WHERE t.conversation_id=c.id AND (t.user_text LIKE ? ESCAPE '\\' OR t.answer LIKE ? ESCAPE '\\'))) ORDER BY c.updated_at DESC,c.id LIMIT 50", (_epoch(conn), unit_id, unit_id, match, match, match)).fetchall()
    result = []
    for row in rows:
        turns = conn.execute('SELECT * FROM tutor_turns WHERE conversation_id=? ORDER BY created_at DESC,id DESC', (row['id'],)).fetchall()
        result.append({k: row[k] for k in ('id', 'title', 'unit_id', 'video_id', 'created_at', 'updated_at')} | {'turn_count': len(turns), 'last_status': _turn(turns[0])['status'] if turns else None, 'preview': turns[0]['user_text'][:140] if turns else ''})
    return {'conversations': result}


def _receipt(row):
    return {'conversationId': row['conversation_id'], 'turnId': row['id'], 'status': _turn(row)['status']}


def send(conn, body):
    epoch = network_workspace.require_epoch(conn, body)
    epoch = epoch['epoch'] if epoch else _epoch(conn)
    text = body.get('text')
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= MAX_QUESTION:
        raise ApiError(400, 'Write a question of at most 2,000 characters')
    text = text.strip()
    try:
        request_id = str(uuid.UUID(body.get('request_id')))
    except (ValueError, TypeError, AttributeError):
        raise ApiError(400, 'A unique request ID is required')
    identity = body.get('conversation_id')
    if identity is not None and (not isinstance(identity, str) or not re.fullmatch('[a-f0-9]{32}', identity)):
        raise ApiError(400, 'Invalid conversation ID')
    request_sha = hashlib.sha256(encode({'text': text, 'conversation_id': identity, 'context': body.get('context')}).encode()).hexdigest()
    old = conn.execute('SELECT * FROM tutor_turns WHERE epoch=? AND request_id=?', (epoch, request_id)).fetchone()
    if old:
        if old['request_sha256'] != request_sha:
            raise ApiError(409, 'That request ID was already used for a different question')
        return _receipt(old)
    if not _provider().status()['configured']:
        raise ApiError(503, 'The lesson tutor connection is not configured')
    packet = None
    if identity is None:
        packet = build_context(conn, body.get('context'))
    elif body.get('context') is not None:
        existing = conversation(conn, identity)
        saved = conn.execute('SELECT context_json FROM tutor_conversations WHERE id=?', (identity,)).fetchone()
        if json.loads(saved[0])['descriptor'] != body['context']:
            raise ApiError(409, 'This conversation remains attached to its original lesson sources')
    stamp = iso()
    lease = iso(now()+timedelta(seconds=LEASE_SECONDS))
    conn.execute('BEGIN IMMEDIATE')
    try:
        # Recheck under the same lock used to reserve the one active API call.
        if _epoch(conn) != epoch:
            raise ApiError(409, 'The workspace changed; refresh before sending')
        old = conn.execute('SELECT * FROM tutor_turns WHERE epoch=? AND request_id=?', (epoch, request_id)).fetchone()
        if old:
            if old['request_sha256'] != request_sha:
                raise ApiError(409, 'That request ID was already used for a different question')
            conn.rollback()
            return _receipt(old)
        if conn.execute("SELECT 1 FROM tutor_turns WHERE status='pending' AND lease_until>? LIMIT 1", (stamp,)).fetchone():
            raise ApiError(409, 'The tutor is answering another saved question; wait for it to finish')
        day = now().date().isoformat()+'T00:00:00Z'
        if conn.execute('SELECT count(*) FROM tutor_turns WHERE epoch=? AND created_at>=?', (epoch, day)).fetchone()[0] >= DAILY_LIMIT:
            raise ApiError(429, 'The tutor has reached its daily question allowance')
        if identity is not None:
            saved = conn.execute('SELECT * FROM tutor_conversations WHERE id=? AND epoch=?', (identity, epoch)).fetchone()
            if not saved:
                raise ApiError(404, 'Saved tutor conversation not found in this workspace')
            if conn.execute('SELECT count(*) FROM tutor_turns WHERE conversation_id=?', (identity,)).fetchone()[0] >= CONVERSATION_LIMIT:
                raise ApiError(429, 'Start a new conversation for more questions about these sources')
        else:
            identity = uuid.uuid4().hex
            conn.execute('INSERT INTO tutor_conversations VALUES (?,?,?,?,?,?,?,?)', (identity, epoch, packet['unit_id'], packet['video_id'], text[:100], encode(packet), stamp, stamp))
        turn_id = uuid.uuid4().hex
        conn.execute('INSERT INTO tutor_turns(id,conversation_id,epoch,request_id,request_sha256,user_text,status,created_at,lease_until) VALUES (?,?,?,?,?,?,\'pending\',?,?)', (turn_id, identity, epoch, request_id, request_sha, text, stamp, lease))
        conn.execute('UPDATE tutor_conversations SET updated_at=? WHERE id=?', (stamp, identity))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    database = conn.execute('PRAGMA database_list').fetchone()[2]
    try:
        _enqueue(database, turn_id)
    except Exception:
        with conn:
            conn.execute("UPDATE tutor_turns SET status='failed',error_code='queue_unavailable',completed_at=? WHERE id=? AND status='pending'", (iso(), turn_id))
    return _receipt(conn.execute('SELECT * FROM tutor_turns WHERE id=?', (turn_id,)).fetchone())


def _enqueue(database, turn_id):
    _EXECUTOR.submit(_generate_turn, database, turn_id)


def _generate_turn(database, turn_id):
    conn = db.connect(database)
    row = None
    try:
        row = conn.execute('SELECT * FROM tutor_turns WHERE id=?', (turn_id,)).fetchone()
        if not row or row['status'] != 'pending' or row['lease_until'] <= iso() or row['epoch'] != _epoch(conn):
            return
        owner = conn.execute('SELECT * FROM tutor_conversations WHERE id=? AND epoch=?', (row['conversation_id'], row['epoch'])).fetchone()
        packet = json.loads(owner['context_json'])
        earlier = conn.execute("SELECT user_text,answer FROM tutor_turns WHERE conversation_id=? AND status='completed' AND id<>? ORDER BY created_at DESC,id DESC LIMIT 8", (row['conversation_id'], turn_id)).fetchall()
        history = [{'user_text': r['user_text'], 'answer': r['answer']} for r in reversed(earlier)]
        # There is no database transaction held during the external API request.
        result = _provider().generate(packet, history, row['user_text'])
        allowed = {s['id']: s for s in packet['sources']}
        answer = result.get('answer')
        citations = result.get('citation_ids')
        if not isinstance(answer, str) or not answer.strip() or len(answer) > 18000 or not isinstance(citations, list) or any(not isinstance(c, str) or c not in allowed for c in citations):
            raise ValueError('invalid_response')
        model = result.get('model')
        prompt_revision = result.get('prompt_revision')
        if not isinstance(prompt_revision, str) or not 1 <= len(prompt_revision) <= 128:
            raise ValueError('invalid_response')
        if not isinstance(model, str) or not 1 <= len(model) <= 128:
            raise ValueError('invalid_response')
        citation_data = [{k: allowed[c][k] for k in ('id', 'kind', 'title', 'href')} for c in dict.fromkeys(citations)]
        raw_usage = result.get('usage') or {}
        usage = {k: v for k, v in raw_usage.items() if k in ('input_tokens', 'output_tokens', 'total_tokens', 'cached_input_tokens', 'reasoning_tokens') and type(v) is int and v >= 0}
        latency = result.get('latency_ms')
        if type(latency) is not int or not 0 <= latency <= 120000:
            raise ValueError('invalid_response')
        with conn:
            if _epoch(conn) != row['epoch']:
                return
            stamp = iso()
            conn.execute("UPDATE tutor_turns SET status='completed',answer=?,citations_json=?,model=?,prompt_revision=?,usage_json=?,generation_ms=?,completed_at=? WHERE id=? AND status='pending' AND lease_until>?", (answer.strip(), encode(citation_data), model, prompt_revision, encode(usage), latency, stamp, turn_id, stamp))
            conn.execute('UPDATE tutor_conversations SET updated_at=? WHERE id=?', (stamp, row['conversation_id']))
    except Exception as error:
        # Provider failures are typed and safe; never persist raw exception text.
        code = getattr(error, 'code', 'invalid_response' if isinstance(error, ValueError) else 'generation_failed')
        if not isinstance(code, str) or not re.fullmatch('[a-z_]{1,50}', code):
            code = 'generation_failed'
        state = network_workspace.config(conn)
        if row is not None and state and state['epoch'] == row['epoch']:
            with conn:
                conn.execute("UPDATE tutor_turns SET status='failed',error_code=?,completed_at=? WHERE id=? AND status='pending' AND epoch=?", (code, iso(), turn_id, row['epoch']))
    finally:
        conn.close()
