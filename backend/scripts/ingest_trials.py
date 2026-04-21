"""
scripts/ingest_trials.py
Fetches trials from ClinicalTrials.gov API v2 and seeds the database.
Run once: python scripts/ingest_trials.py
Then re-run weekly to keep trials fresh.
"""

import os
import time
import uuid
import requests
import psycopg2
import psycopg2.extras
from sentence_transformers import SentenceTransformer

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:cliniq@localhost:5432/cliniq")

# Searches to run — add more conditions as needed
SEARCH_QUERIES = [
    "lung cancer",
    "breast cancer",
    "prostate cancer",
    "colorectal cancer",
    "diabetes type 2",
    "Alzheimer's disease",
    "heart failure",
    "leukemia",
    "multiple sclerosis",
]

PAGE_SIZE = 20       # trials per API request
MAX_PER_QUERY = 100  # cap per search term

BASE_URL = "https://clinicaltrials.gov/api/v2/studies"

print("Loading embedding model...")
model = SentenceTransformer("all-MiniLM-L6-v2")  # 384-dim, ~80MB, runs on CPU


def fetch_trials(condition: str, max_results: int = MAX_PER_QUERY) -> list[dict]:
    """Fetch recruiting trials for a condition from ClinicalTrials.gov v2 API."""
    trials = []
    next_page_token = None

    while len(trials) < max_results:
        params = {
            "query.cond": condition,
            "filter.overallStatus": "RECRUITING",
            "pageSize": PAGE_SIZE,
            "format": "json",
            "fields": (
                "NCTId,BriefTitle,Phase,OverallStatus,Condition,InterventionName,"
                "EligibilityCriteria,MinimumAge,MaximumAge,Sex,"
                "LocationCity,LocationState,LocationZip,LeadSponsorName"
            ),
        }
        if next_page_token:
            params["pageToken"] = next_page_token

        resp = requests.get(BASE_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        studies = data.get("studies", [])
        if not studies:
            break

        for s in studies:
            proto = s.get("protocolSection", {})
            id_mod = proto.get("identificationModule", {})
            status_mod = proto.get("statusModule", {})
            design_mod = proto.get("designModule", {})
            elig_mod = proto.get("eligibilityModule", {})
            cond_mod = proto.get("conditionsModule", {})
            arms_mod = proto.get("armsInterventionsModule", {})
            contacts_mod = proto.get("contactsLocationsModule", {})
            sponsor_mod = proto.get("sponsorCollaboratorsModule", {})

            # Parse age — API returns strings like "18 Years"
            def parse_age(age_str):
                if not age_str:
                    return None
                parts = age_str.split()
                try:
                    val = int(parts[0])
                    unit = parts[1].lower() if len(parts) > 1 else "years"
                    if "month" in unit:
                        return val // 12
                    if "week" in unit:
                        return val // 52
                    return val
                except (ValueError, IndexError):
                    return None

            # Build locations list
            locations = []
            for loc in contacts_mod.get("locations", []):
                locations.append({
                    "city": loc.get("city"),
                    "state": loc.get("state"),
                    "zip": loc.get("zip"),
                    "country": loc.get("country"),
                })

            interventions = [
                i.get("interventionName", "")
                for i in arms_mod.get("interventions", [])
            ]

            eligibility_text = elig_mod.get("eligibilityCriteria", "") or ""

            trials.append({
                "nct_id": id_mod.get("nctId"),
                "title": id_mod.get("briefTitle", ""),
                "phase": (design_mod.get("phases") or [""])[0],
                "status": status_mod.get("overallStatus", ""),
                "conditions": cond_mod.get("conditions", []),
                "interventions": interventions,
                "min_age": parse_age(elig_mod.get("minimumAge")),
                "max_age": parse_age(elig_mod.get("maximumAge")),
                "sex_filter": elig_mod.get("sex", "ALL").upper(),
                "eligibility_text": eligibility_text,
                "locations": locations,
                "sponsor": sponsor_mod.get("leadSponsor", {}).get("name", ""),
            })

        next_page_token = data.get("nextPageToken")
        if not next_page_token:
            break
        time.sleep(0.5)  # be polite to the API

    return trials[:max_results]


def embed_texts(texts: list[str]) -> list:
    """Generate 384-dim embeddings for a batch of texts."""
    clean = [t[:2000] if t else "" for t in texts]  # truncate very long criteria
    return model.encode(clean, show_progress_bar=False).tolist()


def upsert_trials(trials: list[dict], conn):
    """Insert or update trials in the database. Uses NCT ID as the unique key."""
    if not trials:
        return

    print(f"  Generating embeddings for {len(trials)} trials...")
    embeddings = embed_texts([t["eligibility_text"] for t in trials])

    with conn.cursor() as cur:
        for trial, embedding in zip(trials, embeddings):
            if not trial["nct_id"]:
                continue
            cur.execute(
                """
                INSERT INTO clinical_trials
                    (id, nct_id, title, phase, status, conditions, interventions,
                     min_age, max_age, sex_filter, eligibility_text,
                     eligibility_embedding, locations, sponsor, last_synced_at)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector, %s, %s, NOW())
                ON CONFLICT (nct_id) DO UPDATE SET
                    title               = EXCLUDED.title,
                    phase               = EXCLUDED.phase,
                    status              = EXCLUDED.status,
                    conditions          = EXCLUDED.conditions,
                    interventions       = EXCLUDED.interventions,
                    min_age             = EXCLUDED.min_age,
                    max_age             = EXCLUDED.max_age,
                    sex_filter          = EXCLUDED.sex_filter,
                    eligibility_text    = EXCLUDED.eligibility_text,
                    eligibility_embedding = EXCLUDED.eligibility_embedding,
                    locations           = EXCLUDED.locations,
                    sponsor             = EXCLUDED.sponsor,
                    last_synced_at      = NOW()
                """,
                (
                    str(uuid.uuid4()),
                    trial["nct_id"],
                    trial["title"],
                    trial["phase"],
                    trial["status"],
                    trial["conditions"],
                    trial["interventions"],
                    trial["min_age"],
                    trial["max_age"],
                    trial["sex_filter"],
                    trial["eligibility_text"],
                    str(embedding),
                    psycopg2.extras.Json(trial["locations"]),
                    trial["sponsor"],
                ),
            )
    conn.commit()


def main():
    conn = psycopg2.connect(DATABASE_URL)
    psycopg2.extras.register_uuid()
    total = 0

    for condition in SEARCH_QUERIES:
        print(f"\nFetching trials for: {condition}")
        trials = fetch_trials(condition)
        print(f"  Found {len(trials)} trials — upserting...")
        upsert_trials(trials, conn)
        total += len(trials)
        time.sleep(1)  # rate limit buffer between queries

    conn.close()
    print(f"\nDone. Total trials processed: {total}")
    print("Duplicates are handled — NCT IDs already in the DB were updated.")


if __name__ == "__main__":
    main()
