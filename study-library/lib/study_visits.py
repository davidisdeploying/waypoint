"""Read-only visit projection from immutable, bounded activity intervals.

No daily/topic buckets and no record rewrites. Explicit pause/leave signals cut
visits; overlapping focus, video and check windows count once. Historical source
gaps are disclosed, never filled with invented study time.
"""
import hashlib
import json
from datetime import datetime, timezone

from . import guided_readings, network_course, study_activity, study_clock

HORIZON = 40
TOLERANCE = 0.001


def now():
    return datetime.now(timezone.utc).timestamp()


def _payload(raw):
    try:
        result = json.loads(raw)
        return result if isinstance(result, dict) else {}
    except (TypeError, ValueError):
        return {}


def _context(unit, value):
    if not isinstance(value, dict):
        return None
    video = next((v for v in unit['videos'] if v['videoId'] == value.get('video_id')), None)
    stage, index = value.get('stage'), value.get('reading_index')
    step = next((s for s in guided_readings._guides().get(unit['id'], {}).get('steps', []) if video and s['videoId'] == video['videoId']), None)
    if not video or stage not in ('watch', 'read', 'check') or type(index) is not int or not step or not 0 <= index < len(step['readings']):
        return None
    return {'stage': stage, 'video_id': video['videoId'], 'video_title': video['title'], 'excerpt_heading': step['readings'][index]['heading']}


def _timers(conn, units):
    runs, cuts, replaced = [], [], set()
    for kind, table, event_table, owner in [('focus', 'network_course_sessions', 'network_course_session_events', 'session_id'), ('assessment', 'transcript_checks', 'transcript_check_events', 'check_id')]:
        for row in conn.execute('SELECT * FROM '+table):
            if kind == 'focus':
                unit = units.get(row['unit_id']); catalog = None
            else:
                catalog = _payload(row['catalog_json'])
                unit = next((u for u in units.values() if u['lessonId'] == row['lesson_id']), None)
            if not unit:
                continue
            involved=[u for u in units.values() if catalog and u['lessonId'] in catalog.get('lesson_ids',[])] or [unit]
            mixed=bool(catalog and catalog.get('mode')=='mixed')
            events = conn.execute('SELECT * FROM '+event_table+' WHERE '+owner+'=? ORDER BY revision', (row['id'],)).fetchall()
            if not events:
                continue
            previous = None; running = False; current = None; context = None; source_runs = []

            def finish(end, reason, approximate=False, ongoing=False, submitted=False):
                nonlocal current
                if current is None and submitted and row['status'] == 'completed':
                    current = {'identity': kind+':'+row['id']+':submit:'+str(end), 'kind': kind, 'owner': row['id'], 'unit': unit, 'lesson_units':involved, 'mixed':mixed, 'title': catalog['title'] if catalog else unit['title'], 'start': end, 'end': end, 'windows': [], 'pieces': [], 'approximate': False, 'ongoing': False}
                if current is not None:
                    current.update(end=max(current['start'], end), end_reason=reason, approximate=current['approximate'] or approximate, ongoing=ongoing)
                    if submitted and row['status'] == 'completed':
                        result = _payload(row['result_json'])
                        if all(type(result.get(k)) is int for k in ('correct', 'total', 'percent')):
                            current['assessment'] = {k: result[k] for k in ('correct', 'total', 'percent')}
                            if not current['windows']:
                                current['windows'] = [(end,end)];current['pieces'] = [{'start':end,'end':end,'context':None}]
                    if current['windows']:
                        source_runs.append(current)
                current = None

            for event in events:
                timestamp = study_activity.ts(event['created_at']); action = event['action']; payload = _payload(event['payload_json'])
                if previous is not None and running:
                    delta = max(0, timestamp-previous); credited = min(HORIZON, int(delta))
                    if credited and current is not None:
                        current['windows'].append((previous, previous+credited))
                        current['pieces'].append({'start': previous, 'end': previous+credited, 'context': context})
                    if delta > HORIZON:
                        finish(previous+credited, 'heartbeat_timeout', approximate=True)
                        running = False
                if action in ('start', 'resume'):
                    if current is None:
                        current = {'identity': kind+':'+row['id']+':'+str(event['revision']), 'kind': kind, 'owner': row['id'], 'unit': unit, 'lesson_units':involved, 'mixed':mixed, 'title': catalog['title'] if catalog else unit['title'], 'start': timestamp, 'end': timestamp, 'windows': [], 'pieces': [], 'approximate': False, 'ongoing': False}
                    running = True
                if 'context' in payload or action == 'context':
                    context = _context(unit, payload.get('context')) if kind == 'focus' else None
                if action in ('pause', 'finish', 'submit'):
                    reason = payload.get('end_reason', 'submitted' if action == 'submit' else action)
                    if reason not in {'pause', 'finish', 'submitted', 'hidden', 'pagehide', 'leave', 'video_pause', 'video_ended', 'navigation', 'return_recovery', 'heartbeat_timeout', 'assessment_start', 'topic_change', 'manual_pause', 'unmount', 'route_leave', 'reload'}:
                        reason = action
                    cuts.append((timestamp, reason))
                    if current is not None and kind=='focus':
                        candidate=payload.get('boundary_video_id') or (context or {}).get('video_id')
                        if candidate in {v['videoId'] for v in unit['videos']}:current['end_video_id']=candidate
                    finish(timestamp, reason, approximate=reason in ('return_recovery', 'heartbeat_timeout'), submitted=action == 'submit')
                    running = False
                previous = timestamp
            if current is not None:
                fresh = running and previous is not None and 0 <= now()-previous <= HORIZON
                finish(previous, 'in_progress' if fresh else 'last_recorded_activity', approximate=not fresh, ongoing=fresh)
            # A submit timestamp alone cannot replace an older positive record
            # whose credited intervals are no longer reconstructible.
            if source_runs and row['active_seconds'] > 0 and not any(study_activity.seconds(r['windows']) > 0 for r in source_runs):
                source_runs = []
            if source_runs:
                if row['shared_update_id']:
                    replaced.add(row['shared_update_id'])
                elif kind == 'focus':
                    replaced.add('net-course-session-'+row['id'])
                elif row['status'] == 'completed':
                    replaced.add('check-'+row['id'])
                runs.extend(source_runs)
    return runs, cuts, replaced


