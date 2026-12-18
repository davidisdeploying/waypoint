import {useEffect, useRef, useState} from "react";
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {Link, useNavigate, useParams} from "react-router-dom";
import {ApiError, studyGet, studyPost} from "../api";
import "./zelda.css";

type Step = {
  id: string; title: string; minutes: number; paragraphs: string[]; prompt: string;
  code?: string; hints: string[]; checklist: string[]; requires_draft: boolean;
  demo?: "gate" | "bits";
  quiz?: {question: string; choices: string[]; correct: number; explanation: string};
};
type Week = {number: number; title: string; setting: string; focus: string; project: string;
  available: boolean; minutes: number; steps: Step[]};
type Course = {title: string; subtitle: string; description: string; weeks: Week[];
  sources: {title: string; url: string}[]};
export type CourseProgress = {revision: number; updated_at: string | null; evidence: string;
  state: {cursor: string; completed: string[]; drafts: Record<string, string>;
    hints: Record<string, number>; checklists: Record<string, number[]>}};
type Envelope = {course: Course; progress: CourseProgress};
type Action = {action: "visit" | "save" | "hint" | "complete"; step: string; draft?: string; checklist?: number[]};

export function coursePath(key: string) {
  const [week, step] = key.split(".");
  return `/zelda/week/${week}/${step}`;
}

function Crest() {
  return <svg width="32" height="30" viewBox="0 0 40 36" aria-hidden="true"><path fill="currentColor" d="M20 1 30 18H10ZM10 18 20 35H0ZM30 18 40 35H20Z" /></svg>;
}

function Landscape() {
  return <svg className="z-landscape" viewBox="0 0 600 360" aria-hidden="true">
    <defs>
      <linearGradient id="z-sky" x2="0" y2="1"><stop stopColor="#173f37"/><stop offset="1" stopColor="#507561"/></linearGradient>
      <linearGradient id="z-mountain" x2="0" y2="1"><stop stopColor="#88a68b"/><stop offset="1" stopColor="#2b5146"/></linearGradient>
    </defs>
    <rect width="600" height="360" fill="url(#z-sky)"/>
    <circle cx="417" cy="76" r="37" fill="#ead7a0" opacity=".85"/>
    <path d="M0 260 130 83 239 219 326 115 481 277 600 175V360H0Z" fill="url(#z-mountain)"/>
    <path d="m130 83-35 48 35-14 32 6ZM326 115l-29 39 31-14 29 10Z" fill="#e1e6d0" opacity=".75"/>
    <path d="M0 273q112-66 245 16t355-13v84H0Z" fill="#173e33"/>
    <path d="M0 326q173-69 289-17t311-7v58H0Z" fill="#102f29"/>
    <path d="M318 360q74-51 2-75t30-67" fill="none" stroke="#d8c48c" strokeWidth="7" opacity=".6"/>
    <path d="M335 227v-24h33v24m-42 0h51m-42-30 16-17 17 17Z" fill="#c9ba88"/>
    <g fill="#0d2b24"><path d="m55 226-28 76h56Zm0 31-36 74h72ZM511 199l-31 86h62Zm0 35-43 88h86ZM557 254l-22 62h44Z"/></g>
    <g fill="#ead7a0"><circle cx="70" cy="61" r="1.5"/><circle cx="239" cy="49" r="1.5"/><circle cx="523" cy="97" r="1.5"/></g>
  </svg>;
}

