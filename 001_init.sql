-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- ── Trials ──────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS clinical_trials (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nct_id           TEXT UNIQUE NOT NULL,
    title            TEXT NOT NULL,
    phase            TEXT,
    status           TEXT,
    conditions       TEXT[],
    interventions    TEXT[],
    min_age          INT,
    max_age          INT,
    sex_filter       TEXT DEFAULT 'ALL',
    eligibility_text TEXT,
    eligibility_embedding VECTOR(384),
    locations        JSONB,
    sponsor          TEXT,
    last_synced_at   TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trials_status
    ON clinical_trials(status);
CREATE INDEX IF NOT EXISTS idx_trials_conditions
    ON clinical_trials USING GIN(conditions);
-- HNSW index for fast approximate nearest-neighbour on embeddings
CREATE INDEX IF NOT EXISTS idx_trials_embedding
    ON clinical_trials USING hnsw(eligibility_embedding vector_cosine_ops);

-- ── Patients ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS patients (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    fhir_id             TEXT UNIQUE,
    name                TEXT,
    age                 INT,
    sex                 TEXT,
    zip_code            TEXT,
    diagnoses           TEXT[],        -- ICD-10 codes
    medications         TEXT[],        -- RxNorm codes
    lab_values          JSONB,         -- e.g. {"HbA1c": 7.2, "eGFR": 55}
    ecog_score          INT,           -- performance status 0-4
    clinical_summary    TEXT,          -- human-readable text blob for embedding
    summary_embedding   VECTOR(384),
    created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_patients_embedding
    ON patients USING hnsw(summary_embedding vector_cosine_ops);

-- ── Chat sessions ─────────────────────────────────────────────────────────────
-- One row per conversation. Stores full message history + last extracted filters.
CREATE TABLE IF NOT EXISTS chat_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    messages        JSONB NOT NULL DEFAULT '[]', -- [{role, content, timestamp}]
    active_filters  JSONB NOT NULL DEFAULT '{}', -- last parsed structured filters
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── Match results ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS match_results (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id          UUID REFERENCES chat_sessions(id) ON DELETE CASCADE,
    trial_id            UUID REFERENCES clinical_trials(id) ON DELETE CASCADE,
    overall_score       FLOAT NOT NULL,
    hard_filter_pass    BOOL NOT NULL,
    semantic_score      FLOAT,
    criteria_breakdown  JSONB,  -- {"age": true, "sex": true, "condition": true}
    matched_at          TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (session_id, trial_id)
);

CREATE INDEX IF NOT EXISTS idx_match_results_session
    ON match_results(session_id);
CREATE INDEX IF NOT EXISTS idx_match_results_score
    ON match_results(session_id, overall_score DESC);

-- ── Eligibility rules ─────────────────────────────────────────────────────────
-- Each trial's eligibility text is split into individual parsed rules.
CREATE TABLE IF NOT EXISTS eligibility_rules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trial_id        UUID REFERENCES clinical_trials(id) ON DELETE CASCADE,
    rule_type       TEXT NOT NULL CHECK (rule_type IN ('INCLUSION', 'EXCLUSION')),
    criterion_text  TEXT NOT NULL,
    structured      JSONB,   -- {"field": "age", "op": ">=", "val": 18} if parseable
    is_parseable    BOOL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_rules_trial
    ON eligibility_rules(trial_id);
