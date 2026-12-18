import hashlib,json,unittest
from lib import db,waypoint_state,education_journey,official_evaluation as official
from test_waypoint_state import valid_state
MET={'D270','D339','D246','D267','C963','D333','D459','C957','C955','C458','C165','E004','D315','E204','E010','D281','D282'}
class OfficialEvaluationTests(unittest.TestCase):
 def setUp(self):
  self.c=db.connect(':memory:');db.init_db(self.c);waypoint_state.save(self.c,valid_state(),0);education_journey.apply_bsaiio_plan(self.c)
  self.pdf=b'%PDF-test-private-source';self.record={'id':'official-test','programCode':'BSAIIO','evaluatedAt':'2026-11-11','anticipatedStartDate':'2027-01-01','pdfSha256':hashlib.sha256(self.pdf).hexdigest(),'totalCu':125,'awardedCu':51,'remainingCu':74,'generalEducationAwardedCu':34,'otherAwardedCu':17,'courses':[{'code':c['code'],'cu':c['cu'],'status':'met' if c['code'] in MET else 'not_met'} for c in waypoint_state.get(self.c)['state']['courses']]}
 def tearDown(self):self.c.close()
 def test_official_awards_preserve_study_and_exclude_cloud_double_count(self):
  before=waypoint_state.get(self.c);result=official.apply(self.c,self.record,self.pdf);after=waypoint_state.get(self.c);plan=after['state']['degreePlan'];scenario=plan['transferScenario']
  self.assertEqual((result['metCourses'],result['remainingCourses'],result['awardedCu'],result['remainingCu']),(17,23,51,74))
  self.assertEqual((scenario['afterPlannedRemainingCourses'],scenario['afterPlannedRemainingCu']),(17,53))
  self.assertNotIn('aws-clf-c02',scenario['certificationOrder']);self.assertEqual(len(scenario['certificationOrder']),6)
  self.assertEqual(after['state']['certs'][0]['status'],before['state']['certs'][0]['status']);self.assertEqual(after['state']['meta'],before['state']['meta']);self.assertEqual(after['state']['log'],before['state']['log'])
  self.assertEqual(sum(c['status']=='done' for c in after['state']['courses']),17)
  self.assertEqual(self.c.execute('select source_pdf from education_evaluations').fetchone()[0],self.pdf)
  self.assertNotIn('anticipatedStartDate',json.dumps(after['state']));self.assertNotIn('pdfSha256',json.dumps(after['state']))
  frozen=json.loads(self.c.execute('select prior_state_json from education_plan_history where id=?',('official-test',)).fetchone()[0]);self.assertEqual(frozen,before)
  self.assertEqual(official.apply(self.c,self.record,self.pdf)['status'],'already_applied');self.assertEqual(waypoint_state.get(self.c)['revision'],after['revision'])
  self.assertEqual(self.c.execute('select count(*) from objective_mastery').fetchone()[0],0)
 def test_invalid_source_or_totals_cannot_award_credit(self):
  for record,pdf in [(self.record,b'%PDF-other'),({**self.record,'awardedCu':52},self.pdf),({**self.record,'programCode':'other'},self.pdf)]:
   with self.assertRaises(ValueError):official.apply(self.c,record,pdf)
  self.assertEqual(self.c.execute('select count(*) from education_evaluations').fetchone()[0],0);self.assertIsNone(waypoint_state.get(self.c)['state']['degreePlan']['awardedCu'])
 def test_recommended_plan_preserves_genuine_statuses_and_awards(self):
  official.apply(self.c,self.record,self.pdf);before=waypoint_state.get(self.c)
  result=education_journey.apply_certification_study_plan(self.c);after=waypoint_state.get(self.c);roadmap=after['state']['degreePlan']['certificationStudyPlan']
  self.assertEqual(roadmap['recommendedNextId'],'netplus');self.assertEqual(roadmap['priorityOrder'],['netplus','secplus','aws-aif-c01'])
  self.assertEqual(after['state']['certs'][0]['status'],'paused');self.assertEqual(after['state']['certs'][1:],before['state']['certs'][1:]);self.assertEqual(after['state']['courses'],before['state']['courses']);self.assertEqual(after['state']['meta'],before['state']['meta'])
  self.assertEqual(after['state']['degreePlan']['awardedCu'],51);self.assertNotIn('Six non-overlapping planned',after['state']['degreePlan']['transferScenario']['basis'])
  self.assertEqual(after['state']['degreePlan']['transferScenario']['afterPlannedRemainingCu'],63);self.assertEqual(roadmap['enrollmentPlan']['status'],'proposed');self.assertEqual(roadmap['enrollmentPlan']['startDate'],'2027-07-01');self.assertEqual(roadmap['enrollmentPlan']['targetBudget'],4*4625);self.assertEqual(roadmap['creditMilestones'][1]['remainingCu'],63);self.assertEqual(sum(d['minutes'] for d in roadmap['weeklyRoutine']),300)
  self.assertEqual(education_journey.apply_certification_study_plan(self.c)['status'],'already_applied');self.assertEqual(waypoint_state.get(self.c)['revision'],result['revision'])
  pdf=b'%PDF-next-verified-evaluation';record={**self.record,'id':'official-test-next','evaluatedAt':'2027-01-01','pdfSha256':hashlib.sha256(pdf).hexdigest()}
  official.apply(self.c,record,pdf)
  self.assertNotIn('certificationStudyPlan',waypoint_state.get(self.c)['state']['degreePlan'])

 def test_selected_plan_rejects_duplicates_met_courses_and_wrong_totals(self):
  import tempfile
  from unittest.mock import patch
  official.apply(self.c,self.record,self.pdf);before=waypoint_state.get(self.c)
  plan=json.loads(education_journey.STUDY_PLAN.read_text())
  invalid=[{**plan,'priorityOrder':['netplus','netplus','aws-aif-c01']},{**plan,'priorityOrder':['aws-clf-c02']},{**plan,'priorityOrder':['unknown']},{**plan,'creditMilestones':[{**plan['creditMilestones'][-1],'remainingCu':62}]}]
  for candidate in invalid:
   with tempfile.TemporaryDirectory() as d:
    path=education_journey.Path(d)/'plan.json';path.write_text(json.dumps(candidate))
    with patch.object(education_journey,'STUDY_PLAN',path):
     with self.assertRaises(ValueError):education_journey.apply_certification_study_plan(self.c)
   self.assertEqual(waypoint_state.get(self.c),before)
 def test_prior_six_option_plan_can_still_be_validated(self):
  from unittest.mock import patch
  official.apply(self.c,self.record,self.pdf)
  old=education_journey.STUDY_PLAN.with_name('bsaiio-certification-plan-20261111.json')
  with patch.object(education_journey,'STUDY_PLAN',old):result=education_journey.apply_certification_study_plan(self.c)
  self.assertEqual((result['firstMilestoneRemainingCourses'],result['firstMilestoneRemainingCu']),(17,53))
