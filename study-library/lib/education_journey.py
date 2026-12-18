"""A source-backed degree plan; transfer scenarios are never awards or mastery."""
import copy
import json
from pathlib import Path
from . import waypoint_state
from .api_logic import now_iso

CATALOG = Path(__file__).resolve().parents[1]/'sources/education/bsaiio-202701.json'
PLAN_ID = 'bsaiio-plan-2026-11-10'


def apply_bsaiio_plan(conn):
    existing = conn.execute('SELECT applied_revision FROM education_plan_history WHERE id=?',(PLAN_ID,)).fetchone()
    if existing:
        return {'status':'already_applied','revision':existing[0]}
    catalog = json.loads(CATALOG.read_text())
    envelope = waypoint_state.get(conn)
    if not envelope:
        raise ValueError('Journey must be initialized')
    state = copy.deepcopy(envelope['state'])
    prior_by_id = {c['id']:c for c in state['certs']}
    certs=[]
    for spec in catalog['certifications']:
        prior=prior_by_id.get(spec['id'],{})
        cert=dict(id=spec['id'],order=spec['order'],kind=spec['kind'],name=spec['name'],code=spec['code'],
                  price=0,clears=f"Potential transfer: {spec['courseCode']} {spec['courseName']} ({spec['cu']} CU); official evaluation pending",
                  cu=spec['cu'],wlo=0,whi=0,estHoursLow=0,estHoursHigh=0,actualHours=prior.get('actualHours'),
                  status=prior.get('status','todo'),exam=prior.get('exam',''),started=prior.get('started',''),**{'pass':prior.get('pass','')})
        if spec['id']=='aws-clf-c02':
            cert.update(status='studying' if cert['status']!='passed' else 'passed',started=prior.get('started') or '2026-11-10',estHoursLow=32.333,estHoursHigh=50,wlo=6.5,whi=10)
        elif cert['status']=='studying':
            cert['status']='paused'
        certs.append(cert)
    state['certs']=certs
    # All previous course/evidence values are in the immutable private history row below.
    state['courses']=catalog['courses']
    state['meta']['wguStartDate']=''  # No start date for the new degree has been chosen.
    state['degreePlan']={k:v for k,v in catalog.items() if k!='courses'}
    state['degreePlan'].update(
        evaluationStatus='pending_official_evaluation',
        awardedCu=None,
        studyPlan={'startDate':'2026-11-10','hoursPerWeek':5,'days':'Monday–Friday','minutesPerStudyDay':60},
        transferScenario={'baselineCourses':16,'baselineCu':48,'baselineRemainingCourses':24,'baselineRemainingCu':77,
                          'afterSevenRemainingCourses':17,'afterSevenRemainingCu':53,
                          'status':'conditional_estimate','basis':'Earlier discussion: 14 matching courses from a different-program evaluation plus 2 possible degree waivers. Not an official BSAIIO evaluation.',
                          'certificationOrder':['netplus','secplus','aws-clf-c02','aws-aif-c01','aws-soa-c03','ms-sc-300','ms-az-700'],
                          'caveat':'Each certification only removes a course if WGU accepts it and that course is not already satisfied by prior coursework. The seven are not mandatory before enrollment.'})
    encoded=waypoint_state.validate(state)
    conn.execute('BEGIN IMMEDIATE')
    try:
        current=conn.execute('SELECT revision FROM waypoint_state WHERE singleton_id=1').fetchone()[0]
        if current!=envelope['revision']:
            raise ValueError('Journey changed during preparation; reread before applying')
        stamp=now_iso(); revision=current+1
        conn.execute('INSERT INTO education_plan_history VALUES (?,?,?,?,?)',(PLAN_ID,json.dumps(envelope),revision,json.dumps(catalog['sourceVerification']),stamp))
        conn.execute('UPDATE waypoint_state SET revision=?,state_json=?,updated_at=? WHERE singleton_id=1',(revision,encoded,stamp))
        conn.commit()
    except Exception:
        conn.rollback();raise
    return {'status':'applied','revision':revision,'certifications':len(certs),'courses':len(state['courses']),'awarded_cu':None}


STUDY_PLAN = Path(__file__).resolve().parents[1]/'sources/education/bsaiio-certification-plan-20261116.json'

def apply_certification_study_plan(conn):
    """Add reviewed recommendations; preserve actual study, credentials and official awards."""
    study_plan=json.loads(STUDY_PLAN.read_text());identity=study_plan['id']
    existing=conn.execute('SELECT applied_revision FROM education_plan_history WHERE id=?',(identity,)).fetchone()
    if existing:return {'status':'already_applied','revision':existing[0]}
    envelope=waypoint_state.get(conn);state=copy.deepcopy(envelope['state']);plan=state['degreePlan']
    if plan.get('evaluationStatus')!='official_evaluation' or plan.get('awardedCu')!=51:raise ValueError('Reconcile the official evaluation before this planning revision')
    specs={c['id']:c for c in plan['certifications']};by_code={c['code']:c for c in state['courses']}
    order=study_plan['priorityOrder']
    if not order or len(set(order))!=len(order) or any(i not in specs for i in order):raise ValueError('Invalid certification priorities')
    codes=[specs[i]['courseCode'] for i in order]
    if len(set(codes))!=len(codes) or any(by_code[code].get('transferStatus')!='not_met' for code in codes):raise ValueError('Candidate mappings must match distinct unmet requirements')
    additional_cu=sum(specs[i]['cu'] for i in order)
    projected_courses=plan['transferScenario']['baselineRemainingCourses']-len(order)
    projected_cu=plan['transferScenario']['baselineRemainingCu']-additional_cu
    milestone=study_plan['creditMilestones'][-1]
    if (milestone['additionalCourses'],milestone['additionalCu'],milestone['remainingCourses'],milestone['remainingCu'])!=(len(order),additional_cu,projected_courses,projected_cu):raise ValueError('Candidate milestone mismatch')
    if study_plan.get('transferCaveat'):plan['transferScenario']['caveat']=study_plan['transferCaveat']
    plan['certificationStudyPlan']=study_plan
    plan['transferScenario'].update(certificationOrder=order,afterPlannedRemainingCourses=projected_courses,afterPlannedRemainingCu=projected_cu,basis=study_plan['mappingBasis'])
    # Pause only the study focus David explicitly stopped; do not start another credential.
    for cert in state['certs']:
        if cert['id'] in study_plan.get('pausedCredentialIds',[]) and cert['status']!='passed':cert['status']='paused'
    encoded=waypoint_state.validate(state);stamp=now_iso()
    conn.execute('BEGIN IMMEDIATE')
    try:
        current=conn.execute('SELECT revision FROM waypoint_state WHERE singleton_id=1').fetchone()[0]
        if current!=envelope['revision']:raise ValueError('Journey changed during preparation')
        conn.execute('INSERT INTO education_plan_history VALUES (?,?,?,?,?)',(identity,json.dumps(envelope),current+1,json.dumps({'reviewedAt':study_plan['reviewedAt'],'sources':study_plan['sources'],'mappingBasis':study_plan['mappingBasis']}),stamp))
        conn.execute('UPDATE waypoint_state SET revision=?,state_json=?,updated_at=? WHERE singleton_id=1',(current+1,encoded,stamp));conn.commit()
    except Exception:conn.rollback();raise
    return {'status':'applied','revision':current+1,'recommendedNextId':study_plan['recommendedNextId'],'priorityOrder':order,'firstMilestoneRemainingCourses':projected_courses,'firstMilestoneRemainingCu':projected_cu}
