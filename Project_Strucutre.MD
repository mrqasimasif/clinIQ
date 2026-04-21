# 1 Start Postgres pgvector

docker run -d \
  --name cliniq-db \
  -e POSTGRES_PASSWORD=cliniq \
  -e POSTGRES_DB=cliniq \
  -p 5432:5432 \
  pgvector/pgvector:pg16


## apply schema
psql postgresql://postgres:cliniq@localhost:5432/cliniq -f 001_init.sql

## verify 
docker exec -i cliniq-db psql -U postgres -d cliniq < 001_init.sql
docker exec -it cliniq-db psql -U postgres -d cliniq -c "\dt"

## confirm pgvector works
docker exec -it cliniq-db psql -U postgres -d cliniq \
  -c "SELECT '[1,2,3]'::vector;"


# 2 - Project Strucutre

create backend folder
Go to console.groq.com
Click API Keys → Create API Key

.\.venv\Scripts\activate
pip install -r requirements.txt

add the files
ingest_trials.py into cliniq/backend/scripts/

add intent_parser
cliniq/backend/services/

test the parser
cliniq/backend/scripts/test_parser.py


add the matcher
cliniq/backend/services/matcher.py

test the matcher
cliniq/backend/scripts/test_matcher.py


# 3 - FASTAPI Backend Setup

Create main.py

cliniq/backend/app/main.py

create the routers
mkdir cliniq\backend\app
mkdir cliniq\backend\app\routers
New-Item cliniq\backend\app\__init__.py -ItemType File
New-Item cliniq\backend\app\routers\__init__.py -ItemType File

## Add the chat
cliniq/backend/app/routers/chat.py


## Start the session

.\venv\Scripts\Activate
uvicorn app.main:app --reload --port 8000

hit http://localhost:8000/health

## Session Persistence
docker exec -it cliniq-db psql -U postgres -d cliniq -c "SELECT COUNT(*) FROM chat_sessions;"


### Test 1 - Start a new session

curl.exe -X POST "http://localhost:8000/chat/new" `
  -H "Content-Type: application/json" `
  -d "{}"

then copy the session id
{"session_id":"efacb3e2-9fb8-4c12-a7a5-29383272c5b9"}

### Test 2 - First query

curl.exe -X POST http://localhost:8000/chat `
  -H "Content-Type: application/json" `
  -d '{\"message\": \"Show me Phase 2 lung cancer trials\", \"session_id\": \"efacb3e2-9fb8-4c12-a7a5-29383272c5b9\"}'

### Test 3 — Follow-up refinement (multi-turn)

curl.exe -X POST http://localhost:8000/chat `
  -H "Content-Type: application/json" `
  -d '{\"message\": \"narrow to Kentucky only\", \"session_id\": \"efacb3e2-9fb8-4c12-a7a5-29383272c5b9\"}'

Everything works


# Phase 4

## Project Setup

cd cliniq
npx create-next-app@latest frontend --typescript --tailwind --app --no-src-dir --import-alias "@/*"
cd frontend

npm install lucide-react

npm run dev


## Updates

frontend/app/api/chat/route.ts
frontend/components/FilterBadges.tsx
frontend/components/TrialCard.tsx
frontend/app/page.tsx


# Phase 5 - Plosish and Deploy

create 

cliniq/docker-compose.yml
cliniq/backend/Dockerfile
cliniq/frontend/Dockerfile


## Full Test Run
cd cliniq
docker compose up --build
