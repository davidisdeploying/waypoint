import {useEffect,useState} from "react";
import {useIsFetching,useQuery} from "@tanstack/react-query";
import {getWaypointState,queries} from "./api";
import {ErrorNotice,Loading} from "./components";
import {JourneyContent} from "./JourneyContent";
import {useAppAppearance} from "./AppAppearance";
import "./field-guide-journey.css";

const statusLabels={todo:"Not started",paused:"Paused",studying:"Studying",scheduled:"Exam booked",passed:"Passed"};

// Public host: read-only shared projections only. No private navigation, timers or mutations.
export function SharedJourneyPage() {
  const appearance=useAppAppearance();
  const fetching=useIsFetching(),[online,setOnline]=useState(navigator.onLine);
  const stateQuery=useQuery({queryKey:["waypoint-state"],queryFn:getWaypointState});
  const timelineQuery=useQuery({queryKey:["timeline"],queryFn:queries.timeline});
  useEffect(()=>{const update=()=>setOnline(navigator.onLine);window.addEventListener("online",update);window.addEventListener("offline",update);return()=>{window.removeEventListener("online",update);window.removeEventListener("offline",update);};},[]);
  const loading=stateQuery.isLoading||timelineQuery.isLoading,error=stateQuery.error||timelineQuery.error,envelope=stateQuery.data;
  return <div className="app fg-shared-journey" data-field-guide-theme={appearance.resolvedTheme}>
    <header className="fg-shared-header"><a className="fg-shared-brand" href="/" aria-label="Waypoint learning journal">Waypoint<span aria-hidden="true">✧</span></a><span className="fg-shared-subtitle">A shared learning journal</span><div className="fg-shared-status fg-glass" role="status" data-online={online}><span aria-hidden="true"/>{!online?"Offline snapshot":fetching?"Refreshing journal":"Live shared view"}</div></header>
    <main className="fg-shared-main">
      {loading?<Loading label="Opening the learning journal"/>:null}
      {!loading&&error?<ErrorNotice error={error}/>:null}
      {!loading&&!error&&!envelope?<ErrorNotice error={new Error("Waypoint milestone state has not been initialized.")}/>:null}
      {!loading&&!error&&envelope&&timelineQuery.data?<JourneyContent shared envelope={envelope} timeline={timelineQuery.data} renderStatus={c=><div className="credential-status">{statusLabels[c.status]}</div>}/>:null}
    </main>
    <footer className="fg-shared-footer"><strong>Waypoint</strong><span>A record of the learning. Detailed answers and notes stay private.</span></footer>
  </div>;
}
