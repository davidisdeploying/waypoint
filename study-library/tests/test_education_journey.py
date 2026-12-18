import json,unittest
from lib import db,waypoint_state,education_journey,timeline
from test_waypoint_state import valid_state

class EducationJourneyTests(unittest.TestCase):
    def test_revision_preserves_old_plan_and_does_not_award_estimated_credit(self):
        conn=db.connect(':memory:');db.init_db(conn)
        old=valid_state();old['certs'][0]['started']='2026-08-14'
        waypoint_state.save(conn,old,0)
        result=education_journey.apply_bsaiio_plan(conn)
        new=waypoint_state.get(conn)
        self.assertEqual(result['revision'],2)
        self.assertEqual(len(new['state']['certs']),7)
        self.assertEqual(len(new['state']['courses']),40)
        self.assertEqual(sum(c['cu'] for c in new['state']['courses']),125)
        self.assertIsNone(new['state']['degreePlan']['awardedCu'])
        self.assertEqual(new['state']['meta']['wguStartDate'],'')
        self.assertEqual(new['state']['certs'][0]['started'],'2026-11-10')
        self.assertEqual(new['state']['certs'][0]['status'],'studying')
        self.assertEqual(new['state']['degreePlan']['transferScenario']['afterSevenRemainingCu'],53)
        saved=json.loads(conn.execute('SELECT prior_state_json FROM education_plan_history').fetchone()[0])
        self.assertEqual(saved['state'],old)
        self.assertEqual(education_journey.apply_bsaiio_plan(conn)['status'],'already_applied')
        self.assertEqual(waypoint_state.get(conn)['revision'],2)
        self.assertEqual(conn.execute('SELECT count(*) FROM study_sessions').fetchone()[0],0)
        self.assertEqual(conn.execute('SELECT count(*) FROM objective_mastery').fetchone()[0],0)
        self.assertTrue(all(c['status']=='todo' for c in new['state']['courses']))
        entries=timeline.compute_timeline(new['state']['certs'],5,0)
        self.assertIsNone(entries[-1]['projectedFinish'])
        conn.close()
