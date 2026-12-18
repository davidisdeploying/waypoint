import copy
import json
import sqlite3
import unittest
from unittest.mock import patch

from lib import guided_readings, question_review as review, transcript_checks
from lib.api_logic import ApiError


LESSON = 'net-n10-009-1-1'
STABLE = 'network-n10-009-exam-cram-8e:0015'
ATTEMPT = 'a' * 32
VIDEO = 'AYgXr1dynKU'
UNIT = {'id': '1.1', 'lessonId': LESSON, 'videos': [{'videoId': VIDEO, 'title': 'Understanding the OSI Model'}], 'readings': [{'stableId': STABLE, 'sourceMember': 'OEBPS/ch01.xhtml'}]}
LOCATOR = {'stableId': STABLE, 'sourceMember': 'OEBPS/ch01.xhtml', 'anchor': 'ch01lev3sec1', 'heading': 'Physical Layer (Layer 1)'}
QUESTION = {'id': 'q3', 'topic': 'OSI', 'prompt': 'A cable is damaged. Which layer?', 'options': ['Physical', 'Network'], 'correct': 0, 'explanation': 'The cable is physical.', 'source_references': {'video_ids': [VIDEO], 'book_sections': [STABLE], 'book_anchors': [{k: v for k, v in LOCATOR.items() if k != 'stableId'}]}}


