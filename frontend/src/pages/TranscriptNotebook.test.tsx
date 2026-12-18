import {cleanup, fireEvent, render, screen} from "@testing-library/react";
import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {MemoryRouter, Route, Routes} from "react-router-dom";
import {afterEach, describe, expect, it, vi} from "vitest";
import {studyGet, studyPost} from "../api";
import {TranscriptNotebook, transcriptSegments} from "./TranscriptNotebook";
vi.mock("../api", () => ({studyGet: vi.fn(), studyPost: vi.fn()}));
afterEach(() => {cleanup();vi.clearAllMocks();});
const asset={id:"a1",title:"Scaling diagram",alt_text:"One resource becomes larger",start_char:2,end_char:9,anchor_quote:"scaling",captured_local:"2026-11-10T18:12:50",timezone:"America/Chicago",crop_url:"/crop",original_url:"/original"};
const overview={lessons:[{id:"l1",title:"Scaling",certification:"CLF-C02",domain:"Cloud concepts",learning_status:"completed_user_report; understanding_not_assessed"}],events:[{id:"e1",event_date:"2026-11-10",start_observed:"2026-11-10T18:00:05",end_observed:"2026-11-10T18:17:24",observed_span_seconds:1039,active_duration_seconds:null}],asset_count:1,attempt_count:0,next_action:"Lesson 3: Design principles",study_plan:{start_date:"2026-11-10",hours_per_week:5,days:"Monday–Friday"}};
const lesson={...overview.lessons[0],transcript:"🌲 scaling end",summary:"Summary",objectives:[],clarifications:[],media:[asset],prompts:[{id:"p1",prompt:"What changes?",attempts:[]}]};
function mount(initial="/lessons/l1"){return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}})}><MemoryRouter initialEntries={[initial]}><Routes><Route path="/lessons" element={<TranscriptNotebook/>}/><Route path="/lessons/:lessonId" element={<TranscriptNotebook/>}/></Routes></MemoryRouter></QueryClientProvider>);}
describe("Transcript notebook",()=>{
  it("keeps Python code-point anchors aligned around Unicode",()=>{
    const parts=transcriptSegments(lesson.transcript,[asset]);
    expect(parts.chunks[0].text+parts.tail).toBe(lesson.transcript);
    expect(parts.chunks[0].text).toBe("🌲 scaling");
  });
  it("shows images and unknown duration without exposing practice guidance first",async()=>{
    vi.mocked(studyGet).mockImplementation(async path=>path.includes("/lessons/")?lesson:overview);
    mount();
    fireEvent.click(await screen.findByRole("button",{name:"Illustrated transcript"}));
    expect(await screen.findByAltText(asset.alt_text)).toHaveAttribute("src","/crop");
    expect(screen.getByRole("link",{name:"Open original capture"})).toHaveAttribute("href","/original");
    expect(screen.getByText(/Active study duration: unknown/)).toBeInTheDocument();
    expect(screen.queryByText("Reference answer")).not.toBeInTheDocument();
    expect(studyPost).not.toHaveBeenCalled();
    vi.mocked(studyPost).mockResolvedValue({answer_guidance:"Reference answer"});
    fireEvent.click(screen.getByRole("button",{name:"Practice"}));
    fireEvent.change(screen.getByLabelText("Your explanation"),{target:{value:"My explanation"}});
    fireEvent.click(screen.getByRole("button",{name:"Save answer and compare"}));
    expect(await screen.findByText("Reference answer")).toBeInTheDocument();
    expect(studyPost).toHaveBeenCalledWith("transcript-notebook/prompts/p1/attempts",expect.objectContaining({answer:"My explanation"}));
  });
  it("does not count prepared lessons as completed",async()=>{
    const prepared={...overview,completed_count:0,events:[],lessons:Array.from({length:26},(_,i)=>({id:i?`net-${i}`:"net-n10-009-intro",title:`Network topic ${i}`,certification:"N10-009",domain:"Networking",learning_status:"prepared; understanding_not_assessed"}))};
    vi.mocked(studyGet).mockImplementation(async path=>path.includes("/lessons/")?lesson:prepared);
    mount("/lessons");expect(await screen.findByText(/0 lessons completed/)).toBeInTheDocument();expect(screen.getByText("Lessons available")).toBeInTheDocument();expect(screen.queryByText("28 lessons completed")).not.toBeInTheDocument();expect(screen.getByRole("link",{name:"Open your Network+ course"})).toHaveAttribute("href","/network-plus");expect(screen.getByRole("link",{name:"Open knowledge check"})).toHaveAttribute("href","/lessons/net-n10-009-intro/check");
  });

});
