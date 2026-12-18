import {KnowledgeCheckEntry} from "./KnowledgeCheck";
import {Fragment, useRef, useState} from "react";
import {useMutation, useQuery, useQueryClient} from "@tanstack/react-query";
import {Link, useParams} from "react-router-dom";
import {studyGet, studyPost} from "../api";
import {ErrorNotice, Loading, Metric, Panel} from "../components";
import "./transcript-notebook.css";

type LessonSummary = {id: string; title: string; certification: string; domain: string; learning_status: string};
type StudyEvent = {reported_time?:{start_local:string;end_local:string;active_seconds:number;approximate:boolean}|null;id: string; event_date: string; start_observed: string; end_observed: string; observed_span_seconds: number; active_duration_seconds: number | null; notes: string};
export type NotebookOverview = {check_count?:number; latest_check?:{id:string;lesson_id:string;result_json:string;active_seconds:number;finished_at:string}|null;lessons: LessonSummary[]; events: StudyEvent[]; asset_count: number; completed_count?: number; attachments?: {id:string;filename:string;role:string}[]; attempt_count: number; understanding: string; next_action: string | null; study_plan: {start_date: string; hours_per_week: number; days: string} | null};
type Asset = {id: string; title: string; alt_text: string; start_char: number; end_char: number; anchor_quote: string; captured_local: string; timezone: string; crop_url: string; original_url: string};
type Prompt = {id: string; prompt: string; answer_guidance?: string; attempts: {id: number; answer: string; created_at: string}[]};
type Lesson = LessonSummary & {latest_check?:NotebookOverview["latest_check"];transcript: string; summary: string; transcript_sha256: string; objectives: {id: string; title: string}[]; clarifications: {topic: string; note: string; source?: string}[]; media: Asset[]; prompts: Prompt[]};

const overviewPath=(certification?:string)=>"transcript-notebook"+(certification?`?certification=${encodeURIComponent(certification)}`:"");
const overviewKey=(certification?:string)=>["transcript-notebook",...(certification?[certification]:[])];

export function NotebookEntry({certification}:{certification?:string}={}) {
  const q = useQuery({queryKey: overviewKey(certification), queryFn:()=>studyGet<NotebookOverview>(overviewPath(certification))});
  if (q.isLoading) return <Loading label="Opening saved lessons" />;
  if (q.error) return <ErrorNotice error={q.error} />;
  if (!q.data?.lessons.length) return null;
  const data = q.data;
  const cloud=certification==="CLF-C02"||data.lessons.every(l=>l.certification.includes("CLF-C02"));
  const reviewLesson=data.lessons.find(l=>!l.learning_status.startsWith("completed_"))??data.lessons.at(-1)!;
  const latestResult=data.latest_check?JSON.parse(data.latest_check.result_json) as {correct:number;total:number}:null;
  return <Panel eyebrow="Private lesson notebook" title="Your saved lessons and reviews">
    <p className="large-copy">{data.completed_count ?? 0} lessons completed · {data.check_count ? `${data.check_count} knowledge check${data.check_count===1?"":"s"} saved${latestResult?` · Latest ${latestResult.correct}/${latestResult.total}`:""}` : "Understanding unassessed"}</p>
    <p>{data.asset_count} linked diagrams and original captures. {data.attempt_count} retrieval answers saved.</p>
    <p><strong>Next:</strong> {data.next_action ?? (cloud?"Continue your AWS Skill Builder course":"Begin your Network+ course")}</p>
    <p>Study plan: {data.study_plan?.hours_per_week} hours/week, {data.study_plan?.days}. Resume after missed days.</p>
    <KnowledgeCheckEntry lessonId={cloud?reviewLesson.id:data.lessons.find(l=>l.id==="net-n10-009-intro")?.id??data.lessons[0].id}/>
    <div className="notebook-actions"><Link className="button primary" to={cloud?`/lessons/${reviewLesson.id}`:"/network-plus"}>{cloud?"Review your saved Cloud lesson":"Open your Network+ course"}</Link><Link className="text-link" to="/lessons">Open lessons and learning log</Link></div>
  </Panel>;
}

function ActivityLog({events}: {events: StudyEvent[]}) {
  return <Panel eyebrow="Learning log" title="Completed work and its evidence">
    {events.map(e => <article key={e.id} className="notebook-event">
      <h3>{e.event_date} · Study evidence</h3>
      <p>{e.notes||"Saved study observations. Completion and understanding are recorded separately."}</p>
      <p>Captures: <strong>{e.start_observed.slice(11)}–{e.end_observed.slice(11)} Central</strong> · Observed span: {Math.floor(e.observed_span_seconds / 60)}m {e.observed_span_seconds % 60}s.</p>
      {e.reported_time?<p><strong>Study time: about {Math.round(e.reported_time.active_seconds/60)} minutes</strong> · {e.reported_time.start_local.slice(11,16)}–{e.reported_time.end_local.slice(11,16)} Central. You reported continuous study; the duration is saved in learning history.</p>:<p><strong>Active study duration: unknown.</strong> This span is not added to banked study minutes.</p>}
      <p className="fine-print">Capture times come from local screenshot filenames in America/Chicago. The exact completion instant is unknown. Understanding is unassessed.</p>
    </article>)}
  </Panel>;
}

