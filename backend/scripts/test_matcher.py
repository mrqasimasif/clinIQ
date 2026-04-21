import sys, os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
from dotenv import load_dotenv
load_dotenv()

from services.intent_parser import parse_intent
from services.matcher import match_trials
import json

query = "Show me recruiting Phase 2 lung cancer trials"

print(f"Query: {query}")
print("Parsing intent...")
filters = parse_intent(query, conversation_history=[], current_filters=None)
print(f"Filters: {json.dumps(filters, indent=2)}\n")

print("Matching trials...")
results = match_trials(filters, top_n=5)

print(f"\nTop {len(results)} matches:\n")
for i, t in enumerate(results, 1):
    score = int(t['overall_score'] * 100)
    print(f"{i}. [{t['nct_id']}] {t['title']}")
    print(f"   Score: {score}%  |  Phase: {t.get('phase')}  |  Status: {t.get('status')}")
    print(f"   Criteria: {t.get('criteria_breakdown')}")
    print()
    
    
'''
Results from the above test matcher:

Query: Show me recruiting Phase 2 lung cancer trials
Parsing intent...
Filters: {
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

Matching trials...

Top 5 matches:

1. [NCT04789681] Canakinumab for the Prevention of Lung Cancer, the Can-Prevent-Lung Trial
   Score: 62%  |  Phase: PHASE2  |  Status: RECRUITING
   Criteria: {'phase': True, 'condition': True}

2. [NCT03645928] Study of Autologous Tumor Infiltrating Lymphocytes in Patients With Solid Tumors
   Score: 59%  |  Phase: PHASE2  |  Status: RECRUITING
   Criteria: {'phase': True, 'condition': True}

3. [NCT06617936] Tislelizumab Combined With Recombinant Human Endostatin Combined With Chemotherapy for Unresectable Stage III Non-small Cell Lung Cancer.
   Score: 58%  |  Phase: PHASE2  |  Status: RECRUITING
   Criteria: {'phase': True, 'condition': True}

4. [NCT07425795] Tislelizumab Combined With Chemotherapy Followed by Thoracic Consolidation Radiotherapy in the First-line Treatment of Extensive Stage Small Cell Lung Cancer
   Score: 57%  |  Phase: PHASE2  |  Status: RECRUITING
   Criteria: {'phase': True, 'condition': True}

5. [NCT06719700] Concurrent Chemoradiotherapy Combined With Toripalimab and Surufatinib in the Treatment of Limited-Stage Small Cell Lung Cancer
   Score: 56%  |  Phase: PHASE2  |  Status: RECRUITING
   Criteria: {'phase': True, 'condition': True}
'''