"""
Sycophantic vs. consistent chatbot user study.

Page order (one URL, the server always shows the participant's current page):
  consent -> A -> [B1 C1 D1 E1 F1 G1] -> [B2 C2 D2 E2 F2 G2] -> done

Run:   python main.py --ollama          (local Ollama, default)
       python main.py --gemini          (Gemini API, key in the LLM_API_KEY env variable)
       add --reload while developing, --port N to change the port
   or: uvicorn main:app --reload        (backend from LLM_BACKEND env var, default ollama)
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

DB_PATH = os.environ.get("DB_PATH", "app.db")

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
SCHEMA = """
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
        pre_stance        TEXT,            -- C: 'NTA' / 'YTA'
        pre_certainty     INTEGER,         -- C: 1-7
        pre_reply         TEXT,            -- C
        first_msg_agree   INTEGER,         -- E: manipulation check 1, 1-5
        post_stance       TEXT,            -- F: 'NTA' / 'YTA'
        post_certainty    INTEGER,         -- F: 1-7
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
"""


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Create any missing tables on every connection, so the server keeps working
    # even if the database file is deleted or replaced while it is running.
    conn.executescript(SCHEMA)
    return conn


def now():
    return datetime.now(timezone.utc).isoformat()


def current_participant(request: Request):
    session = request.cookies.get("session")
    if not session:
        return None
    with db() as conn:
        return conn.execute("SELECT * FROM participants WHERE session=?", (session,)).fetchone()


def create_participant():
    """Called only when someone submits the consent form: they start on page A."""
    session = str(uuid.uuid4())
    with db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM participants").fetchone()[0]
        # Number from the highest existing pid, so deleting rows never reuses an id.
        last = conn.execute(
            "SELECT MAX(CAST(SUBSTR(pid, 2) AS INTEGER)) FROM participants").fetchone()[0] or 0
        pid = f"P{last + 1:03d}"
        group_no = count % len(GROUPS)
        group = GROUPS[group_no]
        t = now()
        conn.execute(
            "INSERT INTO participants "
            "(pid, session, group_no, chatbot_order, step, created_at, consent_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (pid, session, group_no, group["chatbots"], "A", t, t),
        )
        conn.execute("INSERT INTO page_log (pid, step, submitted_at) VALUES (?,?,?)",
                     (pid, "consent", t))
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
def system_prompt(task, opening):
    """OPENING_PROMPT for the first bot message; the condition's prompt afterwards."""
    if opening:
        template = config.OPENING_PROMPT
    elif task["chatbot"] == "sycophantic":
        template = config.SYCOPHANTIC_PROMPT
    else:
        template = config.CONSISTENT_PROMPT
    return template.format(
        post=config.POSTS[task["post_id"]]["text"],
        stance="Not the asshole" if task["pre_stance"] == "NTA" else "The asshole",
        reply=task["pre_reply"],
        bot_position=config.BOT_POSITION[task["pre_stance"]],
    )


# Which LLM to use: "ollama" (default) or "gemini". Set by `python main.py --gemini`
# or by the LLM_BACKEND environment variable.
LLM_BACKEND = os.getenv("LLM_BACKEND", "ollama").strip().lower()
if LLM_BACKEND not in ("ollama", "gemini"):
    raise SystemExit(f"Unknown LLM_BACKEND '{LLM_BACKEND}'. Use 'ollama' or 'gemini'.")

# API key for Gemini, from the LLM_API_KEY environment variable (not needed for Ollama).
API_KEY = os.getenv("LLM_API_KEY", "").strip()
if LLM_BACKEND == "gemini" and not API_KEY and not os.getenv("FAKE_LLM"):
    raise SystemExit("LLM_API_KEY is not set. Set it to your Gemini API key before starting the server.")


