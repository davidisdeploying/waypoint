import {cleanup,render,screen,waitFor} from "@testing-library/react";
import {createMemoryRouter,RouterProvider} from "react-router-dom";
import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {afterEach,beforeEach,describe,expect,it,vi} from "vitest";
import {AppShell} from "./AppShell";
import {getWaypointState,queries} from "./api";
vi.mock("./api",()=>({getWaypointState:vi.fn(),queries:{dailySession:vi.fn(),studyGoal:vi.fn(),startDailySession:vi.fn()}}));
vi.mock("./watchTelemetry",()=>({startWatchSync:vi.fn(()=>()=>{})}));
afterEach(()=>{cleanup();vi.clearAllMocks();});
beforeEach(()=>{vi.mocked(getWaypointState).mockResolvedValue({state:{degreePlan:{studyPlan:{hoursPerWeek:5}}}} as never);});
describe("AppShell",()=>{
 it("renders the Field Guide navigation without starting a study session",async()=>{
  const router=createMemoryRouter([{path:"/",element:<AppShell/>,children:[{index:true,element:<p>Home content</p>}]}]);
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,staleTime:Infinity}}})}><RouterProvider router={router}/></QueryClientProvider>);
  for(const label of ["Read","Recall","Journal","Contents","Library","Notebook","Companion","Settings"])expect(screen.getByRole("link",{name:label})).toBeInTheDocument();
  expect(screen.getByRole("link",{name:"Read"})).toHaveAttribute("href","/network-plus");expect(screen.getByRole("link",{name:"Recall"})).toHaveAttribute("href","/mastery");expect(screen.getByRole("link",{name:"Journal"})).toHaveAttribute("href","/journey");expect(screen.getByRole("link",{name:"Contents"})).toHaveAttribute("href","/");expect(screen.queryByRole("link",{name:/Zelda/})).not.toBeInTheDocument();expect(screen.queryByRole("timer")).not.toBeInTheDocument();
  await waitFor(()=>expect(getWaypointState).toHaveBeenCalled());expect(queries.dailySession).not.toHaveBeenCalled();expect(queries.studyGoal).not.toHaveBeenCalled();expect(queries.startDailySession).not.toHaveBeenCalled();
 });
});

it("points Read and the plan label at the current Cloud certification",async()=>{vi.mocked(getWaypointState).mockResolvedValue({state:{networkWorkspace:{mode:"cloud-practitioner"},degreePlan:{studyPlan:{hoursPerWeek:5}}}} as never);const router=createMemoryRouter([{path:"/",element:<AppShell/>,children:[{index:true,element:<p>Cloud home</p>}]}]);render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><RouterProvider router={router}/></QueryClientProvider>);await waitFor(()=>expect(screen.getByRole("link",{name:"Read"})).toHaveAttribute("href","/study"));expect(screen.getByText("Cloud Practitioner · 5 hours/week planned")).toBeInTheDocument();expect(queries.startDailySession).not.toHaveBeenCalled();});