class QuestionReviewTests(unittest.TestCase):
    def setUp(self):
        self.units = patch.object(review, '_units', return_value=[copy.deepcopy(UNIT)])
        self.units.start()
        self.addCleanup(self.units.stop)

    def test_precise_question_sources_not_all_topic_sources(self):
        q = copy.deepcopy(QUESTION)
        before = json.dumps(q, sort_keys=True)
        result = review.sources(q, LESSON, ATTEMPT)
        self.assertEqual(len(result['videos']), 1)
        self.assertEqual(len(result['readings']), 1)
        r = result['readings'][0]
        self.assertEqual(r['anchor'], LOCATOR['anchor'])
        self.assertIn('stage=read', r['href'])
        self.assertIn('question=q3', r['href'])
        self.assertEqual(r['endpoint'], f'network-course/review/{ATTEMPT}/questions/q3/readings/0')
        self.assertEqual(before, json.dumps(q, sort_keys=True))

    def test_mixed_review_preserves_opaque_question_identity_and_source_lesson(self):
        q = {**copy.deepcopy(QUESTION), 'id': 'b'*64, 'source_question_id': 'q3', 'lesson_id': LESSON}
        result = review.sources(q, 'net-n10-009-intro', ATTEMPT)
        self.assertIn('question='+'b'*64, result['readings'][0]['href'])
        self.assertTrue(result['readings'][0]['href'].startswith('/network-plus/1.1?'))

    def test_legacy_mapping_requires_exact_prompt_and_original_references(self):
        q = copy.deepcopy(QUESTION)
        del q['source_references']['book_anchors']
        # Reviewed source can correct an incorrect historical coarse split part.
        locator = {**LOCATOR, 'stableId': STABLE.replace('0015', '0016')}
        entry = {'prompt': q['prompt'], 'sourceReferences': copy.deepcopy(q['source_references']), 'videoIds': [VIDEO], 'readings': [locator]}
        with patch.object(review, '_legacy_sources', return_value={LESSON+'/q3': entry}):
            self.assertEqual(review.sources(q, LESSON, ATTEMPT)['readings'][0]['stableId'], locator['stableId'])
            q['prompt'] = 'A different future question'
            self.assertEqual(review.sources(q, LESSON, ATTEMPT)['readings'], [])
            q['prompt'] = entry['prompt']
            q['source_references']['book_sections'] = ['changed']
            self.assertEqual(review.sources(q, LESSON, ATTEMPT)['readings'], [])

    def test_legacy_mixed_mapping_uses_source_question_id(self):
        q = {**copy.deepcopy(QUESTION), 'id': 'b'*64, 'source_question_id': 'q3', 'lesson_id': LESSON}
        del q['source_references']['book_anchors']
        entry = {'prompt': q['prompt'], 'sourceReferences': copy.deepcopy(q['source_references']), 'videoIds': [VIDEO], 'readings': [LOCATOR]}
        with patch.object(review, '_legacy_sources', return_value={LESSON+'/q3': entry}):
            self.assertEqual(review.sources(q, 'net-n10-009-intro', ATTEMPT)['readings'][0]['anchor'], LOCATOR['anchor'])

    def test_old_missing_sources_and_foreign_videos_have_no_invented_reading(self):
        for question in [{**QUESTION, 'source_references': {}}, {**QUESTION, 'lesson_id': 'retired-cloud'}, {**QUESTION, 'source_references': {'video_ids': ['foreign'], 'book_sections': [STABLE]}}]:
            self.assertEqual(review.sources(question, LESSON, ATTEMPT), {'videos': [], 'readings': []})
        q = copy.deepcopy(QUESTION)
        del q['source_references']['book_anchors']
        with patch.object(review, '_legacy_sources', return_value={}):
            self.assertEqual(review.sources(q, LESSON, ATTEMPT)['readings'], [])

    def test_precise_question_reference_can_differ_from_coarse_unit_reading(self):
        q = copy.deepcopy(QUESTION)
        q['source_references']['book_sections'] = ['network-n10-009-exam-cram-8e:0013']
        q['source_references']['book_anchors'] = [{'sourceMember': 'OEBPS/pref07.xhtml', 'anchor': 'pref07lev1sec1', 'heading': 'About Network+ Exam Cram'}]
        source = review.sources(q, LESSON, ATTEMPT)['readings'][0]
        self.assertEqual(source['stableId'], 'network-n10-009-exam-cram-8e:0013')
        self.assertEqual(source['sourceMember'], 'OEBPS/pref07.xhtml')

    def test_related_reading_discloses_book_application_scope_boundary(self):
        q = copy.deepcopy(QUESTION)
        del q['source_references']['book_anchors']
        entry = {'prompt': q['prompt'], 'sourceReferences': copy.deepcopy(q['source_references']), 'videoIds': [VIDEO], 'readings': [LOCATOR], 'scopeNote': 'Application checklist semantics are not a claim made by the book.'}
        with patch.object(review, '_legacy_sources', return_value={LESSON+'/q3': entry}):
            result = review.sources(q, LESSON, ATTEMPT)
        self.assertEqual(result['scope_note'], entry['scopeNote'])
        self.assertTrue(result['readings'][0]['title'].startswith('Related reading: '))
        self.assertIn('attempt='+ATTEMPT, result['videos'][0]['href'])
        self.assertIn('question=q3', result['videos'][0]['href'])

    def row(self, status='completed'):
        return {'id': ATTEMPT, 'lesson_id': LESSON, 'catalog_json': json.dumps({'title': 'Historical two-question check', 'scope': 'Review', 'questions': [QUESTION]}), 'status': status, 'revision': 3, 'answers_json': '{"q3":1}', 'active_seconds': 17, 'running_since': None, 'last_seen_at': '2026-11-16T00:00:00Z', 'started_at': '2026-11-16T00:00:00Z', 'finished_at': '2026-11-16T00:00:17Z' if status == 'completed' else None, 'result_json': json.dumps({'correct': 0, 'total': 1, 'percent': 0, 'feedback': []})}

    def test_serialization_adds_sources_only_after_finishing_without_changing_score(self):
        active = transcript_checks.serialize(self.row('active'))
        self.assertNotIn('result', active)
        self.assertNotIn('review_sources', active['questions'][0])
        for private in ['correct', 'explanation', 'source_references']:
            self.assertNotIn(private, active['questions'][0])
        row = self.row()
        before = json.dumps(row, sort_keys=True)
        completed = transcript_checks.serialize(row)
        self.assertEqual(completed['result'], json.loads(row['result_json']))
        self.assertEqual(completed['questions'][0]['review_sources']['readings'][0]['anchor'], LOCATOR['anchor'])
        self.assertEqual(before, json.dumps(row, sort_keys=True))

    def connection(self, status='completed'):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        row = self.row(status)
        conn.execute('CREATE TABLE transcript_checks ('+','.join(k+' TEXT' for k in row)+')')
        conn.execute('INSERT INTO transcript_checks VALUES ('+','.join('?' for k in row)+')', list(row.values()))
        conn.commit()
        self.addCleanup(conn.close)
        return conn

    def test_private_excerpt_is_resolved_from_saved_attempt_without_writes(self):
        c = self.connection()
        before = list(c.execute('SELECT * FROM transcript_checks'))[0]
        with patch.object(transcript_checks, '_ensure_active_lesson'), patch.object(review.network_course, 'catalog', return_value={'units': [UNIT]}), patch.object(guided_readings, 'render_locator', return_value={'anchor': LOCATOR['anchor']}) as render:
            value = review.reading(c, ATTEMPT, 'q3', 0)
            self.assertEqual(value['anchor'], LOCATOR['anchor'])
            self.assertEqual(render.call_args.args[1]['anchor'], LOCATOR['anchor'])
        self.assertEqual(c.total_changes, 1)
        self.assertEqual(tuple(before), tuple(c.execute('SELECT * FROM transcript_checks').fetchone()))

    def test_active_missing_unknown_and_out_of_range_readings_fail_closed(self):
        for status, question, index, expected in [('active', 'q3', 0, 409), ('completed', 'unknown', 0, 404), ('completed', 'q3', 1, 404), ('completed', 'q3', -1, 404)]:
            with self.subTest(status=status, question=question, index=index):
                c = self.connection(status)
                with patch.object(transcript_checks, '_ensure_active_lesson'), self.assertRaises(ApiError) as caught:
                    review.reading(c, ATTEMPT, question, index)
                self.assertEqual(caught.exception.status, expected)
        with self.assertRaises(ApiError) as caught:
            review.reading(self.connection(), 'missing', 'q3', 0)
        self.assertEqual(caught.exception.status, 404)

    def test_source_render_failure_propagates_without_substitute_excerpt(self):
        c = self.connection()
        with patch.object(transcript_checks, '_ensure_active_lesson'), patch.object(review.network_course, 'catalog', return_value={'units': [UNIT]}), patch.object(guided_readings, 'render_locator', side_effect=ApiError(503, 'Wrong EPUB hash')), self.assertRaises(ApiError) as caught:
            review.reading(c, ATTEMPT, 'q3', 0)
        self.assertEqual(caught.exception.status, 503)

    def test_removed_selected_legacy_video_does_not_pass_via_another_broad_reference(self):
        c = self.connection()
        q = copy.deepcopy(QUESTION)
        del q['source_references']['book_anchors']
        q['source_references']['video_ids'].append('otherVideo1')
        saved = json.loads(c.execute('SELECT catalog_json FROM transcript_checks').fetchone()[0])
        saved['questions'] = [q]
        c.execute('UPDATE transcript_checks SET catalog_json=?', (json.dumps(saved),))
        c.commit()
        entry = {'prompt': q['prompt'], 'sourceReferences': copy.deepcopy(q['source_references']), 'videoIds': [VIDEO], 'readings': [LOCATOR]}
        admitted = {**UNIT, 'videos': [{'videoId': 'otherVideo1'}]}
        with patch.object(review, '_legacy_sources', return_value={LESSON+'/q3': entry}), patch.object(transcript_checks, '_ensure_active_lesson'), patch.object(review.network_course, 'catalog', return_value={'units': [admitted]}), self.assertRaises(ApiError) as caught:
            review.reading(c, ATTEMPT, 'q3', 0)
        self.assertEqual(caught.exception.status, 503)

    def test_admitted_course_video_mismatch_fails_closed(self):
        c = self.connection()
        unit = {**UNIT, 'videos': [{'videoId': 'foreign'}]}
        with patch.object(transcript_checks, '_ensure_active_lesson'), patch.object(review.network_course, 'catalog', return_value={'units': [unit]}), self.assertRaises(ApiError) as caught:
            review.reading(c, ATTEMPT, 'q3', 0)
        self.assertEqual(caught.exception.status, 503)


if __name__ == '__main__':
    unittest.main()
