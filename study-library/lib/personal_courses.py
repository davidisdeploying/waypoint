"""Versioned personal-course save points; never certification evidence."""
import copy
import json
from functools import lru_cache
from pathlib import Path

from .api_logic import ApiError, now_iso

COURSE_ID = "zelda-programming"
CATALOG = Path(__file__).resolve().parent.parent / "sources/personal_courses/zelda-programming.json"


@lru_cache(maxsize=1)
def catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def step_index():
    return {f"{week['number']}.{step['id']}": step
            for week in catalog()["weeks"] for step in week.get("steps", [])}


def initial_state():
    return {"cursor": "1.begin", "completed": [], "drafts": {}, "hints": {}, "checklists": {}}


def progress(conn):
    row = conn.execute("SELECT * FROM personal_course_progress WHERE course_id = ?", (COURSE_ID,)).fetchone()
    return {"revision": row["revision"] if row else 0,
            "state": json.loads(row["state_json"]) if row else initial_state(),
            "updated_at": row["updated_at"] if row else None,
            "evidence": "self_reported_personal_course_activity"}


def get_course(conn):
    return {"course": catalog(), "progress": progress(conn)}


def save(conn, payload):
    revision = payload.get("expected_revision")
    if type(revision) is not int or revision < 0:
        raise ApiError(400, "expected_revision must be a nonnegative integer")
    action = payload.get("action")
    if action not in {"visit", "save", "hint", "complete"}:
        raise ApiError(400, "unknown course action")
    key = payload.get("step")
    steps = step_index()
    if not isinstance(key, str) or key not in steps:
        raise ApiError(400, "unknown or unavailable lesson step")
    # Lock before checking revision: competing browser tabs cannot overwrite each other.
    conn.execute("BEGIN IMMEDIATE")
    try:
        previous = progress(conn)
        if previous["revision"] != revision:
            raise ApiError(409, "Another tab saved progress. Reload the saved version before saving again.")
        state = copy.deepcopy(previous["state"])
        event = {"step": key}
        if action == "visit":
            state["cursor"] = key
        elif action == "hint":
            state["hints"][key] = min(state["hints"].get(key, 0) + 1, len(steps[key].get("hints", [])))
        else:
            draft = payload.get("draft", "")
            checks = payload.get("checklist", [])
            if not isinstance(draft, str) or len(draft) > 20000:
                raise ApiError(400, "draft must be text of at most 20000 characters")
            allowed = set(range(len(steps[key].get("checklist", []))))
            if not isinstance(checks, list) or any(type(v) is not int or v not in allowed for v in checks):
                raise ApiError(400, "invalid checklist item")
            checks = sorted(set(checks))
            state["drafts"][key] = draft
            state["checklists"][key] = checks
            state["cursor"] = key
            event.update(draft=draft, checklist=checks)
            if action == "complete":
                if set(checks) != allowed:
                    raise ApiError(400, "Review every item in the completion checklist first")
                if steps[key].get("requires_draft") and not draft.strip():
                    raise ApiError(400, "Save your work or reflection before completing this step")
                if key not in state["completed"]:
                    state["completed"].append(key)
        stamp = now_iso()
        new_revision = revision + 1
        conn.execute("INSERT INTO personal_course_progress VALUES (?, ?, ?, ?) "
                     "ON CONFLICT(course_id) DO UPDATE SET revision=excluded.revision, "
                     "state_json=excluded.state_json, updated_at=excluded.updated_at",
                     (COURSE_ID, new_revision, json.dumps(state), stamp))
        conn.execute("INSERT INTO personal_course_events "
                     "(course_id,revision,action,payload_json,created_at) VALUES (?,?,?,?,?)",
                     (COURSE_ID, new_revision, action, json.dumps(event), stamp))
        conn.commit()
        return {"progress": progress(conn)}
    except Exception:
        conn.rollback()
        raise
