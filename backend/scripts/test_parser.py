import sys, os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from dotenv import load_dotenv
load_dotenv()

from services.intent_parser import parse_intent
import json


test_queries = [
    "Show me recruiting Phase 2 lung cancer trials",
    "Find trials for diabetic patients over 60",
    "Breast cancer trials in Kentucky, no prior chemotherapy",
    "Phase 3 Alzheimer's trials for women only",
    "narrow results to Phase 2 only",   # ← refinement turn, no prior context
]

for query in test_queries:
    print(f"\nQuery: {query}")
    filters = parse_intent(query, conversation_history=[], current_filters=None)
    print(json.dumps(filters, indent=2))
    print("-" * 50)
    
    
    
'''
Results for the above queries:

Query: Show me recruiting Phase 2 lung cancer trials
{
  "condition": "lung cancer",
  "phase": [
    "PHASE2"
  ],
  "status": "RECRUITING",
  "age_min": null,
  "age_max": null,
  "sex": null,
  "location_state": null,
  "location_city": null,
  "exclude_interventions": null,
  "require_interventions": null,
  "keywords": null,
  "semantic_query": "Lung cancer clinical trials in Phase 2 that are currently recruiting participants."
}
--------------------------------------------------

Query: Find trials for diabetic patients over 60
{
  "condition": "diabetes",
  "phase": null,
  "status": "RECRUITING",
  "age_min": 60,
  "age_max": null,
  "sex": null,
  "location_state": null,
  "location_city": null,
  "exclude_interventions": null,
  "require_interventions": null,
  "keywords": null,
  "semantic_query": "Clinical trials for diabetic patients over the age of 60"
}
--------------------------------------------------

Query: Breast cancer trials in Kentucky, no prior chemotherapy
{
  "condition": "breast cancer",
  "phase": null,
  "status": "RECRUITING",
  "age_min": null,
  "age_max": null,
  "sex": null,
  "location_state": "KY",
  "location_city": null,
  "exclude_interventions": [
    "chemotherapy"
  ],
  "require_interventions": null,
  "keywords": null,
  "semantic_query": "Clinical trials for breast cancer patients in Kentucky with no prior chemotherapy."
}
--------------------------------------------------

Query: Phase 3 Alzheimer's trials for women only
{
  "condition": "Alzheimer's",
  "phase": [
    "PHASE3"
  ],
  "status": "RECRUITING",
  "age_min": null,
  "age_max": null,
  "sex": "FEMALE",
  "location_state": null,
  "location_city": null,
  "exclude_interventions": null,
  "require_interventions": null,
  "keywords": null,
  "semantic_query": "Phase 3 clinical trials for women with Alzheimer's disease"
}
--------------------------------------------------

Query: narrow results to Phase 2 only
{
  "condition": null,
  "phase": [
    "PHASE2"
  ],
  "status": "RECRUITING",
  "age_min": null,
  "age_max": null,
  "sex": null,
  "location_state": null,
  "location_city": null,
  "exclude_interventions": null,
  "require_interventions": null,
  "keywords": null,
  "semantic_query": "Clinical trials in Phase 2"
'''