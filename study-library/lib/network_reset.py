"""Explicit, backed-up Network-only workspace reset. Never invoked by startup.

Callers must quiesce writers, back up BOTH stores, and rehearse first. An attached
SQLite transaction updates both stores normally; WAL cannot guarantee atomicity
across files after a power loss, so independent backups remain the rollback point.
"""
import copy
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from . import waypoint_state

COURSE_ID = 'network-n10-009-personal'
IMPORT_ID = 'network-course-sources-20261116-v1'
BOOK_SLUG = 'network-n10-009-exam-cram-8e'
PLANNED_IDS = ('netplus', 'secplus', 'aws-aif-c01')
RETIRED = re.compile(r'aws-clf-c02|clf-c02|cloud practitioner|\baplus\b|CompTIA\s+A\+|220-120[12]|(?<![A-Za-z0-9])A\+(?![A-Za-z0-9])', re.I)
_REMOVE = object()
NEUTRAL_CAVEAT = ('Potential certification transfer credit applies only if earned and accepted by WGU before enrollment. '
                  'Official awards remain unchanged until WGU issues an updated evaluation.')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def _rows_digest(rows):
    hashes = []
    for row in rows:
        h = hashlib.sha256()
        for value in tuple(row):
            if value is None:
                tag, payload = b'n', b''
            elif isinstance(value, bytes):
                tag, payload = b'b', value
            else:
                tag, payload = type(value).__name__.encode(), str(value).encode()
            h.update(tag + b':' + str(len(payload)).encode() + b':' + payload)
        hashes.append(h.digest())
    return {'rows': len(hashes), 'sha256': hashlib.sha256(b''.join(sorted(hashes))).hexdigest()}


def _protected(conn):
    book = conn.execute('SELECT id FROM books WHERE slug=?', (BOOK_SLUG,)).fetchone()
    cert = conn.execute('SELECT id FROM certifications WHERE code=?', ('netplus',)).fetchone()
    exam = conn.execute('SELECT id FROM exams WHERE code=?', ('N10-009',)).fetchone()
    if not book or not cert or not exam:
        raise ValueError('The preserved Network+ book, certification and exam must exist before reset')
    queries = {
        'network_book': ('SELECT * FROM books WHERE id=?', (book['id'],)),
        'network_sections': ('SELECT * FROM sections WHERE book_id=?', (book['id'],)),
        'network_certification': ('SELECT * FROM certifications WHERE id=?', (cert['id'],)),
        'network_exam': ('SELECT * FROM exams WHERE id=?', (exam['id'],)),
        'network_course_imports': ('SELECT * FROM network_course_imports', ()),
        'network_video_sources': ('SELECT * FROM network_course_video_sources', ()),
        'network_video_assets': ('SELECT * FROM network_video_assets', ()),
        'network_slide_imports': ('SELECT * FROM network_slide_imports', ()),
        'network_video_frames': ('SELECT * FROM network_video_frames', ()),
        'network_questions': ('SELECT q.* FROM lesson_review_questions q JOIN transcript_lessons l ON l.id=q.lesson_id WHERE l.import_id=?', (IMPORT_ID,)),
        'network_question_heads': ('SELECT h.* FROM lesson_review_heads h JOIN lesson_review_questions q ON q.bank_id=h.bank_id JOIN transcript_lessons l ON l.id=q.lesson_id WHERE l.import_id=?', (IMPORT_ID,)),
        'education_evaluations': ('SELECT * FROM education_evaluations', ()),
        'network_transcript_import_identity': ('SELECT id,sha256,imported_at FROM transcript_imports WHERE id=?', (IMPORT_ID,)),
    }
    out = {name: _rows_digest(conn.execute(sql, params)) for name, (sql, params) in queries.items()}
    lessons = []
    for row in conn.execute('SELECT id,import_id,payload_json FROM transcript_lessons WHERE import_id=?', (IMPORT_ID,)):
        payload = json.loads(row['payload_json']); payload.pop('learning_status', None)
        lessons.append((row['id'], row['import_id'], _json(payload)))
    out['network_lessons_source'] = _rows_digest(lessons)
    row = conn.execute('SELECT manifest_json FROM transcript_imports WHERE id=?', (IMPORT_ID,)).fetchone()
    if not row:
        raise ValueError('The Network+ notebook source import is missing')
    manifest = json.loads(row['manifest_json']); manifest.pop('original_waypoint_state', None)
    out['network_manifest_without_old_state'] = _rows_digest([(_json(manifest),)])
    expected = {'network_book': 1, 'network_sections': 42, 'network_certification': 1, 'network_exam': 1,
                'network_course_imports': 1, 'network_video_sources': 87, 'network_video_assets': 87,
                'network_slide_imports': 1, 'network_video_frames': 2130, 'network_questions': 52,
                'network_question_heads': 52, 'education_evaluations': 1, 'network_lessons_source': 26,
                'network_transcript_import_identity': 1}
    bad = {key: {'expected': n, 'actual': out[key]['rows']} for key, n in expected.items() if out[key]['rows'] != n}
    if bad:
        raise ValueError('Incomplete preserved resource inventory: ' + _json(bad))
    return out


