"""
routers/chat.py

POST /chat        — send a message, get matched trials + AI response
POST /chat/new    — start a fresh session
GET  /chat/:id    — retrieve session history
"""

import uuid
import json
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import psycopg2
import psycopg2.extras

from services.intent_parser import parse_intent, generate_response
from services.matcher import match_trials

import os
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:cliniq@localhost:5432/cliniq")

router = APIRouter(prefix="/chat", tags=["chat"])


# ── Request / Response models ─────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None   # omit to start a new session


class TrialResult(BaseModel):
    nct_id: str
    title: str
    phase: str | None
    status: str | None
    conditions: list[str]
    sponsor: str | None
    overall_score: float
    semantic_score: float | None
    criteria_breakdown: dict
    locations: list | None


class ChatResponse(BaseModel):
    session_id: str
    assistant_message: str
    active_filters: dict
    trials: list[TrialResult]
    total_found: int


# ── DB helpers ────────────────────────────────────────────────────────────────

def get_conn():
    conn = psycopg2.connect(DATABASE_URL)
    psycopg2.extras.register_uuid()
    return conn


def load_session(session_id: str) -> dict | None:
    conn = get_conn()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id, messages, active_filters FROM chat_sessions WHERE id = %s",
                (session_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "id": str(row["id"]),
                "messages": row["messages"] if isinstance(row["messages"], list) else json.loads(row["messages"]),
                "active_filters": row["active_filters"] if isinstance(row["active_filters"], dict) else json.loads(row["active_filters"]),
            }
    finally:
        conn.close()


def save_session(session_id: str, messages: list, active_filters: dict):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chat_sessions (id, messages, active_filters, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (id) DO UPDATE SET
                    messages       = EXCLUDED.messages,
                    active_filters = EXCLUDED.active_filters,
                    updated_at     = NOW()
                """,
                (
                    session_id,
                    json.dumps(messages),
                    json.dumps(active_filters),
                ),
            )
        conn.commit()
    finally:
        conn.close()


def save_match_results(session_id: str, trials: list[dict], conn):
    """Persist match results for this turn so they can be referenced later."""
    with conn.cursor() as cur:
        # Clear previous results for this session turn
        cur.execute("DELETE FROM match_results WHERE session_id = %s", (session_id,))

        for trial in trials:
            cur.execute(
                """
                INSERT INTO match_results
                    (id, session_id, trial_id, overall_score, hard_filter_pass,
                     semantic_score, criteria_breakdown, matched_at)
                SELECT %s, %s, id, %s, %s, %s, %s, NOW()
                FROM clinical_trials WHERE nct_id = %s
                ON CONFLICT (session_id, trial_id) DO UPDATE SET
                    overall_score      = EXCLUDED.overall_score,
                    semantic_score     = EXCLUDED.semantic_score,
                    criteria_breakdown = EXCLUDED.criteria_breakdown,
                    matched_at         = NOW()
                """,
                (
                    str(uuid.uuid4()),
                    session_id,
                    trial["overall_score"],
                    trial["hard_filter_pass"],
                    trial.get("semantic_score"),
                    json.dumps(trial["criteria_breakdown"]),
                    trial["nct_id"],
                ),
            )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/new")
def new_session():
    """Create a blank session and return its ID."""
    session_id = str(uuid.uuid4())
    save_session(session_id, [], {})
    return {"session_id": session_id}


@router.get("/{session_id}")
def get_session(session_id: str):
    """Return full message history for a session."""
    session = load_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.post("", response_model=ChatResponse)
def chat(req: ChatRequest):
    """
    Main chat endpoint.

    Flow:
      1. Load or create session
      2. Parse intent → structured filters (merges with existing session filters)
      3. Run two-stage matcher
      4. Generate natural-language response
      5. Persist updated session + match results
      6. Return response + trial cards
    """
    # ── 1. Session ────────────────────────────────────────────────────────────
    if req.session_id:
        session = load_session(req.session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found. Start a new one.")
    else:
        session = {
            "id": str(uuid.uuid4()),
            "messages": [],
            "active_filters": {},
        }

    session_id = session["id"]
    messages = session["messages"]
    current_filters = session["active_filters"]

    # Build history in LLM message format (exclude system messages)
    llm_history = [
        {"role": m["role"], "content": m["content"]}
        for m in messages
        if m["role"] in ("user", "assistant")
    ]

    # ── 2. Intent parsing ─────────────────────────────────────────────────────
    new_filters = parse_intent(
        user_message=req.message,
        conversation_history=llm_history,
        current_filters=current_filters,
    )

    # Merge: new filters override old ones only where non-null
    merged_filters = {**current_filters}
    for k, v in new_filters.items():
        if v is not None:
            merged_filters[k] = v

    # ── 3. Match trials ───────────────────────────────────────────────────────
    matched = match_trials(merged_filters, top_n=20)

    # ── 4. Generate response ──────────────────────────────────────────────────
    assistant_text = generate_response(
        user_message=req.message,
        filters=merged_filters,
        matched_trials=matched,
        conversation_history=llm_history,
    )

    # ── 5. Persist ────────────────────────────────────────────────────────────
    now = datetime.now(timezone.utc).isoformat()
    messages.append({"role": "user", "content": req.message, "timestamp": now})
    messages.append({"role": "assistant", "content": assistant_text, "timestamp": now})
    save_session(session_id, messages, merged_filters)

    if matched:
        conn = get_conn()
        try:
            save_match_results(session_id, matched, conn)
            conn.commit()
        finally:
            conn.close()

    # ── 6. Return ─────────────────────────────────────────────────────────────
    trial_results = [
        TrialResult(
            nct_id=t["nct_id"],
            title=t["title"],
            phase=t.get("phase"),
            status=t.get("status"),
            conditions=t.get("conditions") or [],
            sponsor=t.get("sponsor"),
            overall_score=t["overall_score"],
            semantic_score=t.get("semantic_score"),
            criteria_breakdown=t.get("criteria_breakdown", {}),
            locations=t.get("locations"),
        )
        for t in matched
    ]

    return ChatResponse(
        session_id=session_id,
        assistant_message=assistant_text,
        active_filters=merged_filters,
        trials=trial_results,
        total_found=len(trial_results),
    )
