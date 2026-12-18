import {useQuery} from "@tanstack/react-query";
import {Link,Navigate,useParams,useSearchParams} from "react-router-dom";
import {getWaypointState,studyGet} from "../api";
import {ErrorNotice,Loading,Metric,Panel} from "../components";
import {NetworkHome,NetworkLibrary,NetworkMore,NetworkPractice} from "./NetworkWorkspace";
import {TranscriptNotebook,type NotebookOverview} from "./TranscriptNotebook";
import {MixedReview} from "./MixedReview";
import "./network-workspace.css";

export const CLOUD_CERTIFICATION="CLF-C02";
export function useCurrentCertification(){
 const state=useQuery({queryKey:["waypoint-state"],queryFn:getWaypointState});
 return {...state,isCloud:state.data?.state.networkWorkspace?.mode==="cloud-practitioner"};
}
function useCloudNotebook(){return useQuery({queryKey:["transcript-notebook",CLOUD_CERTIFICATION],queryFn:()=>studyGet<NotebookOverview>("transcript-notebook?certification=CLF-C02")});}
function score(data:NotebookOverview){try{const result=data.latest_check?JSON.parse(data.latest_check.result_json):null;return result&&typeof result.correct==="number"&&typeof result.total==="number"?`${result.correct}/${result.total}`:null;}catch{return null;}}
export function CloudHome(){
 const notebook=useCloudNotebook();
 if(notebook.isLoading)return <Loading label="Opening your Cloud Practitioner study"/>;
 if(notebook.error)return <ErrorNotice error={notebook.error}/>;
 if(!notebook.data)return null;
 const data=notebook.data;
 const saved=data.lessons.find(l=>!l.learning_status.startsWith("completed_"))??data.lessons.at(-1);
 const latest=score(data);
 return <div className="network-workspace fg-frontispiece">
  <header className="fg-book-top"><span className="eyebrow">Your current certification</span><span>AWS Cloud Practitioner · CLF-C02</span></header>
  <div className="fg-frontispiece-spread"><section className="fg-frontispiece-chapter">
   <span className="eyebrow">Continue your field guide</span><h1>Back to<br/><em>the cloud.</em></h1>
   <p className="fg-opening">Your saved Cloud Practitioner lessons, diagrams and knowledge checks are here. Pick up with a short review, then continue in AWS Skill Builder.</p>
   <article className="fg-next-chapter"><span className="eyebrow">Return to a saved lesson</span><h2>{saved?.title??"Your Cloud Practitioner notebook"}</h2><p>Revisit the illustrated notes or try a knowledge check. Each study visit keeps its own record.</p><Link className="button primary" to={saved?`/lessons/${saved.id}`:"/lessons"}>Continue Cloud Practitioner →</Link></article>
   <div className="fg-reading-links"><Link to="/lessons">Browse saved Cloud lessons →</Link><Link to="/mastery">Practice Cloud questions →</Link><Link to="/companion">Track Skill Builder with Companion →</Link></div>
  </section><aside className="fg-margin-notes"><span className="eyebrow">The next lesson</span><h2>{data.next_action??"Continue your AWS Skill Builder course"}</h2><p>Study the next lesson in AWS Skill Builder, then send its name, transcript and screenshots to add it to Waypoint.</p><a className="text-link" href="https://skillbuilder.aws/" target="_blank" rel="noreferrer">Open AWS Skill Builder ↗</a><p className="fine-print">This next lesson has not been recorded as completed.</p><hr/><p>Your Network+ course, book and study history remain saved for later.</p><Link className="text-link" to="/network-plus">Open Network+ materials →</Link></aside></div>
  <section className="fg-learning-record" aria-label="Cloud Practitioner learning record"><span className="eyebrow">Your saved Cloud work</span><div className="metric-grid"><Metric value={data.completed_count??0} label="Lessons completed" detail={`${data.lessons.length} saved lessons`}/><Metric value={data.asset_count} label="Linked diagrams"/><Metric value={latest??"Unassessed"} label="Latest knowledge check" detail={data.check_count?`${data.check_count} saved check${data.check_count===1?"":"s"}`:"No saved check yet"}/><Metric value={data.study_plan?.hours_per_week??"—"} label="Hours per week planned" detail={data.study_plan?.days??"Your saved study plan"}/></div></section>
  <footer className="fg-frontispiece-foot"><p>Lesson completion, active time and check results describe different parts of your work.</p><Link to="/journey">Open your study journal →</Link></footer>
 </div>;
}
export function CloudLibrary(){return <div className="network-workspace"><div className="page-title"><span className="eyebrow">Your library</span><h1>Keep the sources<br/>close at hand.</h1><p>Cloud Practitioner is your current course. Your Network+ materials remain available.</p></div><div className="network-workspace-grid"><Panel eyebrow="Current · AWS CLF-C02" title="Cloud Practitioner notebook"><p>Your saved lesson transcripts, associated diagrams, study notes and knowledge checks.</p><div className="network-resource-links"><Link to="/lessons">Read Cloud lessons and diagrams →</Link><Link to="/mastery">Review Cloud questions →</Link><Link to="/companion">Skill Builder time & slide collection →</Link><a href="https://skillbuilder.aws/" target="_blank" rel="noreferrer">AWS Skill Builder ↗</a></div></Panel><Panel eyebrow="Saved for later · N10-009" title="Network+ collection"><p>Your guided video course, original Exam Cram EPUB, questions and existing progress are preserved.</p><div className="network-resource-links"><Link to="/network-plus">Open Network+ course →</Link><Link to="/network-plus/library">Read Network+ book →</Link><Link to="/network-plus/practice">Practice Network+ questions →</Link><Link to="/lessons?certification=N10-009">Network+ lesson notebook →</Link></div></Panel></div></div>;}
export function CloudMore(){return <div className="network-workspace"><div className="page-title"><span className="eyebrow">Waypoint</span><h1>Your learning,<br/>ready to return to.</h1><p>Cloud Practitioner is your current certification. Network+ is saved for later.</p></div><div className="network-workspace-grid"><Panel title="Your study spaces"><div className="network-resource-links"><Link to="/lessons">Cloud Practitioner notebook →</Link><Link to="/mastery">Cloud Practitioner practice →</Link><Link to="/companion">Waypoint Companion →</Link><Link to="/network-plus">Network+ course →</Link><Link to="/library">All saved materials →</Link></div></Panel><Panel title="A record of your work"><p>Your detailed sources and answers stay private. Journey presents supported study summaries for Edgar.</p><div className="network-resource-links"><Link to="/journey">Open your journal →</Link><a href="https://waypointjourney.example.com/" target="_blank" rel="noreferrer">Edgar’s read-only Journey ↗</a></div></Panel></div></div>;}
function CurrentPage({cloud,network}:{cloud:React.ReactNode;network:React.ReactNode}){const state=useCurrentCertification();if(state.isLoading)return <Loading label="Opening your current certification"/>;if(state.error)return <ErrorNotice error={state.error}/>;return <>{state.isCloud?cloud:network}</>;}
export function CurrentHome(){return <CurrentPage cloud={<CloudHome/>} network={<NetworkHome/>}/>;}
export function CurrentStudy(){return <CurrentPage cloud={<TranscriptNotebook certification={CLOUD_CERTIFICATION}/>} network={<Navigate to="/network-plus" replace/>}/>;}
export function CurrentPractice(){return <CurrentPage cloud={<MixedReview title="Cloud Practitioner practice" fixedCertification={CLOUD_CERTIFICATION}/>} network={<NetworkPractice/>}/>;}
export function CurrentLibrary(){return <CurrentPage cloud={<CloudLibrary/>} network={<NetworkLibrary/>}/>;}
export function CurrentMore(){return <CurrentPage cloud={<CloudMore/>} network={<NetworkMore/>}/>;}
export function CurrentNotebook(){const {lessonId}=useParams();const [params]=useSearchParams();const state=useCurrentCertification();if(state.isLoading)return <Loading label="Opening your lesson notebook"/>;if(state.error)return <ErrorNotice error={state.error}/>;const requested=params.get("certification");const cert=lessonId?.startsWith("net-n10-009-")||requested==="N10-009"?"N10-009":lessonId?.startsWith("clf-c02-")||state.isCloud?CLOUD_CERTIFICATION:undefined;return <TranscriptNotebook key={cert??"all"} certification={cert}/>;}