def _videos(conn, units):
    video_units = {v['videoId']: (u, v) for u in units.values() for v in u['videos']}
    runs, cuts, signals = [], [], []
    for session in conn.execute('SELECT * FROM network_watch_sessions'):
        if session['video_id'] not in video_units:
            continue
        unit, video = video_units[session['video_id']]
        events = conn.execute('SELECT * FROM network_watch_events WHERE session_id=? ORDER BY sequence', (session['id'],)).fetchall()
        if not events:
            continue
        intervals = {r['id']: dict(r) for r in conn.execute('SELECT * FROM network_watch_intervals WHERE session_id=? ORDER BY start_at', (session['id'],))}
        previous = None; bucket = None; source_runs = []

        def finish(end, reason, approximate=False, ongoing=False):
            nonlocal bucket
            if bucket is not None and bucket['windows']:
                # A late end signal never stretches a visit over an unobserved gap.
                last = max(b for _, b in bucket['windows'])
                if end-last > HORIZON:
                    end = last; approximate = True
                    if reason not in ('hidden', 'pagehide', 'pause'):
                        reason = 'last_recorded_activity'
                bucket.update(end=max(last, end), end_reason=reason, approximate=bucket['approximate'] or approximate, ongoing=ongoing)
                source_runs.append(bucket)
            bucket = None

        for event_index,event in enumerate(events):
            data = _payload(event['payload_json']); timestamp = study_activity.ts(event['recorded_at']); sequence = event['sequence']
            interval = intervals.get(session['id']+':'+str(sequence)+':'+str(sequence+1))
            if previous is not None and timestamp-previous > HORIZON and bucket is not None:
                last_end = max((b for _, b in bucket['windows']), default=previous)
                # A reconstructed interval can itself contain measured progress
                # beyond the heartbeat window; retain every canonical second.
                if last_end < timestamp-TOLERANCE:
                    finish(last_end, 'client_interruption', approximate=True)
            following = _payload(events[event_index+1]['payload_json']) if event_index+1<len(events) else {}
            natural_end = data.get('reason')=='pause' and following.get('reason')=='ended' and 0<=study_activity.ts(events[event_index+1]['recorded_at'])-timestamp<=1 and abs(following.get('position',-10)-data.get('position',0))<=.01
            hidden = data.get('reason') == 'visibility' and not data.get('visible', True)
            terminal = data.get('reason') in ('pause', 'ended', 'finish', 'pagehide') or hidden
            if terminal:
                reason = 'ended' if natural_end else 'hidden' if hidden else data['reason']
                if reason in ('pause', 'hidden', 'pagehide'):
                    cuts.append((timestamp, reason));signals.append({'at':timestamp,'reason':reason,'video_id':video['videoId'],'owner':session['id']})
                finish(timestamp, reason)
            if interval:
                start, end = interval['start_at'], interval['end_at']
                if bucket is None:
                    bucket = {'identity': 'video:'+session['id']+':'+str(sequence), 'kind': 'video', 'owner': session['id'], 'unit': unit, 'title': video['title'], 'video_id': video['videoId'], 'start': start, 'end': end, 'windows': [], 'pieces': [], 'approximate': False, 'ongoing': False}
                bucket['windows'].append((start, end));bucket['pieces'].append({'start': start, 'end': end, 'context': None});bucket['approximate'] |= bool(interval['reconstructed'])
            previous = timestamp
        if bucket is not None:
            fresh = session['status'] == 'recording' and previous is not None and 0 <= now()-previous <= HORIZON
            finish(max(b for _, b in bucket['windows']), 'in_progress' if fresh else 'last_recorded_activity', approximate=not fresh, ongoing=fresh)
        runs.extend(source_runs)
    return runs, cuts, signals


