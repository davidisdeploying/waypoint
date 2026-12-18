import {useState,type FormEvent} from "react";
import {useQuery} from "@tanstack/react-query";
import {Link} from "react-router-dom";
import {getWaypointState,queries,studyGet} from "../api";
import {ErrorNotice,Loading,Metric,Panel} from "../components";
import {BookReader,type ReaderBook} from "../BookReader";
import {MixedReview} from "./MixedReview";
import "./network-workspace.css";

const BOOK="network-n10-009-exam-cram-8e";
type Course={course:{title:string;videoCount:number;videoSeconds:number;unitCount:number;units:{id:string;title:string;questionCount:number}[]};progress:{state:{cursor:string;completed:string[]}};session:{unit_id:string;active_seconds:number;running:boolean}|null};
type Activity={watch:{watchSeconds:number;uniqueContentSeconds:number};study:{studySeconds:number;byDay?:Record<string,number>}};
export function recordedTime(value:number){const s=Math.max(0,Math.floor(value));return `${Math.floor(s/60)}:${String(s%60).padStart(2,"0")}`;}

export function NetworkHome(){
 const course=useQuery({queryKey:["network-personal-course"],queryFn:()=>studyGet<Course>("network-course"),staleTime:0,refetchInterval:15000});
 const activity=useQuery({queryKey:["network-activity-summary"],queryFn:()=>studyGet<Activity>("network-course/watch-summary"),staleTime:0,refetchInterval:15000});
 const milestone=useQuery({queryKey:["waypoint-state"],queryFn:getWaypointState});
 if(course.isLoading||activity.isLoading)return <Loading label="Opening your Network+ workspace"/>;
 if(course.error||activity.error)return <ErrorNotice error={course.error??activity.error}/>;
 if(!course.data||!activity.data)return null;
 const data=course.data,c=data.course,p=data.progress.state;const next=c.units.find(u=>u.id===p.cursor&&!p.completed.includes(u.id))??c.units.find(u=>!p.completed.includes(u.id))??c.units[0];
 const questions=c.units.reduce((n,u)=>n+u.questionCount,0);const degree=milestone.data?.state.degreePlan;
 return <div className="network-workspace fg-frontispiece">
  <header className="fg-book-top"><span className="eyebrow">A personal field guide</span><span>Network+ · N10-009</span></header>
  <div className="fg-frontispiece-spread"><section className="fg-frontispiece-chapter">
    <span className="eyebrow">Contents / Your next chapter</span><h1>A network,<br/><em>understood.</em></h1>
    <p className="fg-opening">Follow each video into its matching book passages, then check what you understand. One connected lesson at a time.</p>
    <article className="fg-next-chapter"><span className="eyebrow">{p.completed.length===c.unitCount?"Return to your field guide":"Begin where you are"}</span><h2>{next?.title??"Open your course map"}</h2><p>Watch the explanation, read the matching excerpt, then answer a fuller knowledge check.</p><Link className="button primary" to={next?`/network-plus/${encodeURIComponent(next.id)}`:"/network-plus"}>{p.completed.length||data.session?"Continue your course":"Begin your course"} →</Link></article>
    <div className="fg-reading-links"><Link to="/network-plus">Browse the course contents →</Link><Link to="/library">Open the companion book →</Link></div>
  </section><aside className="fg-margin-notes"><span className="eyebrow">In the margins</span><h2>A record of<br/>the real work.</h2><p>Prepared material is a place to begin. It becomes completed work when you study and record it.</p><progress aria-label="Network+ topic completion" max={c.unitCount} value={p.completed.length}/><strong>{p.completed.length} of {c.unitCount} topics completed</strong><dl className="fg-source-counts"><div><dt>{c.videoCount}</dt><dd>Professor Messer videos</dd></div><div><dt>{c.unitCount}</dt><dd>paired topics available</dd></div><div><dt>{questions}</dt><dd>original practice questions</dd></div></dl><Link className="text-link" to="/mastery">Recall what you know →</Link></aside></div>
  <section className="fg-learning-record" aria-label="Your learning record"><span className="eyebrow">The work so far</span><div className="metric-grid network-workspace-metrics"><Metric value={`${p.completed.length} / ${c.unitCount}`} label="Topics completed" detail={`${c.unitCount} topics available`}/><Metric value={recordedTime(activity.data.study.studySeconds)} label="Recorded study time" detail="Study, video and checks · overlaps counted once"/><Metric value={recordedTime(activity.data.watch.watchSeconds)} label="Active video time" detail="Playback time, separate from video length"/><Metric value={questions} label="Practice questions available" detail="Original review questions · not exam readiness"/></div></section>
  <footer className="fg-frontispiece-foot"><p>Play a video to record playback. Use the study timer for focused reading and practice. Time, completion and check results stay separate.</p>{degree?<Link to="/journey">Official degree credit: {degree.awardedCu??0} of {degree.totalCu} CU →</Link>:<Link to="/journey">Open your degree journey →</Link>}</footer>
 </div>;
}

