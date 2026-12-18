"""Reviewed video-to-original-EPUB learning paths; no learner-state writes."""
import copy
import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

from . import epub_reader
from .api_logic import ApiError

ROOT = Path(__file__).resolve().parents[1] / 'sources/personal_courses'
FILES = (ROOT / 'guided-a.json', ROOT / 'guided-b.json')
BOOK_SHA = 'f93d7ffb7293262df571c76bc81c2a489e0c3fae555b7da36ecec147190636d7'
HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
GUIDE_IMPORT_ID = 'network-course-guided-20261116-v2'

@lru_cache(maxsize=1)
def _guides():
    units = {}
    try:
        for file in FILES:
            data = json.loads(file.read_text())
            if data['version'] != 2:
                raise ValueError('Unsupported guided course version')
            for unit in data['units']:
                if unit['id'] in units:
                    raise ValueError('Duplicate guided topic')
                if not unit['summary'] or not unit['steps']:
                    raise ValueError('Empty guided topic')
                for step in unit['steps']:
                    if step['id'] != step['videoId'] or not step['connection'].strip() or not step['keyIdeas']:
                        raise ValueError('Incomplete video-book relationship')
                    if not step['readings']:
                        raise ValueError('No paired original book passage')
                    for reading in step['readings']:
                        if not all(isinstance(reading.get(k), str) and reading[k].strip() for k in ('stableId', 'sourceMember', 'anchor', 'heading')):
                            raise ValueError('Incomplete book passage locator')
                units[unit['id']] = unit
        return units
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ApiError(503, 'The reviewed video and book learning path is unavailable') from exc

def sync_guides(conn):
    """Persist an immutable mapping revision, without touching activity or v1 sources."""
    from . import network_course, transcript_checks
    original = conn.execute('SELECT catalog_json FROM network_course_imports WHERE id=?', (network_course.IMPORT_ID,)).fetchone()
    if not original:
        return
    course = json.loads(original[0])
    guides = _guides()
    if set(guides) != {u['id'] for u in course['units']} or any([s['videoId'] for s in guides[u['id']]['steps']] != [v['videoId'] for v in u['videos']] for u in course['units']):
        raise ValueError('Reviewed guide does not match the admitted course')
    payload = json.dumps({'kind': 'guided-video-book-path', 'version': 2, 'bookSha256': BOOK_SHA, 'sourceImportId': network_course.IMPORT_ID, 'units': list(guides.values())}, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    sha = hashlib.sha256(payload.encode()).hexdigest()
    old = conn.execute('SELECT course_sha256 FROM network_course_imports WHERE id=?', (GUIDE_IMPORT_ID,)).fetchone()
    if old:
        if old[0] != sha:
            raise ValueError('A changed guide requires a new immutable mapping revision')
        return
    with conn:
        conn.execute('INSERT OR IGNORE INTO network_course_imports VALUES (?,?,?,?,?)', (GUIDE_IMPORT_ID, sha, payload, sum(len(u['videos']) for u in course['units']), transcript_checks.iso(transcript_checks.now())))
        if conn.execute('SELECT course_sha256 FROM network_course_imports WHERE id=?', (GUIDE_IMPORT_ID,)).fetchone()[0] != sha:
            raise ValueError('Concurrent guide admission has a different immutable hash')

def enrich(display):
    """Derive a v2 presentation without rewriting the immutable v1 import."""
    from . import transcript_checks
    guides = _guides()
    if set(guides) != {u['id'] for u in display['units']}:
        raise ApiError(503, 'Guided course topics do not match the admitted source course')
    for unit in display['units']:
        guided = guides[unit['id']]
        if [s['videoId'] for s in guided['steps']] != [v['videoId'] for v in unit['videos']]:
            raise ApiError(503, 'Guided lessons do not match the admitted video sequence')
        unit['steps'] = copy.deepcopy(guided['steps'])
        unit['summary'] = guided['summary']
        unit['questionCount'] = len(transcript_checks.load_catalog(unit['lessonId'])['questions'])
        unit['checklist'] = ['Reviewed video and paired reading: '+v['title'] for v in unit['videos']] + ['Reviewed the paired book passages']
        unit.pop('practice', None)
    display['sourceCatalogVersion'] = display.get('version', 1)
    display['version'] = 2
    display['description'] = 'Follow each video into its matching original book passages, then check your understanding with original questions.'
    return display

def reading(conn, original_course, unit_id, video_id, index):
    unit = next((u for u in original_course['units'] if u['id'] == unit_id), None)
    if not unit:
        raise ApiError(404, 'Guided topic not found')
    if video_id not in {v['videoId'] for v in unit['videos']}:
        raise ApiError(404, 'This video is not part of that topic')
    guided = _guides().get(unit_id)
    step = next((s for s in guided['steps'] if s['videoId'] == video_id), None) if guided else None
    if not step or type(index) is not int or not 0 <= index < len(step['readings']):
        raise ApiError(404, 'Paired book excerpt not found')
    return render_locator(conn, step['readings'][index])

def render_locator(conn, locator):
    """Render only a server-resolved, pinned original heading interval."""
    row = epub_reader._section_row(conn, locator['stableId'])
    if not row or row['source_epub_sha256'] != BOOK_SHA or row['source_item'] != locator['sourceMember']:
        raise ApiError(503, 'The original book no longer matches this reviewed passage')
    try:
        path = epub_reader._book_epub(row)
        with zipfile.ZipFile(path) as epub:
            root = ET.fromstring(epub.read(locator['sourceMember']))
            body = next((n for n in root.iter() if epub_reader._local(n.tag) == 'body'), root)
            ordered = list(body.iter())
            start = next((n for n in ordered if n.get('id') == locator['anchor']), None)
            if start is None or epub_reader._local(start.tag) not in HEADINGS:
                raise epub_reader.EpubUnavailable('Reviewed passage heading is missing')
            title = re.sub(r'\s+', ' ', ' '.join(start.itertext())).strip()
            if title != re.sub(r'\s+', ' ', locator['heading']).strip():
                raise epub_reader.EpubUnavailable('Reviewed passage title changed')
            level = int(epub_reader._local(start.tag)[1])
            end = None
            # Keep the conceptual reading separate from the publisher's question bank.
            for node in ordered[ordered.index(start)+1:]:
                tag = epub_reader._local(node.tag)
                text = re.sub(r'\s+', ' ', ' '.join(node.itertext())).strip()
                if (tag in HEADINGS and int(tag[1]) <= level) or (tag in HEADINGS | {'p', 'div'} and re.fullmatch(r'Cram\s*(?:Quiz(?:\s+Answers)?|Saver)(?:\s+Answers)?', text, re.I)):
                    end = node
                    break
            rendered = epub_reader._clone_range(body, locator['sourceMember'], locator['stableId'], set(epub.namelist()), start, end)
            if rendered is None:
                raise epub_reader.EpubUnavailable('Reviewed passage is empty')
            html = '<div class="epub-reader-content">'+epub_reader._inner_html(rendered)+'</div>'
            words = len(' '.join(rendered.itertext()).split())
            return {'reader_format': 'epub', 'html': html, 'title': title, 'book_title': row['book_title'], 'stable_id': locator['stableId'], 'anchor': locator['anchor'], 'word_count': words, 'sourceMember': locator['sourceMember']}
    except (epub_reader.EpubUnavailable, OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise ApiError(503, 'The exact original book excerpt is unavailable; open Library or retry') from exc
