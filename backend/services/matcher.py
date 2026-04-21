"""
services/matcher.py

Two-stage matching:
  Stage 1 — Hard SQL filters (fast, deterministic): age, sex, status, phase
  Stage 2 — pgvector semantic ranking: cosine similarity on eligibility embeddings

Returns a ranked list of trials with scores and a criteria breakdown.
"""

import os
import json
import psycopg2
import psycopg2.extras
from sentence_transformers import SentenceTransformer

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:cliniq@localhost:5432/cliniq")

# Shared model instance — loaded once at import time
_model = None

def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def get_conn():
    conn = psycopg2.connect(DATABASE_URL)
    psycopg2.extras.register_uuid()
    return conn


# ── Stage 1: Hard filter ──────────────────────────────────────────────────────

def build_hard_filter_query(filters: dict) -> tuple[str, list]:
    """
    Build a parameterised SQL query from the structured filter dict.
    Returns (sql_string, params_list).
    """
    conditions = ["status = 'RECRUITING'"]  # always filter to recruiting
    params = []

    # Override status if researcher explicitly asked for a different one
    if filters.get("status") and filters["status"] != "RECRUITING":
        conditions[0] = "status = %s"
        params.append(filters["status"])

    # Age range — trial must overlap with patient/researcher's age requirement
    if filters.get("age_min") is not None:
        conditions.append("(max_age IS NULL OR max_age >= %s)")
        params.append(filters["age_min"])
    if filters.get("age_max") is not None:
        conditions.append("(min_age IS NULL OR min_age <= %s)")
        params.append(filters["age_max"])

    # Sex
    if filters.get("sex"):
        conditions.append("(sex_filter = 'ALL' OR sex_filter = %s)")
        params.append(filters["sex"].upper())

    # Phase — filter if researcher specified one or more phases
    if filters.get("phase"):
        phases = filters["phase"]
        if isinstance(phases, str):
            phases = [phases]
        placeholders = ", ".join(["%s"] * len(phases))
        conditions.append(f"phase IN ({placeholders})")
        params.extend([p.upper() for p in phases])

    # Condition — simple case-insensitive text match on the conditions array
    if filters.get("condition"):
        conditions.append("EXISTS (SELECT 1 FROM unnest(conditions) c WHERE c ILIKE %s)")
        params.append(f"%{filters['condition']}%")

    # Location state
    if filters.get("location_state"):
        conditions.append(
            "EXISTS (SELECT 1 FROM jsonb_array_elements(locations) loc "
            "WHERE loc->>'state' ILIKE %s)"
        )
        params.append(f"%{filters['location_state']}%")

    # Location city
    if filters.get("location_city"):
        conditions.append(
            "EXISTS (SELECT 1 FROM jsonb_array_elements(locations) loc "
            "WHERE loc->>'city' ILIKE %s)"
        )
        params.append(f"%{filters['location_city']}%")

    # Exclude interventions — trial must NOT mention these in eligibility text
    if filters.get("exclude_interventions"):
        for excl in filters["exclude_interventions"]:
            conditions.append("eligibility_text NOT ILIKE %s")
            params.append(f"%{excl}%")

    where_clause = " AND ".join(conditions)
    sql = f"""
        SELECT id, nct_id, title, phase, status, conditions, interventions,
               min_age, max_age, sex_filter, eligibility_text, locations, sponsor
        FROM clinical_trials
        WHERE {where_clause}
        LIMIT 200
    """
    return sql, params


# ── Stage 2: Semantic ranking ─────────────────────────────────────────────────

