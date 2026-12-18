"""Selective, verified recovery of David's Cloud Practitioner notebook.

Never replace either live database. Quiesce writers and back up both stores;
rehearse on copies before confirming. The source is a read-only pre-reset backup.
"""
import copy
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from . import waypoint_state

IMPORT = 'aws-skill-builder-2026-11-10'
LESSONS = ('clf-c02-d1-l1', 'clf-c02-d1-l2')
SOURCE_SHA = 'a768a70e32ffdcc09f1a13005a635e0431b64e71ea9aa410e41b892bfdc87e19'


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _json(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def _source(path):
    path = Path(path).resolve()
    if not path.is_file() or digest(path) != SOURCE_SHA:
        raise ValueError('The exact verified November 16 pre-reset backup is required')
    c = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA query_only=ON')
    if c.execute('PRAGMA quick_check').fetchone()[0] != 'ok' or c.execute('PRAGMA foreign_key_check').fetchall():
        c.close()
        raise ValueError('Recovery source integrity failed')
    return c


def _rows(c, table, where, params=()):
    return [dict(r) for r in c.execute('SELECT * FROM '+table+' WHERE '+where, params)]


def _selected(c):
    lesson = 'lesson_id IN (?,?)'
    result = {'transcript_imports': _rows(c, 'transcript_imports', 'id=?', (IMPORT,)),
              'transcript_lessons': _rows(c, 'transcript_lessons', 'id IN (?,?)', LESSONS)}
    if len(result['transcript_imports']) != 1 or len(result['transcript_lessons']) != 2:
        raise ValueError('Incomplete Cloud notebook source')
    for table in ('transcript_media', 'transcript_links', 'transcript_prompts', 'lesson_review_questions', 'transcript_checks'):
        result[table] = _rows(c, table, lesson, LESSONS)
    for table in ('transcript_study_events', 'transcript_attachments', 'shared_learning_updates'):
        result[table] = _rows(c, table, 'import_id=?', (IMPORT,))
    for table in ('shared_learning_update_presentations', 'transcript_time_reports'):
        result[table] = _rows(c, table, 'update_id IN (SELECT id FROM shared_learning_updates WHERE import_id=?)', (IMPORT,))
    result['transcript_attempts'] = _rows(c, 'transcript_attempts', 'prompt_id IN (SELECT id FROM transcript_prompts WHERE '+lesson+')', LESSONS)
    result['lesson_review_heads'] = _rows(c, 'lesson_review_heads', 'bank_id IN (SELECT bank_id FROM lesson_review_questions WHERE '+lesson+')', LESSONS)
    result['transcript_check_events'] = _rows(c, 'transcript_check_events', 'check_id IN (SELECT id FROM transcript_checks WHERE '+lesson+')', LESSONS)
    history_ids = sorted({r['history_session_id'] for t in ('transcript_checks', 'transcript_time_reports') for r in result[t] if r['history_session_id'] is not None})
    result['study_sessions'] = _rows(c, 'study_sessions', 'id IN ('+','.join('?' for _ in history_ids)+')', history_ids)
    if any(r['exam_id'] is not None or r['week_id'] is not None for r in result['study_sessions']):
        raise ValueError('Unexpected catalog dependency in Cloud history; do not restore A+ catalog rows')
    if any(r['status'] != 'completed' for r in result['transcript_checks']):
        raise ValueError('Active historical checks cannot be silently resumed')
    return result


def _insert(c, table, row, key, *, numeric=False):
    """Preserve exact existing rows; remap only colliding integer surrogate IDs."""
    if numeric:
        fields = [k for k in row if k != key]
        prior = c.execute('SELECT * FROM '+table+' WHERE '+' AND '.join(k+' IS ?' for k in fields), tuple(row[k] for k in fields)).fetchone()
        if prior:
            return prior[key], False
    else:
        keys = (key,) if isinstance(key, str) else key
        prior = c.execute('SELECT * FROM '+table+' WHERE '+' AND '.join(k+'=?' for k in keys), tuple(row[k] for k in keys)).fetchone()
        if prior:
            if dict(prior) != row:
                raise ValueError('Conflicting existing '+table+' identity; no overwrite permitted')
            return row[key] if isinstance(key, str) else None, False
    values = dict(row)
    if numeric and c.execute('SELECT 1 FROM '+table+' WHERE '+key+'=?', (row[key],)).fetchone():
        values.pop(key)
    cur = c.execute('INSERT INTO '+table+' ('+','.join(values)+') VALUES ('+','.join('?' for _ in values)+')', tuple(values.values()))
    return (cur.lastrowid if numeric else row[key] if isinstance(key, str) else None), True


def _state(current, source):
    result = copy.deepcopy(current)
    cert = next((c for c in source['certs'] if c['id'] == 'aws-clf-c02'), None)
    if not cert:
        raise ValueError('Cloud milestone source is missing')
    # The official evaluation already satisfies D282. This personal study goal
    # awards zero additional CU and never claims the certification is earned.
    cert = copy.deepcopy(cert)
    cert.update(status='studying', cu=0, order=0,
                clears='D282 already satisfied by coursework; no additional transfer credit')
    existing = next((c for c in result['certs'] if c['id'] == 'aws-clf-c02'), None)
    if existing:
        cert = {**existing, 'status':'studying', 'cu':0, 'order':0, 'clears':cert['clears']}
    result['certs'] = [cert]+[c for c in result['certs'] if c['id'] != 'aws-clf-c02']
    for n, item in enumerate(result['certs']):
        item['order'] = n
        if item['id'] != 'aws-clf-c02' and (item['id'] == 'netplus' or item['status'] == 'studying'):
            if item['status'] != 'passed':
                item['status'] = 'paused'
    result['networkWorkspace']['mode'] = 'cloud-practitioner'
    return result


def restore(conn, source_backup, legacy_database, *, confirmed=False):
    source = _source(source_backup)
    try:
        selected = _selected(source)
        counts = {t:len(rows) for t,rows in selected.items()}
        result = {'status':'dry_run', 'databaseMutated':False, 'source_sha256':SOURCE_SHA,
                  'selectedCounts':counts, 'scope':'Cloud Practitioner notebook only; preserve Network+ and keep A+ retired',
                  'manifestTransformation':'Omit embedded original_waypoint_state snapshot; retain exact source hash and all lesson/evidence payloads'}
        if not confirmed:
            return result
        if conn.in_transaction:
            raise ValueError('Recovery requires no active transaction')
        legacy = Path(legacy_database).resolve()
        if not legacy.is_file():
            raise ValueError('Existing paired legacy database is required')
        main = next(r['file'] for r in conn.execute('PRAGMA database_list') if r['name']=='main')
        if Path(main).resolve() == legacy:
            raise ValueError('Paired stores must be distinct')
        workspace = conn.execute('SELECT * FROM learning_workspace WHERE id=1').fetchone()
        if not workspace or workspace['mode'] not in ('network-only', 'cloud-practitioner'):
            raise ValueError('Expected fenced learning workspace')
        source_state = json.loads(source.execute('SELECT state_json FROM waypoint_state WHERE singleton_id=1').fetchone()[0])
        conn.execute('ATTACH DATABASE ? AS restore_legacy', (str(legacy),))
        try:
            conn.execute('BEGIN IMMEDIATE')
            inserted = {}; mapping = {}
            def put(table, rows, key='id', numeric=False):
                inserted[table] = 0
                for r in rows:
                    identity, added = _insert(conn, table, r, key, numeric=numeric)
                    inserted[table] += int(added)
                    if table == 'study_sessions':
                        mapping[r['id']] = identity
            # The original import's embedded full-state snapshot includes retired
            # courses. It is not notebook evidence and is deliberately not merged.
            imports = copy.deepcopy(selected['transcript_imports'])
            for row in imports:
                manifest = json.loads(row['manifest_json']); manifest.pop('original_waypoint_state', None)
                row['manifest_json'] = _json(manifest)
            put('transcript_imports', imports)
            for t in ('transcript_lessons','transcript_media','transcript_links','transcript_prompts','transcript_study_events','transcript_attachments','lesson_review_questions'):
                put(t, selected[t], key='bank_id' if t=='lesson_review_questions' else 'asset_id' if t=='transcript_links' else 'id')
            put('lesson_review_heads', selected['lesson_review_heads'], key='question_key')
            put('shared_learning_updates', selected['shared_learning_updates'])
            put('shared_learning_update_presentations', selected['shared_learning_update_presentations'], key=('update_id','revision'))
            put('study_sessions', selected['study_sessions'], numeric=True)
            for t in ('transcript_time_reports','transcript_checks'):
                rows = copy.deepcopy(selected[t])
                for row in rows:
                    if row['history_session_id'] is not None:
                        row['history_session_id'] = mapping[row['history_session_id']]
                put(t, rows, key='update_id' if t=='transcript_time_reports' else 'id')
            for t in ('transcript_check_events','transcript_attempts'):
                put(t, selected[t], numeric=True)
            canonical = conn.execute('SELECT revision,state_json FROM waypoint_state WHERE singleton_id=1').fetchone()
            paired = conn.execute('SELECT revision,state_json FROM restore_legacy.waypoint_state WHERE singleton_id=1').fetchone()
            if not canonical or not paired or json.loads(canonical['state_json']) != json.loads(paired['state_json']):
                raise ValueError('Paired milestone states disagree; reconcile before restoring')
            state = _state(json.loads(canonical['state_json']), source_state)
            if state['networkWorkspace'].get('epoch') != workspace['epoch'] or state['networkWorkspace'].get('resetAt') != workspace['reset_at']:
                raise ValueError('Workspace fence mismatch')
            encoded = waypoint_state.validate(state)
            changed = encoded != canonical['state_json'] or workspace['mode'] != 'cloud-practitioner'
            revision = max(canonical['revision'],paired['revision'])+int(changed)
            if changed:
                stamp = datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
                for prefix in ('','restore_legacy.'):
                    conn.execute('UPDATE '+prefix+'waypoint_state SET state_json=?,revision=?,updated_at=? WHERE singleton_id=1', (encoded,revision,stamp))
                conn.execute("UPDATE learning_workspace SET mode='cloud-practitioner' WHERE id=1")
            if conn.execute('PRAGMA foreign_key_check').fetchall() or conn.execute('PRAGMA restore_legacy.foreign_key_check').fetchall():
                raise ValueError('Recovered dependency integrity failed')
            conn.commit()
            return {**result, 'status':'restored', 'databaseMutated':changed or any(inserted.values()),
                    'insertedCounts':inserted, 'historyIdMap':mapping, 'canonicalRevision':revision,
                    'workspaceMode':'cloud-practitioner', 'preservedEpoch':True}
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.execute('DETACH DATABASE restore_legacy')
    finally:
        source.close()
