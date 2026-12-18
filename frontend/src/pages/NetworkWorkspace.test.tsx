import {cleanup,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {MemoryRouter} from "react-router-dom";
import {afterEach,beforeEach,describe,expect,it,vi} from "vitest";
import {getWaypointState,queries,studyGet,studyPost} from "../api";
import {NetworkHome,NetworkLibrary,NetworkMore} from "./NetworkWorkspace";
vi.mock("../api",()=>({getWaypointState:vi.fn(),studyGet:vi.fn(),studyPost:vi.fn(),queries:{books:vi.fn(),search:vi.fn()},ApiError:class extends Error{status=400;}}));
vi.mock("../BookReader",()=>({BookReader:({book,onClose}:{book:{title:string};onClose:()=>void})=><div role="dialog" aria-label={book.title}><button onClick={onClose}>Close book</button></div>}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
const book={slug:"network-n10-009-exam-cram-8e",title:"Network+ Exam Cram",creator:"Emmett Dulaney",section_count:42,total_words:187902,original_epub_linked:true,reader_sections:[{stable_id:"net:001",title:"OSI",position:0,part:null,part_count:null}]};
const course={course:{title:"Network+",videoCount:87,videoSeconds:46477,unitCount:26,units:Array.from({length:26},(_,i)=>({id:i?`topic-${i}`:"intro",title:i?`Networking topic ${i}`:"Start your Network+ course",questionCount:2}))},progress:{state:{cursor:"intro",completed:[]}},session:null};
beforeEach(()=>{vi.mocked(getWaypointState).mockResolvedValue({state:{degreePlan:{awardedCu:51,totalCu:125}}} as never);vi.mocked(studyGet).mockImplementation(async path=>{if(path==="network-course")return course as never;if(path==="network-course/watch-summary")return {watch:{watchSeconds:0,uniqueContentSeconds:0},study:{studySeconds:0}} as never;throw Error(`Unexpected legacy API: ${path}`);});});
function mount(child:React.ReactNode){return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}})}><MemoryRouter>{child}</MemoryRouter></QueryClientProvider>);}
describe("Network-only workspace",()=>{
 it("shows available sources separately from zero learning and never loads the old study engine",async()=>{mount(<NetworkHome/>);expect(await screen.findByRole("heading",{name:"Start your Network+ course"})).toBeInTheDocument();expect(screen.getByText("0 / 26")).toBeInTheDocument();expect(screen.getByText("26 topics available")).toBeInTheDocument();expect(screen.getAllByText("52").length).toBeGreaterThan(0);expect(screen.getAllByText("0:00")).toHaveLength(2);expect(screen.getByRole("link",{name:/Official degree credit: 51 of 125 CU/})).toHaveAttribute("href","/journey");expect(screen.getByRole("link",{name:/Begin your course/})).toHaveAttribute("href","/network-plus/intro");expect(vi.mocked(studyGet).mock.calls.map(c=>c[0])).toEqual(expect.arrayContaining(["network-course","network-course/watch-summary"]));expect(vi.mocked(studyGet).mock.calls.every(c=>String(c[0]).startsWith("network-course"))).toBe(true);expect(studyPost).not.toHaveBeenCalled();expect(screen.queryByText(/Mobile Devices|Cloud Practitioner|AWS lessons/)).not.toBeInTheDocument();});
 it("keeps library reading and search scoped to the Network+ book",async()=>{vi.mocked(queries.books).mockResolvedValue({books:[book,{...book,slug:"old-aplus",title:"Old A+ guide"}]} as never);vi.mocked(queries.search).mockResolvedValue({query:"subnet",results:[]} as never);mount(<NetworkLibrary/>);expect(await screen.findByRole("heading",{name:book.title})).toBeInTheDocument();expect(screen.getByText(/42 saved sections/)).toBeInTheDocument();expect(screen.queryByText("Old A+ guide")).not.toBeInTheDocument();fireEvent.click(screen.getByRole("button",{name:"Read original EPUB"}));expect(screen.getByRole("dialog",{name:book.title})).toBeInTheDocument();fireEvent.click(screen.getByRole("button",{name:"Close book"}));fireEvent.change(screen.getByRole("searchbox",{name:"Search book text"}),{target:{value:"subnet"}});fireEvent.click(screen.getByRole("button",{name:"Search"}));await waitFor(()=>expect(queries.search).toHaveBeenCalledWith("subnet",book.slug));expect(screen.queryByText(/Core 1|Core 2|Both exams/)).not.toBeInTheDocument();expect(studyPost).not.toHaveBeenCalled();});
 it("offers only the active learning workspace without legacy automatic timing claims",()=>{mount(<NetworkMore/>);expect(screen.getByRole("link",{name:/Network. course/})).toHaveAttribute("href","/network-plus");expect(screen.queryByText(/Alpha|A\+|Cloud Practitioner|automatically on active study screens/)).not.toBeInTheDocument();});
 it("continues with the next unfinished real topic and preserves recorded activity",async()=>{
  vi.mocked(studyGet).mockImplementation(async path=>{
    if(path==="network-course")return {...course,progress:{state:{cursor:"intro",completed:["intro"]}}} as never;
    if(path==="network-course/watch-summary")return {watch:{watchSeconds:84,uniqueContentSeconds:80},study:{studySeconds:120}} as never;
    throw Error(`Unexpected API: ${path}`);
  });
  mount(<NetworkHome/>);
  expect(await screen.findByRole("heading",{name:"Networking topic 1"})).toBeInTheDocument();
  expect(screen.getByRole("link",{name:/Continue your course/})).toHaveAttribute("href","/network-plus/topic-1");
  expect(screen.getByText("1 / 26")).toBeInTheDocument();
  expect(screen.getByText("2:00")).toBeInTheDocument();
  expect(screen.getByText("1:24")).toBeInTheDocument();
  expect(studyPost).not.toHaveBeenCalled();
 });

});
