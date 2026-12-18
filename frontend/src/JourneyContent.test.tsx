import {cleanup,fireEvent,render,screen} from "@testing-library/react";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {afterEach,describe,expect,it,vi} from "vitest";
import {JourneyContent} from "./JourneyContent";
import {studyGet} from "./api";
import type {TimelineResponse,WaypointStateEnvelope} from "./types";
import type {DegreePlan} from "./DegreeJourney";
import catalog from "../../study-library/sources/education/bsaiio-202701.json";
vi.mock("./api",()=>({studyGet:vi.fn()}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
const spec=catalog.certifications.find(c=>c.id==="netplus")!;
const envelope={schema_version:1,revision:21,updated_at:"",migration_id:null,state:{
 meta:{name:"David",startDate:"2026-11-16",wguStartDate:""},certs:[{...spec,order:1,status:"todo",kind:"CompTIA",price:0,exam:"",pass:"",started:"",wlo:0,whi:0,estHoursLow:0,estHoursHigh:0,actualHours:null}],
 courses:catalog.courses,log:[],studyEndpoint:"",studySummary:null,studySummaryReceivedAt:null,
 degreePlan:{...catalog,certifications:[spec],evaluationStatus:"official_evaluation",awardedCu:51,evaluation:{date:"2026-11-11",awardedCourses:17,remainingCourses:23,remainingCu:74,percentComplete:40.8},studyPlan:{startDate:"2026-11-16",hoursPerWeek:5,days:"Monday–Friday",minutesPerStudyDay:60},transferScenario:{baselineCourses:17,baselineCu:51,baselineRemainingCourses:23,baselineRemainingCu:74,afterSevenRemainingCourses:22,afterSevenRemainingCu:70,afterPlannedRemainingCourses:22,afterPlannedRemainingCu:70,basis:"Official baseline",caveat:"Future credit is conditional.",certificationOrder:["netplus"]}} as DegreePlan,
}} as WaypointStateEnvelope;
function show(value=envelope){return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><JourneyContent envelope={value} timeline={{} as TimelineResponse} renderStatus={c=><select aria-label={`Status for ${c.name}`} defaultValue={c.status}><option value="todo">Not started</option></select>}/></QueryClientProvider>);}

describe("Field Guide journal",()=>{
 it("shows one genuine empty timeline before a closed academic plan",async()=>{
  vi.mocked(studyGet).mockResolvedValue({updates:[],total_lessons_completed:0,understanding:"not_assessed"});
  const view=show();
  expect(await screen.findByText("No study sessions have been recorded in this workspace.")).toBeInTheDocument();
  expect(screen.getByRole("heading",{name:"Your learning journal."})).toBeInTheDocument();
  expect(view.container.querySelectorAll("#study-achievements")).toHaveLength(1);
  const journal=view.container.querySelector("#study-achievements")!,plan=view.container.querySelector(".fg-plan-drawer")!;
  expect(journal.compareDocumentPosition(plan)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(plan).not.toHaveAttribute("open");
  expect(screen.getByText("51 of 125 CU awarded · official transfer evaluation")).toBeInTheDocument();
  expect(screen.queryByText(/Preview an example|Making sense of the OSI|Example recap/)).not.toBeInTheDocument();
  expect(view.container.querySelectorAll(".achievement-card")).toHaveLength(0);
  fireEvent.click(screen.getByText("Degree & certification plan"));
  expect(screen.getByRole("combobox",{name:"Status for Network+"})).toBeInTheDocument();
  expect(view.container.querySelectorAll(".degree-course-grid article")).toHaveLength(40);
  expect(screen.getByText("125 competency units")).toBeInTheDocument();
 });
 it("keeps actual start/end/duration and only the supplied selected diagrams",async()=>{
  vi.mocked(studyGet).mockResolvedValue({updates:[{id:"actual-session",study_date:"2026-11-16",title:"Mapping network layers",summary:"Reviewed the recorded networking lesson.",topics:["OSI"],completed_lessons:0,diagram_count:1,understanding:"not_assessed",active_duration_seconds:120,observation_note:"",lesson_titles:[],timing:{timezone:"America/Chicago",observed_start_local:null,observed_end_local:null,observed_seconds:null,reported:null,tracked:{start_local:"2026-11-16T18:00:00",end_local:"2026-11-16T18:02:00",active_seconds:120,basis:"in_app_course_timer",approximate:false}},featured_diagrams:[{asset_id:"selected",title:"Layer map",alt_text:"Selected layer diagram",caption:"The selected study diagram.",url:"/api/v2/study/learning-timeline/media/selected"}]}],total_lessons_completed:0,understanding:"not_assessed"});
  const view=show();
  expect(await screen.findByText("Mapping network layers")).toBeInTheDocument();
  expect(screen.getByText("2 min")).toBeInTheDocument();expect(screen.getByText("Nov 16, 2026, 6:00 PM")).not.toBeVisible();expect(screen.getByText("Nov 16, 2026, 6:02 PM")).not.toBeVisible();fireEvent.click(screen.getByText("Timing details"));expect(screen.getByText("Nov 16, 2026, 6:00 PM")).toBeVisible();
  expect(screen.getByAltText("Selected layer diagram")).toHaveAttribute("src","/api/v2/study/learning-timeline/media/selected");
  expect(view.container.querySelectorAll(".achievement-card")).toHaveLength(1);expect(view.container.querySelectorAll(".achievement-diagrams img")).toHaveLength(1);
  expect(studyGet).toHaveBeenCalledWith("learning-timeline");expect(studyGet).not.toHaveBeenCalledWith("transcript-notebook");
 });
 it("keeps actual learning visible if no degree plan is available",async()=>{
  vi.mocked(studyGet).mockResolvedValue({updates:[],total_lessons_completed:0,understanding:"not_assessed"});
  const absent=structuredClone(envelope);delete absent.state.degreePlan;show(absent);
  expect(await screen.findByText("Your first session starts here.")).toBeInTheDocument();
  fireEvent.click(screen.getByText("Degree & certification plan"));
  expect(screen.getByRole("heading",{name:"Your degree plan is unavailable"})).toBeInTheDocument();
  expect(screen.queryByText(/109 CU|50 awarded|52-week/)).not.toBeInTheDocument();
 });
});
