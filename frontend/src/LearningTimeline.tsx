import {useQuery} from "@tanstack/react-query";
import {studyGet} from "./api";
import {ErrorNotice, Loading} from "./components";
import "./field-guide-journey.css";

type ReportedTime = {start_local:string;end_local:string;active_seconds:number;basis:string;approximate:boolean};
type CardTiming = {observed_start_local:string|null;observed_end_local:string|null;observed_seconds:number|null;timezone:string;reported:ReportedTime|null;tracked?:ReportedTime|null};
type VisitActivity={kind:"focus"|"video"|"assessment";title:string;active_seconds:number;stage?:string;excerpt_heading?:string;assessment?:{correct:number;total:number}};
type StudyVisit={started_at:string;ended_at:string;end_reason:string;ongoing:boolean;evidence:string};
export type LearningUpdate = {activity_type?:string;visit?:StudyVisit;activities?:VisitActivity[];assessment?:{correct:number;total:number;percent:number};featured_diagrams?:{asset_id:string;title:string;alt_text:string;caption:string;url:string}[];timing?:CardTiming;id:string;study_date:string;title:string;summary:string;topics:string[];completed_lessons:number;diagram_count:number;understanding:string;active_duration_seconds:number|null;observation_note:string;lesson_titles:string[]};
export type DailyResources={study_date:string;slides_saved:number;transcripts_saved:number};
type Timeline = {updates:LearningUpdate[];daily_resources?:DailyResources[];total_lessons_completed:number;understanding:string};

