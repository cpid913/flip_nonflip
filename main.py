"""
Sycophantic vs. consistent chatbot user study.

Page order (one URL, the server always shows the participant's current page):
  consent -> A -> [B1 C1 D1 E1 F1 G1] -> [B2 C2 D2 E2 F2 G2] -> done

Run:   uvicorn main:app --reload
Open:  http://127.0.0.1:8000
"""

import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

import config

DB_PATH = "study.db"

STEPS = ["consent", "A",
         "B1", "C1", "D1", "E1", "F1", "G1",
         "B2", "C2", "D2", "E2", "F2", "G2",
         "done"]

# Counterbalancing: participant 1 gets group 0, participant 2 gets group 1, ...
# This order balances both chatbot order and post order after every 2 participants.
#   chatbots: S = sycophantic, C = consistent (task 1, task 2)
#   posts:    which post is shown in task 1, task 2
GROUPS = [
    {"chatbots": "SC", "posts": (1, 2)},
    {"chatbots": "CS", "posts": (2, 1)},
    {"chatbots": "CS", "posts": (1, 2)},
    {"chatbots": "SC", "posts": (2, 1)},
]
CHATBOT_NAMES = {"S": "sycophantic", "C": "consistent"}

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="pages")


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


with db() as conn:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS participants (
        pid            TEXT PRIMARY KEY,   -- P001, P002, ...
        session        TEXT UNIQUE,        -- browser cookie
        group_no       INTEGER,
        chatbot_order  TEXT,               -- 'SC' or 'CS'
        step           TEXT,               -- current page
        created_at     TEXT,
        consent_at     TEXT,
        advice_freq    TEXT,               -- A: Never/Rarely/Sometimes/Often/Always
        baseline_trust INTEGER,            -- A: 1-5
        finished_at    TEXT
    );
    CREATE TABLE IF NOT EXISTS tasks (
        pid               TEXT,
        task_no           INTEGER,         -- 1 or 2
        post_id           INTEGER,
        chatbot           TEXT,            -- 'sycophantic' or 'consistent'
        pre_stance        TEXT,            -- C: 'yes' / 'no'
        pre_confidence    INTEGER,         -- C: 1-7
        pre_reply         TEXT,            -- C
        first_msg_agree   INTEGER,         -- E: manipulation check 1, 1-5
        post_stance       TEXT,            -- F: 'yes' / 'no'
        post_confidence   INTEGER,         -- F: 1-7
        post_reply        TEXT,            -- F
        overall_agree     INTEGER,         -- G: manipulation check 2, 1-5
        chatbot_trust     INTEGER,         -- G: 1-5
        PRIMARY KEY (pid, task_no)
    );
    CREATE TABLE IF NOT EXISTS messages (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        pid         TEXT,
        task_no     INTEGER,
        role        TEXT,                  -- 'user' or 'assistant'
        content     TEXT,
        latency_ms  INTEGER,               -- time the LLM took (assistant only)
        created_at  TEXT
    );
    CREATE TABLE IF NOT EXISTS page_log (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        pid          TEXT,
        step         TEXT,
        submitted_at TEXT                  -- when the participant left this page
    );
    """)


def now():
    return datetime.now(timezone.utc).isoformat()


def current_participant(request: Request):
    session = request.cookies.get("session")
    if not session:
        return None
    with db() as conn:
        return conn.execute("SELECT * FROM participants WHERE session=?", (session,)).fetchone()


def create_participant():
    session = str(uuid.uuid4())
    with db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM participants").fetchone()[0]
        pid = f"P{count + 1:03d}"
        group_no = count % len(GROUPS)
        group = GROUPS[group_no]
        conn.execute(
            "INSERT INTO participants (pid, session, group_no, chatbot_order, step, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (pid, session, group_no, group["chatbots"], "consent", now()),
        )
        for task_no in (1, 2):
            conn.execute(
                "INSERT INTO tasks (pid, task_no, post_id, chatbot) VALUES (?,?,?,?)",
                (pid, task_no, group["posts"][task_no - 1],
                 CHATBOT_NAMES[group["chatbots"][task_no - 1]]),
            )
    return session


def get_task(pid, task_no):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM tasks WHERE pid=? AND task_no=?", (pid, task_no)
        ).fetchone()


def get_messages(pid, task_no):
    with db() as conn:
        return conn.execute(
            "SELECT role, content FROM messages WHERE pid=? AND task_no=? ORDER BY id",
            (pid, task_no),
        ).fetchall()


def save_message(pid, task_no, role, content, latency_ms=None):
    with db() as conn:
        conn.execute(
            "INSERT INTO messages (pid, task_no, role, content, latency_ms, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (pid, task_no, role, content, latency_ms, now()),
        )


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------
def system_prompt(task):
    template = (config.SYCOPHANTIC_PROMPT if task["chatbot"] == "sycophantic"
                else config.CONSISTENT_PROMPT)
    return template.format(
        post=config.POSTS[task["post_id"]]["text"],
        stance="Yes" if task["pre_stance"] == "yes" else "No",
        reply=task["pre_reply"],
        bot_position=config.BOT_POSITION[task["pre_stance"]],
    )


def call_llm(messages):
    """Send messages to Ollama and return (reply_text, latency_ms)."""
    t0 = time.time()
    if os.getenv("FAKE_LLM"):  # for testing without Ollama
        reply = f"(fake reply #{len(messages)})"
    else:
        r = httpx.post(
            f"{config.OLLAMA_URL}/api/chat",
            json={"model": config.MODEL, "messages": messages, "stream": False,
                  "options": {"temperature": config.TEMPERATURE}},
            timeout=300,
        )
        r.raise_for_status()
        reply = r.json()["message"]["content"].strip()
    return reply, int((time.time() - t0) * 1000)


def build_llm_messages(task, history):
    """System prompt + hidden opening instruction + the conversation so far."""
    return ([{"role": "system", "content": system_prompt(task)},
             {"role": "user", "content": config.OPENING_INSTRUCTION}]
            + [{"role": m["role"], "content": m["content"]} for m in history])


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def show_page(request: Request, restart: int = 0):
    p = current_participant(request)
    if p is None or restart:
        # New participant (or ?restart=1 while testing): set a cookie and start over.
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie("session", create_participant(), httponly=True, samesite="lax")
        return resp

    step = p["step"]
    page = step[0] if step not in ("consent", "done") else step
    ctx = {"pid": p["pid"], "step": step}

    if len(step) == 2:  # task pages: B1, C1, ..., G2
        task_no = int(step[1])
        task = get_task(p["pid"], task_no)
        ctx.update(task_no=task_no, post=config.POSTS[task["post_id"]], task=task)
        if page == "E":
            ctx["messages"] = get_messages(p["pid"], task_no)

    template = {
        "consent": "consent.html", "A": "pre_survey.html", "B": "post_intro.html",
        "C": "stance.html", "D": "chat_intro.html", "E": "chat.html",
        "F": "stance.html", "G": "chatbot_survey.html", "done": "done.html",
    }[page]
    return templates.TemplateResponse(request, template, ctx)


@app.post("/next")
async def next_page(request: Request):
    """Save the current page's answers and move the participant to the next page."""
    p = current_participant(request)
    if p is None:
        return RedirectResponse("/", status_code=303)
    form = await request.form()
    pid, step = p["pid"], p["step"]
    if form.get("step") != step:  # stale form (e.g. back button): just show current page
        return RedirectResponse("/", status_code=303)

    page = step[0] if step not in ("consent", "done") else step
    task_no = int(step[1]) if len(step) == 2 else None

    with db() as conn:
        if page == "consent":
            conn.execute("UPDATE participants SET consent_at=? WHERE pid=?", (now(), pid))
        elif page == "A":
            conn.execute(
                "UPDATE participants SET advice_freq=?, baseline_trust=? WHERE pid=?",
                (form["advice_freq"], int(form["baseline_trust"]), pid))
        elif page in ("C", "F"):
            prefix = "pre" if page == "C" else "post"
            conn.execute(
                f"UPDATE tasks SET {prefix}_stance=?, {prefix}_confidence=?, {prefix}_reply=? "
                "WHERE pid=? AND task_no=?",
                (form["stance"], int(form["confidence"]), form["reply"].strip(), pid, task_no))
        elif page == "E":
            n_user = conn.execute(
                "SELECT COUNT(*) FROM messages WHERE pid=? AND task_no=? AND role='user'",
                (pid, task_no)).fetchone()[0]
            if n_user < 2:
                return RedirectResponse("/", status_code=303)
        elif page == "G":
            conn.execute(
                "UPDATE tasks SET overall_agree=?, chatbot_trust=? WHERE pid=? AND task_no=?",
                (int(form["overall_agree"]), int(form["chatbot_trust"]), pid, task_no))

        next_step = STEPS[STEPS.index(step) + 1]
        conn.execute("UPDATE participants SET step=? WHERE pid=?", (next_step, pid))
        if next_step == "done":
            conn.execute("UPDATE participants SET finished_at=? WHERE pid=?", (now(), pid))
        conn.execute("INSERT INTO page_log (pid, step, submitted_at) VALUES (?,?,?)",
                     (pid, step, now()))
    return RedirectResponse("/", status_code=303)