def _table_counts(conn):
    return {row['name']: conn.execute('SELECT count(*) FROM "' + row['name'] + '"').fetchone()[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}


def _workspace(conn):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learning_workspace'").fetchone():
        return None
    row = conn.execute('SELECT mode,epoch,reset_at FROM learning_workspace WHERE id=1').fetchone()
    return {'mode': row['mode'], 'epoch': row['epoch'], 'resetAt': row['reset_at']} if row else None


def _legacy_read(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError('Existing legacy database is required')
    c = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True); c.row_factory = sqlite3.Row
    try:
        row = c.execute('SELECT singleton_id,revision,state_json FROM waypoint_state WHERE singleton_id=1').fetchone()
        if not row:
            raise ValueError('Legacy milestone state is missing')
        return dict(row)
    finally:
        c.close()


def inventory(conn, legacy_database):
    state = conn.execute('SELECT revision FROM waypoint_state WHERE singleton_id=1').fetchone()
    if not state:
        raise ValueError('Canonical milestone state is missing')
    return {'status': 'dry_run', 'databaseMutated': False, 'tableCounts': _table_counts(conn),
            'protectedSourceFingerprints': _protected(conn), 'workspace': _workspace(conn),
            'canonicalRevision': state['revision'], 'legacyRevision': _legacy_read(legacy_database)['revision'],
            'scope': 'Remove prior live learning/history and A+/CLF resources; preserve Network+ resources and official education evaluation',
            'archives': 'Source originals, Git history, Vault artifacts and verified offline backups are retained'}


def _clean_tree(value):
    if isinstance(value, dict):
        if value.get('id') in ('aplus', 'aws-clf-c02'):
            return _REMOVE
        return {k: cleaned for k, v in value.items()
                if k != 'cloudPractitionerDecision' and (cleaned := _clean_tree(v)) is not _REMOVE}
    if isinstance(value, list):
        return [cleaned for item in value if (cleaned := _clean_tree(item)) is not _REMOVE]
    if isinstance(value, str) and RETIRED.search(value):
        if value in ('aplus', 'aws-clf-c02'):
            return _REMOVE
        return NEUTRAL_CAVEAT
    return value


def _clean_state(state, workspace, study_date):
    result = copy.deepcopy(state)
    result.setdefault('meta', {})['startDate'] = study_date
    by_id = {c['id']: c for c in result['certs']}
    if not all(key in by_id for key in PLANNED_IDS):
        raise ValueError('The three reviewed certification goals must exist before reset')
    result['certs'] = []
    for n, key in enumerate(PLANNED_IDS, 1):
        item = by_id[key]; item.update(order=n, status='todo', started='', exam='', actualHours=None)
        item['pass'] = ''; result['certs'].append(item)
    result['log'] = []; result['studySummary'] = None; result['studySummaryReceivedAt'] = None
    degree = _clean_tree(result.get('degreePlan', {}))
    if 'certifications' in degree:
        degree['certifications'] = [c for c in degree['certifications'] if c.get('id') in PLANNED_IDS]
    study = degree.setdefault('studyPlan', {})
    study.update(startDate=study_date, hoursPerWeek=5, minutesPerStudyDay=60, days='Monday–Friday')
    planned = degree.get('certificationStudyPlan', {})
    if 'weeklyHours' in planned:
        planned['weeklyHours'] = 5
    if 'optionalExamNote' in planned:
        planned['optionalExamNote'] = 'These certifications are optional before enrollment; remaining requirements can be completed at WGU.'
    result['degreePlan'] = degree; result['networkWorkspace'] = workspace
    # Remove obsolete study references anywhere in the public/private milestone envelope.
    # Course notes may lose obsolete study wording; official identities/awards cannot change.
    result = _clean_tree(result)
    identity_fields = ('code', 'name', 'cu', 'status', 'transferStatus')
    identity = lambda rows: [{key: row.get(key) for key in identity_fields} for row in rows]
    if identity(result.get('courses', [])) != identity(state.get('courses', [])):
        raise ValueError('Official course names, statuses and awards cannot change in a learning reset')
    if RETIRED.search(_json(result)):
        raise ValueError('Retired study references remain in milestone state')
    return result


def reset_workspace(conn, legacy_database, *, confirmed=False, study_date=None):
    if not confirmed:
        return inventory(conn, legacy_database)
    if conn.in_transaction:
        raise ValueError('Reset requires a connection with no active transaction')
    legacy_path = Path(legacy_database).resolve()
    _legacy_read(legacy_path)
    main_path = next((r['file'] for r in conn.execute('PRAGMA database_list') if r['name'] == 'main'), '')
    if main_path and Path(main_path).resolve() == legacy_path:
        raise ValueError('Canonical and legacy databases must be different files')
    if any(r['name'] == 'reset_legacy' for r in conn.execute('PRAGMA database_list')):
        raise ValueError('Reserved reset_legacy attachment is already in use')
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='learning_workspace'").fetchone():
        raise ValueError('Apply the supported schema 28 migration before confirming reset')
    day = date.fromisoformat(study_date) if study_date else datetime.now(ZoneInfo('America/Chicago')).date()
    stamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    workspace = {'mode': 'network-only', 'epoch': uuid.uuid4().hex, 'resetAt': stamp}
    conn.execute('ATTACH DATABASE ? AS reset_legacy', (str(legacy_path),))
    try:
        conn.execute('PRAGMA foreign_keys=ON'); conn.execute('BEGIN IMMEDIATE')
        before_counts = _table_counts(conn); protected = _protected(conn)
        row = conn.execute('SELECT revision,state_json FROM waypoint_state WHERE singleton_id=1').fetchone()
        old_state = json.loads(row['state_json']); legacy = conn.execute('SELECT revision FROM reset_legacy.waypoint_state WHERE singleton_id=1').fetchone()
        state = _clean_state(old_state, workspace, day.isoformat()); encoded = waypoint_state.validate(state)
        prior_progress = conn.execute('SELECT revision FROM personal_course_progress WHERE course_id=?', (COURSE_ID,)).fetchone()
        progress_revision = (prior_progress['revision'] if prior_progress else 0) + 1
        net_cert = conn.execute('SELECT id FROM certifications WHERE code=?', ('netplus',)).fetchone()['id']
        net_exam = conn.execute('SELECT id FROM exams WHERE code=?', ('N10-009',)).fetchone()['id']
        net_book = conn.execute('SELECT id FROM books WHERE slug=?', (BOOK_SLUG,)).fetchone()['id']
        # All learner evidence is explicitly reset. Clear restrictive children first.
        for table in ('network_watch_intervals', 'network_watch_events', 'network_watch_sessions', 'network_watch_devices',
                      'network_course_session_events', 'network_course_sessions', 'transcript_check_events', 'transcript_checks',
                      'transcript_time_reports', 'shared_learning_update_presentations', 'shared_learning_updates',
                      'transcript_attempts', 'transcript_study_events', 'guided_study_events', 'guided_study_sessions',
                      'study_clock_segments', 'remediation_readings', 'remediation_items', 'plan_task_exemptions',
                      'scope_mastery', 'diagnostic_responses', 'diagnostic_attempts', 'practice_exam_responses',
                      'practice_exam_attempts', 'practice_exam_question_pool', 'practice_attempts',
                      'objective_retention_reviews', 'objective_retention_state', 'learning_events', 'objective_mastery',
                      'lab_template_launches', 'hands_on_labs', 'study_annotations', 'learning_requests', 'study_sessions',
                      'personal_course_events', 'personal_course_progress', 'education_plan_history', 'study_week_goals'):
            conn.execute('DELETE FROM ' + table)
        # Retired notebook resources; keep all resources belonging to the Network source import.
        old_lessons = 'SELECT id FROM transcript_lessons WHERE import_id<>?'
        conn.execute('DELETE FROM lesson_review_heads WHERE bank_id IN (SELECT bank_id FROM lesson_review_questions WHERE lesson_id IN (' + old_lessons + '))', (IMPORT_ID,))
        conn.execute('DELETE FROM lesson_review_questions WHERE lesson_id IN (' + old_lessons + ')', (IMPORT_ID,))
        for table in ('transcript_prompts', 'transcript_links', 'transcript_media'):
            conn.execute('DELETE FROM ' + table + ' WHERE lesson_id IN (' + old_lessons + ')', (IMPORT_ID,))
        conn.execute('DELETE FROM transcript_lessons WHERE import_id<>?', (IMPORT_ID,))
        conn.execute('DELETE FROM transcript_attachments WHERE import_id<>?', (IMPORT_ID,))
        conn.execute('DELETE FROM transcript_imports WHERE id<>?', (IMPORT_ID,))
        manifest_row = conn.execute('SELECT manifest_json FROM transcript_imports WHERE id=?', (IMPORT_ID,)).fetchone()
        manifest = json.loads(manifest_row['manifest_json']); manifest.pop('original_waypoint_state', None)
        conn.execute('UPDATE transcript_imports SET manifest_json=? WHERE id=?', (_json(manifest), IMPORT_ID))
        for lesson in conn.execute('SELECT id,payload_json FROM transcript_lessons WHERE import_id=?', (IMPORT_ID,)).fetchall():
            payload = json.loads(lesson['payload_json'])
            if payload.get('learning_status') != 'not_started_understanding_not_assessed':
                payload['learning_status'] = 'not_started_understanding_not_assessed'
                conn.execute('UPDATE transcript_lessons SET payload_json=? WHERE id=?', (_json(payload), lesson['id']))
        # Compiler RESTRICT links must disappear before retired source/build parents.
        old_packs = 'SELECT id FROM certification_packs WHERE certification_id<>?'
        conn.execute('DELETE FROM certification_pack_active_builds WHERE certification_id<>?', (net_cert,))
        for table in ('objective_dossiers', 'certification_pack_objectives', 'certification_pack_sources', 'compiler_findings'):
            conn.execute('DELETE FROM ' + table + ' WHERE pack_id IN (' + old_packs + ')', (net_cert,))
        conn.execute('DELETE FROM certification_pack_builds WHERE certification_id<>?', (net_cert,))
        conn.execute('DELETE FROM certification_packs WHERE certification_id<>?', (net_cert,))
        conn.execute('DELETE FROM source_verification_runs WHERE source_id IN (SELECT id FROM source_registry WHERE certification_id<>?)', (net_cert,))
        conn.execute('DELETE FROM source_registry WHERE certification_id<>?', (net_cert,))
        conn.execute('DELETE FROM question_bank WHERE exam_id<>?', (net_exam,))
        conn.execute('DELETE FROM diagnostic_scopes WHERE exam_id<>? OR exam_id IS NULL', (net_exam,))
        conn.execute('DELETE FROM study_plans WHERE certification_id<>?', (net_cert,))
        conn.execute('DELETE FROM objective_chunk_links WHERE book_id<>? OR objective_id IN (SELECT id FROM objectives WHERE exam_id<>?)', (net_book, net_exam))
        conn.execute('DELETE FROM objectives WHERE exam_id<>?', (net_exam,))
        conn.execute('DELETE FROM domains WHERE exam_id<>?', (net_exam,))
        conn.execute('DELETE FROM exams WHERE certification_id<>?', (net_cert,))
        conn.execute('DELETE FROM certifications WHERE id<>?', (net_cert,))
        # Cascades execute the existing FTS delete triggers for retired sections.
        conn.execute('DELETE FROM books WHERE id<>?', (net_book,))
        conn.execute('INSERT INTO personal_course_progress VALUES (?,?,?,?)',
                     (COURSE_ID, progress_revision, _json({'cursor': 'intro', 'completed': [], 'drafts': {}, 'checklists': {}}), stamp))
        monday = (day - timedelta(days=day.weekday())).isoformat()
        conn.execute('INSERT INTO study_week_goals VALUES (?,?,?,?)', (monday, 60, stamp, stamp))
        conn.execute("INSERT INTO learning_workspace VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE SET mode=excluded.mode,epoch=excluded.epoch,reset_at=excluded.reset_at",
                     (workspace['mode'], workspace['epoch'], stamp))
        new_revision = max(row['revision'], legacy['revision']) + 1
        for prefix in ('', 'reset_legacy.'):
            conn.execute('UPDATE ' + prefix + 'waypoint_state SET revision=?,state_json=?,updated_at=?,migration_id=? WHERE singleton_id=1',
                         (new_revision, encoded, stamp, 'network-only-reset-' + workspace['epoch']))
        after_protected = _protected(conn)
        if protected != after_protected:
            raise ValueError('A protected Network+ source or official evaluation changed; reset rolled back')
        if conn.execute('PRAGMA foreign_key_check').fetchall() or conn.execute('PRAGMA reset_legacy.foreign_key_check').fetchall():
            raise ValueError('Foreign-key violation; reset rolled back')
        after_counts = _table_counts(conn)
        result = {'status': 'applied', 'databaseMutated': True, 'workspace': workspace, 'studyDate': day.isoformat(),
                  'canonicalRevision': new_revision, 'legacyRevision': new_revision, 'networkProgressRevision': progress_revision,
                  'beforeTableCounts': before_counts, 'afterTableCounts': after_counts,
                  'protectedSourceFingerprints': after_protected, 'protectedSourcesUnchanged': True,
                  'officialAwardsUnchanged': True, 'historyMinutes': 0, 'assessmentAttempts': 0,
                  'rollback': 'Use the caller-verified backups of BOTH databases; never use a QA database as production state',
                  'archives': 'Original sources, Git history, Vault artifacts and offline backups retained'}
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute('DETACH DATABASE reset_legacy')
