"""Private review links derived from each completed attempt's immutable sources.

No current question-head lookup, answer regrading, arbitrary URL locators, or
learner-state writes occur here. Exact EPUB identity is checked at read time.
"""
import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from .api_logic import ApiError
from . import guided_readings, network_course


@lru_cache(maxsize=1)
def _units():
    return json.loads(network_course.CATALOG.read_text())['units']


@lru_cache(maxsize=1)
def _legacy_sources():
    path = Path(__file__).resolve().parents[1] / 'sources/personal_courses/question-review-anchors.json'
    try:
        data = json.loads(path.read_text())
        return data['questions'] if data['version'] == 1 else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def sources(question, fallback_lesson_id, attempt_id):
    """Add presentation metadata without rewriting the saved question catalog."""
    empty = {'videos': [], 'readings': []}
    lesson_id = question.get('lesson_id', fallback_lesson_id)
    unit = next((u for u in _units() if u['lessonId'] == lesson_id), None)
    refs = question.get('source_references')
    if not unit or not isinstance(refs, dict):
        return empty
    legacy = None
    if not refs.get('book_anchors'):
        key = lesson_id+'/'+str(question.get('source_question_id', question['id']))
        entry = _legacy_sources().get(key)
        if isinstance(entry, dict) and entry.get('prompt') == question.get('prompt') and entry.get('sourceReferences') == refs:
            legacy = entry
    video_ids = legacy.get('videoIds', refs.get('video_ids', [])) if legacy else refs.get('video_ids', [])
    selected = [v for v in unit['videos'] if v['videoId'] in video_ids]
    if not selected:
        return empty
    videos = [{'title': v['title'], 'href': '/network-plus/'+unit['id']+'?'+urlencode({'video': v['videoId'], 'stage': 'watch'})} for v in selected]
    # Question-level references can name a different original section from
    # the broad unit reading (including front matter). They are not restricted
    # to that unit's coarse chapter mapping. Rendering verifies actual identity.
    section_ids = [s for s in refs.get('book_sections', []) if isinstance(s, str) and s.startswith('network-n10-009-exam-cram-8e:')]
    sections = {r['stableId']: r for u in _units() for r in u['readings'] if r['stableId'] in section_ids}
    anchors = refs.get('book_anchors', [])
    locators = []
    if anchors:
        for anchor in anchors:
            if not isinstance(anchor, dict) or not all(isinstance(anchor.get(k), str) and anchor[k].strip() for k in ('sourceMember', 'anchor', 'heading')):
                continue
            section = next((r for r in sections.values() if r['sourceMember'] == anchor['sourceMember']), None)
            stable_id = section_ids[0] if len(section_ids) == 1 else section['stableId'] if section else None
            if stable_id:
                locators.append({'stableId': stable_id, **{k: anchor[k] for k in ('sourceMember', 'anchor', 'heading')}})
    elif legacy:
        # Reviewed supplemental locators correct coarse historical references,
        # while exact prompt and original-reference identity preserve provenance.
        for locator in legacy.get('readings', []):
            if isinstance(locator, dict) and all(isinstance(locator.get(k), str) and locator[k].strip() for k in ('stableId', 'sourceMember', 'anchor', 'heading')) and locator['stableId'].startswith('network-n10-009-exam-cram-8e:'):
                locators.append({k: locator[k] for k in ('stableId', 'sourceMember', 'anchor', 'heading')})
    readings = []
    for index, locator in enumerate(locators):
        query = {'video': selected[0]['videoId'], 'stage': 'read', 'attempt': attempt_id, 'question': question['id'], 'source': index}
        endpoint = 'network-course/review/'+quote(str(attempt_id), safe='')+'/questions/'+quote(str(question['id']), safe='')+'/readings/'+str(index)
        readings.append({**locator, 'title': locator['heading'], 'href': '/network-plus/'+unit['id']+'?'+urlencode(query), 'endpoint': endpoint})
    if readings:
        for video, source in zip(videos, selected):
            video['href'] = '/network-plus/'+unit['id']+'?'+urlencode({'video': source['videoId'], 'stage': 'watch', 'attempt': attempt_id, 'question': question['id'], 'source': 0})
    result = {'videos': videos, 'readings': readings}
    if legacy and isinstance(legacy.get('scopeNote'), str):
        result['scope_note'] = legacy['scopeNote']
        for reading in readings:
            reading['title'] = 'Related reading: '+reading['heading']
    return result


def reading(conn, attempt_id, question_id, index):
    from . import transcript_checks
    row = conn.execute('SELECT * FROM transcript_checks WHERE id=?', (attempt_id,)).fetchone()
    if not row:
        raise ApiError(404, 'Knowledge check not found')
    if row['status'] != 'completed':
        raise ApiError(409, 'Finish the check before opening its review sources')
    catalog = json.loads(row['catalog_json'])
    question = next((q for q in catalog['questions'] if q['id'] == question_id), None)
    if question is None:
        raise ApiError(404, 'Question not found in this saved check')
    lesson_id = question.get('lesson_id', row['lesson_id'])
    transcript_checks._ensure_active_lesson(conn, lesson_id)
    metadata = sources(question, row['lesson_id'], attempt_id)
    if type(index) is not int or not 0 <= index < len(metadata['readings']):
        raise ApiError(404, 'Question book excerpt not found')
    # The file-backed presentation and admitted source catalog must still agree.
    unit = next((u for u in network_course.catalog(conn)['units'] if u['lessonId'] == lesson_id), None)
    locator = metadata['readings'][index]
    selected_ids = [parse_qs(urlsplit(v['href']).query).get('video', [None])[0] for v in metadata['videos']]
    admitted_ids = {v['videoId'] for v in unit['videos']} if unit else set()
    if not unit or not selected_ids or not all(video_id in admitted_ids for video_id in selected_ids) or not locator['stableId'].startswith('network-n10-009-exam-cram-8e:'):
        raise ApiError(503, 'The saved review sources no longer match the admitted course')
    return guided_readings.render_locator(conn, locator)
