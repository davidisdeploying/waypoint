import {DegreeJourney} from "./DegreeJourney";
import {LearningTimeline} from "./LearningTimeline";
import type {ReactNode} from "react";
import {Panel} from "./components";
import type {Credential, TimelineResponse, WaypointStateEnvelope} from "./types";
import "./field-guide-journey.css";

export function JourneyContent({envelope,renderStatus,shared=false}: {
  envelope:WaypointStateEnvelope;
  timeline:TimelineResponse;
  renderStatus:(credential:Credential)=>ReactNode;
  showTimelineLink?:boolean;
  shared?:boolean;
}) {
  const plan=envelope.state.degreePlan;
  const official=plan?.evaluationStatus==="official_evaluation"&&plan.awardedCu!=null;
  return <div className="fg-journey">
    <header className="fg-journal-heading"><span className="eyebrow">Waypoint · Field notes</span><h1>Your learning journal.</h1><p>Time, ideas and selected diagrams. A visible record of the work, one day at a time.</p></header>
    <LearningTimeline privateCollection={!shared}/>
    <details className="fg-plan-drawer">
      <summary className="fg-glass"><span className="fg-plan-summary-copy"><span className="eyebrow">Looking ahead</span><strong>Degree & certification plan</strong><small>{official?`${plan.awardedCu} of ${plan.totalCu} CU awarded · official transfer evaluation`:"Academic goals, credential priorities and transfer planning"}</small></span><span className="fg-plan-disclosure" aria-hidden="true">＋</span></summary>
      <div className="fg-plan-body">{plan?<DegreeJourney envelope={envelope} renderStatus={renderStatus} showLearningTimeline={false}/>:<Panel eyebrow="Academic plan" title="Your degree plan is unavailable"><p>Refresh the page to try again. Your learning record and official degree credit remain separate.</p></Panel>}</div>
    </details>
  </div>;
}