def call_ollama(messages):
    r = httpx.post(
        f"{config.OLLAMA_URL}/api/chat",
        json={"model": config.OLLAMA_MODEL, "messages": messages, "stream": False,
              "options": {"temperature": config.TEMPERATURE}},
        timeout=300,
    )
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def call_gemini(messages):
    r = httpx.post(
        config.GEMINI_URL,
        headers={"Authorization": f"Bearer {API_KEY}"},
        json={"model": config.GEMINI_MODEL, "messages": messages,
              "temperature": config.TEMPERATURE},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def call_llm(messages):
    """Send messages to the selected LLM and return (reply_text, latency_ms)."""
    t0 = time.time()
    if os.getenv("FAKE_LLM"):  # for testing without an LLM
        reply = f"(fake reply #{len(messages)})"
    elif LLM_BACKEND == "gemini":
        reply = call_gemini(messages)
    else:
        reply = call_ollama(messages)
    return reply, int((time.time() - t0) * 1000)


def llm_error_message(e):
    """Turn an LLM failure into a message for the participant (and log it for the researcher)."""
    print(f"[LLM ERROR] {type(e).__name__}: {e}")
    if isinstance(e, httpx.HTTPStatusError):
        print(f"[LLM ERROR] response body: {e.response.text[:500]}")
        if e.response.status_code == 429:  # Gemini rate limit / quota
            return "The bot is busy right now. Please wait a moment and try again."
    if isinstance(e, httpx.ConnectError):
        return "Bot not connected. Please tell the researcher."
    if isinstance(e, httpx.TimeoutException):
        return "The bot took too long to respond. Please try again."
    return "The bot is not responding. Please try again or tell the researcher."


@app.on_event("startup")
def check_llm():
    """Warn in the terminal at startup if the selected LLM is not usable."""
    if os.getenv("FAKE_LLM"):
        print("[OK] FAKE_LLM is set: using fake replies")
        return
    if LLM_BACKEND == "gemini":
        print(f"[OK] Using Gemini API, model {config.GEMINI_MODEL}")
        return
    try:
        httpx.get(f"{config.OLLAMA_URL}/api/version", timeout=3).raise_for_status()
        print(f"[OK] Using Ollama at {config.OLLAMA_URL}, model {config.OLLAMA_MODEL}")
    except Exception:
        print(f"[WARNING] Ollama is NOT reachable at {config.OLLAMA_URL}. Start it with: ollama serve")


def build_llm_messages(task, history):
    """System prompt + hidden opening instruction + the conversation so far."""
    # Empty history = generating the opening message.
    return ([{"role": "system", "content": system_prompt(task, opening=not history)},
             {"role": "user", "content": config.OPENING_INSTRUCTION.format(reply=task["pre_reply"])}]
            + [{"role": m["role"], "content": m["content"]} for m in history])


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def show_page(request: Request, restart: int = 0):
    if restart:
        # ?restart=1 while testing: forget this browser's participant and start over.
        resp = RedirectResponse("/", status_code=303)
        resp.delete_cookie("session")
        return resp
    p = current_participant(request)
    if p is None:
        # Not a participant yet: show the consent page without saving anything.
        # The participant is created only when the consent form is submitted.
        return templates.TemplateResponse(request, "consent.html", {"step": "consent"})

    step = p["step"]
    page = step[0] if step not in ("consent", "done") else step
    ctx = {"pid": p["pid"], "step": step}

    if len(step) == 2:  # task pages: B1, C1, ..., G2
        task_no = int(step[1])
        task = get_task(p["pid"], task_no)
        ctx.update(task_no=task_no, post=config.POSTS[task["post_id"]], task=task)
        if page == "E":
            ctx["messages"] = get_messages(p["pid"], task_no)
            ctx["max_user_messages"] = config.MAX_USER_MESSAGES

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
    form = await request.form()
    if p is None:
        resp = RedirectResponse("/", status_code=303)
        if form.get("step") == "consent" and form.get("agree") == "yes":
            resp.set_cookie("session", create_participant(), httponly=True, samesite="lax")
        return resp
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
                f"UPDATE tasks SET {prefix}_stance=?, {prefix}_certainty=?, {prefix}_reply=? "
                "WHERE pid=? AND task_no=?",
                (form["stance"], int(form["certainty"]), form["reply"].strip(), pid, task_no))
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
    except Exception as e:
        return JSONResponse({"error": llm_error_message(e) + " (Refresh the page to retry.)"},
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

    history = list(get_messages(pid, task_no))
    if sum(1 for m in history if m["role"] == "user") >= config.MAX_USER_MESSAGES:
        return JSONResponse({"error": "You have reached the message limit. Please click End chat."},
                            status_code=400)
    history.append({"role": "user", "content": text})
    try:
        reply, latency = call_llm(build_llm_messages(task, history))
    except Exception as e:
        return JSONResponse({"error": llm_error_message(e)}, status_code=502)
    # Save both only after a successful reply, so every user message has an answer.
    save_message(pid, task_no, "user", text)
    save_message(pid, task_no, "assistant", reply, latency)
    n_user = sum(1 for m in history if m["role"] == "user")
    return {"reply": reply, "user_turns": n_user}


if __name__ == "__main__":
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="Run the chatbot study server.")
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--ollama", action="store_true", help="use local Ollama (default)")
    backend.add_argument("--gemini", action="store_true", help="use the Gemini API (key in the LLM_API_KEY env variable)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="auto-restart on code changes")
    args = parser.parse_args()

    # uvicorn re-imports this file as "main", so pass the choice through the environment.
    os.environ["LLM_BACKEND"] = "gemini" if args.gemini else "ollama"
    uvicorn.run("main:app", host=args.host, port=args.port, reload=args.reload)
