"""
services/intent_parser.py

Takes a researcher's natural-language query + the conversation history,
and returns a structured filter dict that the matcher can execute.

Groq is free, fast, and llama-3.3-70b is very good at structured extraction.
Sign up at console.groq.com — takes 2 minutes, no credit card.
"""

import os
import json
import re
from groq import Groq

client = Groq(api_key=os.environ["GROQ_API_KEY"])

# ── The schema the LLM must always return ────────────────────────────────────
FILTER_SCHEMA = {
    "condition": "string or null — medical condition, e.g. 'non-small cell lung cancer'",
    "phase": "list of strings or null — e.g. ['PHASE2'] or ['PHASE1','PHASE2']",
    "status": "string or null — always 'RECRUITING' unless researcher says otherwise",
    "age_min": "integer or null — minimum patient age",
    "age_max": "integer or null — maximum patient age",
    "sex": "string or null — 'MALE', 'FEMALE', or null for any",
    "location_state": "string or null — US state abbreviation e.g. 'KY'",
    "location_city": "string or null",
    "exclude_interventions": "list of strings or null — treatments patient must NOT have had",
    "require_interventions": "list of strings or null — treatments required",
    "keywords": "list of strings or null — any extra free-text search terms",
    "semantic_query": "string — a clean, dense summary of what to semantically search for. Always populated.",
}

SYSTEM_PROMPT = f"""You are a clinical trial search assistant. Your job is to parse a researcher's
query into a structured JSON filter object used to search a trial database.

RULES:
1. Always return ONLY valid JSON — no explanation, no markdown, no backticks.
2. If the researcher refines a previous search (e.g. "narrow to Kentucky"), merge the new
   constraint with the existing filters passed in — do not discard prior filters.
3. If a field is not mentioned, set it to null (don't guess).
4. "semantic_query" must always be populated — write a clean, information-dense sentence
   describing the ideal trial, used for vector similarity search.
5. Phase values must be formatted as: PHASE1, PHASE2, PHASE3, PHASE4, EARLY_PHASE1, NA.

Return exactly this JSON shape:
{json.dumps(FILTER_SCHEMA, indent=2)}
"""


def parse_intent(
    user_message: str,
    conversation_history: list[dict],
    current_filters: dict | None = None,
) -> dict:
    """
    Parse a researcher's message into structured search filters.

    Args:
        user_message: The latest message from the researcher.
        conversation_history: Full prior messages [{role, content}] for context.
        current_filters: The active filters from the previous turn, so refinements
                         (e.g. "also require no prior chemo") merge correctly.

    Returns:
        A dict matching FILTER_SCHEMA with null for unspecified fields.
    """
    # Build a context block so the LLM knows what filters are already active
    context_block = ""
    if current_filters:
        active = {k: v for k, v in current_filters.items() if v is not None}
        if active:
            context_block = (
                f"\n\nCurrently active filters (merge new constraints into these):\n"
                f"{json.dumps(active, indent=2)}"
            )

    # Only pass the last 6 messages to keep the prompt lean
    recent_history = conversation_history[-6:] if conversation_history else []

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT + context_block},
        *recent_history,
        {"role": "user", "content": user_message},
    ]

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=messages,
        temperature=0.0,      # deterministic — we want consistent JSON
        max_tokens=512,
        response_format={"type": "json_object"},  # Groq supports this
    )

    raw = response.choices[0].message.content.strip()

    try:
        filters = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback: try to extract JSON from the response if wrapped in text
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            filters = json.loads(match.group())
        else:
            # Return a minimal filter that at least does a semantic search
            filters = {"semantic_query": user_message}

    # Ensure semantic_query always exists
    if not filters.get("semantic_query"):
        filters["semantic_query"] = user_message

    return filters


def generate_response(
    user_message: str,
    filters: dict,
    matched_trials: list[dict],
    conversation_history: list[dict],
) -> str:
    """
    Generate a natural-language response explaining the search results.

    Args:
        user_message: What the researcher asked.
        filters: The structured filters that were applied.
        matched_trials: Top trial results [{nct_id, title, score, phase, status, ...}].
        conversation_history: Prior messages for context.

    Returns:
        A conversational response string.
    """
    # Summarise filters applied (skip nulls)
    active_filters = {k: v for k, v in filters.items()
                      if v is not None and k != "semantic_query"}

    # Build a compact trial summary for the prompt (top 5 only to stay within tokens)
    trial_summaries = []
    for i, t in enumerate(matched_trials[:5], 1):
        score_pct = int(t.get("overall_score", 0) * 100)
        trial_summaries.append(
            f"{i}. [{t['nct_id']}] {t['title']} "
            f"— Score: {score_pct}% | Phase: {t.get('phase','?')} | "
            f"Status: {t.get('status','?')}"
        )

    trials_text = "\n".join(trial_summaries) if trial_summaries else "No trials found."
    total_count = len(matched_trials)

    prompt = f"""The researcher asked: "{user_message}"

Filters applied: {json.dumps(active_filters)}

I found {total_count} matching trial(s). Top results:
{trials_text}

Write a concise, helpful response (3-5 sentences):
- Confirm what was searched and how many trials matched.
- Highlight the top 1-2 results naturally, mentioning their NCT ID and why they rank highly.
- If 0 results: suggest how to broaden the search (remove a filter, try a related condition).
- End with ONE follow-up question to help refine the search further.
- Do NOT use bullet points. Write in flowing prose."""

    recent_history = conversation_history[-6:] if conversation_history else []

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            *recent_history,
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
        max_tokens=300,
    )

    return response.choices[0].message.content.strip()