def _video_cuts(timers, signals):
    """Coalesce one explicit same-video end cause with its server ack only."""
    matching={reason:{'pause'} for reason in ('video_pause','pause','finish','navigation','topic_change','manual_pause','unmount','route_leave','assessment_start')}
    matching.update(hidden={'hidden'},pagehide={'pagehide'},leave={'hidden','pagehide'})
    result=[]
    for signal in signals:
        matched=False
        for run in timers:
            if run['kind']!='focus' or run.get('end_video_id')!=signal['video_id']:continue
            cause_matches=signal['reason'] in matching.get(run['end_reason'],set())
            if signal['reason']=='pause' and run['end_reason'] in ('hidden','pagehide','leave'):
                cause_matches=any(previous['owner']==signal['owner'] and previous['reason'] in matching.get(run['end_reason'],set()) and 0<=signal['at']-previous['at']<=1 for previous in signals)
            if not cause_matches:continue
            if not run['start']<=signal['at']<=run['end'] or not 0<=run['end']-signal['at']<=HORIZON:continue
            if any(other['kind']=='focus' and signal['at']<other['start']<=run['end'] for other in timers):continue
            matched=True;break
        if not matched:result.append((signal['at'],signal['reason']))
    return result


def _split(runs, cuts):
    result = []
    for run in runs:
        if run.get('assessment') and study_activity.seconds(run['windows'])==0:
            result.append(run);continue
        times = sorted({t for t, _ in cuts if run['start'] < t < run['end']})
        bounds = [run['start'], *times, run['end']]
        for start, end in zip(bounds, bounds[1:]):
            windows = [(max(a, start), min(b, end)) for a, b in run['windows'] if min(b, end) > max(a, start)]
            if not windows:
                continue
            part = {**run, 'start': start, 'end': end, 'windows': windows, 'pieces': [{**p, 'start': max(p['start'], start), 'end': min(p['end'], end)} for p in run['pieces'] if min(p['end'], end) > max(p['start'], start)], 'assessment': run.get('assessment') if end == run['end'] else None, 'ongoing': run['ongoing'] and end == run['end']}
            if start != run['start'] and run['kind']=='focus' and not run.get('companion'):
                part['approximate']=True;part['legacy_continuation']=True
            if end != run['end']:
                part['end_reason'] = next(reason for t, reason in cuts if t == end)
            result.append(part)
    return result