function Demo({kind}: {kind: "gate" | "bits"}) {
  const [bits, setBits] = useState([false, true, false, true]);
  const [keys, setKeys] = useState(1);
  const [pressed, setPressed] = useState(false);
  const [opened, setOpened] = useState(false);
  const [result, setResult] = useState("Make a prediction, then try the gate.");
  if (kind === "bits") return <div className="z-demo">
    <span className="z-kicker">Try it · four bit switches</span>
    <div className="z-bits">{[8, 4, 2, 1].map((value, i) => <button key={value} type="button"
      aria-label={`${value} place`} aria-pressed={bits[i]} onClick={() => setBits(bits.map((b, n) => n === i ? !b : b))}>
      <small>{value}</small><strong>{bits[i] ? "1" : "0"}</strong><span>{bits[i] ? "On" : "Off"}</span>
    </button>)}</div>
    <p className="z-demo-result" aria-live="polite">{bits.map(b => b ? "1" : "0").join("")} in binary = <strong>{bits.reduce((sum, b, i) => sum + (b ? [8, 4, 2, 1][i] : 0), 0)}</strong> in decimal</p>
  </div>;
  return <div className="z-demo">
    <span className="z-kicker">Try it · one key and one switch</span>
    <div className="z-demo-controls"><label>Keys <input type="number" min="0" max="3" value={keys} disabled={opened}
      onChange={e => setKeys(Math.max(0, Math.min(3, Number(e.target.value))))} /></label>
      <label><input type="checkbox" checked={pressed} disabled={opened} onChange={e => setPressed(e.target.checked)}/> Switch pressed</label></div>
    <div className="z-actions"><button type="button" className="z-button" disabled={opened} onClick={() => {
      if (pressed && keys > 0) {setKeys(keys - 1); setOpened(true); setResult("OPEN · one key consumed. This attempt has ended.");}
      else setResult("LOCKED · key count unchanged.");
    }}>Try the gate</button><button className="z-button z-secondary" type="button" onClick={() => {setOpened(false); setKeys(1); setPressed(false); setResult("Reset · make another prediction.");}}>Reset example</button></div>
    <p className="z-demo-result" aria-live="polite">{result} Keys remaining: {keys}.</p>
  </div>;
}

function Quiz({quiz}: {quiz: NonNullable<Step["quiz"]>}) {
  const [choice, setChoice] = useState<number | null>(null);
  return <fieldset className="z-quiz"><legend>Pause and predict</legend><p>{quiz.question}</p>
    {quiz.choices.map((text, i) => <label key={text}><input type="radio" name={quiz.question} checked={choice === i} onChange={() => setChoice(i)}/>{text}</label>)}
    {choice !== null && <p className="z-feedback" role="status">{choice === quiz.correct ? "That’s it. " : "Try tracing it once more. "}{quiz.explanation}</p>}
  </fieldset>;
}

