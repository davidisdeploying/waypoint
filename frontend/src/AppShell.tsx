import {useEffect, useState} from "react";
import {NavLink, Outlet, useLocation} from "react-router-dom";
import {getWaypointState} from "./api";
import {useQuery, useIsFetching} from "@tanstack/react-query";
import {AppAppearanceSettings, useAppAppearance} from "./AppAppearance";
import {startWatchSync} from "./watchTelemetry";
import "./field-guide-shell.css";

const navigation = [
  {to:"/network-plus", label:"Read"},
  {to:"/mastery", label:"Recall"},
  {to:"/journey", label:"Journal"},
];
const utilities = [
  {to:"/", label:"Contents"},
  {to:"/library", label:"Library"},
  {to:"/lessons", label:"Notebook"},
  {to:"/companion", label:"Companion"},
  {to:"/more", label:"Settings"},
];

export function AppShell() {
  useEffect(()=>startWatchSync(),[]);
  const fetching = useIsFetching();
  const milestoneState=useQuery({queryKey:["waypoint-state"],queryFn:getWaypointState});
  const [online,setOnline]=useState(navigator.onLine);
  const location=useLocation();
  const isCloud=milestoneState.data?.state.networkWorkspace?.mode==="cloud-practitioner";
  const activeNavigation=navigation.map(item=>item.label==="Read"&&isCloud?{...item,to:"/study"}:item);
  const appearance=useAppAppearance();
  useEffect(()=>{
    const update=()=>setOnline(navigator.onLine);
    window.addEventListener("online",update);window.addEventListener("offline",update);
    return ()=>{window.removeEventListener("online",update);window.removeEventListener("offline",update);};
  },[]);
  return <div className="app fg-shell">
    <header className="fg-header">
      <NavLink className="fg-wordmark" to="/" aria-label="Waypoint contents">Way<span>point</span><small>A personal field guide</small></NavLink>
      <nav className="fg-primary fg-glass" aria-label="Primary navigation">{activeNavigation.map(item=><NavLink key={item.to} to={item.to}>{item.label}</NavLink>)}</nav>
    </header>
    <div className="fg-utility-row">
      <nav className="fg-utility" aria-label="Workspace navigation">{utilities.map(item=><NavLink key={item.to} to={item.to} end={item.to==="/"}>{item.label}</NavLink>)}</nav>
      <span className="fg-plan">{isCloud?"Cloud Practitioner":"Network+"} · {milestoneState.data?.state.degreePlan?.studyPlan.hoursPerWeek??5} hours/week planned</span>
    </div>
    <div className={`fg-status${online?"":" fg-offline"}`} role="status"><span aria-hidden="true" className="fg-status-dot"/>{!online?"Offline snapshot":fetching?"Refreshing your field guide":"Private workspace connected"}</div>
    <main className="fg-main">
      <Outlet/>
      {location.pathname==="/more"?<AppAppearanceSettings preference={appearance.preference} resolvedTheme={appearance.resolvedTheme} onChange={appearance.setPreference} reducedTransparency={appearance.reducedTransparency} onReducedTransparencyChange={appearance.setReducedTransparency}/>:null}
    </main>
    <footer className="fg-footer"><span>Waypoint</span><p>Read carefully. Recall often. Keep a record.</p><small>Your sources and detailed learning evidence stay private.</small></footer>
  </div>;
}