function ReviewPrompt({prompt, lessonId}: {prompt: Prompt; lessonId: string}) {
  const [answer, setAnswer] = useState("");
  const requestId = useRef<string | null>(null);
  const client = useQueryClient();
  const save = useMutation({mutationFn: () => {
    requestId.current ??= crypto.randomUUID();
    return studyPost<{answer_guidance: string}>(`transcript-notebook/prompts/${prompt.id}/attempts`, {answer, request_id: requestId.current});
  }, onSuccess: () => {
    void client.invalidateQueries({queryKey: ["transcript-lesson", lessonId]});
    void client.invalidateQueries({queryKey: ["transcript-notebook"]});
    requestId.current = null;
  }});
  return <article className="notebook-question">
    <h3>{prompt.prompt}</h3>
    <form onSubmit={e => {e.preventDefault(); save.mutate();}}>
      <label>Your explanation<textarea rows={4} maxLength={20000} value={answer} onChange={e => {setAnswer(e.target.value); requestId.current = null; save.reset();}} /></label>
      <button className="button" disabled={!answer.trim() || save.isPending} type="submit">{save.isPending ? "Saving answer…" : "Save answer and compare"}</button>
    </form>
    {save.error ? <ErrorNotice error={save.error} /> : null}
    {save.isSuccess ? <p role="status">Answer saved. Understanding still needs review.</p> : null}
    {(save.data?.answer_guidance ?? prompt.answer_guidance) ? <details><summary>Compare with answer guidance</summary><p>{save.data?.answer_guidance ?? prompt.answer_guidance}</p></details> : <p className="fine-print">Try the question first; guidance becomes available after you save an answer.</p>}
    {prompt.attempts.length ? <details><summary>Your saved answers ({prompt.attempts.length})</summary>{prompt.attempts.map(a => <div key={a.id}><time>{new Date(a.created_at).toLocaleString("en-US", {timeZone: "America/Chicago"})} Central</time><p className="notebook-source">{a.answer}</p></div>)}</details> : null}
  </article>;
}

export function transcriptSegments(text: string, media: Asset[]) {
  const chars = Array.from(text);
  let cursor = 0;
  const chunks = [...media].sort((a,b) => a.end_char - b.end_char).map(asset => {
    const part = {text: chars.slice(cursor,asset.end_char).join(""), asset};
    cursor = Math.max(cursor,asset.end_char);
    return part;
  });
  return {chunks, tail: chars.slice(cursor).join("")};
}

function LessonReader({id}: {id: string}) {
  const [view,setView]=useState<"overview"|"transcript"|"practice">("overview");
  const q = useQuery({queryKey: ["transcript-lesson", id], queryFn: () => studyGet<Lesson>(`transcript-notebook/lessons/${encodeURIComponent(id)}`)});
  if (q.isLoading) return <Loading label="Loading illustrated transcript" />;
  if (q.error) return <ErrorNotice error={q.error} />;
  const lesson = q.data!;
  const checkResult=lesson.latest_check?JSON.parse(lesson.latest_check.result_json) as {correct:number;total:number}:null;
  const segments = transcriptSegments(lesson.transcript,lesson.media);
  return <>
    <Panel eyebrow={`${lesson.certification} · ${lesson.domain}`} title={lesson.title}>
      <p><strong>{lesson.learning_status.startsWith("completed_") ? "Completed" : "Saved for study"} · {checkResult?`Knowledge check ${checkResult.correct}/${checkResult.total}`:"Understanding unassessed"}</strong></p>
      <p>{lesson.summary}</p>
      <details><summary>Course objectives mentioned</summary><ul>{lesson.objectives.map(o => <li key={o.id}>{o.id}: {o.title}</li>)}</ul><p>Overview coverage is not demonstrated mastery.</p></details>
    </Panel>
    <KnowledgeCheckEntry lessonId={lesson.id}/>
    <nav className="notebook-tabs" aria-label="Lesson views">{(["overview","transcript","practice"] as const).map(tab=><button key={tab} className={view===tab?"selected":""} aria-pressed={view===tab} onClick={()=>setView(tab)}>{tab==="transcript"?"Illustrated transcript":tab==="practice"?"Practice":"Overview"}</button>)}</nav>
    <div hidden={view!=="overview"}>
    {lesson.clarifications.length ? <Panel eyebrow="Study notes" title="Clarifications to keep beside the source">
      <p>The original transcript and slide wording are preserved below.</p>
      <dl>{lesson.clarifications.map(c => <Fragment key={c.topic}><dt><strong>{c.topic}</strong></dt><dd>{c.note}{c.source?.startsWith("https://") ? <> <a href={c.source} target="_blank" rel="noreferrer">Reference</a></> : null}</dd></Fragment>)}</dl>

    </Panel> : null}
    </div><div hidden={view!=="transcript"}>
    <Panel eyebrow="Original source + associated captures" title="Illustrated transcript">
      <nav aria-label="Lesson diagrams" className="notebook-diagram-index">{lesson.media.map(a => <a key={a.id} href={`#${a.id}`}>{a.title}</a>)}</nav>
      {segments.chunks.map(({text,asset}) => <Fragment key={asset.id}>
        <p className="notebook-source">{text}</p>
        <figure id={asset.id} className="notebook-figure">
          <a href={asset.crop_url} target="_blank" rel="noreferrer" aria-label={`Enlarge ${asset.title}`}><img src={asset.crop_url} alt={asset.alt_text} loading="lazy" /></a>
          <figcaption><strong>{asset.title}</strong><p>Associated passage: “{asset.anchor_quote}”</p><p>{asset.captured_local.replace("T"," ")} Central · <a href={asset.original_url} target="_blank" rel="noreferrer">Open original capture</a></p></figcaption>
        </figure>
      </Fragment>)}
      {segments.tail ? <p className="notebook-source">{segments.tail}</p> : null}
      <p className="fine-print">Images are linked by exact transcript text. Capture time is separate from video position and study duration. The infrastructure map reflects the source lesson.</p>
    </Panel>
    </div><div hidden={view!=="practice"}>
    <Panel eyebrow="Retrieval practice" title="Explain it in your own words">
      <p>Save a short answer before comparing with guidance. Answers are preserved for review; this does not award mastery.</p>
      {lesson.prompts.map(p => <ReviewPrompt key={`${lesson.id}-${p.id}`} prompt={p} lessonId={lesson.id} />)}
    </Panel></div>
  </>;
}