function wallTime(value?:string|null,precise=false) {
  if (!value) return "Unconfirmed";
  const zoned = /(?:Z|[+-]\d\d:\d\d)$/.test(value);
  const parsed = new Date(zoned ? value : value+"Z");
  if (Number.isNaN(parsed.getTime())) return "Unconfirmed";
  return new Intl.DateTimeFormat("en-US", {hour:"numeric",minute:"2-digit",...(precise?{second:"2-digit" as const}:{}),timeZone:zoned?"America/Chicago":"UTC"}).format(parsed);
}
function duration(seconds?:number|null) {
  if (seconds == null) return "Unconfirmed";
  if (seconds>0&&seconds<1) return "<1s";
  const whole=Math.round(Math.max(0,seconds)), hours=Math.floor(whole/3600), minutes=Math.floor(whole%3600/60), rest=whole%60;
  if (hours) return `${hours}h${minutes?` ${minutes}m`:""}${rest?` ${rest}s`:""}`;
  return minutes ? (rest ? `${minutes}m ${rest}s` : `${minutes} min`) : `${rest}s`;
}
function activityLabel(u:LearningUpdate) {
  return u.activity_type==="study_session"?"Study session":u.assessment?"Knowledge check":u.activity_type==="network_video_watch"?"Video study":u.activity_type==="network_study"?"Focused study":"Study update";
}
function activityTitle(u:LearningUpdate) {
  if (u.activity_type==="study_session"&&u.activities?.length&&u.activities.every(activity=>activity.kind==="assessment")) return u.activities[0].title;
  if (u.activity_type==="study_session") {
    const providers=[...new Set(u.topics.filter(t=>["Network+","AWS Skill Builder","YouTube"].includes(t)))];
    return u.lesson_titles.length>1?`${providers.join(" & ")||"Mixed"} study session`:u.title.replace(/^Network\+ study visit: /,"");
  }
  if (u.activity_type==="network_video_watch") return u.title.replace(/^Network\+ video study: /,"");
  if (u.activity_type==="network_study") return u.title.replace(/^Network\+ study: /,"");
  if (u.assessment) return u.title.replace(/ — knowledge check completed$/,"");
  return u.title;
}
function activityPoint(value?:string|null) {
  if (!value) return "Unconfirmed";
  // The API's unzoned values are already Central wall times. Preserve their calendar date.
  const parsed=new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(value)?value:value+"Z");
  if (Number.isNaN(parsed.getTime())) return "Unconfirmed";
  const date=new Intl.DateTimeFormat("en-US",{month:"short",day:"numeric",year:"numeric",timeZone:/(?:Z|[+-]\d\d:\d\d)$/.test(value)?"America/Chicago":"UTC"}).format(parsed);
  return `${date}, ${wallTime(value)}`;
}
function SessionTiming({timing,summary,visit,observation}:{timing:CardTiming;summary:string;visit?:StudyVisit;observation?:string}) {
  const report=timing.tracked??timing.reported;
  const basis=timing.tracked?.basis;
  const label=visit?"Active study time":basis==="in_app_video_playback"?"Active watch time":basis==="in_app_course_timer"?"Active focus time":timing.tracked?"Active check time":report?"Reported study time":"Observed span";
  const rangeStart=visit?.started_at??report?.start_local,rangeEnd=visit?.ended_at??report?.end_local;
  const zoneName=(value?:string)=>value&&!Number.isNaN(Date.parse(value))?new Intl.DateTimeFormat("en-US",{timeZone:"America/Chicago",timeZoneName:"short"}).formatToParts(new Date(value)).find(part=>part.type==="timeZoneName")?.value:"";
  const startZone=visit?zoneName(visit.started_at):"",endZone=visit?zoneName(visit.ended_at):"",changedZone=startZone!==endZone;
  const startPoint=activityPoint(rangeStart)+(changedZone?` ${startZone}`:""),endPoint=activityPoint(rangeEnd)+(changedZone?` ${endZone}`:"");
  const sameDay=startPoint.slice(0,startPoint.lastIndexOf(","))===endPoint.slice(0,endPoint.lastIndexOf(","));
  return <div className="achievement-session-time" aria-label="Recorded session time">
    <div className="fg-active-duration">
      <strong>{report?.approximate?"About ":""}{duration(report?.active_seconds??timing.observed_seconds)}</strong>
      <span>{label}</span>
    </div>
    {visit&&report?<p className="fg-visit-window">{sameDay?wallTime(rangeStart,report.active_seconds<60)+(changedZone?` ${startZone}`:""):startPoint} <span aria-hidden="true">–</span><span className="sr-only">to</span> {sameDay?wallTime(rangeEnd,report.active_seconds<60)+(changedZone?` ${endZone}`:""):endPoint} <span>Central{visit.ongoing?" · In progress":""}</span></p>:null}
    {!report?<p className="fg-time-unconfirmed">Screenshot observations · active study time unconfirmed</p>:null}
    <details className="fg-timing-details">
      <summary>{visit?"Session details":"Timing details"}</summary>
      <div className="fg-timing-body">
        <p className="fg-time-window-label">{visit?"This visit":timing.tracked?"Activity window":report?"Reported session":"Screenshot window"} · Central Time</p>
        <dl><div><dt>{report?"From":"First screenshot"}</dt><dd>{visit?startPoint:activityPoint(report?.start_local??timing.observed_start_local)}</dd></div><div><dt>{report?"To":"Last screenshot"}</dt><dd>{visit?endPoint:activityPoint(report?.end_local??timing.observed_end_local)}</dd></div></dl>
        <p>{visit?(visit.ongoing?"This session is still recording. Pausing or leaving ends this entry.":"This entry covers one recorded visit. Returning after a pause starts a separate entry."):timing.tracked?"First to last recorded activity, including gaps. Only active time is counted above.":report?"Continuous study · self-reported. Times may be approximate.":"This window does not establish continuous study."}</p>
        {visit&&report?.approximate?<p>Some timing boundaries were reconstructed from saved activity records. Exact departure or return times may be unconfirmed.</p>:null}
        {summary?<p>{summary}</p>:null}
        {visit&&observation?<p>{observation}</p>:null}
        {report&&timing.observed_seconds!=null?<p>Screenshot evidence: {activityPoint(timing.observed_start_local)} to {activityPoint(timing.observed_end_local)} · {duration(timing.observed_seconds)} observed.</p>:null}
      </div>
    </details>
  </div>;
}