def project(conn):
    from . import skillbuilder_companion
    external=skillbuilder_companion.runs(conn)
    if not external and not conn.execute('SELECT 1 FROM network_course_imports WHERE id=?', (network_course.IMPORT_ID,)).fetchone():
        return {'updates': [], 'replaced_ids': set()}
    imported=conn.execute('SELECT 1 FROM network_course_imports WHERE id=?',(network_course.IMPORT_ID,)).fetchone()
    course = network_course.catalog(conn) if imported else {'units':[]}; units = {u['id']: u for u in course['units']}
    timers, cuts, replaced = _timers(conn, units); videos, video_cuts, signals = _videos(conn, units); cuts += _video_cuts(timers, signals)
    runs = _split(timers+videos+external, cuts)
    groups = []
    for run in sorted(runs, key=lambda r: (r['start'], r['identity'])):
        if groups:
            group = groups[-1]
            boundary = any(group['start'] < t <= run['start'] and group['end']-TOLERANCE <= t <= run['start']+TOLERANCE for t, _ in cuts)
            external_boundary=run.get('companion') and abs(run['start']-group['end'])<=TOLERANCE and any(r.get('companion') and r['owner']!=run['owner'] for r in group['runs']) and not any(not native.get('companion') and native['start']<run['start']<native['end'] for native in runs)
            if run['start'] <= group['end']+TOLERANCE and not boundary and not external_boundary:
                group['runs'].append(run);group['end'] = max(group['end'], run['end']);continue
        groups.append({'start': run['start'], 'end': run['end'], 'runs': [run]})
    updates = []
    for group in groups:
        rows = group['runs']; windows = [w for r in rows for w in r['windows']]; seconds = round(study_activity.seconds(windows), 3)
        # Derived identities are tied to a source boundary, not a daily ordinal.
        first = min(rows, key=lambda r: (r['start'], r['identity']))
        identity = 'study-visit-'+hashlib.sha256((first['identity']+':'+str(group['start'])).encode()).hexdigest()[:24]
        by_activity = {}; lessons = []; topics = list(dict.fromkeys(r['unit']['title'] for r in rows)) if all(r.get('companion') for r in rows) else ['Network+']; assessment = None; featured = []
        for run in rows:
            unit = run['unit']
            for involved_unit in run.get('lesson_units',[unit]):
                if involved_unit['title'] not in lessons:lessons.append(involved_unit['title'])
                if involved_unit['objective'] not in topics:topics.append(involved_unit['objective'])
            for piece in run['pieces']:
                context = piece['context']; key = (run['kind'], run.get('companion',False), run.get('video_id'), context['stage'] if context else None, context['video_id'] if context else None, context['excerpt_heading'] if context and context['stage'] == 'read' else None, unit['id'])
                item = by_activity.setdefault(key, {'kind': run['kind'], 'title': run['title'] if run.get('companion') else context['video_title'] if run['kind']=='focus' and context else unit['title'] if run['kind']=='focus' else run['title'], '_windows': []})
                item['_windows'].append((piece['start'], piece['end']))
                if run.get('companion'):item['source']=run.get('provider','skill_builder');item['inferred_reading']=run.get('inferred_reading',False)
                if run.get('video_id'):item['video_id'] = run['video_id']
                if context:
                    item['stage'] = context['stage'];item['video_id'] = context['video_id']
                    if context['stage'] == 'read':item['excerpt_heading'] = context['excerpt_heading']
                if run.get('assessment'):
                    item['assessment'] = run['assessment'];assessment = run['assessment']
            if run.get('assessment'):
                source = conn.execute('SELECT payload_json FROM shared_learning_updates WHERE id=?', ('check-'+run['owner'],)).fetchone()
                if source:
                    payload = _payload(source[0]); selected = conn.execute('SELECT payload_json FROM shared_learning_update_presentations WHERE update_id=? ORDER BY revision DESC LIMIT 1', ('check-'+run['owner'],)).fetchone()
                    diagrams = _payload(selected[0]).get('featured_diagrams', payload.get('featured_diagrams', [])) if selected else payload.get('featured_diagrams', [])
                    for diagram in diagrams:
                        if diagram.get('asset_id') not in {d.get('asset_id') for d in featured}:featured.append(diagram)
        activities = []
        for item in by_activity.values():
            item['active_seconds'] = round(study_activity.seconds(item.pop('_windows')), 3);activities.append(item)
        end_run = max(rows, key=lambda r: (r['end'], not r['ongoing'], r['identity']))
        ongoing = any(r['ongoing'] for r in rows)
        reason = 'in_progress' if ongoing else end_run['end_reason']
        approximate = any(r['approximate'] for r in rows)
        zone = study_clock.study_zone(); local = lambda t: datetime.fromtimestamp(t, timezone.utc).astimezone(zone).replace(tzinfo=None).isoformat(timespec='seconds')
        utc = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat().replace('+00:00', 'Z')
        notes = 'Source activity times overlap where indicated; total active time counts each moment once.'
        if approximate:notes += ' A boundary is limited to the last recorded activity or a bounded heartbeat; actual departure time was not established.'
        unconfirmed_return=any(r.get('legacy_continuation') for r in rows)
        if unconfirmed_return:notes += ' An older focus clock continued after a pause or leave signal; a return was not recorded.'
        if any(not r.get('companion') and r['kind'] == 'focus' and any(p['context'] is None for p in r['pieces']) for r in rows):notes += ' Specific reading views were not logged for part of this visit.'
        if any(r.get('inferred_reading') for r in rows):notes += (' YouTube' if all(r.get('provider')=='youtube' for r in rows if r.get('inferred_reading')) else ' Skill Builder')+' reading-view time is inferred from explicit eligible foreground samples; it does not prove reading or comprehension.'
        companion_labels=list(dict.fromkeys(r['unit']['title'] for r in rows if r.get('companion')))
        update = {'id': identity, 'activity_type': 'study_session', 'study_date': study_clock.local_date(utc(group['start'])).isoformat(), 'title': 'Study visit: '+(' / '.join(companion_labels)) if companion_labels else 'Network+ mixed review visit' if all(r['kind']=='assessment' for r in rows) and any(r.get('mixed') for r in rows) else 'Network+ study visit: '+(' · '.join(lessons[:2]) if len(lessons) <= 2 else str(len(lessons))+' topics'), 'summary': ' '.join(('Reading view: '+item['excerpt_heading'] if item.get('stage')=='read' else {'focus':'Focused study: ','video':'Watched: ','assessment':'Knowledge check: '}[item['kind']]+item['title'])+'.' for item in activities), 'topics': topics[:8], 'completed_lessons': 0, 'diagram_count': min(3, len(featured)), 'featured_diagrams': featured[:3], 'understanding': 'course_check_recorded' if assessment else 'not_assessed', 'active_duration_seconds': seconds, 'observation_note': notes, 'lesson_titles': lessons, 'activities': activities, 'visit': {'started_at': utc(group['start']), 'ended_at': utc(group['end']), 'end_reason': reason, 'ongoing': ongoing, 'unconfirmed_return':unconfirmed_return, 'evidence': 'browser_companion_observation' if all(r.get('companion') for r in rows) else 'combined_activity' if any(r.get('companion') for r in rows) else 'first_party_activity'}, 'timing': {'timezone': 'America/Chicago', 'observed_start_local': None, 'observed_end_local': None, 'observed_seconds': None, 'reported': None, 'tracked': {'start_local': local(group['start']), 'end_local': local(group['end']), 'active_seconds': seconds, 'basis': 'bounded_companion_observation' if all(r.get('companion') for r in rows) else 'first_party_uninterrupted_visit', 'approximate': approximate}}}
        if assessment:update['assessment'] = assessment
        updates.append(update)
    updates.sort(key=lambda u: (u['visit']['started_at'], u['id']), reverse=True)
    return {'updates': updates, 'replaced_ids': replaced}
