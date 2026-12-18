import {act,cleanup,fireEvent,render,screen} from "@testing-library/react";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {afterEach,expect,it,vi} from "vitest";
import {LearningTimeline,groupStudyDays, type LearningUpdate} from "./LearningTimeline";
import {studyGet} from "./api";
vi.mock("./api",()=>({studyGet:vi.fn()}));afterEach(()=>{cleanup();vi.clearAllMocks();});
const base:LearningUpdate={id:"observation",study_date:"2026-11-17",title:"Saved source captures",summary:"Original source summary.",topics:[],completed_lessons:0,diagram_count:0,understanding:"not_assessed",active_duration_seconds:null,observation_note:"",lesson_titles:[]};
function show(update:LearningUpdate) {
 vi.mocked(studyGet).mockResolvedValue({updates:[update],total_lessons_completed:update.completed_lessons,understanding:"not_assessed"});
 return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><LearningTimeline/></QueryClientProvider>);
}
it("does not promote an observation window to active study time",async()=>{
 show({...base,timing:{timezone:"America/Chicago",observed_start_local:"2026-11-16T18:00:00",observed_end_local:"2026-11-16T18:02:00",observed_seconds:120,reported:null}});
 expect(await screen.findByText("Saved source captures")).toBeInTheDocument();expect(screen.getByText("Observed span")).toBeVisible();expect(screen.getByText(/active study time unconfirmed/)).toBeVisible();expect(screen.queryByText("Active focus time")).not.toBeInTheDocument();
 expect(screen.getByText("First screenshot")).not.toBeVisible();expect(screen.getByText("Last screenshot")).not.toBeVisible();
});
it("leads with active watch time and keeps a multi-hour activity window collapsed",async()=>{
 const view=show({...base,title:"Network+ video study: Follow data through the OSI layers",activity_type:"network_video_watch",timing:{timezone:"America/Chicago",observed_start_local:null,observed_end_local:null,observed_seconds:null,reported:null,tracked:{start_local:"2026-11-17T16:03:10",end_local:"2026-11-17T19:29:57",active_seconds:419,basis:"in_app_video_playback",approximate:false}}});
 expect(await screen.findByRole("heading",{name:"Follow data through the OSI layers"})).toBeVisible();expect(screen.getByText("6m 59s")).toBeVisible();expect(screen.getByText("Active watch time")).toBeVisible();
 expect(screen.getByText("Nov 17, 2026, 4:03 PM")).not.toBeVisible();expect(screen.getByText("Nov 17, 2026, 7:29 PM")).not.toBeVisible();expect(screen.queryByText("Started")).not.toBeInTheDocument();expect(screen.queryByText("Finished")).not.toBeInTheDocument();expect(view.container.querySelector('.achievement-evidence')).toBeNull();
 fireEvent.click(screen.getByText("Timing details"));expect(screen.getByText("Nov 17, 2026, 4:03 PM")).toBeVisible();expect(screen.getByText(/including gaps/)).toBeVisible();expect(screen.getByText(base.summary)).toBeVisible();expect(studyGet).toHaveBeenCalledTimes(1);
});
it("keeps both calendar dates for overnight records and preserves check and positive evidence",async()=>{
 show({...base,title:"Course intro — knowledge check completed",assessment:{correct:8,total:10,percent:80},completed_lessons:1,diagram_count:2,timing:{timezone:"America/Chicago",observed_start_local:null,observed_end_local:null,observed_seconds:null,reported:null,tracked:{start_local:"2026-11-16T19:55:01",end_local:"2026-11-17T16:02:53",active_seconds:3661,basis:"in_app_timer",approximate:false}}});
 expect(await screen.findByRole("heading",{name:"Course intro"})).toBeVisible();expect(screen.getByText("8 / 10")).toBeVisible();expect(screen.getByText("1h 1m 1s")).toBeVisible();expect(screen.getByText(/lesson completed/)).toBeVisible();expect(screen.getByText(/diagrams saved/)).toBeVisible();
 fireEvent.click(screen.getByText("Timing details"));expect(screen.getByText("Nov 16, 2026, 7:55 PM")).toBeVisible();expect(screen.getByText("Nov 17, 2026, 4:02 PM")).toBeVisible();
});
it("shows a visit's own time range and the recorded work without promoting it to completion",async()=>{
 show({...base,title:"OSI layers",activity_type:"study_session",visit:{started_at:"2026-11-17T22:03:10Z",ended_at:"2026-11-17T22:07:10Z",end_reason:"pause",ongoing:false,evidence:"first_party_activity"},activities:[{kind:"video",title:"Understanding the OSI Model",active_seconds:180},{kind:"focus",title:"Understanding the OSI Model",stage:"read",excerpt_heading:"The OSI Seven-Layer Model",active_seconds:60}],timing:{timezone:"America/Chicago",observed_start_local:null,observed_end_local:null,observed_seconds:null,reported:null,tracked:{start_local:"2026-11-17T16:03:10",end_local:"2026-11-17T16:07:10",active_seconds:240,basis:"first_party_uninterrupted_visit",approximate:false}}});
 expect(await screen.findByRole("heading",{name:"OSI layers"})).toBeVisible();expect(screen.getByText("Active study time")).toBeVisible();expect(screen.getByText(/4:03 PM/,{selector:"p.fg-visit-window"})).toBeVisible();expect(screen.getByText(/4:07 PM/,{selector:"p.fg-visit-window"})).toBeVisible();expect(screen.getByRole("heading",{name:"What you worked on"})).toBeVisible();expect(screen.getByText("Video")).toBeVisible();expect(screen.getByText("Book reading")).toBeVisible();expect(screen.getByText("The OSI Seven-Layer Model")).toBeVisible();expect(screen.queryByText(/lessons completed|Understanding unassessed/)).not.toBeInTheDocument();expect(screen.queryByText("Active check time")).not.toBeInTheDocument();
});
it("uses visit UTC boundaries to distinguish the repeated Central hour",async()=>{
 show({...base,title:"DST visit",activity_type:"study_session",visit:{started_at:"2026-11-01T06:50:00Z",ended_at:"2026-11-01T07:10:00Z",end_reason:"pause",ongoing:false,evidence:"first_party_activity"},timing:{timezone:"America/Chicago",observed_start_local:null,observed_end_local:null,observed_seconds:null,reported:null,tracked:{start_local:"2026-11-01T01:50:00",end_local:"2026-11-01T01:10:00",active_seconds:1200,basis:"first_party_uninterrupted_visit",approximate:false}}});
 await screen.findByRole("heading",{name:"DST visit"});expect(screen.getByText(/1:50 AM CDT/,{selector:"p.fg-visit-window"})).toBeVisible();expect(screen.getByText(/1:10 AM CST/,{selector:"p.fg-visit-window"})).toBeVisible();
});

