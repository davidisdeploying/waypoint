"""Apply a source-verified official evaluation without inferring exams passed or enrollment."""
import copy,hashlib,json
from . import waypoint_state
from .api_logic import now_iso


def apply(conn,record,pdf):
    sha=hashlib.sha256(pdf).hexdigest()
    if not pdf.startswith(b'%PDF-') or sha!=record.get('pdfSha256'):raise ValueError('Source PDF hash mismatch')
    if record.get('programCode')!='BSAIIO':raise ValueError('Expected a BSAIIO evaluation')
    rows=record['courses'];codes=[r['code'] for r in rows];met=[r for r in rows if r['status']=='met']
    if len(codes)!=len(set(codes)) or len(codes)!=40 or sum(r['cu'] for r in rows)!=record['totalCu']:raise ValueError('Course inventory mismatch')
    if sum(r['cu'] for r in met)!=record['awardedCu'] or record['awardedCu']+record['remainingCu']!=record['totalCu']:raise ValueError('Evaluation totals mismatch')
    if record['generalEducationAwardedCu']+record['otherAwardedCu']!=record['awardedCu']:raise ValueError('Award breakdown mismatch')
    existing=conn.execute('SELECT id FROM education_evaluations WHERE id=? OR pdf_sha256=?',(record['id'],sha)).fetchone()
    if existing:
        saved=conn.execute('SELECT pdf_sha256 FROM education_evaluations WHERE id=?',(record['id'],)).fetchone()
        if not saved or saved[0]!=sha:raise ValueError('Evaluation identity conflicts with a different document')
        return {'status':'already_applied','id':record['id']}
    envelope=waypoint_state.get(conn);state=copy.deepcopy(envelope['state']);plan=state['degreePlan']
    if set(codes)!={c['code'] for c in state['courses']}:raise ValueError('Degree course inventory differs; reconcile before applying')
    by_code={r['code']:r for r in rows};met_codes={r['code'] for r in met}
    for course in state['courses']:
        source=by_code[course['code']]
        if course['cu']!=source['cu']:raise ValueError('Course units differ: '+course['code'])
        course['transferStatus']=source['status']
        course['note']=('Requirement satisfied by official transfer evaluation' if source['status']=='met' else 'Not satisfied in official transfer evaluation' if source['status']=='not_met' else 'Non-transferable WGU course')+' dated '+record['evaluatedAt']
        if source['status']=='met':course['status']='done'
    for spec in plan['certifications']:
        spec['courseAlreadySatisfied']=spec['courseCode'] in met_codes
        spec['additionalTransferCu']=0 if spec['courseAlreadySatisfied'] else spec['cu']
    for cert in state['certs']:
        spec=next(s for s in plan['certifications'] if s['id']==cert['id'])
        cert['clears']=(f"{spec['courseCode']} already satisfied by coursework; no additional transfer credit" if spec['courseAlreadySatisfied'] else f"Potential transfer: {spec['courseCode']} {spec['courseName']} ({spec['cu']} CU), subject to WGU acceptance")
        # Credential status, study plan, dates, log and mastery stay unchanged.
    scenario=plan['transferScenario'];order=[i for i in scenario['certificationOrder'] if not next(s for s in plan['certifications'] if s['id']==i)['courseAlreadySatisfied']]
    additional=sum(next(s for s in plan['certifications'] if s['id']==i)['cu'] for i in order)
    remaining=len(rows)-len(met)
    scenario.update(baselineCourses=len(met),baselineCu=record['awardedCu'],baselineRemainingCourses=remaining,baselineRemainingCu=record['remainingCu'],
                    afterPlannedRemainingCourses=remaining-len(order),afterPlannedRemainingCu=record['remainingCu']-additional,
                    afterSevenRemainingCourses=remaining-len(order),afterSevenRemainingCu=record['remainingCu']-additional,
                    certificationOrder=order,status='official_baseline_conditional_future_transfers',
                    basis=f"Official WGU BSAIIO evaluation dated {record['evaluatedAt']}: {len(met)} requirements satisfied, {record['awardedCu']} CU awarded. Six non-overlapping planned certification transfers remain possible.",
                    caveat='Cloud Foundations is already satisfied by Collin coursework, so Cloud Practitioner adds no further transfer credit. Future certification credit requires WGU acceptance before the first term; the six are not mandatory before enrollment.')
    plan.pop('certificationStudyPlan',None)  # Replan recommendations against each new official award.
    plan.update(evaluationStatus='official_evaluation',awardedCu=record['awardedCu'],
                evaluation={'date':record['evaluatedAt'],'awardedCourses':len(met),'remainingCourses':remaining,'remainingCu':record['remainingCu'],'percentComplete':round(100*record['awardedCu']/record['totalCu'],1)})
    for item in plan['otherProgramCertifications']:
        if item.get('code')=='Linux Essentials' or 'Linux Essentials' in item['name']:
            item['note']='Linux Foundations (D281) is already satisfied by coursework in the official evaluation. This credential would not add credit for that course.'
    encoded=waypoint_state.validate(state);stamp=now_iso()
    conn.execute('BEGIN IMMEDIATE')
    try:
        current=conn.execute('SELECT revision FROM waypoint_state WHERE singleton_id=1').fetchone()[0]
        if current!=envelope['revision']:raise ValueError('Journey changed; reread before applying')
        conn.execute('INSERT INTO education_evaluations VALUES (?,?,?,?,?)',(record['id'],sha,pdf,json.dumps(record),stamp))
        conn.execute('INSERT INTO education_plan_history VALUES (?,?,?,?,?)',(record['id'],json.dumps(envelope),current+1,json.dumps({'type':'official_transfer_evaluation','sha256':sha,'date':record['evaluatedAt']}),stamp))
        conn.execute('UPDATE waypoint_state SET revision=?,state_json=?,updated_at=? WHERE singleton_id=1',(current+1,encoded,stamp))
        conn.commit()
    except Exception:conn.rollback();raise
    return {'status':'applied','revision':current+1,'awardedCu':record['awardedCu'],'remainingCu':record['remainingCu'],'metCourses':len(met),'remainingCourses':remaining,'futureTransferCandidates':len(order),'conditionalRemainingCu':record['remainingCu']-additional}
