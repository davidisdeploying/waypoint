import json,unittest
from ops.public_projection import project_state
class PublicProjectionTests(unittest.TestCase):
 def test_private_notes_and_unknown_nested_fields_are_not_shared(self):
  secret='DO-NOT-SHARE-PRIVATE';source={'schema_version':1,'revision':19,'migration_id':secret,'private':secret,'state':{'meta':{'name':'David','private':secret},'certs':[{'id':'network','status':'todo','note':secret}],'courses':[{'code':'D1','name':'Networks','note':secret}],'log':[{'note':secret}],'studySummary':{'notes':secret},'degreePlan':{'id':'degree','name':'AI','private':secret,'studyPlan':{'hoursPerWeek':5,'private':secret},'certificationStudyPlan':{'id':'plan','sourceAttachment':{'name':secret},'steps':[{'id':'network','target':'January','private':secret}],'enrollmentPlan':{'startDate':'2027-07-01','private':secret}}}}}
  out=project_state(source);self.assertNotIn(secret,json.dumps(out));self.assertEqual(out['state']['degreePlan']['certificationStudyPlan']['steps'][0]['target'],'January');self.assertEqual(out['state']['certs'][0]['status'],'todo');self.assertEqual(out['state']['log'],[])

 def test_malformed_objects_in_scalar_fields_cannot_carry_private_payloads(self):
  out=project_state({'state':{'meta':{'name':{'private':'SECRET'}},'degreePlan':{'name':{'private':'SECRET'},'transferScenario':{'certificationOrder':['network',{'private':'SECRET'}]},'certificationStudyPlan':{'priorityOrder':['network',{'private':'SECRET'}]}}}})
  self.assertNotIn('SECRET',json.dumps(out));self.assertEqual(out['state']['degreePlan']['transferScenario']['certificationOrder'],['network'])

 def test_malformed_lists_and_nonfinite_numbers_cannot_break_public_json(self):
  for malformed in (7,'wrong',False,None,{'private':'SECRET'}):
   result=project_state({'state':{'degreePlan':{'awardedCu':float('nan'),'studyPlan':{'hoursPerWeek':float('inf')},'transferScenario':{'certificationOrder':malformed},'certificationStudyPlan':{'priorityOrder':malformed,'pausedCredentialIds':malformed}}}})
   plan=result['state']['degreePlan'];self.assertEqual(plan['certificationStudyPlan']['priorityOrder'],[]);self.assertEqual(plan['certificationStudyPlan']['pausedCredentialIds'],[]);self.assertEqual(plan['transferScenario']['certificationOrder'],[]);self.assertNotIn('awardedCu',plan);self.assertNotIn('hoursPerWeek',plan['studyPlan']);json.dumps(result,allow_nan=False)