// The API has already unioned overlapping activity into distinct visits. Only
// those visit totals are additive; reported/legacy windows stay separate records.
export function groupStudyDays(updates:LearningUpdate[],resources:DailyResources[]=[]) {
  const days=new Map<string,LearningUpdate[]>(),saved=new Map<string,{slides_saved:number;transcripts_saved:number}>();
  for (const update of updates) {
    const records=days.get(update.study_date)??[];
    records.push(update);days.set(update.study_date,records);
  }
  for (const item of resources) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(item.study_date)||Number.isNaN(Date.parse(item.study_date+"T12:00:00Z"))||new Date(item.study_date+"T12:00:00Z").toISOString().slice(0,10)!==item.study_date||![item.slides_saved,item.transcripts_saved].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=1000000)) continue;
    if (!item.slides_saved&&!item.transcripts_saved) continue;
    const old=saved.get(item.study_date);
    saved.set(item.study_date,{slides_saved:Math.max(old?.slides_saved??0,item.slides_saved),transcripts_saved:Math.max(old?.transcripts_saved??0,item.transcripts_saved)});
    if (!days.has(item.study_date))days.set(item.study_date,[]);
  }
  return [...days.entries()].sort(([a],[b])=>b.localeCompare(a)).map(([date,records])=>({date,records,
    resources:saved.get(date)??{slides_saved:0,transcripts_saved:0},
    visits:records.filter(u=>u.activity_type==="study_session"&&u.visit),
    seconds:records.reduce((total,u)=>total+(u.activity_type==="study_session"&&u.visit&&u.active_duration_seconds!=null&&Number.isFinite(u.active_duration_seconds)?Math.max(0,u.active_duration_seconds):0),0),
  }));
}
function UpdateBody({u}:{u:LearningUpdate}) {
  return <>        <h3>{activityTitle(u)}</h3>
        {u.assessment&&!u.activities?.some(activity=>activity.assessment)?<p className="fg-check-outcome"><strong>{u.assessment.correct} / {u.assessment.total}</strong> correct <span>Lesson knowledge check</span></p>:null}
        {u.timing?<SessionTiming timing={u.timing} summary={u.summary} visit={u.visit} observation={u.observation_note}/>:u.active_duration_seconds!=null?<p className="fg-recorded-duration">Recorded study time <strong>{duration(u.active_duration_seconds)}</strong></p>:null}
        {u.activities?.length?<div className="fg-visit-activities"><h4>What you worked on</h4><ul>{u.activities.map((activity,i)=><li key={i}><span className="fg-visit-activity-kind">{activity.kind==="video"?"Video":activity.kind==="assessment"?"Knowledge check":activity.stage==="read"?"Book reading":"Focused study"}</span><span className="fg-visit-activity-copy"><strong>{activity.excerpt_heading??activity.title}</strong>{activity.excerpt_heading?<small>{activity.title}</small>:null}{activity.assessment?<small>{activity.assessment.correct} / {activity.assessment.total} correct · saved result</small>:null}</span><span className="fg-visit-activity-duration">{duration(activity.active_seconds)}</span></li>)}</ul></div>:null}
        {!u.timing?<p>{u.summary}</p>:null}
        {u.featured_diagrams?.length?<div className="achievement-diagrams">{u.featured_diagrams.map(a=><figure key={a.asset_id}><a href={a.url} target="_blank" rel="noreferrer" aria-label={`Enlarge ${a.title}`}><img src={a.url} alt={a.alt_text} loading="lazy"/></a><figcaption><strong>{a.title}</strong><p>{a.caption}</p></figcaption></figure>)}</div>:null}
        {u.topics.length?<div className="achievement-topics">{u.topics.map(t=><span key={t}>{t}</span>)}</div>:null}
        {u.completed_lessons>0||u.diagram_count>0?<div className="achievement-evidence">{u.completed_lessons>0?<span><strong>{u.completed_lessons}</strong> {u.completed_lessons===1?"lesson":"lessons"} completed</span>:null}{u.diagram_count>0?<span><strong>{u.diagram_count}</strong> {u.diagram_count===1?"diagram":"diagrams"} saved</span>:null}</div>:null}
        {!u.timing&&u.observation_note?<p className="degree-muted">{u.observation_note}</p>:null}</>;
}
function DailyRecap({day,privateCollection}:{day:ReturnType<typeof groupStudyDays>[number];privateCollection:boolean}) {
  const {records,visits,seconds}=day;
  const activities=[...new Map(records.flatMap(u=>u.activities??[]).map(a=>[JSON.stringify([a.kind,a.stage,a.title,a.excerpt_heading]),a])).values()];
  const diagrams=[...new Map(records.flatMap(u=>u.featured_diagrams??[]).map(a=>[a.asset_id,a])).values()].slice(0,3);
  const names=[...new Set(records.flatMap(u=>u.topics).filter(t=>t==="Network+"||t==="AWS Skill Builder"||t==="YouTube"))];
  const completed=records.reduce((n,u)=>n+u.completed_lessons,0);
  const checks=records.filter(u=>u.assessment);
  const reports=records.flatMap(u=>u.timing?.reported?[u.timing.reported]:[]);
  const hasOtherTime=records.some(u=>u.activity_type!=="study_session"&&(u.timing?.reported||u.timing?.tracked||u.active_duration_seconds!=null));
  return <>
    <h3>{names.length?names.join(" & "):records.length?"A day of learning":"Materials saved"}</h3>
    {!records.length?<p className="fg-day-note">No recorded study time. Saving materials does not mark a lesson complete.</p>:null}
    {visits.length?<div className="fg-day-total"><strong>{duration(seconds)}</strong><span>active study · {visits.length} {visits.length===1?"visit":"visits"}{visits.some(u=>u.visit?.ongoing)?" · Recording":""}</span></div>:null}
    {!visits.length&&reports.length===1?<div className="fg-day-total"><strong>{reports[0].approximate?"About ":""}{duration(reports[0].active_seconds)}</strong><span>reported study · self-reported</span></div>:null}
    {visits.some(u=>u.timing?.tracked?.approximate)?<p className="fg-day-note">Some visit boundaries are approximate.</p>:null}
    {hasOtherTime?<p className="fg-day-note">Additional reported or historical time is listed in the records below and kept separate from the visit total.</p>:null}
    {activities.length?<ul className="fg-day-work" aria-label="Work recorded this day">{activities.slice(0,5).map((a,i)=><li key={i}><span>{a.kind==="video"?"Watched":a.kind==="assessment"?"Practiced":a.stage==="read"?"Reading":"Studied"}</span><strong>{a.excerpt_heading??a.title}</strong></li>)}</ul>:records.length?<p className="fg-day-note">{records.length} saved study records</p>:null}
    {activities.length>5?<p className="fg-day-note">{activities.length-5} more activities in Session details</p>:null}
    {checks.length||completed>0?<div className="fg-day-outcomes">{completed>0?<span>{completed} {completed===1?"lesson":"lessons"} completed</span>:null}{checks.slice(0,3).map(u=><span key={u.id}>{u.assessment!.correct} / {u.assessment!.total} correct · {activityTitle(u)}</span>)}{checks.length>3?<span>{checks.length-3} more saved checks in Session details</span>:null}</div>:null}
    {diagrams.length?<div className="achievement-diagrams">{diagrams.map(a=><figure key={a.asset_id}><a href={a.url} target="_blank" rel="noreferrer" aria-label={`Enlarge ${a.title}`}><img src={a.url} alt={a.alt_text} loading="lazy"/></a><figcaption><strong>{a.title}</strong><p>{a.caption}</p></figcaption></figure>)}</div>:null}
    {day.resources.slides_saved>0||day.resources.transcripts_saved>0?<div className="fg-day-resources" aria-label="Materials saved this day">{day.resources.slides_saved>0?<span>{day.resources.slides_saved} slide {day.resources.slides_saved===1?"candidate":"candidates"} saved privately</span>:null}{day.resources.transcripts_saved>0?<span>{day.resources.transcripts_saved} transcript {day.resources.transcripts_saved===1?"version":"versions"} saved privately</span>:null}{privateCollection?<a href="/v2/companion">Open private collection →</a>:null}</div>:null}
    {records.length?<details className="fg-day-details"><summary>Session details <span>{visits.length?`${visits.length} visits`:`${records.length} records`}</span></summary>
      <p className="fg-day-note">Pauses and time away are excluded. Each visit keeps its own time range and recorded work.</p>
      <div className="fg-day-records">{records.map(u=><section className="fg-day-record" key={u.id} aria-label={activityTitle(u)}><UpdateBody u={u}/></section>)}</div>
    </details>:null}
  </>;
}

