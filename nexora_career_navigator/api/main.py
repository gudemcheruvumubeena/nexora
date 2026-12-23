"""FastAPI API; only password login is intentionally public."""

from __future__ import annotations

import logging
import os
import sqlite3
from typing import Any
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import jwt
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError

from nexora_career_navigator.agents.orchestrator import OrchestratorAgent
from nexora_career_navigator.auth.db import (
    AuthError,
    authenticate,
    check_database_connection,
    init_db,
    load_user_data,
    save_user_data,
    signup,
)
from nexora_career_navigator.auth.security import create_access_token, decode_access_token
from nexora_career_navigator.core.branding import APP_NAME, TEAM_NAME
from nexora_career_navigator.core.schemas import (
    InterviewQuestion,
    InterviewQuestionInput,
    InterviewReport,
    InterviewReportInput,
    InterviewSubmissionInput,
    InterviewSubmissionOutput,
    Job,
    OrchestratorRunInput,
    ResumeAnalysisInput,
    AgentTraceEntry,
    Roadmap,
    RoadmapInput,
    SkillGapInput,
    SkillGapReport,
    StudentProfile,
    StudentState,
)
from nexora_career_navigator.core.tracing import timed_trace

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title=f"{APP_NAME} | Built by {TEAM_NAME}", version="1.0.0")
orchestrator = OrchestratorAgent()

try:
    init_db()
except (OSError, PyMongoError, RuntimeError, sqlite3.Error, ValueError) as exc:
    logger.error(
        "Database initialization failed (%s). Check MongoDB credentials and network access.",
        type(exc).__name__,
    )
    raise RuntimeError(
        "Database initialization failed. Verify the backend database environment variables."
    ) from None


def _cors_origins() -> list[str]:
    configured = ",".join(
        value
        for value in (
            os.getenv("CORS_ORIGINS", ""),
            os.getenv("CORS_EXTRA_ORIGINS", ""),
        )
        if value.strip()
    )
    values = configured.split(",") if configured else [
        "http://localhost:8501",
        "http://127.0.0.1:8501",
        "http://localhost:8502",
        "http://127.0.0.1:8502",
    ]
    origins = []
    for value in values:
        candidate = value.strip()
        if not candidate:
            continue
        if "://" not in candidate:
            candidate = f"https://{candidate}"
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise RuntimeError("CORS_ORIGINS must contain valid HTTP(S) origins.")
        origins.append(f"{parsed.scheme}://{parsed.netloc}")
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(PyMongoError)
@app.exception_handler(sqlite3.Error)
async def database_error_handler(request: Request, exc: Exception) -> JSONResponse:
    del request
    logger.error("Database request failed (%s).", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable. Check backend database configuration."},
    )


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str


class RecommendationRequest(BaseModel):
    profile: StudentProfile
    weekly_hours: int = Field(default=8, ge=1, le=80)
    deadline_weeks: int = Field(default=8, ge=1, le=52)


class JobTargetRequest(BaseModel):
    profile: StudentProfile
    target_job_id: str


class RoadmapRequest(JobTargetRequest):
    weekly_hours: int = Field(default=8, ge=1, le=80)
    deadline_weeks: int = Field(default=8, ge=1, le=52)


class InterviewQuestionRequest(BaseModel):
    job_id: str
    turn_number: int = Field(ge=0)
    previous_score: float | None = Field(default=None, ge=0, le=100)


