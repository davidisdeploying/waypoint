import {act,cleanup,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {MemoryRouter,Routes,Route,useLocation} from "react-router-dom";
import {afterEach,describe,expect,it,vi} from "vitest";
import {studyGet,studyPost} from "../api";
import {KnowledgeCheck,Attempt,type CheckAttempt} from "./KnowledgeCheck";
vi.mock("../api",()=>({studyGet:vi.fn(),studyPost:vi.fn(),ApiError:class extends Error {status=400;}}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
function Location(){return <span data-testid="location">{useLocation().search}</span>;}
function mount(search=""){return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}})}><MemoryRouter initialEntries={["/lessons/l2/check"+search]}><Location/><Routes><Route path="/lessons/:lessonId/check" element={<KnowledgeCheck/>}/></Routes></MemoryRouter></QueryClientProvider>);}
const active:CheckAttempt={id:"abc",lesson_id:"l2",title:"Cloud benefits check",scope:"Lesson review",status:"active",revision:1,answers:{},active_seconds:0,running:true,started_at:"2026-11-11T01:30:00Z",finished_at:null,questions:[{id:"q1",topic:"Scaling",prompt:"What changes when you add servers?",options:["Resource count","One resource size"]}]};
describe("Knowledge check",()=>{
 it("waits for an explicit Start before creating assessment activity",async()=>{
  vi.mocked(studyGet).mockResolvedValue({active:null,recent:[],question_count:1});mount();
  await screen.findByRole("button",{name:"Start knowledge check"});expect(studyPost).not.toHaveBeenCalled();
 });
 it("starts, saves an answer, and shows a scored timed result after explicit Finish",async()=>{
  let saved:CheckAttempt=active;vi.mocked(studyGet).mockImplementation(async path=>path==="transcript-notebook/checks/abc"?saved:{active:null,recent:[],question_count:1});
  vi.mocked(studyPost).mockImplementation(async(_path,body)=>{
   const b=body as {action?:string};if(!b.action)return {...active,visit_started:true};
   if(b.action==="answer"){saved={...active,revision:2,answers:{q1:0},active_seconds:8};return saved;}
   saved={...active,revision:3,status:"completed",answers:{q1:0},active_seconds:20,running:false,finished_at:"2026-11-11T01:30:20Z",result:{correct:1,total:1,percent:100,caveat:"Lesson review, not official exam readiness",feedback:[{question_id:"q1",topic:"Scaling",correct:true,chosen:0,expected:0,explanation:"Adding servers changes the resource count."}]}};return saved;
  });mount();
  fireEvent.click(await screen.findByRole("button",{name:"Start knowledge check"}));
  fireEvent.click(await screen.findByRole("radio",{name:"Resource count"}));
  const finish=await screen.findByRole("button",{name:"Finish check and log time"});
  await screen.findByText("Answers save as you choose. Explanations appear after you finish.");fireEvent.click(finish);
  await screen.findByText("Your original answers, score and assessment time.");expect(screen.getByTestId("location")).toHaveTextContent("?attempt=abc");expect(await screen.findByText("1 / 1 correct")).toBeInTheDocument();expect(screen.getByText("0:20")).toBeInTheDocument();
  expect(screen.getByText("Adding servers changes the resource count.")).toBeInTheDocument();
 });
 it("links every completed question to its own matched sources and emphasizes a missed concept",async()=>{
  const readingHref="/network-plus/1.1?video=AYgXr1dynKU&stage=read&attempt=abc&question=q1&source=0",videoHref="/network-plus/1.1?video=AYgXr1dynKU&stage=watch";
  const finished:CheckAttempt={...active,status:"completed",running:false,finished_at:"2026-11-11T01:30:20Z",answers:{q1:1},questions:[{...active.questions[0],review_sources:{videos:[{title:"Understanding OSI",href:videoHref}],readings:[{title:"Data Link Layer",href:readingHref,stableId:"book:15",sourceMember:"ch01.xhtml",anchor:"layer2",heading:"Data Link Layer",endpoint:"network-course/review/abc/questions/q1/readings/0"}]}}],result:{correct:0,total:1,percent:0,caveat:"Original review",feedback:[{question_id:"q1",topic:"Scaling",correct:false,chosen:1,expected:0,explanation:"Review the distinction."}]}};
  vi.mocked(studyGet).mockResolvedValue(finished);
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter><Attempt initial={finished}/></MemoryRouter></QueryClientProvider>);
  expect(await screen.findByRole("link",{name:"Read: Data Link Layer →"})).toHaveAttribute("href",readingHref);
  expect(screen.getByRole("link",{name:"Watch: Understanding OSI →"})).toHaveAttribute("href",videoHref);
  expect(screen.getByLabelText("Review question sources")).toHaveClass("needs-review");
  expect(studyPost).not.toHaveBeenCalled();
 });
 it("reopens a specific mixed review result from a source link without starting a new attempt",async()=>{
  const finished:CheckAttempt={...active,id:"aabb",mode:"mixed",status:"completed",running:false,finished_at:"2026-11-11T01:30:20Z",result:{correct:1,total:1,percent:100,caveat:"Original review",feedback:[{question_id:"q1",topic:"Scaling",correct:true,chosen:0,expected:0,explanation:"Original saved explanation"}]}};
  vi.mocked(studyGet).mockImplementation(async path=>path==="transcript-notebook/lessons/l2/checks"?{active:null,recent:[],question_count:1}:finished);
  mount("?attempt=aabb");expect(await screen.findByText("Original saved explanation")).toBeInTheDocument();
  expect(screen.getByText("1 / 1 correct")).toBeInTheDocument();expect(studyPost).not.toHaveBeenCalled();
 });

});

