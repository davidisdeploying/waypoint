import {cleanup,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {MemoryRouter} from "react-router-dom";
import {afterEach,expect,it,vi} from "vitest";
import {studyGet,studyPost} from "../api";
import {MixedReview} from "./MixedReview";
vi.mock("../api",()=>({studyGet:vi.fn(),studyPost:vi.fn(),ApiError:class extends Error {status=400;}}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
it("shows the saved bank without starting and sends explicit filters on Start",async()=>{
 vi.mocked(studyGet).mockResolvedValue({question_count:11,lessons:[{id:"l1",title:"Intro",certification:"CLF-C02",question_count:3},{id:"l2",title:"Benefits",certification:"CLF-C02",question_count:8}],certifications:["CLF-C02"],active:null,recent:[]});
 vi.mocked(studyPost).mockRejectedValue(new Error("test request captured"));
 render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}})}><MemoryRouter><MixedReview/></MemoryRouter></QueryClientProvider>);
 await screen.findByText("11 questions · 2 saved lessons");expect(studyPost).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText("Lesson"),{target:{value:"l2"}});fireEvent.change(screen.getByLabelText("Questions per review"),{target:{value:"10"}});
 expect(screen.getByText(/8 random questions from 8 available/)).toBeInTheDocument();
 fireEvent.click(screen.getByRole("button",{name:"Start mixed review"}));
 await waitFor(()=>expect(studyPost).toHaveBeenCalledWith("transcript-notebook/review-bank/checks",{count:10,lesson_id:"l2",certification:null}));
});

it("reopens a saved mixed review from its canonical URL without creating an attempt",async()=>{
 const attempt={id:"aabb",mode:"mixed",lesson_id:"l1",title:"Saved random review",scope:"Original review",status:"completed",revision:3,answers:{q1:0},active_seconds:20,running:false,started_at:"2026-11-11T01:30:00Z",finished_at:"2026-11-11T01:30:20Z",questions:[{id:"q1",topic:"Layers",prompt:"Saved prompt",options:["Layer 2","Layer 3"]}],result:{correct:1,total:1,percent:100,caveat:"Not official readiness",feedback:[{question_id:"q1",topic:"Layers",correct:true,chosen:0,expected:0,explanation:"The original saved explanation"}]}};
 vi.mocked(studyGet).mockImplementation(async path=>path==="transcript-notebook/review-bank"?{question_count:1,lessons:[],certifications:[],active:null,recent:[]}:attempt);
 render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}})}><MemoryRouter initialEntries={["/lessons/review?attempt=aabb"]}><MixedReview/></MemoryRouter></QueryClientProvider>);
 expect(await screen.findByText("The original saved explanation")).toBeInTheDocument();expect(screen.getByText("1 / 1 correct")).toBeInTheDocument();expect(studyPost).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole("button",{name:"Start another mixed review"}));expect(await screen.findByRole("heading",{name:"A little practice from across your lessons"})).toBeInTheDocument();expect(studyPost).not.toHaveBeenCalled();
});