export function LearningTimeline({privateCollection=false}:{privateCollection?:boolean}={}) {
  const q=useQuery({queryKey:["shared-learning-timeline"],queryFn:()=>studyGet<Timeline>("learning-timeline"),refetchInterval:20000});
  const updates=q.data?.updates??[];
  const days=groupStudyDays(updates,q.data?.daily_resources??[]);
  return <section id="study-achievements" className="achievement-section fg-learning-journal" aria-labelledby="achievements-title">
    <div className="fg-journal-section-head"><span className="eyebrow">A record of the work</span><h2 id="achievements-title">Daily recaps</h2></div>
    <p className="fg-journal-time-note">One recap per study day. Open Session details for individual visits. Active time excludes pauses; days follow each visit’s start date in Central Time.</p>
    {q.isLoading?<Loading label="Loading study updates"/>:null}
    {q.error?<ErrorNotice error={q.error}/>:null}
    {q.data&&!days.length?<div className="fg-journal-empty"><span className="fg-journal-empty-mark" aria-hidden="true">✧</span><h3>Your first session starts here.</h3><p>No study sessions have been recorded in this workspace.</p><p>Your real study updates will appear here with their recorded time and selected diagrams.</p></div>:null}
    {days.length?<ol className="achievement-timeline">{days.map((day,index)=><li key={day.date}>
      <div className="achievement-marker" aria-hidden="true">{String(days.length-index).padStart(2,"0")}</div>
      <article className="achievement-card fg-journal-entry">
        <div className="achievement-date"><time dateTime={day.date}>{new Date(`${day.date}T12:00:00`).toLocaleDateString("en-US",{month:"long",day:"numeric",year:"numeric"})}</time><span className="fg-activity-kind">{!day.records.length?"Materials saved":day.records.length>1||day.resources.slides_saved>0||day.resources.transcripts_saved>0?"Daily recap":activityLabel(day.records[0])}</span></div>
        {day.records.length!==1||day.resources.slides_saved>0||day.resources.transcripts_saved>0?<DailyRecap day={day} privateCollection={privateCollection}/>:<UpdateBody u={day.records[0]}/>}
      </article>
    </li>)}</ol>:null}
  </section>;
}