export function TranscriptNotebook({certification}:{certification?:string}={}) {
  const {lessonId} = useParams();
  const [search, setSearch] = useState("");
  const all = useQuery({queryKey: overviewKey(certification), queryFn:()=>studyGet<NotebookOverview>(overviewPath(certification))});
  const results = useQuery({queryKey: ["transcript-search",search,certification], queryFn: () => studyGet<NotebookOverview>(`${overviewPath(certification)}${certification?"&":"?"}q=${encodeURIComponent(search)}`)});
  return <div className="transcript-notebook">
    <div className="page-title"><span className="eyebrow">Library / Lesson notebook</span><h1>{certification==="CLF-C02"?"Cloud Practitioner notebook":certification==="N10-009"?"Network+ lesson notebook":"Your lesson notebook"}</h1><p>Your source transcripts, linked diagrams, and learning evidence. Return to the next useful step.</p></div>
    <NotebookEntry certification={certification}/>
    {all.data ? <div className="metric-grid compact"><Metric value={all.data.completed_count??0} label="Lessons completed"/><Metric value={all.data.lessons.length} label="Lessons available"/><Metric value={all.data.asset_count} label="Linked diagrams"/><Metric value={all.data.latest_check?`${JSON.parse(all.data.latest_check.result_json).correct}/${JSON.parse(all.data.latest_check.result_json).total}`:"Unassessed"} label="Latest knowledge check"/></div> : null}
    <Panel eyebrow="Saved lessons" title="Find and revisit a lesson">
      <label>Search lesson text<input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder={certification==="CLF-C02"?"Scaling, availability, disaster recovery…":"OSI model, subnetting, routing…"} /></label>
      {results.isLoading ? <Loading label="Searching lessons"/> : null}
      {results.error ? <ErrorNotice error={results.error}/> : null}
      <div className="notebook-lesson-list">{results.data?.lessons.map(l => <Link className={l.id === lessonId ? "selected" : ""} key={l.id} to={`/lessons/${l.id}`}>{l.title}<span>{l.learning_status.startsWith("completed_")?"Completed":"Saved for study"} · understanding unassessed</span></Link>)}</div>
      {results.data && !results.data.lessons.length ? <p>No matching lessons.</p> : null}
    </Panel>
    {lessonId ? <LessonReader key={lessonId} id={lessonId}/> : <p>Choose a lesson above to read it with its diagrams and practice questions.</p>}
    {all.data ? <ActivityLog events={all.data.events}/> : null}
    {all.data?.attachments?.length ? <details className="notebook-source-files"><summary>Preserved source files and supporting captures</summary><ul>{all.data.attachments.map(a=><li key={a.id}><a href={`/api/v2/study/transcript-notebook/attachments/${a.id}`} target="_blank" rel="noreferrer">{a.filename}</a><p>{a.role}</p></li>)}</ul></details> : null}
  </div>;
}
