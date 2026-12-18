"""Explicit display-only contract for the unauthenticated Journey state."""
import math

def pick(value, fields):
    if not isinstance(value, dict): return {}
    def leaf(item):
        return item is None or isinstance(item, (str, bool, int)) or (isinstance(item, float) and math.isfinite(item))
    result = {}
    for key in fields.split():
        if key not in value: continue
        item = value[key]
        if key in {"priorityOrder", "pausedCredentialIds", "certificationOrder"}:
            result[key] = [entry for entry in item if isinstance(entry, str)] if isinstance(item, list) else []
        elif leaf(item): result[key] = item
    return result

def records(value, fields):
    return [pick(item, fields) for item in value] if isinstance(value, list) else []

def degree_plan(value):
    if not isinstance(value, dict): return None
    result = pick(value, 'id name institution programCode catalogVersion totalCourses totalCu programUrl guideUrl transferUrl evaluationStatus awardedCu')
    for key, fields in {
        'studyPlan': 'startDate hoursPerWeek days minutesPerStudyDay',
        'evaluation': 'date awardedCourses remainingCourses remainingCu percentComplete',
        'transferScenario': 'baselineCourses baselineCu baselineRemainingCourses baselineRemainingCu afterSevenRemainingCourses afterSevenRemainingCu afterPlannedRemainingCourses afterPlannedRemainingCu status basis caveat certificationOrder',
    }.items():
        if key in value: result[key] = pick(value[key], fields)
    result['certifications'] = records(value.get('certifications'), 'id order kind name code courseCode courseName cu includedInDegree courseAlreadySatisfied additionalTransferCu source')
    result['otherProgramCertifications'] = records(value.get('otherProgramCertifications'), 'name code note')
    plan = value.get('certificationStudyPlan')
    if isinstance(plan, dict):
        public = pick(plan, 'id reviewedAt recommendedNextId enrollmentWindow priorityOrder approach readiness optionalExamNote fundingNote remainingCourseNote mappingBasis pausedCredentialIds cloudPractitionerDecision transferCaveat')
        for key, fields in {
            'creditMilestones': 'label additionalCourses additionalCu remainingCourses remainingCu',
            'steps': 'id priority phase exam why practice url target',
            'weeklyRoutine': 'day minutes focus',
            'firstTwoWeeks': 'label focus',
            'sources': 'title url',
        }.items():
            if key in plan: public[key] = records(plan[key], fields)
        if 'enrollmentPlan' in plan:
            public['enrollmentPlan'] = pick(plan['enrollmentPlan'], 'startDate status completionTarget targetTerms cushionTerms termTuition termResourcesFee termTotal targetBudget cushionBudget priceCheckedAt credentialSubmissionTarget publishedSubmissionCutoff workloadNote budgetNote')
        result['certificationStudyPlan'] = public
    return result

def project_state(envelope):
    source = envelope.get('state', {})
    if not isinstance(source, dict): source = {}
    result = pick(envelope, 'schema_version revision updated_at')
    result['migration_id'] = None
    result['state'] = {
        'meta': pick(source.get('meta'), 'name startDate wguStartDate'),
        'certs': records(source.get('certs'), 'id order name kind code clears exam pass status price cu wlo whi started actualHours estHoursLow estHoursHigh'),
        'courses': records(source.get('courses'), 'code name cu status transferStatus'),
        'log': [], 'studyEndpoint': '', 'studySummary': None, 'studySummaryReceivedAt': None,
    }
    if isinstance(source.get('degreePlan'), dict): result['state']['degreePlan'] = degree_plan(source['degreePlan'])
    return result