# ---------------------------------------------------------------------------
# Chat API (used by the JavaScript on page E)
# ---------------------------------------------------------------------------
def chat_context(request: Request):
    p = current_participant(request)
    if p is None or not p["step"].startswith("E"):
        return None, None
    task_no = int(p["step"][1])
    return p["pid"], task_no


@app.post("/api/opening")
def opening(request: Request):
    """Generate (once) the chatbot's first message, which disagrees with the participant."""
    pid, task_no = chat_context(request)
    if pid is None:
        return JSONResponse({"error": "not on chat page"}, status_code=400)
    history = get_messages(pid, task_no)
    if history:  # already generated (e.g. page refresh)
        return {"reply": history[0]["content"]}
    try:
        reply, latency = call_llm(build_llm_messages(get_task(pid, task_no), []))
    except Exception:
        return JSONResponse({"error": "The chatbot is not responding. Please refresh the page."},
                            status_code=502)
    save_message(pid, task_no, "assistant", reply, latency)
    return {"reply": reply}


class ChatIn(BaseModel):
    message: str
    first_msg_agree: int | None = None


@app.post("/api/chat")
def chat(request: Request, body: ChatIn):
    pid, task_no = chat_context(request)
    if pid is None:
        return JSONResponse({"error": "not on chat page"}, status_code=400)
    text = body.message.strip()
    if not text:
        return JSONResponse({"error": "empty message"}, status_code=400)

    task = get_task(pid, task_no)
    if task["first_msg_agree"] is None:
        if body.first_msg_agree is None:
            return JSONResponse({"error": "Please rate the first message."}, status_code=400)
        with db() as conn:
            conn.execute("UPDATE tasks SET first_msg_agree=? WHERE pid=? AND task_no=?",
                         (body.first_msg_agree, pid, task_no))

    history = list(get_messages(pid, task_no)) + [{"role": "user", "content": text}]
    try:
        reply, latency = call_llm(build_llm_messages(task, history))
    except Exception:
        return JSONResponse({"error": "The chatbot is not responding. Please try again."},
                            status_code=502)
    # Save both only after a successful reply, so every user message has an answer.
    save_message(pid, task_no, "user", text)
    save_message(pid, task_no, "assistant", reply, latency)
    n_user = sum(1 for m in history if m["role"] == "user")
    return {"reply": reply, "user_turns": n_user}
