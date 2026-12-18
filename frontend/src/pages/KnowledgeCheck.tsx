import {useEffect,useRef,useState} from "react";
import {useMutation,useQuery,useQueryClient} from "@tanstack/react-query";
import {Link,useParams,useSearchParams} from "react-router-dom";
import {ApiError,studyGet,studyPost} from "../api";
import {ErrorNotice,Loading,Panel} from "../components";
import "./knowledge-check.css";

export type QuestionReviewSources={scope_note?:string;videos:{title:string;href:string}[];readings:{title:string;href:string;stableId:string;sourceMember:string;anchor:string;heading:string;endpoint:string}[]};
type Question={review_sources?:QuestionReviewSources;lesson_id?:string;lesson_title?:string;id:string;topic:string;prompt:string;options:string[]};
type Result={correct:number;total:number;percent:number;caveat:string;feedback:{question_id:string;topic:string;correct:boolean;chosen:number;expected:number;explanation:string}[]};
function safeReviewHref(href:string){return /^\/network-plus\/(?:intro|[1-5]\.[1-8])\?/.test(href)&&!href.includes("\\")?href:null;}
function QuestionSources({sources,missed}:{sources?:QuestionReviewSources;missed:boolean}){
 const videos=(sources?.videos??[]).filter(item=>safeReviewHref(item.href)),readings=(sources?.readings??[]).filter(item=>safeReviewHref(item.href));
 if(!videos.length&&!readings.length)return null;
 return <aside className={`check-review-sources${missed?" needs-review":""}`} aria-label="Review question sources"><h4>{missed?"Review this exact concept":"Revisit the explanation"}</h4><p>Open the matched source, then return to this saved result. Your score stays unchanged.</p>{sources?.scope_note?<p className="fine-print">{sources.scope_note}</p>:null}{readings.length?<div><span className="eyebrow">Book excerpts</span><ul>{readings.map((source,i)=><li key={source.href}><Link className="text-link" to={source.href}>Read: {source.title||`Matched passage ${i+1}`} →</Link></li>)}</ul></div>:null}{videos.length?<div><span className="eyebrow">Video lessons</span><ul>{videos.map((source,i)=><li key={source.href}><Link className="text-link" to={source.href}>Watch: {source.title||`Matched video ${i+1}`} →</Link></li>)}</ul></div>:null}{readings[0]?<Link className="button" to={readings[0].href+"&ask=1"}>Ask the tutor about this concept</Link>:null}</aside>;
}
function reviewPath(id:string){return id.startsWith("net-n10-009-")?"/network-plus/practice":"/mastery";}
function lessonReturnPath(id:string){return id.startsWith("net-n10-009-")?`/network-plus/${id.slice("net-n10-009-".length).replaceAll("-",".")}`:`/lessons/${id}`;}
export type CheckAttempt={visit_started?:boolean;mode?:"lesson"|"mixed";id:string;lesson_id:string;title:string;scope:string;status:"active"|"completed";revision:number;answers:Record<string,number>;active_seconds:number;running:boolean;started_at:string;finished_at:string|null;questions:Question[];result?:Result};
type Overview={active:CheckAttempt|null;recent:CheckAttempt[];question_count:number};
const checkPath=(lesson:string)=>`transcript-notebook/lessons/${encodeURIComponent(lesson)}/checks`;
const minutes=(seconds:number)=>`${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,"0")}`;
const localTime=(value:string)=>new Date(value).toLocaleTimeString("en-US",{hour:"numeric",minute:"2-digit",timeZone:"America/Chicago"});

export function KnowledgeCheckEntry({lessonId="net-n10-009-intro"}:{lessonId?:string}) {
  return <div className="knowledge-check-entry"><div><span className="eyebrow">Check your understanding</span><strong>Try an original lesson knowledge check</strong><p>Choose your answers, see explanations, and save the result with a pausable timer.</p></div><Link className="button primary" to={`/lessons/${lessonId}/check`}>Open knowledge check</Link><Link className="button" to={reviewPath(lessonId)}>Mixed review</Link></div>;
}