function visit(id:string,seconds:number,date="2026-11-30"):LearningUpdate {
 return {...base,id,study_date:date,title:`Visit ${id}`,activity_type:"study_session",topics:["AWS Skill Builder"],active_duration_seconds:seconds,visit:{started_at:`${date}T23:00:00Z`,ended_at:`${date}T23:00:10Z`,end_reason:"pause",ongoing:false,evidence:"browser_companion_observation"},activities:[{kind:"video",title:"AWS Skill Builder video",active_seconds:seconds}]};
}
function showMany(updates:LearningUpdate[]) {
 vi.mocked(studyGet).mockResolvedValue({updates,total_lessons_completed:0,understanding:"not_assessed"});
 return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><LearningTimeline/></QueryClientProvider>);
}
it("collapses short returns into one daily recap while preserving every individual visit",async()=>{
 const view=showMany([visit("short",4),visit("long",33),visit("snapshot",0)]);
 expect(await screen.findByRole("heading",{name:"AWS Skill Builder"})).toBeVisible();
 expect(view.container.querySelectorAll('.achievement-timeline>li')).toHaveLength(1);
 expect(screen.getByText("37s")).toBeVisible();expect(screen.getByText("active study · 3 visits")).toBeVisible();
 const detail=view.container.querySelector<HTMLDetailsElement>('.fg-day-details')!;
 expect(detail.open).toBe(false);expect(screen.getByRole("heading",{name:"Visit short",hidden:true})).not.toBeVisible();
 expect(screen.getAllByText("AWS Skill Builder video").filter(e=>e.closest('.fg-day-work'))).toHaveLength(1);
 fireEvent.click(detail.querySelector('summary')!);
 expect(screen.getByRole("heading",{name:"Visit short"})).toBeVisible();expect(screen.getByRole("heading",{name:"Visit long"})).toBeVisible();expect(screen.getByRole("heading",{name:"Visit snapshot"})).toBeVisible();
 expect(studyGet).toHaveBeenCalledTimes(1);
});
it("keeps days separate and never adds reported or screenshot spans into measured visit totals",async()=>{
 const view=showMany([visit("older",10,"2026-11-29"),{...base,id:"reported",study_date:"2026-11-30",active_duration_seconds:1020,timing:{observed_start_local:null,observed_end_local:null,observed_seconds:1000,timezone:"America/Chicago",reported:{start_local:"2026-11-30T18:00:00",end_local:"2026-11-30T18:17:00",active_seconds:1020,basis:"reported",approximate:true}}},visit("new",5)]);
 await screen.findByRole("heading",{name:"AWS Skill Builder"});
 expect(view.container.querySelectorAll('.achievement-timeline>li')).toHaveLength(2);
 expect(view.container.querySelector('.achievement-date time')).toHaveAttribute('dateTime','2026-11-30');
 expect(view.container.querySelector('.fg-day-total>strong')).toHaveTextContent('5s');
 expect(screen.getByText(/Additional reported or historical time/)).toBeVisible();
 expect(screen.getByText('About 17 min')).not.toBeVisible();
});
it("preserves saved outcomes and uses only already published diagrams in the recap",async()=>{
 const image={asset_id:"approved",title:"Published diagram",alt_text:"Approved crop",caption:"Saved source diagram",url:"/api/v2/study/learning-timeline/media/approved"};
 const view=showMany([{...visit("one",12),assessment:{correct:7,total:8,percent:87.5},featured_diagrams:[image]},{...visit("two",6),featured_diagrams:[image]}]);
 await screen.findByRole("heading",{name:"AWS Skill Builder"});
 expect(view.container.querySelectorAll('article>.achievement-diagrams figure')).toHaveLength(1);
 expect(screen.getByText(/7 \/ 8 correct · Visit one/)).toBeVisible();
 expect(screen.queryByText(/lessons completed/)).not.toBeInTheDocument();
});

