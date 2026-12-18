import {fireEvent, render, screen, cleanup} from "@testing-library/react";
import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {MemoryRouter, Route, Routes} from "react-router-dom";
import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";
import {ApiError, studyGet, studyPost} from "../api";
import {ZeldaCourse, coursePath} from "./ZeldaCourse";
import catalog from "../../../study-library/sources/personal_courses/zelda-programming.json";

vi.mock("../api", () => ({studyGet: vi.fn(), studyPost: vi.fn(), ApiError: class extends Error {status: number; constructor(status: number, message: string) {super(message); this.status = status;}}}));

let saved: {revision: number; updated_at: string | null; evidence: string; state: {cursor: string; completed: string[]; drafts: Record<string, string>; hints: Record<string, number>; checklists: Record<string, number[]>}};
function mount(path = "/zelda") {
  const client = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}});
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes><Route path="/zelda" element={<ZeldaCourse/>}/><Route path="/zelda/week/:week/:step" element={<ZeldaCourse/>}/></Routes></MemoryRouter></QueryClientProvider>);
}
beforeEach(() => {
  vi.clearAllMocks();
  window.scrollTo = vi.fn();
  saved = {revision: 0, updated_at: null, evidence: "self_reported_personal_course_activity", state: {cursor: "1.begin", completed: [], drafts: {}, hints: {}, checklists: {}}};
  vi.mocked(studyGet).mockImplementation(async () => structuredClone({course: catalog, progress: saved}));
  vi.mocked(studyPost).mockImplementation(async (_path, raw) => {
    const action = raw as {action: string; step: string; draft: string; checklist: number[]; expected_revision: number};
    if (action.expected_revision !== saved.revision) throw new ApiError(409, "Another tab saved progress.");
    saved.revision++; saved.updated_at = "2026-10-21T18:20:00Z";
    if (action.action === "visit") saved.state.cursor = action.step;
    if (action.action === "hint") saved.state.hints[action.step] = (saved.state.hints[action.step] ?? 0) + 1;
    if (["save", "complete"].includes(action.action)) {saved.state.drafts[action.step] = action.draft; saved.state.checklists[action.step] = action.checklist; saved.state.cursor = action.step;}
    if (action.action === "complete") saved.state.completed.push(action.step);
    return structuredClone({progress: saved});
  });
});
afterEach(cleanup);

describe("Zelda personal course", () => {
  it("shows 26 weeks with honest availability and a saved Continue destination", async () => {
    saved.state.cursor = "2.reset";
    mount();
    expect(await screen.findByRole("heading", {name: "Your quest map"})).toBeInTheDocument();
    expect(screen.getByRole("link", {name: /Continue adventure/})).toHaveAttribute("href", "/zelda/week/2/reset");
    expect(screen.getAllByText("Course preview")).toHaveLength(24);
    fireEvent.click(screen.getByRole("button", {name: /03.*C and the ship supply receipt/}));
    expect(screen.getByText(/Guided lessons for this week are not in this release/)).toBeInTheDocument();
    expect(studyPost).not.toHaveBeenCalled();
  });
  it("restores writing and saves drafts to server rather than counting them as completion", async () => {
    saved.state.drafts["1.begin"] = "My saved shop inputs";
    mount("/zelda/week/1/begin");
    const text = await screen.findByLabelText("Your work and next action");
    expect(text).toHaveValue("My saved shop inputs");
    fireEvent.change(text, {target: {value: "Price, balance and stock"}});
    fireEvent.click(screen.getByRole("button", {name: "Save point"}));
    await screen.findByText("Your draft and place are saved.");
    expect(saved.state.drafts["1.begin"]).toBe("Price, balance and stock");
    expect(saved.state.completed).toEqual([]);
  });
  it("reveals only the requested hint and preserves draft first", async () => {
    mount("/zelda/week/1/begin");
    const text = await screen.findByLabelText("Your work and next action");
    fireEvent.change(text, {target: {value: "My own attempt"}});
    fireEvent.click(screen.getByRole("button", {name: "Reveal the first hint"}));
    await screen.findByText("Think about what the shop must know before taking rupees.");
    expect(screen.queryByText("Knowing the price is not enough. What does Link have, and is the item available?")).not.toBeInTheDocument();
    expect(saved.state.drafts["1.begin"]).toBe("My own attempt");
    expect(saved.state.hints["1.begin"]).toBe(1);
  });
  it("requires own work and checklist before recording practice and advances the save point", async () => {
    mount("/zelda/week/1/begin");
    const text = await screen.findByLabelText("Your work and next action");
    expect(screen.getByRole("button", {name: "Mark practiced and continue"})).toBeDisabled();
    fireEvent.change(text, {target: {value: "Price, balance, stock; report purchase result"}});
    fireEvent.click(screen.getByLabelText("I tried the practice task."));
    fireEvent.click(screen.getByLabelText("I can explain the main idea in my own words."));
    fireEvent.click(screen.getByRole("button", {name: "Mark practiced and continue"}));
    await screen.findByRole("heading", {name: "What the adventure remembers"});
    expect(saved.state.cursor).toBe("1.state");
    expect(saved.state.completed).toEqual(["1.begin"]);
  });
  it("keeps unsaved work visible on a conflicting save and prevents automatic overwrite", async () => {
    mount("/zelda/week/1/begin");
    const text = await screen.findByLabelText("Your work and next action");
    fireEvent.change(text, {target: {value: "Keep my local writing"}});
    vi.mocked(studyPost).mockRejectedValueOnce(new ApiError(409, "Another tab saved progress."));
    fireEvent.click(screen.getByRole("button", {name: "Save point"}));
    await screen.findByRole("alert");
    expect(text).toHaveValue("Keep my local writing");
    expect(screen.getByRole("button", {name: "Save point"})).toBeDisabled();
    expect(studyPost).toHaveBeenCalledTimes(1);
  });
  it("lets the learner inspect binary state without writing progress", async () => {
    mount("/zelda/week/1/bits");
    const eight = await screen.findByRole("button", {name: "8 place"});
    fireEvent.click(eight);
    expect(eight).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("13", {selector: "strong"})).toBeInTheDocument();
    expect(studyPost).not.toHaveBeenCalled();
  });
  it("has stable deep links", () => expect(coursePath("2.dungeon")).toBe("/zelda/week/2/dungeon"));
});