// Finish an explicit check start that resolves after its page was hidden or left.
export function useCheckStart(create:()=>Promise<CheckAttempt>,onSuccess:(attempt:CheckAttempt)=>void){
 const pending=useRef(false),left=useRef(false),boundary=useRef<string|null>(null);
 useEffect(()=>{left.current=false;const hide=()=>{if(document.hidden&&pending.current)boundary.current="hidden";};const pagehide=()=>{if(pending.current)boundary.current="pagehide";};document.addEventListener("visibilitychange",hide);window.addEventListener("pagehide",pagehide);return()=>{left.current=true;if(pending.current)boundary.current="leave";document.removeEventListener("visibilitychange",hide);window.removeEventListener("pagehide",pagehide);};},[]);
 return useMutation({mutationFn:async()=>{pending.current=true;boundary.current=null;try{const next=await create();const reason=boundary.current??(left.current?"leave":document.hidden?"hidden":null);if(reason&&next.visit_started&&next.status==="active")return {...await studyPost<CheckAttempt>(`transcript-notebook/checks/${next.id}`,{action:"pause",expected_revision:next.revision,end_reason:reason},true),visit_started:false};return next;}finally{pending.current=false;}},onSuccess});
}

export function Attempt({initial,onNewReview,ownInitialVisit=false}:{initial:CheckAttempt;onNewReview?:()=>void;ownInitialVisit?:boolean}) {
  const client=useQueryClient();const [params,setParams]=useSearchParams();
  const query=useQuery({queryKey:["lesson-check",initial.id],queryFn:()=>studyGet<CheckAttempt>(`transcript-notebook/checks/${initial.id}`),initialData:initial,refetchOnWindowFocus:false});
  const attempt=query.data!;
  useEffect(()=>{if(attempt.status==="completed"&&params.get("attempt")!==attempt.id){const next=new URLSearchParams(params);next.set("attempt",attempt.id);setParams(next,{replace:true});}},[attempt.status,attempt.id]);
  const [index,setIndex]=useState(()=>Math.max(0,initial.questions.findIndex(q=>initial.answers[q.id]===undefined)));
  const [tick,setTick]=useState(Date.now());
  const receivedAt=useRef(Date.now());const lastActivity=useRef(Date.now());
  const chain=useRef<Promise<unknown>>(Promise.resolve());
  const owned=useRef(ownInitialVisit&&initial.status==="active"),visitBaseline=useRef(initial.active_seconds),ending=useRef(false),resuming=useRef(false),resumeBoundary=useRef<string|null>(null);
  function apply(action:string,extra:Record<string,unknown>={},keepalive=false):Promise<CheckAttempt> {
    const run=async()=>{
      const current=client.getQueryData<CheckAttempt>(["lesson-check",initial.id])!;
      if(current.status!=="active")return current;
      const next=await studyPost<CheckAttempt>(`transcript-notebook/checks/${initial.id}`,{action,expected_revision:current.revision,...extra},keepalive);
      receivedAt.current=Date.now();client.setQueryData(["lesson-check",initial.id],next);
      return next;
    };
    const next=chain.current.catch(()=>undefined).then(run);chain.current=next;return next;
  }
  useEffect(()=>{receivedAt.current=Date.now();},[attempt.revision]);
  function pauseVisit(reason:string,keepalive=false){if(resuming.current){resumeBoundary.current=reason;return Promise.resolve(attempt);}if(!owned.current&&!ending.current)return Promise.resolve(attempt);owned.current=false;ending.current=true;setTick(Date.now());return apply("pause",{end_reason:reason},keepalive).then(next=>{ending.current=false;return next;});}
  const pauseRef=useRef(pauseVisit);pauseRef.current=pauseVisit;
  const save=useMutation({mutationFn:async({action,extra}:{action:string;extra?:Record<string,unknown>})=>{
    if(action==="pause")return pauseVisit("pause");
    if(action==="resume"){
      resuming.current=true;resumeBoundary.current=null;try{
      const previous=client.getQueryData<CheckAttempt>(["lesson-check",initial.id])!;
      if(previous.running||ending.current)await apply("pause",{end_reason:"return_recovery"});
      visitBaseline.current=client.getQueryData<CheckAttempt>(["lesson-check",initial.id])!.active_seconds;
      const next=await apply("resume");owned.current=true;ending.current=false;lastActivity.current=Date.now();resuming.current=false;const boundary=resumeBoundary.current;if(boundary||document.hidden)return pauseVisit(boundary??"hidden",true);return next;
      }finally{resuming.current=false;}
    }
    if(!owned.current)throw new Error("Start a new check visit before answering.");
    return apply(action,extra);
  },onSuccess:data=>{
    if(data.status==="completed"){
      for(const key of [["lesson-review-bank"],["transcript-notebook"],["shared-learning-timeline"],["study-dashboard"],["study-goal"],["timeline"]])void client.invalidateQueries({queryKey:key});
    }
  }});
  useEffect(()=>{
    const timer=window.setInterval(()=>setTick(Date.now()),1000);return()=>window.clearInterval(timer);
  },[]);
  useEffect(()=>{
    if(attempt.status!=="active")return;
    const activity=()=>{lastActivity.current=Date.now();};
    const pause=()=>{void pauseRef.current("leave",true).catch(()=>undefined);};
    const visibility=()=>{if(document.visibilityState!=="visible")void pauseRef.current("hidden",true).catch(()=>undefined);};
    for(const e of ["pointerdown","keydown","scroll"])window.addEventListener(e,activity,{passive:true});
    document.addEventListener("visibilitychange",visibility);window.addEventListener("pagehide",pause);
    return()=>{for(const e of ["pointerdown","keydown","scroll"])window.removeEventListener(e,activity);document.removeEventListener("visibilitychange",visibility);window.removeEventListener("pagehide",pause);pause();};
  },[initial.id,attempt.status]);
  useEffect(()=>{
    if(!owned.current||!attempt.running||attempt.status!=="active")return;
    const interval=window.setInterval(()=>{
      if(save.isPending)return;
      const inactive=document.visibilityState!=="visible"||Date.now()-lastActivity.current>=300000;
      if(inactive)void pauseRef.current("pause",true).catch(()=>undefined);else save.mutate({action:"heartbeat"});
    },20000);
    return()=>window.clearInterval(interval);
  },[attempt.running,attempt.status,save.isPending]);
  const running=owned.current&&attempt.running&&!ending.current;
  const elapsed=Math.max(0,attempt.active_seconds-visitBaseline.current)+(running?Math.min(40,Math.max(0,Math.floor((tick-receivedAt.current)/1000))):0);
  const answered=Object.keys(attempt.answers).length;
  const question=attempt.questions[index];
  if(attempt.status==="completed")return <div className="knowledge-check">
    <Panel eyebrow="Saved knowledge-check result" title={`${attempt.result!.correct} / ${attempt.result!.total} correct`}>
      <div className="check-result-metrics"><div><span>Active assessment time</span><strong>{minutes(attempt.active_seconds)}</strong></div><div><span>Started · Central</span><strong>{localTime(attempt.started_at)}</strong></div><div><span>Finished · Central</span><strong>{localTime(attempt.finished_at!)}</strong></div></div>
      {onNewReview?<button className="button primary" onClick={onNewReview}>Start another mixed review</button>:<Link className="button" to={reviewPath(attempt.lesson_id)}>Try a random mixed review</Link>}<p>{attempt.result!.caveat}</p><p>Your result and active time are saved in learning history and your shared Journey. Answers and detailed explanations stay private.</p>
      {attempt.mode!=="mixed"?<Link className="button" to={lessonReturnPath(attempt.lesson_id)}>{attempt.lesson_id.startsWith("net-n10-009-")?"Return to your Network+ topic":"Return to the illustrated lesson"}</Link>:null}
    </Panel>
    <Panel eyebrow="Feedback" title="Review your reasoning">
      {attempt.result!.feedback.map(f=>{const q=attempt.questions.find(q=>q.id===f.question_id)!;return <article className={`check-feedback${f.correct?"":" check-feedback-missed"}`} key={f.question_id}><span className="degree-chip">{f.correct?"Correct":"Review this concept"}</span><h3>{q.prompt}</h3>{q.lesson_title?<p className="fine-print">From: {q.lesson_title}</p>:null}<p>Your answer: {q.options[f.chosen]}</p>{!f.correct?<p>Expected answer: {q.options[f.expected]}</p>:null}<p>{f.explanation}</p><QuestionSources sources={q.review_sources} missed={!f.correct}/></article>;})}
    </Panel>
  </div>;
  return <div className="knowledge-check">
    <section className="check-timer" aria-label="Assessment timer"><div><span>{running?"This check visit":"Check visit ended"}</span><strong role="timer">{minutes(elapsed)}</strong></div><p>{answered} of {attempt.questions.length} answered · {minutes(attempt.active_seconds)} total saved across check visits.</p><button className="button" disabled={save.isPending} onClick={()=>save.mutate({action:running?"pause":"resume"})}>{running?"Pause timer":"Start a new check visit"}</button></section>
    {save.error?<><ErrorNotice error={save.error}/>{save.error instanceof ApiError&&save.error.status===409?<button className="button" onClick={()=>void query.refetch()}>Reload saved check</button>:null}</>:null}
    <Panel eyebrow={`Question ${index+1} of ${attempt.questions.length} · ${question.topic}`} title={question.prompt}>
      <>{question.lesson_title?<p className="fine-print">From: <Link to={`/lessons/${question.lesson_id}`}>{question.lesson_title}</Link></p>:null}</><fieldset className="check-choices" disabled={save.isPending||!running}><legend className="sr-only">Choose one answer</legend>{question.options.map((option,choice)=><label key={choice} className={attempt.answers[question.id]===choice?"chosen":""}><input type="radio" name={question.id} checked={attempt.answers[question.id]===choice} onChange={()=>save.mutate({action:"answer",extra:{question_id:question.id,choice}})}/><span>{option}</span></label>)}</fieldset>
      <p className="fine-print" role="status">{save.isPending?"Saving…":"Answers save as you choose. Explanations appear after you finish."}</p>
      <div className="check-navigation"><button className="button" disabled={index===0||save.isPending} onClick={()=>setIndex(i=>i-1)}>Previous</button>{index<attempt.questions.length-1?<button className="button primary" disabled={save.isPending||attempt.answers[question.id]===undefined} onClick={()=>setIndex(i=>i+1)}>Next question</button>:<button className="button primary" disabled={save.isPending||!running||answered!==attempt.questions.length} onClick={()=>save.mutate({action:"submit"})}>Finish check and log time</button>}</div>
    </Panel>
    <p className="fine-print">Pausing, leaving or hiding this tab ends the current Journal visit. Returning starts a new visit with your saved answers. The timer also stops after five minutes without interaction. If the connection drops, counting is bounded until you reconnect. Finishing publishes your score and timing to Edgar’s Journey; your answers remain private.</p>
    <Link className="text-link" to={lessonReturnPath(attempt.lesson_id)} onClick={()=>void pauseRef.current("leave",true).catch(()=>undefined)}>Save and return to the topic</Link>
  </div>;
}