export function NetworkPractice(){return <div className="fg-recall"><MixedReview title="Network+ practice"/></div>;}

export function NetworkLibrary(){
 const [draft,setDraft]=useState(""),[query,setQuery]=useState(""),[reading,setReading]=useState<string|null>(null);
 const books=useQuery({queryKey:["books"],queryFn:queries.books});
 const search=useQuery({queryKey:["network-book-search",query],queryFn:()=>queries.search(query,BOOK),enabled:Boolean(query)});
 const book=books.data?.books.find(b=>b.slug===BOOK) as (ReaderBook&{section_count?:number;total_words?:number})|undefined;
 function submit(e:FormEvent){e.preventDefault();setQuery(draft.trim());}
 if(books.isLoading)return <Loading label="Opening your Network+ library"/>;
 if(books.error)return <ErrorNotice error={books.error}/>;
 return <div className="network-workspace fg-library"><div className="page-title"><span className="eyebrow">The companion volume / Network+</span><h1>The book beside<br/>the lesson.</h1><p>Read the original Exam Cram and find the ideas you want to revisit.</p></div>
 {book?<Panel eyebrow="CompTIA Network+ · N10-009" title={book.title}><p>{book.creator}</p><p>{book.section_count??book.reader_sections?.length??0} saved sections{book.total_words?` · ${book.total_words.toLocaleString()} words`:""}</p><div className="action-row"><button className="button primary" disabled={!book.original_epub_linked||!book.reader_sections?.length} onClick={()=>setReading("")}>Read original EPUB</button><Link className="text-link" to="/network-plus">Open paired study →</Link></div><p className="fine-print">To record focused reading time, open the paired chapter from Read and use its study timer.</p></Panel>:<Panel title="Your Network+ book is unavailable"><p>Your course videos and saved transcripts remain in Read.</p><Link to="/network-plus">Open your course</Link></Panel>}
 <Panel eyebrow="Find a topic" title="Search your Network+ book"><form className="network-book-search" onSubmit={submit}><label>Search book text<input type="search" value={draft} onChange={e=>setDraft(e.target.value)} placeholder="OSI model, subnetting, routing…" required/></label><button className="button primary" type="submit">Search</button></form>{search.isFetching?<Loading label="Searching your book"/>:null}{search.error?<ErrorNotice error={search.error}/>:null}{search.data?<div className="network-search-results">{search.data.results.filter(s=>s.book_slug===BOOK).map(s=><article key={s.stable_id}><h3>{s.title}</h3><p>{s.snippet.replace(/\[|\]/g,"")}</p><button className="text-button" disabled={!book} onClick={()=>setReading(s.stable_id)}>Read this section →</button></article>)}{!search.data.results.filter(s=>s.book_slug===BOOK).length?<p>No matching sections. Try a different networking term.</p>:null}</div>:null}</Panel>
 {reading!==null&&book?<BookReader key={reading} book={book} initialSectionId={reading||undefined} onClose={()=>setReading(null)}/>:null}</div>;
}

export function NetworkMore(){return <div className="network-workspace"><div className="page-title"><span className="eyebrow">Waypoint</span><h1>A place for<br/>your next hour.</h1><p>A few useful places to return to. Your course, your reading and the record you keep.</p></div><div className="network-workspace-grid"><Panel eyebrow="Keep learning" title="Your Network+ workspace"><p>Follow the guided video and book lessons, revisit a saved topic or try a random review.</p><div className="network-resource-links"><Link to="/network-plus">Network+ course →</Link><Link to="/library">Exam Cram book →</Link><Link to="/lessons">Lesson notebook →</Link><Link to="/mastery">Network+ practice →</Link></div></Panel><Panel eyebrow="Your record" title="Private work, visible progress"><p>Your book, videos, full transcripts, notes and detailed answers stay private. Journey shows a brief summary after actual study.</p><div className="network-resource-links"><Link to="/journey">Degree and study journey →</Link><a href="https://waypointjourney.example.com/" target="_blank" rel="noreferrer">Edgar’s read-only Journey ↗</a></div><p className="fine-print">For the Home Screen app, open Waypoint in Safari and choose Share → Add to Home Screen.</p></Panel></div></div>;}