function Lesson({week, step, progress, busy, blocked, error, commit, go, reload}: {
  week: Week; step: Step; progress: CourseProgress; busy: boolean; blocked: boolean; error: string;
  commit: (action: Action) => Promise<void>; go: (key: string) => Promise<void>; reload: () => Promise<void>;
}) {
  const key = `${week.number}.${step.id}`;
  const [draft, setDraft] = useState(progress.state.drafts[key] ?? "");
  const [checks, setChecks] = useState<number[]>(progress.state.checklists[key] ?? []);
  const [notice, setNotice] = useState("");
  const autoPaused = useRef(false);
  const rail = useRef<HTMLElement>(null);
  const position = week.steps.findIndex(s => s.id === step.id);
  const hints = progress.state.hints[key] ?? 0;
  const dirty = draft !== (progress.state.drafts[key] ?? "") || JSON.stringify([...checks].sort()) !== JSON.stringify([...(progress.state.checklists[key] ?? [])].sort());
  const done = progress.state.completed.includes(key);
  const ready = checks.length === step.checklist.length && (!step.requires_draft || Boolean(draft.trim()));
  const save = async (complete = false) => {
    await commit({action: complete ? "complete" : "save", step: key, draft, checklist: checks});
    setNotice(complete ? "Practice recorded as your self-report. Your work is saved." : "Your draft and place are saved.");
  };
  useEffect(() => {
    if (blocked) autoPaused.current = true;
    if (!dirty || blocked || autoPaused.current) return;
    const timer = window.setTimeout(() => {void save().catch(() => undefined);}, 1200);
    return () => window.clearTimeout(timer);
  }, [draft, checks, blocked]);
  useEffect(() => {
    const nav = rail.current;
    const current = nav?.querySelector<HTMLElement>('[aria-current="step"]');
    if (nav && current && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = current.offsetLeft - nav.offsetLeft - 12;
  }, [key]);
  const move = async (nextKey: string) => {await save(); await go(nextKey);};
  const handle = (work: () => Promise<void>) => {setNotice(""); void work().catch(() => undefined);};
  return <div className="z-lesson-grid">
    <aside className="z-step-rail"><span className="z-kicker">Week {week.number} · {week.steps.length} steps</span><h2>{week.title}</h2>
      <nav ref={rail} aria-label="Lesson steps">{week.steps.map((s, i) => {
        const target = `${week.number}.${s.id}`;
        return <button type="button" key={s.id} aria-current={target === key ? "step" : undefined} disabled={busy || blocked}
          onClick={() => handle(() => move(target))}><span>{progress.state.completed.includes(target) ? "✓" : String(i + 1).padStart(2, "0")}</span>{s.title}</button>;
      })}</nav>
      <p>One small step is enough today.</p>
    </aside>
    <article className="z-lesson">
      <div className="z-lesson-meta"><span>Quest {week.number} · Step {position + 1}</span><span>About {step.minutes} min</span></div>
      <h1>{step.title}</h1><p className="z-setting">Inspired by {week.setting}</p>
      <div className="z-reading">{step.paragraphs.map((p, i) => <p key={i}>{p}</p>)}</div>
      {step.code && <div className="z-code"><span className="z-kicker">Worked example · {week.number === 2 ? "Scratch style blocks" : "pseudocode"}</span><pre><code>{step.code}</code></pre></div>}
      {step.demo && <Demo kind={step.demo}/>}
      {step.quiz && <Quiz quiz={step.quiz}/>}
      <section className="z-workspace" aria-labelledby="z-practice-title"><span className="z-kicker">Your turn</span><h2 id="z-practice-title">Put the idea to work</h2><p>{step.prompt}</p>
        <label htmlFor="z-draft">Your work and next action</label>
        <textarea id="z-draft" value={draft} maxLength={20000} rows={9} onChange={e => {autoPaused.current = false; setDraft(e.target.value); setNotice("");}}
          placeholder="Write your prediction, pseudocode, test results, or Scratch project link here…"/>
        <div className="z-draft-meta"><span>{draft.length.toLocaleString()} / 20,000 characters</span><span>{dirty ? "Unsaved changes" : progress.state.drafts[key] !== undefined ? "Saved to Waypoint" : "No draft saved yet"}</span></div>
        <p className="z-small">Drafts save after a short pause while connected. Save point saves immediately; continue saves before moving on.</p>
      </section>
      <section className="z-hints"><div><span className="z-kicker">A little guidance</span><h2>Ask for a hint</h2><p>Reveal one nudge at a time. Take another try between hints.</p></div>
        {step.hints.slice(0, hints).map((hint, i) => <div className="z-hint" key={hint}><strong>Hint {i + 1}</strong><p>{hint}</p></div>)}
        <button type="button" className="z-button z-secondary" disabled={busy || blocked || hints >= step.hints.length}
          onClick={() => handle(async () => {await save(); await commit({action: "hint", step: key});})}>{hints >= step.hints.length ? "All hints revealed" : hints ? "Reveal the next hint" : "Reveal the first hint"}</button>
      </section>
      <fieldset className="z-checklist"><legend>Before you leave this step</legend>{step.checklist.map((item, i) => <label key={item}><input type="checkbox" checked={checks.includes(i)} onChange={e => {autoPaused.current = false; setChecks(e.target.checked ? [...checks, i] : checks.filter(n => n !== i));}}/><span>{item}</span></label>)}</fieldset>
      <p className="z-small">Checking off practice is your own report. It does not grade your program or change certification mastery.</p>
      {error && <div className="z-error" role="alert"><p>{error}</p><p>Your writing is still here.</p><button type="button" className="z-button z-secondary" disabled={busy} onClick={() => handle(reload)}>Reload progress and keep my draft</button></div>}
      <div className="z-savebar"><div aria-live="polite">{busy ? "Saving your adventure…" : dirty ? "You have unsaved work." : notice || (done ? "Practice recorded · revisit anytime" : "Your next small step is ready.")}</div>
        <div className="z-actions"><button type="button" className="z-button z-secondary" disabled={busy || blocked} onClick={() => handle(() => save())}>Save point</button>
          <button type="button" className="z-button" disabled={busy || blocked || !ready} onClick={() => handle(async () => {
            await save(true);
            const next = week.steps[position + 1];
            if (next) await go(`${week.number}.${next.id}`);
            else setNotice("This step is recorded. Return to the quest map whenever you are ready.");
          })}>{position === week.steps.length - 1 ? "Record practice" : "Mark practiced and continue"}</button></div>
      </div>
      <div className="z-lesson-bottom"><button type="button" className="z-link" disabled={busy || blocked} onClick={() => handle(async () => {await save(); await go("");})}>Save and return to quest map</button>
        {position < week.steps.length - 1 && <button type="button" className="z-link" disabled={busy || blocked} onClick={() => handle(() => move(`${week.number}.${week.steps[position + 1].id}`))}>Save and read next →</button>}</div>
    </article>
  </div>;
}

export function ZeldaCourse() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const params = useParams();
  const [preview, setPreview] = useState<number | null>(null);
  const previewPanel = useRef<HTMLElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const blocked = useRef(false);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const latest = useRef<Envelope | null>(null);
  const query = useQuery({queryKey: ["zelda-course"], queryFn: () => studyGet<Envelope>("personal-courses/zelda-programming"), refetchOnWindowFocus: false, staleTime: 0});
  useEffect(() => {if (query.data) latest.current = query.data;}, [query.data]);
  useEffect(() => {const previous = document.title; document.title = "The Hero’s Path · Waypoint"; return () => {document.title = previous;};}, []);
  useEffect(() => {if (preview !== null) previewPanel.current?.scrollIntoView?.({block: "center"});}, [preview]);
  const commit = (action: Action): Promise<void> => {
    const operation = queue.current.catch(() => undefined).then(async () => {
      if (blocked.current) throw new Error("Reload saved progress before saving again.");
      if (!latest.current) throw new Error("Course progress is not loaded.");
      setBusy(true); setError("");
      try {
        const saved = await studyPost<{progress: CourseProgress}>("personal-courses/zelda-programming/progress", {...action, expected_revision: latest.current.progress.revision});
        const value = {...latest.current, progress: saved.progress};
        latest.current = value;
        queryClient.setQueryData(["zelda-course"], value);
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) blocked.current = true;
        setError(e instanceof Error ? e.message : "Could not save. Your draft is still here.");
        throw e;
      } finally {setBusy(false);}
    });
    queue.current = operation;
    return operation;
  };
  const reload = async () => {
    const fresh = await query.refetch();
    if (fresh.data && !fresh.error) {latest.current = fresh.data; blocked.current = false; setError("");}
    else throw fresh.error ?? new Error("Progress could not be reloaded.");
  };
  const go = async (key: string) => {
    if (key) await commit({action: "visit", step: key});
    navigate(key ? coursePath(key) : "/zelda");
    window.scrollTo({top: 0, behavior: "instant"});
  };
  const course = query.data?.course;
  const progress = query.data?.progress;
  const week = course?.weeks.find(w => String(w.number) === params.week);
  const step = week?.steps.find(s => s.id === params.step);
  const allSteps = course?.weeks.flatMap(w => w.steps.map(s => `${w.number}.${s.id}`)) ?? [];
  const currentKey = progress && allSteps.includes(progress.state.cursor) ? progress.state.cursor : "1.begin";
  const currentWeek = course?.weeks.find(w => String(w.number) === currentKey.split(".")[0]);
  const currentStep = currentWeek?.steps.find(s => s.id === currentKey.split(".")[1]);
  const practiced = progress?.state.completed.length ?? 0;
  return <>
    <header className="z-topbar"><div className="z-width"><Link to="/" className="z-waypoint">← Waypoint</Link><Link to="/zelda" className="z-brand"><Crest/><span>The Hero’s Path</span></Link><span className="z-top-note">Your programming adventure</span></div></header>
    <div className="z-width z-main">
      {query.isLoading && <div className="z-loading" role="status">Unfolding your quest map…</div>}
      {query.error && <div className="z-error" role="alert"><h1>Your course could not be loaded</h1><p>{query.error.message}</p><button className="z-button" onClick={() => void query.refetch()}>Try again</button></div>}
      {course && progress && (params.week ? (
        week && step ? <Lesson key={`${week.number}.${step.id}`} week={week} step={step} progress={progress} busy={busy} blocked={blocked.current} error={error} commit={commit} go={go} reload={reload}/> : <section className="z-preview"><h1>This lesson is not available yet</h1><p>Weeks 1–2 are ready. Later weeks are curriculum previews.</p><Link className="z-button" to="/zelda">Return to quest map</Link></section>
      ) : <>
        <section className="z-hero"><div className="z-hero-copy"><span className="z-kicker">A Zelda journey into programming</span><h1>Every adventure<br/>begins with<br/><em>one small step.</em></h1><p>{course.description}</p><div className="z-hero-badges"><span>2–3 hours a week</span><span>Your pace, always</span></div></div><Landscape/></section>
        <section className="z-continue"><div className="z-continue-symbol"><Crest/></div><div><span className="z-kicker">{progress.updated_at ? "Your saved adventure" : "Your first quest awaits"}</span><h2>{currentStep?.title}</h2><p>Week {currentWeek?.number} · {currentWeek?.setting} · about {currentStep?.minutes} minutes</p></div><Link className="z-button" to={coursePath(currentKey)}>Continue adventure <span aria-hidden="true">→</span></Link></section>
        <section className="z-map" aria-labelledby="z-map-title"><div className="z-section-heading"><div><span className="z-kicker">The path through Charlie and beyond</span><h2 id="z-map-title">Your quest map</h2><p>26 flexible weeks. Weeks 1–2 are ready to explore.</p></div><div className="z-progress-summary"><strong>{practiced}<span> / {allSteps.length}</span></strong><span>available steps practiced</span><small>Self-reported · no deadlines</small></div></div>
          <div className="z-map-grid">{course.weeks.map(w => {
            const completed = w.steps.filter(s => progress.state.completed.includes(`${w.number}.${s.id}`)).length;
            const started = w.steps.some(s => progress.state.drafts[`${w.number}.${s.id}`] || progress.state.completed.includes(`${w.number}.${s.id}`));
            const complete = w.available && completed === w.steps.length;
            const classes = `z-quest ${w.available ? "z-quest-ready" : "z-quest-preview"} ${complete ? "z-quest-done" : ""}`;
            const inner = <><span className="z-quest-number">{complete ? "✓" : String(w.number).padStart(2, "0")}</span><span className="z-quest-copy"><small>{w.available ? complete ? "Practice recorded" : started ? `${completed}/${w.steps.length} steps practiced` : "Ready to explore" : "Course preview"}</small><strong>{w.title}</strong><span>{w.focus}</span></span><span className="z-quest-arrow" aria-hidden="true">{w.available ? "↗" : "+"}</span></>;
            return w.available ? <Link key={w.number} className={classes} to={coursePath(`${w.number}.${w.steps[0].id}`)}>{inner}</Link> : <button key={w.number} data-preview-week={w.number} type="button" className={classes} aria-expanded={preview === w.number} onClick={() => setPreview(preview === w.number ? null : w.number)}>{inner}</button>;
          })}</div>
          {preview !== null && <section ref={previewPanel} className="z-preview" aria-live="polite"><span className="z-kicker">Week {preview} · curriculum preview</span><h3>{course.weeks[preview - 1].title}</h3><p>Setting: {course.weeks[preview - 1].setting}</p><p>You will study {course.weeks[preview - 1].focus.toLowerCase()} and build {course.weeks[preview - 1].project.toLowerCase()}.</p><p>Guided lessons for this week are not in this release. Your current save point stays where you left it.</p><button className="z-link" type="button" onClick={() => {const button = document.querySelector<HTMLButtonElement>(`[data-preview-week="${preview}"]`); setPreview(null); button?.focus();}}>Close preview</button></section>}
        </section>
        <section className="z-camp"><span className="z-kicker">There is no falling behind</span><h2>A save point, not a streak.</h2><p>Return for ten minutes. Pick up one idea. Leave yourself a next step. Your adventure waits for you.</p></section>
        <footer className="z-sources"><p>An independent personal course inspired by The Legend of Zelda. Original exercises follow CS50’s subject progression. No Harvard credit or Nintendo affiliation.</p><div>{course.sources.map(s => <a key={s.url} href={s.url} target="_blank" rel="noreferrer">{s.title} ↗</a>)}</div></footer>
      </>)}
    </div>
  </>;
}
