import {CertificationStudyPlan,type CertificationRoadmap} from "./CertificationStudyPlan";
import type {ReactNode} from "react";
import type {Credential, WaypointStateEnvelope} from "./types";
import {LearningTimeline} from "./LearningTimeline";
export {LearningTimeline} from "./LearningTimeline";
import "./degree-journey.css";
import "./field-guide-journey.css";

export interface DegreePlan {
  certificationStudyPlan?:CertificationRoadmap;
  id: string; name: string; institution: string; programCode: string; catalogVersion: string;
  totalCourses: number; totalCu: number; programUrl: string; guideUrl: string; transferUrl: string;
  evaluationStatus: string; awardedCu: number | null;
  evaluation?: {date:string;awardedCourses:number;remainingCourses:number;remainingCu:number;percentComplete:number};
  studyPlan: {startDate: string; hoursPerWeek: number; days: string; minutesPerStudyDay: number};
  transferScenario: {baselineCourses: number; baselineCu: number; baselineRemainingCourses: number; baselineRemainingCu: number; afterSevenRemainingCourses: number; afterSevenRemainingCu: number; basis: string; caveat: string; certificationOrder: string[];afterPlannedRemainingCourses?:number;afterPlannedRemainingCu?:number};
  certifications: {id: string; name: string; code: string; courseCode: string; courseName: string; cu: number; includedInDegree: boolean; courseAlreadySatisfied?:boolean;additionalTransferCu?:number; source: string}[];
  otherProgramCertifications: {name: string; code?: string; note: string}[];
}