it('keeps a previously loaded active check stopped until explicit new visit, retaining saved answers',async()=>{
 let saved:CheckAttempt={...active,revision:4,active_seconds:18,answers:{q1:0}};vi.mocked(studyGet).mockImplementation(async path=>path.endsWith('/checks')?{active:saved,recent:[],question_count:1}:saved);vi.mocked(studyPost).mockImplementation(async(_path,body:any)=>{saved={...saved,revision:saved.revision+1,running:body.action==='resume'};return saved;});mount();
 expect(await screen.findByRole('button',{name:'Start a new check visit'})).toBeInTheDocument();expect(screen.getByRole('radio',{name:'Resource count'})).toBeDisabled();expect(studyPost).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Start a new check visit'}));await waitFor(()=>expect(screen.getByRole('radio',{name:'Resource count'})).toBeEnabled());expect(screen.getByRole('radio',{name:'Resource count'})).toBeChecked();expect(vi.mocked(studyPost).mock.calls.slice(0,2).map(([,body]:any)=>body.action)).toEqual(['pause','resume']);expect(vi.mocked(studyPost).mock.calls[0][1]).toEqual(expect.objectContaining({end_reason:'return_recovery',expected_revision:4}));fireEvent.click(screen.getByRole('button',{name:'Pause timer'}));await screen.findByRole('button',{name:'Start a new check visit'});expect(screen.getByRole('radio',{name:'Resource count'})).toBeChecked();
});
it('ends a delayed check resume after the tab was hidden instead of counting the return gap',async()=>{
 let saved={...active,running:false};let resolveResume!:(value:any)=>void;vi.mocked(studyGet).mockImplementation(async path=>path.endsWith('/checks')?{active:saved,recent:[],question_count:1}:saved);vi.mocked(studyPost).mockImplementation(async(_path,body:any)=>{if(body.action==='resume')return new Promise(resolve=>{resolveResume=resolve;});saved={...saved,revision:saved.revision+1,running:false};return saved;});mount();fireEvent.click(await screen.findByRole('button',{name:'Start a new check visit'}));await waitFor(()=>expect(resolveResume).toBeTypeOf('function'));Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'hidden'});Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});fireEvent(document,new Event('visibilitychange'));await act(async()=>resolveResume({...saved,running:true,revision:2}));await waitFor(()=>expect(vi.mocked(studyPost).mock.calls.some(([,body]:any)=>body.action==='pause'&&body.end_reason==='hidden')).toBe(true));expect(screen.getByRole('radio',{name:'Resource count'})).toBeDisabled();Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'visible'});Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});
});
it('ends a newly started check that resolves after navigation without mounting a running timer',async()=>{
 let resolveStart!:(value:any)=>void;vi.mocked(studyGet).mockResolvedValue({active:null,recent:[],question_count:1});vi.mocked(studyPost).mockImplementation(async(_path,body:any)=>!body.action?new Promise(resolve=>{resolveStart=resolve;}):{...active,running:false,revision:2});const page=mount();fireEvent.click(await screen.findByRole('button',{name:'Start knowledge check'}));await waitFor(()=>expect(resolveStart).toBeTypeOf('function'));page.unmount();await act(async()=>resolveStart({...active,visit_started:true}));await waitFor(()=>expect(studyPost).toHaveBeenLastCalledWith('transcript-notebook/checks/abc',{action:'pause',expected_revision:1,end_reason:'leave'},true));
});