@app.middleware("http")
async def require_bearer_token(request: Request, call_next):
    """Protect API routes, docs, and schema; allow account creation and login."""
    if request.method == "OPTIONS" or request.url.path in {
        "/auth/login",
        "/auth/signup",
        "/healthz",
    }:
        return await call_next(request)
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.casefold() != "bearer" or not token:
        return JSONResponse(status_code=401, content={"detail": "A valid bearer token is required."})
    try:
        claims = decode_access_token(token)
        request.state.user_id = int(claims["sub"])
        request.state.username = str(claims["username"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        logger.info("Rejected invalid bearer token: %s", exc)
        return JSONResponse(status_code=401, content={"detail": "Invalid or expired token."})
    return await call_next(request)


@app.get("/healthz", include_in_schema=False, tags=["health"])
def health_check() -> dict[str, str]:
    """Render health probe that also confirms database connectivity."""
    check_database_connection()
    return {"status": "ok", "database": "connected"}


@app.post("/auth/login", response_model=TokenResponse, tags=["authentication"])
def login(payload: LoginRequest) -> TokenResponse:
    """Exchange a valid local account password for a JWT."""
    try:
        user = authenticate(payload.username, payload.password)
        token = create_access_token(int(user["id"]), str(user["username"]))
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.error("JWT configuration error: %s", exc)
        raise HTTPException(status_code=503, detail="Authentication is not configured.") from exc
    return TokenResponse(
        access_token=token,
        user_id=int(user["id"]),
        username=str(user["username"]),
    )


@app.post("/auth/signup", response_model=TokenResponse, tags=["authentication"])
def create_account(payload: LoginRequest) -> TokenResponse:
    """Create an account and immediately return its bearer token."""
    try:
        create_access_token(0, "configuration-check")
        user = signup(payload.username, payload.password)
        token = create_access_token(int(user["id"]), str(user["username"]))
    except AuthError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.error("JWT configuration error: %s", exc)
        raise HTTPException(status_code=503, detail="Authentication is not configured.") from exc
    return TokenResponse(
        access_token=token,
        user_id=int(user["id"]),
        username=str(user["username"]),
    )


@app.get("/me", tags=["account"])
def get_me(request: Request) -> dict[str, Any]:
    """Return identity from the verified token claims."""
    return {"id": request.state.user_id, "username": request.state.username}


@app.get("/profile", response_model=StudentProfile, tags=["career"])
def get_profile(request: Request) -> StudentProfile:
    """Load the requesting student's profile only."""
    serialized = load_user_data(request.state.user_id, "profile")
    return StudentProfile.model_validate_json(serialized) if serialized else StudentProfile()


@app.put("/profile", response_model=StudentProfile, tags=["career"])
def put_profile(profile: StudentProfile, request: Request) -> StudentProfile:
    """Persist a profile in the authenticated user's namespace."""
    save_user_data(request.state.user_id, "profile", profile.model_dump_json())
    return profile


@app.get("/state", response_model=StudentState, tags=["career"])
def get_state(request: Request) -> StudentState:
    """Load the authenticated student's complete saved career state."""
    serialized = load_user_data(request.state.user_id, "student_state")
    if serialized:
        return StudentState.model_validate_json(serialized)
    profile_json = load_user_data(request.state.user_id, "profile")
    profile = StudentProfile.model_validate_json(profile_json) if profile_json else StudentProfile()
    return StudentState(user_id=request.state.user_id, profile=profile)


@app.put("/state", response_model=StudentState, tags=["career"])
def put_state(state: StudentState, request: Request) -> StudentState:
    """Save roadmap progress and interview history under the token's user ID."""
    if state.user_id != request.state.user_id:
        raise HTTPException(status_code=403, detail="State does not belong to this account.")
    save_user_data(request.state.user_id, "profile", state.profile.model_dump_json())
    save_user_data(request.state.user_id, "student_state", state.model_dump_json())
    return state


def _job_by_id(job_id: str) -> Job:
    job = next((item for item in orchestrator.jobs if item.id == job_id), None)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown target job.")
    return job


@app.post("/career/resume/analyze", response_model=StudentProfile, tags=["career"])
def analyze_resume(payload: ResumeAnalysisInput, request: Request) -> StudentProfile:
    """Analyze resume text through the API-owned resume agent."""
    profile_trace = []
    profile = orchestrator.analyze_resume(
        payload.text, payload.source_name, trace=profile_trace
    )
    serialized = load_user_data(request.state.user_id, "student_state")
    state = (
        StudentState.model_validate_json(serialized)
        if serialized
        else StudentState(user_id=request.state.user_id)
    )
    state.profile = profile
    state.trace.extend(profile_trace)
    save_user_data(request.state.user_id, "profile", profile.model_dump_json())
    save_user_data(request.state.user_id, "student_state", state.model_dump_json())
    return profile


@app.post("/career/recommend", response_model=StudentState, tags=["career"])
def recommend(payload: RecommendationRequest, request: Request) -> StudentState:
    """Run the career agents for the authenticated student and save the result."""
    state = orchestrator.run(
        OrchestratorRunInput(
            profile=payload.profile,
            user_id=request.state.user_id,
            weekly_hours=payload.weekly_hours,
            deadline_weeks=payload.deadline_weeks,
        )
    )
    profile_json = payload.profile.model_dump_json()
    save_user_data(request.state.user_id, "profile", profile_json)
    save_user_data(request.state.user_id, "student_state", state.model_dump_json())
    return state


@app.post("/career/gaps", response_model=SkillGapReport, tags=["career"])
def skill_gaps(payload: JobTargetRequest, request: Request) -> SkillGapReport:
    """Compute target-role skill gaps on the backend."""
    target = _job_by_id(payload.target_job_id)
    serialized = load_user_data(request.state.user_id, "student_state")
    state = (
        StudentState.model_validate_json(serialized)
        if serialized
        else StudentState(user_id=request.state.user_id, profile=payload.profile)
    )
    with timed_trace(state.trace, "SkillGapAgent", f"target={target.title}") as result:
        gaps = orchestrator.skill_gap.run(
            SkillGapInput(
                profile=payload.profile,
                jobs=orchestrator.jobs,
                target_job=target,
            )
        )
        result["output"] = f"{len(gaps.missing_skills)} ranked gaps"
    state.profile = payload.profile
    save_user_data(request.state.user_id, "student_state", state.model_dump_json())
    return gaps


@app.post("/career/roadmap", response_model=Roadmap, tags=["career"])
def create_roadmap(payload: RoadmapRequest, request: Request) -> Roadmap:
    """Generate a target-specific roadmap through the backend agents."""
    target = _job_by_id(payload.target_job_id)
    serialized = load_user_data(request.state.user_id, "student_state")
    state = (
        StudentState.model_validate_json(serialized)
        if serialized
        else StudentState(user_id=request.state.user_id, profile=payload.profile)
    )
    with timed_trace(state.trace, "SkillGapAgent", f"target={target.title}") as result:
        gaps = orchestrator.skill_gap.run(
            SkillGapInput(
                profile=payload.profile,
                jobs=orchestrator.jobs,
                target_job=target,
            )
        )
        result["output"] = f"{len(gaps.missing_skills)} ranked gaps"
    with timed_trace(state.trace, "RoadmapAgent", f"hours={payload.weekly_hours}; weeks={payload.deadline_weeks}") as result:
        roadmap = orchestrator.roadmap_agent.create(
            RoadmapInput(
                target=target,
                gaps=gaps,
                weekly_hours=payload.weekly_hours,
                deadline_weeks=payload.deadline_weeks,
            )
        )
        result["output"] = f"{len(roadmap.phases)} roadmap phases"
    state.profile = payload.profile
    state.roadmap = roadmap
    save_user_data(request.state.user_id, "profile", state.profile.model_dump_json())
    save_user_data(request.state.user_id, "student_state", state.model_dump_json())
    return roadmap


@app.post("/career/interview/question", response_model=InterviewQuestion, tags=["career"])
def interview_question(
    payload: InterviewQuestionRequest, request: Request
) -> InterviewQuestion:
    """Generate one adaptive question for a catalog role."""
    job = _job_by_id(payload.job_id)
    serialized = load_user_data(request.state.user_id, "student_state")
    state = (
        StudentState.model_validate_json(serialized)
        if serialized
        else StudentState(user_id=request.state.user_id)
    )
    question = orchestrator.ask_question(
        InterviewQuestionInput(
            job=job,
            turn_number=payload.turn_number,
            previous_score=payload.previous_score,
        ),
        trace=state.trace,
    )
    save_user_data(request.state.user_id, "student_state", state.model_dump_json())
    return question


@app.post(
    "/career/interview/answer",
    response_model=InterviewSubmissionOutput,
    tags=["career"],
)
def submit_interview_answer(
    payload: InterviewSubmissionInput, request: Request
) -> InterviewSubmissionOutput:
    """Evaluate an interview answer and refresh the authenticated career state."""
    if payload.state.user_id != request.state.user_id:
        raise HTTPException(status_code=403, detail="State does not belong to this account.")
    if not any(item.job.id == payload.job.id for item in payload.state.recommendations):
        raise HTTPException(status_code=403, detail="Interview role is not in this student's matches.")
    result = orchestrator.submit_answer(payload)
    save_user_data(request.state.user_id, "profile", result.state.profile.model_dump_json())
    save_user_data(request.state.user_id, "student_state", result.state.model_dump_json())
    return result


@app.post("/career/interview/report", response_model=InterviewReport, tags=["career"])
def interview_report(
    payload: InterviewReportInput, request: Request
) -> InterviewReport:
    """Return a final report using the backend interview evaluator."""
    serialized = load_user_data(request.state.user_id, "student_state")
    if not serialized:
        raise HTTPException(status_code=404, detail="No saved career state was found.")
    state = StudentState.model_validate_json(serialized)
    if not any(item.job.id == payload.job.id for item in state.recommendations):
        raise HTTPException(status_code=403, detail="Interview role is not in this student's matches.")
    with timed_trace(state.trace, "MockInterviewAgent", f"report job={payload.job.title}") as result:
        report = orchestrator.interview_agent.report(payload)
        result["output"] = f"score={report.overall_score:.0f}"
    save_user_data(request.state.user_id, "student_state", state.model_dump_json())
    return report
