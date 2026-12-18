import {useEffect,useRef,useState} from "react";
import {useMutation,useQueryClient} from "@tanstack/react-query";
import {studyPost} from "../api";
export type StudySession={id:string;unit_id:string;status:string;revision:number;active_seconds:number;running:boolean;started_at:string;finished_at:string|null};
export type StudyContext={stage:"watch"|"read"|"check";video_id:string;reading_index:number}|null;
const key=["network-personal-course"];
// Ownership belongs to this explicit Start, never a row returned by a background GET.
export function useStudyVisit(loaded:StudySession|null|undefined,unitId:string|undefined,context:StudyContext,onMessage:(message:string)=>void){
 const cache=useQueryClient(),[version,render]=useState(0);
 const current=useRef<StudySession|null>(null),owned=useRef<string|null>(null),closed=useRef(new Set<string>()),ending=useRef(false),received=useRef(Date.now()),lastHeartbeat=useRef(Date.now()),chain=useRef<Promise<unknown>>(Promise.resolve()),endPending=useRef<Promise<boolean>|null>(null),startId=useRef<string|null>(null),contextKey=useRef(""),starting=useRef(false),startingUnit=useRef<string|undefined>(undefined),deferredEnd=useRef<{reason:string;keepalive:boolean}|null>(null);
 const latest=useRef({unitId,context,onMessage});latest.current={unitId,context,onMessage};
 if(loaded&&(!owned.current||loaded.id===owned.current)&&!closed.current.has(loaded.id)&&(!current.current||current.current.id!==loaded.id||current.current.revision<=loaded.revision)){if(current.current?.revision!==loaded.revision||current.current.id!==loaded.id)received.current=Date.now();current.current=loaded;}
 if(!loaded&&!owned.current)current.current=null;
 function publish(next:StudySession){const finished=next.status!=="active",firstClose=finished&&!closed.current.has(next.id);if(finished){closed.current.add(next.id);if(owned.current===next.id)owned.current=null;current.current=null;}else current.current=next;received.current=Date.now();lastHeartbeat.current=Date.now();cache.setQueryData(key,(old:any)=>old?{...old,session:finished?null:next,tracked_seconds:old.tracked_seconds+(firstClose?next.active_seconds:0)}:old);render(v=>v+1);}
 function action(action:string,extra:Record<string,unknown>={},keepalive=false,target=current.current?.id):Promise<boolean>{
  const run=async()=>{const s=current.current;if(!target||!s||s.id!==target||closed.current.has(target))return true;try{const next=await studyPost<StudySession>(`network-course/sessions/${target}`,{action,expected_revision:s.revision,...extra},keepalive);publish(next);return true;}catch(error){latest.current.onMessage(error instanceof Error?error.message:"Study visit could not save. Retry before starting another visit.");return false;}};
  const result=chain.current.catch(()=>undefined).then(run);chain.current=result;return result;
 }
 function end(reason:string,keepalive=false,recover=false,boundaryVideoId?:string):Promise<boolean>{
  if(starting.current&&!current.current){deferredEnd.current={reason,keepalive};return Promise.resolve(true);}
  if(endPending.current)return endPending.current;
  const s=current.current;if(!s||(!recover&&owned.current!==s.id))return Promise.resolve(true);
  ending.current=true;
  const boundary:{reason:string;videoId?:string}={reason,videoId:boundaryVideoId};if(!recover)window.dispatchEvent(new CustomEvent("waypoint-study-visit-end",{detail:boundary}));
  if(!boundary.videoId&&["leave","navigation"].includes(reason)&&latest.current.context?.stage==="watch")boundary.videoId=latest.current.context.video_id;
  render(v=>v+1);
  const pending=action("finish",{end_reason:recover?"return_recovery":reason,...(!recover&&boundary.videoId?{boundary_video_id:boundary.videoId}:{})},keepalive,s.id).then(ok=>{if(ok){ending.current=false;latest.current.onMessage("Study visit saved to your history and Journal. Start a new visit when you return.");}return ok;}).finally(()=>{endPending.current=null;});endPending.current=pending;return pending;
 }
 async function updateContext(next:StudyContext){if(!owned.current||ending.current)return true;const signature=JSON.stringify(next);if(signature===contextKey.current)return true;const ok=await action("context",{context:next});if(ok)contextKey.current=signature;return ok;}
 const calls=useRef({end,action,updateContext});calls.current={end,action,updateContext};
 useEffect(()=>{const timer=setInterval(()=>{render(v=>v+1);if(owned.current&&!ending.current&&current.current?.running&&!document.hidden&&Date.now()-lastHeartbeat.current>=15000){lastHeartbeat.current=Date.now();void calls.current.action("heartbeat");}},1000);const hide=()=>{if(document.hidden)void calls.current.end("hidden",true);};const pagehide=()=>void calls.current.end("pagehide",true);document.addEventListener("visibilitychange",hide);window.addEventListener("pagehide",pagehide);return()=>{clearInterval(timer);document.removeEventListener("visibilitychange",hide);window.removeEventListener("pagehide",pagehide);void calls.current.end("leave",true);};},[]);
 useEffect(()=>{if((starting.current&&startingUnit.current!==unitId)||(owned.current&&current.current?.unit_id!==unitId))void calls.current.end("navigation",true);else void calls.current.updateContext(context);},[unitId,JSON.stringify(context)]);
 const start=useMutation({mutationFn:async()=>{if(ending.current)throw new Error("Save the previous visit before starting another.");startId.current??=crypto.randomUUID();starting.current=true;startingUnit.current=latest.current.unitId;return studyPost<StudySession>("network-course/sessions",{unit_id:latest.current.unitId,visit_id:startId.current,context:latest.current.context});},onError:()=>{starting.current=false;},onSuccess:s=>{starting.current=false;owned.current=s.id;ending.current=false;contextKey.current=JSON.stringify(latest.current.context);startId.current=null;publish(s);const boundary=deferredEnd.current;deferredEnd.current=null;if(boundary)void calls.current.end(boundary.reason,boundary.keepalive);else if(document.hidden)void calls.current.end("hidden",true);}});
 const session=current.current&&!closed.current.has(current.current.id)?current.current:null,running=Boolean(session&&owned.current===session.id&&!ending.current&&session.running);
 const elapsed=(session?.active_seconds??0)+(running?Math.min(40,Math.max(0,Math.floor((Date.now()-received.current)/1000))):0);void version;
 return {session,running,elapsed,ending:ending.current,previous:Boolean(session&&owned.current!==session.id),start,end,updateContext};
}