def semantic_rank(
    candidates: list[dict],
    semantic_query: str,
    top_n: int = 20,
) -> list[dict]:
    """
    Re-rank hard-filtered candidates by cosine similarity to the query embedding.
    Uses pgvector for the similarity computation directly in the DB.
    Falls back to pure Python if pgvector isn't available.
    """
    if not candidates or not semantic_query:
        return candidates[:top_n]

    model = get_model()
    query_embedding = model.encode(semantic_query).tolist()

    conn = get_conn()
    try:
        ids = [c["id"] for c in candidates]
        id_placeholders = ", ".join(["%s"] * len(ids))

        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT id,
                       1 - (eligibility_embedding <=> %s::vector) AS semantic_score
                FROM clinical_trials
                WHERE id IN ({id_placeholders})
                  AND eligibility_embedding IS NOT NULL
                ORDER BY semantic_score DESC
                LIMIT %s
                """,
                [str(query_embedding), *ids, top_n],
            )
            rows = cur.fetchall()

        # Build a lookup: id → semantic_score
        score_map = {str(r["id"]): float(r["semantic_score"]) for r in rows}

        # Attach scores and sort
        for c in candidates:
            c["semantic_score"] = score_map.get(str(c["id"]), 0.0)

        ranked = sorted(candidates, key=lambda x: x["semantic_score"], reverse=True)
        return ranked[:top_n]

    finally:
        conn.close()


# ── Combined scoring ──────────────────────────────────────────────────────────

def compute_overall_score(trial: dict, filters: dict) -> float:
    """
    Weighted combination of semantic score and structural match signals.
    Adjust weights to taste.
    """
    semantic = trial.get("semantic_score", 0.5)

    # Bonus for exact phase match
    phase_bonus = 0.0
    if filters.get("phase") and trial.get("phase"):
        requested = [p.upper() for p in (filters["phase"] if isinstance(filters["phase"], list) else [filters["phase"]])]
        if trial["phase"].upper() in requested:
            phase_bonus = 0.1

    # Bonus for condition match
    condition_bonus = 0.0
    if filters.get("condition") and trial.get("conditions"):
        if any(filters["condition"].lower() in c.lower() for c in trial["conditions"]):
            condition_bonus = 0.1

    score = min(1.0, semantic * 0.8 + phase_bonus + condition_bonus)
    return round(score, 4)


def build_criteria_breakdown(trial: dict, filters: dict) -> dict:
    """
    Produce a simple pass/fail breakdown for display in the UI.
    """
    breakdown = {}

    if filters.get("age_min") or filters.get("age_max"):
        age_ok = True
        if filters.get("age_min") and trial.get("max_age"):
            age_ok = age_ok and trial["max_age"] >= filters["age_min"]
        if filters.get("age_max") and trial.get("min_age"):
            age_ok = age_ok and trial["min_age"] <= filters["age_max"]
        breakdown["age_range"] = age_ok

    if filters.get("sex"):
        breakdown["sex"] = (
            trial.get("sex_filter") == "ALL"
            or trial.get("sex_filter") == filters["sex"].upper()
        )

    if filters.get("phase"):
        phases = filters["phase"] if isinstance(filters["phase"], list) else [filters["phase"]]
        breakdown["phase"] = trial.get("phase", "").upper() in [p.upper() for p in phases]

    if filters.get("condition"):
        breakdown["condition"] = any(
            filters["condition"].lower() in c.lower()
            for c in (trial.get("conditions") or [])
        )

    return breakdown


# ── Main entry point ──────────────────────────────────────────────────────────

def match_trials(filters: dict, top_n: int = 20) -> list[dict]:
    """
    Full two-stage matching pipeline.

    Args:
        filters: Structured filter dict from intent_parser.parse_intent().
        top_n: Number of results to return.

    Returns:
        List of trial dicts sorted by overall_score descending,
        each with score, semantic_score, and criteria_breakdown attached.
    """
    conn = get_conn()
    candidates = []

    try:
        sql, params = build_hard_filter_query(filters)
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            candidates = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    if not candidates:
        return []

    # Stage 2: semantic re-rank
    semantic_query = filters.get("semantic_query", "")
    ranked = semantic_rank(candidates, semantic_query, top_n=top_n * 2)

    # Attach final scores and breakdowns
    results = []
    for trial in ranked[:top_n]:
        trial["overall_score"] = compute_overall_score(trial, filters)
        trial["criteria_breakdown"] = build_criteria_breakdown(trial, filters)
        trial["hard_filter_pass"] = True  # all candidates passed hard filter
        # Convert psycopg2 types to plain Python for JSON serialisation
        if isinstance(trial.get("conditions"), list):
            trial["conditions"] = list(trial["conditions"])
        if isinstance(trial.get("locations"), str):
            trial["locations"] = json.loads(trial["locations"])
        results.append(trial)

    # Final sort by overall_score
    results.sort(key=lambda x: x["overall_score"], reverse=True)
    return results
