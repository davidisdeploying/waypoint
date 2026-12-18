import copy
import sqlite3
import tempfile
import unittest
from pathlib import Path

from lib import db, personal_courses as course
from lib.api_logic import ApiError


class PersonalCourseTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()

    def action(self, action="save", step="1.begin", **fields):
        return course.save(self.conn, {"expected_revision": course.progress(self.conn)["revision"],
                                      "action": action, "step": step, **fields})

    def test_catalog_and_get_create_no_learner_evidence(self):
        before = self.conn.total_changes
        result = course.get_course(self.conn)
        self.assertEqual(self.conn.total_changes, before)
        self.assertEqual(len(result["course"]["weeks"]), 26)
        self.assertEqual([w["number"] for w in result["course"]["weeks"] if w["available"]], [1, 2])
        self.assertEqual(result["progress"]["revision"], 0)
        self.assertEqual(result["progress"]["state"]["completed"], [])

    def test_save_hint_visit_and_completion_preserve_draft(self):
        note = "Shield price, balance and stock. Report success and remaining balance."
        self.action(draft=note, checklist=[0])
        self.action("hint")
        result = self.action("visit", step="2.begin")
        state = result["progress"]["state"]
        self.assertEqual(state["drafts"]["1.begin"], note)
        self.assertEqual(state["hints"]["1.begin"], 1)
        self.assertEqual(state["cursor"], "2.begin")
        self.action("complete", draft=note, checklist=[0, 1])
        self.assertEqual(course.progress(self.conn)["state"]["completed"], ["1.begin"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM personal_course_events").fetchone()[0], 4)

    def test_rejected_actions_are_atomic_and_do_not_destroy_other_state(self):
        self.action(draft="keep this")
        before = copy.deepcopy(course.progress(self.conn))
        bad = [dict(action="complete", draft="", checklist=[0, 1]),
               dict(action="complete", draft="work", checklist=[]),
               dict(action="save", draft="x" * 20001),
               dict(action="save", checklist=[True]),
               dict(action="save", step="3.begin"), dict(action="reset")]
        for changes in bad:
            with self.subTest(changes=str(changes)[:100]):
                with self.assertRaises(ApiError):
                    course.save(self.conn, dict(expected_revision=1, step="1.begin", **changes)) if "step" not in changes else course.save(self.conn, dict(expected_revision=1, **changes))
                self.assertEqual(course.progress(self.conn), before)

    def test_stale_revision_cannot_overwrite_and_history_is_retained(self):
        self.action(draft="first")
        self.action(draft="second")
        with self.assertRaises(ApiError) as caught:
            course.save(self.conn, {"expected_revision": 1, "action": "save", "step": "1.begin", "draft": "stale"})
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(course.progress(self.conn)["state"]["drafts"]["1.begin"], "second")
        self.assertIn('first', self.conn.execute("SELECT payload_json FROM personal_course_events WHERE revision=1").fetchone()[0])

    def test_hints_are_bounded_and_not_lesson_completion(self):
        for _ in range(5):
            self.action("hint")
        state = course.progress(self.conn)["state"]
        self.assertEqual(state["hints"]["1.begin"], 3)
        self.assertEqual(state["completed"], [])

    def test_personal_activity_never_becomes_certification_or_timed_evidence(self):
        tables = [r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'personal_course_%' AND name NOT LIKE 'sqlite_%'")]
        before = {t: self.conn.execute(f'SELECT * FROM "{t}"').fetchall() for t in tables}
        self.action(draft="my attempt")
        self.action("complete", draft="my explanation", checklist=[0, 1])
        after = {t: self.conn.execute(f'SELECT * FROM "{t}"').fetchall() for t in tables}
        self.assertEqual(before, after)

    def test_persistence_after_reopen_and_two_connections(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "study.db"
            a = db.connect(path); db.init_db(a)
            b = db.connect(path)
            course.save(a, {"expected_revision": 0, "action": "save", "step": "1.begin", "draft": "persist me"})
            with self.assertRaises(ApiError):
                course.save(b, {"expected_revision": 0, "action": "save", "step": "1.begin", "draft": "old tab"})
            a.close(); b.close()
            reopened = db.connect(path)
            self.assertEqual(course.progress(reopened)["state"]["drafts"]["1.begin"], "persist me")
            reopened.close()


if __name__ == "__main__":
    unittest.main()
