import {useQuery} from "@tanstack/react-query";
import {studyGet} from "../api";
import {ErrorNotice,Loading} from "../components";
import "./guided-reading.css";
export type GuidedReadingSource={stableId:string;sourceMember:string;anchor:string;heading:string};
type Excerpt={reader_format:string;html:string;title:string;book_title:string;stable_id:string;anchor:string;word_count:number;sourceMember:string};
export function GuidedReading({unitId,stepId,reading,index,count,onPrevious,onNext,endpoint}:{endpoint?:string;unitId:string;stepId:string;reading:GuidedReadingSource;index:number;count:number;onPrevious:()=>void;onNext:()=>void}){
 const q=useQuery({queryKey:["network-guided-reading",unitId,stepId,index,endpoint??null],queryFn:()=>studyGet<Excerpt>(endpoint??`network-course/units/${encodeURIComponent(unitId)}/steps/${encodeURIComponent(stepId)}/readings/${index}`)});
 function move(action:()=>void){action();window.requestAnimationFrame(()=>document.querySelector(".guided-reading-header")?.scrollIntoView?.({block:"start",behavior:"auto"}));}
 const valid=q.data?.reader_format==="epub"&&typeof q.data.html==="string"&&q.data.html.trim().length>0&&q.data.stable_id===reading.stableId&&q.data.anchor===reading.anchor&&q.data.sourceMember===reading.sourceMember;
 return <section className="guided-reading" aria-label="Paired original book excerpt"><header className="guided-reading-header"><div><span className="eyebrow">Read · Excerpt {index+1} of {count}</span><h3>{reading.heading}</h3><p>{endpoint?"The original book passage linked to this question. Review the explanation, then return to your saved result.":"Read the original book explanation of the same idea you just watched."}</p></div></header>
 {q.isLoading?<Loading label="Opening your paired excerpt"/>:q.error?<><ErrorNotice error={q.error}/><button className="button" onClick={()=>void q.refetch()}>Retry original excerpt</button></>:!valid?<p role="alert" className="notice error">This exact original EPUB excerpt is unavailable. Retry this exact excerpt; no substitute reading is shown.<button className="button" onClick={()=>void q.refetch()}>Retry original excerpt</button></p>:<><p className="guided-reading-source">{q.data!.book_title} · Original EPUB · {q.data!.word_count} words</p><article className="guided-excerpt-html" aria-label={q.data!.title} dangerouslySetInnerHTML={{__html:q.data!.html}}/></>}
 <nav className="guided-excerpt-navigation" aria-label="Paired excerpt navigation"><button className="button" disabled={index===0} onClick={()=>move(onPrevious)}>← Previous excerpt</button><span>Excerpt {index+1} of {count}</span><button className="button" disabled={index+1>=count} onClick={()=>move(onNext)}>Next excerpt →</button></nav></section>;
}