it("adds private material counts to the same day without changing measured study time",async()=>{
 vi.mocked(studyGet).mockResolvedValue({updates:[{...visit("yt",32),topics:["YouTube"],lesson_titles:["YouTube video"],activities:[{kind:"video",title:"YouTube video",active_seconds:32}]}],daily_resources:[{study_date:"2026-11-30",slides_saved:3,transcripts_saved:1}],total_lessons_completed:0,understanding:"not_assessed"});
 const view=render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><LearningTimeline privateCollection/></QueryClientProvider>);
 expect(await screen.findByRole("heading",{name:"YouTube"})).toBeVisible();expect(view.container.querySelectorAll('.achievement-timeline>li')).toHaveLength(1);
 expect(view.container.querySelector('.fg-day-total')).toHaveTextContent('32s');expect(screen.getByText('3 slide candidates saved privately')).toBeVisible();expect(screen.getByText('1 transcript version saved privately')).toBeVisible();expect(screen.getByRole('link',{name:'Open private collection →'})).toHaveAttribute('href','/v2/companion');
});
it("shows a resource-only date without manufacturing study time, completion or private links on shared Journey",async()=>{
 vi.mocked(studyGet).mockResolvedValue({updates:[],daily_resources:[{study_date:"2026-12-01",slides_saved:1,transcripts_saved:2}],total_lessons_completed:0,understanding:"not_assessed"});
 const view=render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><LearningTimeline/></QueryClientProvider>);
 expect(await screen.findByRole('heading',{name:'Materials saved'})).toBeVisible();expect(view.container.querySelectorAll('.achievement-timeline>li')).toHaveLength(1);expect(screen.getByText(/No recorded study time/)).toBeVisible();expect(view.container.querySelector('.fg-day-total')).toBeNull();expect(screen.queryByText(/first session starts here/)).not.toBeInTheDocument();expect(screen.queryByRole('link',{name:'Open private collection →'})).not.toBeInTheDocument();expect(screen.queryByText('0s')).not.toBeInTheDocument();
});
it("does not turn mixed YouTube visits into a Network+ title",async()=>{
 show({...visit('mixed',9),topics:['YouTube'],lesson_titles:['YouTube video one','YouTube video two']});expect(await screen.findByRole('heading',{name:'YouTube study session'})).toBeVisible();expect(screen.queryByText('Network+ study session')).not.toBeInTheDocument();
});
it("updates totals and material counts in place as the same day's later sessions sync",async()=>{
 let updates=[visit('first',32)],resources=[{study_date:'2026-11-30',slides_saved:1,transcripts_saved:0}];
 vi.mocked(studyGet).mockImplementation(async()=>({updates,daily_resources:resources,total_lessons_completed:0,understanding:'not_assessed'}));
 const cache=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}}),view=render(<QueryClientProvider client={cache}><LearningTimeline/></QueryClientProvider>);
 await screen.findByText('1 slide candidate saved privately');
 updates=[...updates,visit('second',20)];resources=[{study_date:'2026-11-30',slides_saved:2,transcripts_saved:1}];
 await act(async()=>{await cache.invalidateQueries({queryKey:['shared-learning-timeline']});});
 expect(await screen.findByText('2 slide candidates saved privately')).toBeVisible();expect(view.container.querySelector('.fg-day-total')).toHaveTextContent('52s');expect(view.container.querySelectorAll('.achievement-timeline>li')).toHaveLength(1);expect(view.container.querySelectorAll('.fg-day-record')).toHaveLength(2);
});
it("keeps resource-only dates separate and rejects invalid counts and calendar dates",()=>{
 const updates=[visit('kept',7)],days=groupStudyDays(updates,[{study_date:'2026-12-01',slides_saved:2,transcripts_saved:1},{study_date:'2026-12-01',slides_saved:2,transcripts_saved:1},{study_date:'2026-02-30',slides_saved:9,transcripts_saved:9},{study_date:'2026-12-02',slides_saved:-1,transcripts_saved:0}]);
 expect(days.map(d=>d.date)).toEqual(['2026-12-01','2026-11-30']);expect(days[0].seconds).toBe(0);expect(days[0].records).toHaveLength(0);expect(days[0].resources.slides_saved).toBe(2);expect(days[1].seconds).toBe(7);expect(updates[0].id).toBe('kept');
});