export function DegreeJourney({envelope,renderStatus,showLearningTimeline=true}:{envelope:WaypointStateEnvelope;renderStatus:(credential:Credential)=>ReactNode;showLearningTimeline?:boolean}) {
  const plan=envelope.state.degreePlan!;
  const scenario=plan.transferScenario;
  const official=plan.evaluationStatus==="official_evaluation"&&!!plan.evaluation;
  const projectedCourses=scenario.afterPlannedRemainingCourses??scenario.afterSevenRemainingCourses;
  const projectedCu=scenario.afterPlannedRemainingCu??scenario.afterSevenRemainingCu;
  const roadmap=plan.certificationStudyPlan;
  const recommended=roadmap?envelope.state.certs.find(c=>c.id===roadmap.recommendedNextId):null;
  const orderedCerts=envelope.state.certs.slice().sort((a,b)=>a.status==="studying"&&b.status!=="studying"?-1:b.status==="studying"&&a.status!=="studying"?1:roadmap?(roadmap.priorityOrder.indexOf(a.id)<0?99:roadmap.priorityOrder.indexOf(a.id))-(roadmap.priorityOrder.indexOf(b.id)<0?99:roadmap.priorityOrder.indexOf(b.id)):a.order-b.order);
  const current=envelope.state.certs.find(c=>c.status==="studying");
  const passed=envelope.state.certs.filter(c=>c.status==="passed"&&(!roadmap||roadmap.priorityOrder.includes(c.id))).length;
  let remainingCourses=scenario.baselineRemainingCourses;
  let remainingCu=scenario.baselineRemainingCu;
  const scenarioRows=scenario.certificationOrder.map(id=>{
    const c=plan.certifications.find(item=>item.id===id)!;
    remainingCourses-=1;remainingCu-=c.cu;
    return {...c,remainingCourses,remainingCu};
  });
  return <div className="degree-journey fg-degree-plan">
    <section className="degree-hero">
      <div className="degree-hero-copy"><span className="eyebrow">WGU · {plan.programCode} · Catalog {plan.catalogVersion}</span>
        <h2 className="degree-hero-title">Building toward<br/><em>AI infrastructure.</em></h2>
        <p>{plan.name}</p><p className="degree-muted">One certification at a time. A clear next step, and a visible record of the work along the way.</p>
        <div className="degree-hero-links"><a href="#study-achievements">Study updates ↓</a><a href={roadmap?"#certification-study-plan":"#certification-path"}>Certification plan ↓</a><a href="#transfer-scenario">Credit & transfer plan ↓</a></div>
      </div>
      <div className="degree-current"><span className="degree-live-label"><i/> {current?"Studying now":recommended?"Recommended next credit goal":"Studying now"}</span><h2>{current?.name??recommended?.name??"Choose the next certification"}</h2><p>{current?.code??recommended?.code}</p><div className="degree-current-rule"/><p>{current?`Started ${current.started||plan.studyPlan.startDate}`:roadmap?"Saved study focus: No active certification":`Started ${plan.studyPlan.startDate}`}<br/>{plan.studyPlan.minutesPerStudyDay} minutes · {plan.studyPlan.days}<br/>{plan.studyPlan.hoursPerWeek} hours per week planned</p>{current&&recommended&&current.id!==recommended.id?<p className="degree-muted"><span>Recommended next credit goal</span><br/><strong>{recommended.name}</strong> · separate from your current study focus</p>:null}<span className="degree-chip">{passed} of {roadmap?.priorityOrder.length??plan.certifications.length} planned certifications passed</span></div>
    </section>
    <section className="degree-stat-grid" aria-label="Degree planning figures">
      <div><span>Full program</span><strong>{plan.totalCourses}<small>courses</small></strong><p>{plan.totalCu} competency units</p></div>
      <div><span>{official?"Official transfer credit":"After estimated AAS transfers"}</span><strong>{official?plan.awardedCu:scenario.baselineRemainingCourses}<small>{official?"CU awarded":"remaining"}</small></strong><p>{official?`${plan.evaluation!.awardedCourses} courses satisfied · ${plan.evaluation!.percentComplete}% of the degree`:`${scenario.baselineRemainingCu} CU · conditional estimate`}</p></div>
      <div><span>{official?"Remaining at WGU":"If all seven add accepted credit"}</span><strong>{official?scenario.baselineRemainingCourses:projectedCourses}<small>remaining</small></strong><p>{official?`${scenario.baselineRemainingCu} CU · official evaluation`:`${projectedCu} CU · conditional estimate`}</p></div>
    </section>
    <div className="degree-evaluation-note"><span className="degree-chip">{official?`Official evaluation · ${plan.evaluation!.date}`:"Evaluation pending"}</span><p>{official?"WGU has awarded the transfer credit shown above. Future certification transfers remain conditional. ":"These are planning estimates, not awarded WGU credit. "}{scenario.caveat}{!official?" A new official BSAIIO evaluation will establish the actual remaining work.":""}</p></div>
    {roadmap?<CertificationStudyPlan roadmap={roadmap}/>:null}
    {showLearningTimeline?<LearningTimeline/>:null}
    <section id="certification-path" className="degree-path-section">
      <div className="degree-section-head"><div><span className="eyebrow">The current path</span><h2>{roadmap?"Your certification priorities":official?"Your certification goals":"One goal at a time."}</h2></div><span className="degree-chip">{roadmap?"Network+ recommended first":"Choose your study focus"}</span></div>
      <p className="degree-muted">{roadmap?"The order below is a recommendation. Your saved credential statuses remain separate from plans and official transfer awards.":official?"Choose one study goal and keep completed credentials separate from official course credit.":"Certification choices stay flexible while the official evaluation is pending."}</p>
      <div className="degree-path">{orderedCerts.map((c,index)=>{
        const spec=plan.certifications.find(s=>s.id===c.id);
        const guidance=roadmap?.steps.find(s=>s.id===c.id);
        return <article className={`degree-cert ${(c.status==="studying"||(!current&&c.id===roadmap?.recommendedNextId))?"is-current":""}`} key={c.id}>
          <span className="degree-cert-number">{!spec?(c.status==="studying"?"Studying":"Personal study"):roadmap&&spec.courseAlreadySatisfied?"Optional":roadmap&&!roadmap.priorityOrder.includes(c.id)?"Later":String(index+1).padStart(2,"0")}</span><div><span className="eyebrow">{c.kind} · {c.code}</span><h3>{c.name}</h3><p>{spec?<>{spec.courseCode} · {spec.courseName} · {spec.courseAlreadySatisfied?"Already satisfied · 0 additional transfer CU":`${spec.cu} potential CU`}</>:"Personal study goal · 0 additional transfer CU"}</p><span className="degree-muted">{!spec?(c.clears||"This personal study goal has no additional course-transfer credit assigned in the saved degree plan."):spec.courseAlreadySatisfied?"Officially satisfied through Collin coursework; studying this certification remains a separate learning goal.":spec.includedInDegree?"Included in the WGU program; completing it beforehand is a transfer option.":"Accepted certification alternative in WGU’s transfer guidelines; not listed as an included program certification."}</span>{guidance?<div className="cert-guidance"><strong>{guidance.phase}{guidance.target?` · Target: ${guidance.target}`:""}</strong><p>{guidance.why}</p><p><strong>Practice:</strong> {guidance.practice}</p><p className="degree-muted">{guidance.exam}</p><a href={guidance.url} target="_blank" rel="noreferrer">Official preparation information ↗</a></div>:null}</div><div className="degree-cert-status">{renderStatus(c)}</div>
        </article>;
      })}</div>
      <p className="degree-muted">Certification completion and an accepted transfer award are separate milestones. Enrollment and exam windows are planning targets until confirmed.</p>
    </section>
    <section id="transfer-scenario" className="degree-transfer-section">
      <div className="degree-section-head"><div><span className="eyebrow">{official?"Official baseline, possible next steps":"The earlier planning scenario"}</span><h2>How {scenario.baselineRemainingCourses} could become {projectedCourses}</h2></div><span className="degree-chip">{official?`${scenario.certificationOrder.length} future transfers · conditional`:"Not an official evaluation"}</span></div>
      <p className="degree-muted">{scenario.basis}</p>
      <div className="degree-table-wrap"><table><thead><tr><th>Planning step</th><th>Courses remaining</th><th>CU remaining</th></tr></thead><tbody><tr><td>{official?"After official Collin transfer awards":"After estimated Collin AAS transfers"}</td><td>{scenario.baselineRemainingCourses}</td><td>{scenario.baselineRemainingCu}</td></tr>{scenarioRows.map(r=><tr key={r.id}><td>{r.name}{r.code.startsWith("SC-")||r.code.startsWith("AZ-")?` (${r.code})`:""}</td><td>{r.remainingCourses}</td><td>{r.remainingCu}</td></tr>)}</tbody></table></div>
      <p>{scenario.caveat}</p>
    </section>
    <section className="degree-program-notes"><div><span className="eyebrow">Also listed by WGU</span><h2>Program choices to keep in view</h2>{plan.otherProgramCertifications.map(c=><p key={c.name}><strong>{c.name}</strong><br/>{c.note}</p>)}</div><div><span className="eyebrow">Next planning milestone</span><h2>{official?"Confirm the remaining options":"Get the new evaluation"}</h2><p>{official?"The official BSAIIO evaluation is recorded. Confirm future certification transfers and your start date with your enrollment counselor. Transfer credit must be accepted before your first term starts.":"The supplied evaluation is for Cloud and Network Engineering. Request a new official BSAIIO evaluation before treating prior coursework or certification credit as awarded."}</p><p><a href={plan.programUrl} target="_blank" rel="noreferrer">WGU degree overview ↗</a><br/><a href={plan.transferUrl} target="_blank" rel="noreferrer">Current transfer guidelines ↗</a><br/><a href={plan.guideUrl} target="_blank" rel="noreferrer">Program guide ↗</a></p></div></section>
    <details className="degree-course-details"><summary>Explore the {plan.totalCourses}-course degree · {plan.totalCu} CU</summary><p>{official?"Requirement statuses below come from the official evaluation. Transfer credit satisfies a course requirement; it does not imply you earned its associated certification.":"All course-transfer and completion statuses for the new degree await evidence. Course presence alone does not mean completion."}</p><div className="degree-course-grid">{envelope.state.courses.map(c=><article key={c.code}><span className="eyebrow">{c.code} · {c.cu} CU</span><h3>{c.name}</h3><p>{official?(c.transferStatus==="met"?"Satisfied by official transfer credit":c.transferStatus==="non_transferable"?"Remaining · non-transferable WGU course":"Remaining · not met in evaluation"):"Transfer evaluation pending"}</p></article>)}</div></details>
  </div>;
}