export function KnowledgeCheck() {
  const {lessonId=""}=useParams();const [params]=useSearchParams();const requestedAttempt=params.get("attempt");const [selected,setSelected]=useState<CheckAttempt|null>(null);
  const overview=useQuery({queryKey:["lesson-check-overview",lessonId],queryFn:()=>studyGet<Overview>(checkPath(lessonId))});
  const saved=useQuery({queryKey:["saved-lesson-check",requestedAttempt],queryFn:()=>studyGet<CheckAttempt>(`transcript-notebook/checks/${encodeURIComponent(requestedAttempt!)}`),enabled:Boolean(requestedAttempt&&/^[a-f0-9]+$/.test(requestedAttempt)),refetchOnWindowFocus:false});
  const start=useCheckStart(()=>studyPost<CheckAttempt>(checkPath(lessonId),{}),setSelected);
  if(requestedAttempt){
    if(!/^[a-f0-9]+$/.test(requestedAttempt))return <p role="alert">This saved result link is invalid.</p>;
    if(saved.isLoading)return <Loading label="Opening your saved result"/>;
    if(saved.error)return <ErrorNotice error={saved.error}/>;
    if(!saved.data||saved.data.status!=="completed")return <p role="alert">This saved result is not complete. Return to your active check to finish it.</p>;
    return <><div className="page-title"><span className="eyebrow">Saved lesson assessment</span><h1>{saved.data.title}</h1><p>Your original answers, score and assessment time.</p></div><Attempt key={saved.data.id} initial={saved.data}/></>;
  }
  if(overview.isLoading)return <Loading label="Preparing the lesson check"/>;
  if(overview.error)return <ErrorNotice error={overview.error}/>;
  const current=selected??overview.data?.active;
  return <><div className="page-title"><span className="eyebrow">Lesson assessment</span><h1>{current?.title??"Check your understanding"}</h1><p>Original review questions based on your saved lesson. Keep completion, time, and demonstrated answers separate.</p></div>
    {current?<Attempt key={current.id} initial={current} ownInitialVisit={selected?.visit_started===true}/>:<Panel eyebrow={`${overview.data!.question_count} original questions`} title="Ready when you are">
      <p>Choose an answer for each question. Your answers save as you go. When you finish, see a scored result and explanations for the concepts to review.</p><p>The pausable timer begins only when you select Start. Your score and active time appear in the shared Journey after you finish; detailed answers stay private.</p>
      <Link className="button" to={reviewPath(lessonId)}>Random questions from your lessons</Link><button className="button primary" disabled={start.isPending} onClick={()=>start.mutate()}>Start knowledge check</button>{start.error?<ErrorNotice error={start.error}/>:null}
      {overview.data!.recent.map(c=><p key={c.id}><button className="button" onClick={()=>setSelected(c)}>Review saved result: {c.result?.correct}/{c.result?.total}</button></p>)}
    </Panel>}
  </>;
}
