import copy
import json
import os
import tempfile
import unittest
import uuid
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from lib import db, guided_readings, lesson_tutor as tutor, network_course
from lib.api_logic import ApiError

VIDEO = 'AYgXr1dynKU'
CONTEXT = {'unit_id': '1.1', 'video_id': VIDEO, 'reading_index': 0}
EXCERPT = {'html': '<h3>OSI concept</h3><p>Only this relevant idea.</p>', 'title': 'OSI concept'}


class TutorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'tutor.db'
        self.c = db.connect(self.path)
        db.init_db(self.c)
        self.c.execute("INSERT INTO learning_workspace VALUES(1,'network-only','epoch-one','2026-11-17T00:00:00Z')")
        self.c.execute('INSERT INTO network_course_imports VALUES(?,?,?,?,?)', (network_course.IMPORT_ID, 'fixture', network_course.CATALOG.read_text(), 87, 'fixture'))
        self.c.commit()
        self.provider = SimpleNamespace(status=Mock(return_value={'configured': True, 'provider': 'openai', 'model': 'test-model'}), generate=Mock(return_value={'answer': 'MAC forwarding is a Layer 2 function.', 'citation_ids': ['book', 'video'], 'model': 'test-model', 'usage': {'input_tokens': 22, 'output_tokens': 9, 'total_tokens': 31}, 'latency_ms': 110, 'prompt_revision': 'test-v1'}))
        self.patches = [patch.object(tutor, '_provider', return_value=self.provider), patch.object(tutor, '_enqueue'), patch.object(guided_readings, 'reading', return_value=EXCERPT), patch.object(network_course, 'transcript', return_value={'text': 'The video explains OSI and local framing.'}), patch.dict(os.environ, {'WAYPOINT_TUTOR_ENV_FILE': str(Path(self.tmp.name)/'missing-key')})]
        self.mocks = [p.start() for p in self.patches]
        for p in self.patches:
            self.addCleanup(p.stop)
        self.enqueue = self.mocks[1]

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def body(self, **values):
        return {'request_id': str(uuid.uuid4()), 'text': 'Why does a switch use a MAC address?', 'context': copy.deepcopy(CONTEXT), 'workspaceEpoch': 'epoch-one', **values}

    def begin(self, **values):
        return tutor.send(self.c, self.body(**values))

    def finish(self, result):
        tutor._generate_turn(str(self.path), result['turnId'])
        return tutor.conversation(self.c, result['conversationId'])

    def test_additive_migration_and_reads_preserve_existing_history(self):
        self.assertEqual(db.get_schema_version(self.c), '33')
        self.c.execute("INSERT INTO schema_meta(key,value) VALUES('keep','original')")
        self.c.commit()
        db.init_db(self.c)
        changes = self.c.total_changes
        self.assertEqual(tutor.conversations(self.c), {'conversations': []})
        self.assertEqual(tutor.status(self.c)['today_turns'], 0)
        self.assertEqual(changes, self.c.total_changes)
        self.assertEqual(self.c.execute("SELECT value FROM schema_meta WHERE key='keep'").fetchone()[0], 'original')
        self.assertEqual(self.c.execute('SELECT count(*) FROM transcript_checks').fetchone()[0], 0)

    def test_question_saved_before_inference_and_duplicate_retry_never_schedules_again(self):
        body = self.body()
        result = tutor.send(self.c, body)
        self.assertEqual(result['status'], 'pending')
        saved = tutor.conversation(self.c, result['conversationId'])
        self.assertEqual(saved['turns'][0]['user_text'], body['text'])
        self.assertNotIn('text', saved['context']['sources'][0])
        self.assertEqual(tutor.send(self.c, body), result)
        self.enqueue.assert_called_once()
        self.provider.generate.assert_not_called()
        with self.assertRaises(ApiError) as conflict:
            tutor.send(self.c, {**body, 'text': 'Different question'})
        self.assertEqual(conflict.exception.status, 409)
        self.assertEqual(self.c.execute('SELECT count(*) FROM tutor_turns').fetchone()[0], 1)

    def test_complete_reload_citations_usage_and_followup_context_are_saved(self):
        first = self.begin()
        saved = self.finish(first)
        turn = saved['turns'][0]
        self.assertEqual(turn['status'], 'completed')
        self.assertEqual([c['id'] for c in turn['citations']], ['book', 'video'])
        self.assertEqual(turn['usage']['total_tokens'], 31)
        self.assertEqual(turn['prompt_revision'], 'test-v1')
        second = self.begin(conversation_id=first['conversationId'], context=None, text='How does that differ from IP routing?')
        self.finish(second)
        packet, history, question = self.provider.generate.call_args.args
        self.assertEqual(history, [{'user_text': 'Why does a switch use a MAC address?', 'answer': turn['answer']}])
        self.assertEqual(packet['video_id'], VIDEO)
        self.assertEqual(question, 'How does that differ from IP routing?')
        self.c.close(); self.c = db.connect(self.path)
        self.assertEqual(len(tutor.conversation(self.c, first['conversationId'])['turns']), 2)
        self.assertEqual(self.c.execute('SELECT count(*) FROM network_course_sessions').fetchone()[0], 0)
        self.assertEqual(self.c.execute('SELECT count(*) FROM shared_learning_updates').fetchone()[0], 0)

    def test_expired_pending_is_interrupted_without_read_write_or_automatic_retry(self):
        result = self.begin()
        self.c.execute('UPDATE tutor_turns SET lease_until=?', (tutor.iso(tutor.now()-timedelta(seconds=1)),));self.c.commit()
        before = self.c.total_changes
        saved = tutor.conversation(self.c, result['conversationId'])
        self.assertEqual(saved['turns'][0]['status'], 'interrupted')
        self.assertEqual(before, self.c.total_changes)
        tutor._generate_turn(str(self.path), result['turnId'])
        self.provider.generate.assert_not_called()
        self.enqueue.assert_called_once()

    def test_provider_failure_and_invalid_citation_are_honest_failed_turns(self):
        for failure in ['unknown_citation', 'provider_exception']:
            with self.subTest(failure=failure):
                result = self.begin(text=failure)
                if failure == 'unknown_citation':
                    self.provider.generate.return_value['citation_ids'] = ['invented']
                else:
                    self.provider.generate.side_effect = ValueError('SECRET MUST NOT PERSIST')
                saved = self.finish(result)
                self.assertEqual(saved['turns'][0]['status'], 'failed')
                self.assertIsNone(saved['turns'][0]['answer'])
                self.assertNotIn('SECRET', json.dumps(saved))
                self.assertEqual(self.c.execute('SELECT count(*) FROM study_sessions').fetchone()[0], 0)

    def test_epoch_fence_hides_history_and_rejects_stale_posts(self):
        result = self.begin()
        self.c.execute("UPDATE learning_workspace SET epoch='epoch-two'");self.c.commit()
        with self.assertRaises(ApiError):tutor.conversation(self.c, result['conversationId'])
        self.assertEqual(tutor.conversations(self.c)['conversations'], [])
        with self.assertRaises(ApiError) as error:tutor.send(self.c, self.body())
        self.assertEqual(error.exception.status, 409)
        tutor._generate_turn(str(self.path), result['turnId'])
        self.provider.generate.assert_not_called()

    def test_one_pending_reservation_works_across_independent_connections(self):
        self.begin()
        other = db.connect(self.path)
        try:
            with self.assertRaises(ApiError) as error:tutor.send(other, self.body(text='Concurrent question'))
            self.assertEqual(error.exception.status, 409)
        finally:other.close()
        self.assertEqual(self.c.execute('SELECT count(*) FROM tutor_turns').fetchone()[0], 1)

    def test_missing_provider_does_not_create_a_fake_question_or_answer(self):
        self.provider.status.return_value['configured'] = False
        with self.assertRaises(ApiError) as error:self.begin()
        self.assertEqual(error.exception.status, 503)
        self.assertEqual(self.c.execute('SELECT count(*) FROM tutor_conversations').fetchone()[0], 0)

    def test_context_rejects_arbitrary_locator_cross_video_and_preserves_original(self):
        for context in [{**CONTEXT, 'anchor': '../../private'}, {**CONTEXT, 'video_id': 'bad'}, {**CONTEXT, 'reading_index': -1}, {**CONTEXT, 'reading_index': True}]:
            with self.subTest(context=context), self.assertRaises(ApiError):self.begin(context=context)
        first = self.begin()
        self.finish(first)
        with self.assertRaises(ApiError) as error:self.begin(conversation_id=first['conversationId'], context={**CONTEXT, 'reading_index': 1})
        self.assertEqual(error.exception.status, 409)
        packet = json.loads(self.c.execute('SELECT context_json FROM tutor_conversations').fetchone()[0])
        self.assertIn('Only this relevant idea.', packet['sources'][0]['text'])
        self.assertNotIn('<p>', packet['sources'][0]['text'])
        self.assertIn('excerpt=0', packet['sources'][0]['href'])

    def test_context_packet_is_bounded_and_truncation_is_disclosed(self):
        self.mocks[3].return_value = {'text': 'video '*10000}
        packet = tutor.build_context(self.c, CONTEXT)
        self.assertLessEqual(len(tutor.encode(packet)), 30000)
        self.assertTrue(packet['sources'][1]['truncated'])

    def test_history_search_is_literal_and_daily_limit_is_enforced(self):
        first = self.begin(text='Why 100% utilization?')
        self.finish(first)
        self.assertEqual(len(tutor.conversations(self.c, '%')['conversations']), 1)
        self.assertEqual(tutor.conversations(self.c, 'absent')['conversations'], [])
        with patch.object(tutor, 'DAILY_LIMIT', 1), self.assertRaises(ApiError) as error:self.begin()
        self.assertEqual(error.exception.status, 429)

    def test_active_question_context_cannot_leak_answers(self):
        context = {**CONTEXT, 'attempt_id': 'a'*32, 'question_id': 'q1', 'source_index': 0}
        with self.assertRaises(ApiError) as error:tutor.build_context(self.c, context)
        self.assertEqual(error.exception.status, 409)
        self.assertEqual(self.c.execute('SELECT count(*) FROM tutor_turns').fetchone()[0], 0)

    def test_completed_question_context_includes_only_that_saved_feedback(self):
        from lib import transcript_checks
        catalog = transcript_checks.load_catalog('net-n10-009-1-1')
        question = catalog['questions'][2]
        catalog['questions'] = [question]
        lesson = 'net-n10-009-1-1'
        self.c.execute("INSERT INTO transcript_imports VALUES('fixture','sha','fixture','{}')")
        self.c.execute('INSERT INTO transcript_lessons VALUES(?,?,?)', (lesson, 'fixture', '{}'))
        feedback = {'question_id': question['id'], 'chosen': 1, 'expected': question['correct'], 'explanation': question['explanation']}
        self.c.execute("INSERT INTO transcript_checks(id,lesson_id,catalog_json,status,revision,answers_json,result_json,started_at,finished_at,last_seen_at) VALUES (?,?,?,'completed',1,?,?,?,?,?)", ('b'*32, lesson, json.dumps(catalog), json.dumps({question['id']: 1}), json.dumps({'feedback': [feedback]}), '2026-11-17T01:00:00Z', '2026-11-17T01:00:20Z', '2026-11-17T01:00:20Z'))
        self.c.commit()
        with patch.object(tutor.question_review, 'reading', return_value=EXCERPT):
            context = {**CONTEXT, 'attempt_id': 'b'*32, 'question_id': question['id'], 'source_index': 0}
            packet = tutor.build_context(self.c, context)
        self.assertEqual(packet['question_context']['prompt'], question['prompt'])
        self.assertEqual(packet['question_context']['submitted_answer'], question['options'][1])
        self.assertEqual(packet['question_context']['expected_answer'], question['options'][question['correct']])
        self.assertNotIn('questions', packet)
        with patch.object(tutor.question_review, 'reading', return_value=EXCERPT), self.assertRaises(ApiError):
            tutor.build_context(self.c, {**context, 'unit_id': '1.2'})

    def test_queue_failure_still_saves_question_and_does_not_auto_retry(self):
        self.enqueue.side_effect = RuntimeError('queue stopped')
        body = self.body()
        result = tutor.send(self.c, body)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(tutor.send(self.c, body), result)
        self.enqueue.assert_called_once()
        saved = tutor.conversation(self.c, result['conversationId'])['turns'][0]
        self.assertEqual(saved['user_text'], body['text'])
        self.assertEqual(saved['error_code'], 'queue_unavailable')

    def test_network_only_route_policy_admits_only_new_tutor_post(self):
        import app
        self.assertTrue(app._network_only_route_allowed('POST', '/api/network-course/tutor/turns'))
        self.assertFalse(app._network_only_route_allowed('POST', '/api/network-course/tutor/conversations'))
        self.assertTrue(app._network_only_route_allowed('GET', '/api/network-course/tutor/status'))


if __name__ == '__main__':
    unittest.main()
