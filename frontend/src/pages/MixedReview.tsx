import {useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {Link,useSearchParams} from "react-router-dom";
import {studyGet,studyPost} from "../api";
import {ErrorNotice,Loading,Panel} from "../components";
import {Attempt,useCheckStart,type CheckAttempt} from "./KnowledgeCheck";

type Bank={question_count:number;lessons:{id:string;title:string;certification:string;question_count:number}[];certifications:string[];active:CheckAttempt|null;recent:CheckAttempt[]};
export function MixedReview({title="Mixed review",fixedCertification}:{title?:string;fixedCertification?:string}={}) {
 const [params,setParams]=useSearchParams();const requestedAttempt=params.get("attempt");
 const saved=useQuery({queryKey:["saved-lesson-check",requestedAttempt],queryFn:()=>studyGet<CheckAttempt>(`transcript-notebook/checks/${encodeURIComponent(requestedAttempt!)}`),enabled:Boolean(requestedAttempt&&/^[a-f0-9]+$/.test(requestedAttempt)),refetchOnWindowFocus:false});
 const bank=useQuery({queryKey:["lesson-review-bank",...(fixedCertification?[fixedCertification]:[])],queryFn:()=>studyGet<Bank>("transcript-notebook/review-bank"+(fixedCertification?`?certification=${encodeURIComponent(fixedCertification)}`:""))});
 const [selected,setSelected]=useState<CheckAttempt|null>(null);
 const [count,setCount]=useState(5);const [cert,setCert]=useState("");const [lesson,setLesson]=useState("");
 const start=useCheckStart(()=>studyPost<CheckAttempt>("transcript-notebook/review-bank/checks",{count,lesson_id:lesson||null,certification:fixedCertification||cert||null}),setSelected);
 function newReview(){setSelected(null);setParams({});void bank.refetch();}
 if(requestedAttempt){
  if(!/^[a-f0-9]+$/.test(requestedAttempt))return <p role="alert">This saved result link is invalid.</p>;
  if(saved.isLoading)return <Loading label="Opening your saved mixed review"/>;
  if(saved.error)return <ErrorNotice error={saved.error}/>;
  if(!saved.data||saved.data.status!=="completed")return <p role="alert">This saved review is not complete. Return to your active check to finish it.</p>;
  return <><div className="page-title"><span className="eyebrow">Saved mixed review</span><h1>{saved.data.title}</h1><p>Your original answers, score and assessment time.</p></div><Attempt key={saved.data.id} initial={saved.data} onNewReview={newReview}/></>;
 }
 if(bank.isLoading)return <Loading label="Loading your question bank"/>;
 if(bank.error)return <ErrorNotice error={bank.error}/>;
 const data=bank.data!;const current=selected??data.active;
 const lessons=data.lessons.filter(l=>fixedCertification||!cert||l.certification===cert);
 const available=lessons.filter(l=>!lesson||l.id===lesson).reduce((n,l)=>n+l.question_count,0);
 return <><div className="page-title"><span className="eyebrow">Your growing question bank</span><h1>{title}</h1><p>Revisit what you have studied, one random question at a time.</p></div>
 {current?.mode==="mixed"?<Attempt key={current.id} initial={current} onNewReview={newReview} ownInitialVisit={selected?.visit_started===true}/>:current?.status==="active"?<Panel title="Finish your current lesson check"><p>Your saved answers and timer are ready to resume.</p><Link className="button primary" to={`/lessons/${current.lesson_id}/check`}>Resume lesson check</Link></Panel>:<>
 <Panel eyebrow={`${data.question_count} questions · ${data.lessons.length} saved lessons`} title="A little practice from across your lessons">
 <p>New reviewed lesson questions join this database as lessons are added. Each review draws without repeats within that attempt and shuffles the answer choices.</p>
 <div className="review-filters">{fixedCertification?<p>Certification: {fixedCertification}</p>:<label>Certification<select value={cert} onChange={e=>{setCert(e.target.value);setLesson("");}}><option value="">All certifications</option>{data.certifications.map(c=><option key={c}>{c}</option>)}</select></label>}
 <label>Lesson<select value={lesson} onChange={e=>setLesson(e.target.value)}><option value="">All saved lessons</option>{lessons.map(l=><option value={l.id} key={l.id}>{l.title} ({l.question_count})</option>)}</select></label>
 <label>Questions per review<select value={count} onChange={e=>setCount(Number(e.target.value))}>{[3,5,10,20].map(n=><option key={n} value={n}>{n} questions</option>)}</select></label></div>
 <p>{Math.min(count,available)} random questions from {available} available. Your timer starts only when you select Start.</p>
 <p>Finishing saves your score and active time to your shared Journey. Detailed answers and feedback stay private. This is original lesson practice, separate from official exam readiness.</p>
 <button className="button primary" disabled={!available||start.isPending} onClick={()=>start.mutate()}>Start mixed review</button>{start.error?<ErrorNotice error={start.error}/>:null}
 </Panel>
 {data.recent.length?<Panel title="Previous mixed reviews">{data.recent.map(c=><p key={c.id}><button className="button" onClick={()=>setSelected(c)}>Review {c.result?.correct}/{c.result?.total} · {new Date(c.finished_at!).toLocaleDateString("en-US",{timeZone:"America/Chicago"})}</button></p>)}</Panel>:null}
 </>}
 <Link className="text-link" to={fixedCertification==="N10-009"?"/lessons?certification=N10-009":"/lessons"}>Back to the lesson notebook</Link>
 </>;
}
