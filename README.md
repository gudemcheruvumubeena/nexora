# NEXORA
## AI Career Navigator

**Navigate your career with Nexora.**  
**Built by Team Nexora**

AI Career Navigator is a login-first career planning workspace for students. It turns resume evidence into explainable job matches, prioritizes prerequisite-aware skill gaps, creates time-bounded learning roadmaps, and uses mock interview feedback to refresh the student's profile.

## Architecture

```mermaid
flowchart TD
    Student --> Streamlit[Streamlit login and career workspace]
    Streamlit -->|JWT bearer HTTP| API[FastAPI + JWT middleware]
    API --> Auth[MongoDB or local SQLite + bcrypt account store]
    API --> Orchestrator
    Orchestrator --> Resume[Resume Analyzer]
    Orchestrator --> Recommender[Job Recommender]
    Recommender --> Critic[Critic debate, max 2 rounds]
    Orchestrator --> Gaps[Skill Gap + prerequisite graph]
    Orchestrator --> Roadmap[Roadmap Agent]
    Orchestrator --> Interview[Adaptive Mock Interview]
    Interview --> Profile[Evidence-backed student profile]
    Profile --> Recommender
    Jobs[(Local jobs.json)] --> Recommender
    Graph[(Local skill_graph.json)] --> Gaps
    LLM[Anthropic structured output / MockLLM] --> Interview
```

## Setup

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `JWT_SECRET` in `.env` to a long, unique random value before using the API. `ANTHROPIC_API_KEY` is optional: without it, the structured LLM client uses its deterministic `MockLLM` fallback, so the app and tests work offline.

Start the FastAPI backend in one terminal:

```powershell
uvicorn nexora_career_navigator.api.main:app --host 127.0.0.1 --port 8000
```

Then start Streamlit from a second terminal:

```powershell
streamlit run app.py
```

The Streamlit app now calls FastAPI for signup/login, resume analysis, recommendations, skill gaps, roadmaps, interviews, and all profile/state persistence. The API issues a JWT at signup or login, and the Streamlit client sends it as a bearer token. Set `NEXORA_API_URL` in `.env` if the backend is not at `http://127.0.0.1:8000`.

## Render deployment

The root `render.yaml` defines two Render web services. In Render, create a Blueprint from this repository and provide the backend's `MONGODB_URI` when prompted. Render generates `JWT_SECRET`; the Blueprint makes MongoDB mandatory for the API, links the frontend to the API service hostname, and sets the API CORS origin to the frontend service. Never commit `.env` or paste database credentials into source code.

The verified entry points and commands are:

- Frontend: `app.py` — `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`
- Backend: `nexora_career_navigator/api/main.py` — `uvicorn nexora_career_navigator.api.main:app --host 0.0.0.0 --port $PORT`
- Render health probe: `/healthz` (returns healthy only if the database is reachable)

The frontend reads `NEXORA_API_URL` from its environment. Its HTTP client accepts either a full URL or a Render service hostname, adds HTTPS to a deployed hostname, and uses a longer timeout for Render cold starts. It uses localhost only during local development; on Render, a missing `NEXORA_API_URL` is reported as a configuration error. CORS is restricted to `CORS_ORIGINS` and `CORS_EXTRA_ORIGINS`; the Blueprint allows the new frontend service and the existing `nexora-baw6.onrender.com` site.

Roadmap YouTube buttons open videos in the computer's default browser rather than the embedded app preview, which may not support video codecs.

When `MONGODB_URI` is set in `.env`, the backend connects to the configured MongoDB database and stores accounts, login lockout state, and user-scoped profile/career documents in the `users`, `counters`, and `user_data` collections. It verifies connectivity and creates unique indexes at startup. Keep the URI private and configure MongoDB Atlas network access and a database user with read/write privileges. If `MONGODB_URI` is empty, the backend uses SQLite at `DATABASE_PATH`. Existing SQLite accounts and data are not automatically migrated to MongoDB.

The first screen is account login. Choose **Sign up** to create a student account. The interface remains private to that account; resume profile, roadmap completion, and interview reports are stored in MongoDB when configured, otherwise in SQLite.

All API routes, including the OpenAPI schema and interactive docs, require `Authorization: Bearer <token>` except `/auth/login` and `/auth/signup`. API docs use the title **AI Career Navigator | Built by Team Nexora**.

Run tests:

```powershell
pytest -q
```

## How the agents work

Each agent has a single responsibility and accepts/returns typed Pydantic contracts:

1. **ResumeAnalyzerAgent** reads PDF, DOCX, and TXT resumes. Extracted skills include a resume quote and a confidence score; absent evidence is explicitly marked `claimed, unverified`.
2. **SkillGapAgent** compares an evidence-backed profile with job requirements and ranks missing skills by the count of catalog roles they can unlock, plus target-role weight. Prerequisites come from the local directed skill graph.
3. **JobRecommenderAgent** computes a transparent readiness breakdown: 50% weighted skill match, 30% evidence strength, and 20% project/experience fit. It explains both matching evidence and missing skills.
4. **CriticAgent** challenges weak, low-demand, and experience/seniority-mismatched proposals. The orchestrator revises the list for at most two review rounds and only shows accepted roles, with critic notes attached.
5. **RoadmapAgent** divides gaps into weekly phases based on available hours and deadline. Each phase has YouTube tutorial links, a mini-project, and a measurable milestone. Checkboxes persist per account; a Markdown download is available.
6. **MockInterviewAgent** presents one technical or behavioral question at a time, adapts question difficulty from the preceding score, and evaluates correctness, clarity, and depth. Demonstrated skills become interview-sourced evidence; the orchestrator re-runs role matching, gap ranking, and roadmap generation.
7. **OrchestratorAgent** coordinates the workflow, keeps a typed `StudentState`, records per-agent latency and input/output summaries, and enforces the critic retry limit.

The Anthropic provider requests output through a JSON-schema-constrained tool and validates responses with Pydantic, retrying invalid JSON/schema output. Its provider-independent `MockLLM` fallback requires no API key.

## Authentication and data isolation

The selected database stores unique case-insensitive usernames and bcrypt password hashes; plaintext passwords are never persisted. Five failed password checks lock that username for 30 seconds. The Streamlit session retains the API-issued JWT, while FastAPI verifies it on each request. Every stored document is keyed by the authenticated user ID. JWT signing requires `JWT_SECRET` from `.env`.

## What makes Nexora different

- Resume skills are auditable: recommendations can point back to quoted evidence and confidence rather than treating every keyword as proven.
- The prerequisite graph orders learning by cross-role unlock value, not just by a generic skills checklist.
- Readiness scores expose their weighted components, and a separate critic debates realism before results are displayed.
- Mock interview answers feed the student's evidence profile and automatically refresh their matches and learning plan.
- Recommendations show both **why this job** and **what's missing**.

## Team Nexora

**Built by Team Nexora.**  
Navigate your career with Nexora.

## Known limitations

- The bundled job-demand values and role requirements are a local illustrative dataset, not a live labor-market feed.
- Resume extraction is text-based; image-only/scanned PDFs need OCR, which is not included.
- Without an Anthropic API key, mock interview rubric feedback uses the offline deterministic fallback and is not a substitute for human evaluation.
- JWTs expire after one hour; logout clears the local Streamlit session but does not revoke a token already issued to an API client.
