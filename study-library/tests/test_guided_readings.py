import hashlib
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from lib import guided_readings as guided
from lib.api_logic import ApiError


class GuidedReadingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'original.epub'
        self.member = 'OEBPS/ch01.xhtml'
        html = '''<html><body><h3 id="before">Unrelated earlier topic</h3><p>UNRELATED BEFORE</p>
        <h4 id="target">Target concept</h4><p onclick="bad()">RELEVANT EXPLANATION <strong>important</strong></p>
        <figure><img src="images/diagram.png" alt="Relevant diagram"/><figcaption>A useful diagram</figcaption></figure>
        <script>UNSAFE SCRIPT</script><a href="https://example.invalid/">external link</a>
        <h5 id="quiz">Cram Quiz</h5><p>PUBLISHER QUESTION NOT PART OF EXCERPT</p>
        <h4 id="after">Unrelated next topic</h4><p>UNRELATED AFTER</p></body></html>'''
        with zipfile.ZipFile(self.path, 'w') as book:
            book.writestr(self.member, html)
            book.writestr('OEBPS/images/diagram.png', b'fixture')
        self.locator = {'stableId': 'book:0001', 'sourceMember': self.member, 'anchor': 'target', 'heading': 'Target concept'}
        self.row = {'source_epub_sha256': guided.BOOK_SHA, 'source_item': self.member, 'book_title': 'Original book'}
        self.guide = {'1.1': {'steps': [{'videoId': 'AYgXr1dynKU', 'readings': [self.locator]}]}}
        self.course = {'units': [{'id': '1.1', 'videos': [{'videoId': 'AYgXr1dynKU'}]}]}
        self.patches = [patch.object(guided, '_guides', return_value=self.guide), patch.object(guided.epub_reader, '_section_row', return_value=self.row), patch.object(guided.epub_reader, '_book_epub', return_value=self.path)]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in self.patches:
            item.stop()
        self.tmp.cleanup()

    def read(self, **kwargs):
        return guided.reading(None, self.course, kwargs.get('unit', '1.1'), kwargs.get('video', 'AYgXr1dynKU'), kwargs.get('index', 0))

    def test_only_matched_original_passage_and_its_image_are_present(self):
        result = self.read()
        self.assertEqual(result['reader_format'], 'epub')
        self.assertEqual(result['anchor'], 'target')
        self.assertGreater(result['word_count'], 3)
        self.assertIn('RELEVANT EXPLANATION', result['html'])
        self.assertIn('/api/v2/study/sections/book%3A0001/epub-assets/OEBPS/images/diagram.png', result['html'])
        for forbidden in ['UNRELATED BEFORE', 'UNRELATED AFTER', 'Cram Quiz', 'PUBLISHER QUESTION', '<script', 'onclick=', 'https://example.invalid']:
            self.assertNotIn(forbidden, result['html'])

    def test_locator_errors_fail_closed_without_whole_chapter_fallback(self):
        for field, value in [('anchor', 'missing'), ('heading', 'Changed title'), ('sourceMember', 'OEBPS/other.xhtml')]:
            with self.subTest(field=field):
                old = self.locator[field]
                self.locator[field] = value
                with self.assertRaises(ApiError) as result:
                    self.read()
                self.assertEqual(result.exception.status, 503)
                self.locator[field] = old
        self.row['source_epub_sha256'] = 'wrong book'
        with self.assertRaises(ApiError):
            self.read()

    def test_cross_topic_video_and_out_of_range_requests_are_rejected(self):
        for request in [{'unit': '1.2'}, {'video': 'k7IOn3TiUc8'}, {'index': -1}, {'index': 1}]:
            with self.subTest(request=request), self.assertRaises(ApiError) as result:
                self.read(**request)
            self.assertEqual(result.exception.status, 404)

    def test_display_does_not_allow_mismatched_video_order(self):
        with self.assertRaises(ApiError):
            guided.enrich({'units': [{'id': '1.1', 'videos': [{'videoId': 'k7IOn3TiUc8'}]}]})

    def test_mapping_admission_is_immutable_and_idempotent(self):
        from lib import network_course
        c=sqlite3.connect(':memory:')
        c.execute('CREATE TABLE network_course_imports(id TEXT PRIMARY KEY,course_sha256 TEXT,catalog_json TEXT,video_count INTEGER,created_at TEXT)')
        original=json.dumps(self.course)
        c.execute('INSERT INTO network_course_imports VALUES (?,?,?,?,?)',(network_course.IMPORT_ID,'originalhash',original,1,'originaltime'));c.commit()
        guided.sync_guides(c);before=c.execute('SELECT * FROM network_course_imports ORDER BY id').fetchall();guided.sync_guides(c)
        self.assertEqual(before,c.execute('SELECT * FROM network_course_imports ORDER BY id').fetchall())
        self.assertEqual(c.execute('SELECT catalog_json FROM network_course_imports WHERE id=?',(network_course.IMPORT_ID,)).fetchone()[0],original)
        self.assertEqual(c.execute('SELECT count(*) FROM network_course_imports').fetchone()[0],2)
        self.guide['1.1']['changed']=True
        with self.assertRaises(ValueError):guided.sync_guides(c)
        self.assertEqual(before,c.execute('SELECT * FROM network_course_imports ORDER BY id').fetchall());c.close()
