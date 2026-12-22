"""Synchronous HTTP client used by Streamlit to call the FastAPI backend."""

from __future__ import annotations

import os
from typing import Any

import httpx

from nexora_career_navigator.core.schemas import (
    InterviewQuestion,
    InterviewReport,
    InterviewSubmissionInput,
    InterviewSubmissionOutput,
    Job,
    Roadmap,
    SkillGapReport,
    StudentProfile,
    StudentState,
)


class APIClientError(RuntimeError):
    """A backend connection, authentication, or request failure."""


class CareerAPIClient:
    """Authenticated API facade for Streamlit workflows."""

    def __init__(
        self,
        token: str | None = None,
        base_url: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("NEXORA_API_URL", "http://127.0.0.1:8000")
        ).rstrip("/")
        self.token = token
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=30,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def _request(
        self, method: str, path: str, *, payload: dict[str, Any] | None = None
    ) -> Any:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            response = self._client.request(
                method, path, json=payload, headers=headers
            )
        except httpx.RequestError as exc:
            raise APIClientError(
                "Cannot reach the career API. Start it with "
                "`uvicorn nexora_career_navigator.api.main:app --port 8000`."
            ) from exc
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.is_error:
            detail = body.get("detail") if isinstance(body, dict) else None
            raise APIClientError(str(detail or f"Career API returned HTTP {response.status_code}."))
        return body

    def signup(self, username: str, password: str) -> dict[str, Any]:
        return self._request(
            "POST", "/auth/signup", payload={"username": username, "password": password}
        )

    def login(self, username: str, password: str) -> dict[str, Any]:
        return self._request(
            "POST", "/auth/login", payload={"username": username, "password": password}
        )

    def load_profile(self) -> StudentProfile:
        return StudentProfile.model_validate(self._request("GET", "/profile"))

    def save_profile(self, profile: StudentProfile) -> StudentProfile:
        result = self._request("PUT", "/profile", payload=profile.model_dump(mode="json"))
        return StudentProfile.model_validate(result)

    def load_state(self) -> StudentState:
        return StudentState.model_validate(self._request("GET", "/state"))

    def save_state(self, state: StudentState) -> StudentState:
        result = self._request("PUT", "/state", payload=state.model_dump(mode="json"))
        return StudentState.model_validate(result)

    def analyze_resume(self, text: str, source_name: str) -> StudentProfile:
        result = self._request(
            "POST",
            "/career/resume/analyze",
            payload={"text": text, "source_name": source_name},
        )
        return StudentProfile.model_validate(result)

    def recommend(
        self,
        profile: StudentProfile,
        weekly_hours: int = 8,
        deadline_weeks: int = 8,
    ) -> StudentState:
        result = self._request(
            "POST",
            "/career/recommend",
            payload={
                "profile": profile.model_dump(mode="json"),
                "weekly_hours": weekly_hours,
                "deadline_weeks": deadline_weeks,
            },
        )
        return StudentState.model_validate(result)

    def skill_gaps(self, profile: StudentProfile, job: Job) -> SkillGapReport:
        result = self._request(
            "POST",
            "/career/gaps",
            payload={
                "profile": profile.model_dump(mode="json"),
                "target_job_id": job.id,
            },
        )
        return SkillGapReport.model_validate(result)

    def create_roadmap(
        self,
        profile: StudentProfile,
        job: Job,
        weekly_hours: int,
        deadline_weeks: int,
    ) -> Roadmap:
        result = self._request(
            "POST",
            "/career/roadmap",
            payload={
                "profile": profile.model_dump(mode="json"),
                "target_job_id": job.id,
                "weekly_hours": weekly_hours,
                "deadline_weeks": deadline_weeks,
            },
        )
        return Roadmap.model_validate(result)

    def interview_question(
        self, job: Job, turn_number: int, previous_score: float | None = None
    ) -> InterviewQuestion:
        result = self._request(
            "POST",
            "/career/interview/question",
            payload={
                "job_id": job.id,
                "turn_number": turn_number,
                "previous_score": previous_score,
            },
        )
        return InterviewQuestion.model_validate(result)

    def submit_interview_answer(
        self, payload: InterviewSubmissionInput
    ) -> InterviewSubmissionOutput:
        result = self._request(
            "POST",
            "/career/interview/answer",
            payload=payload.model_dump(mode="json"),
        )
        return InterviewSubmissionOutput.model_validate(result)

    def interview_report(self, job: Job, turns: list[Any]) -> InterviewReport:
        result = self._request(
            "POST",
            "/career/interview/report",
            payload={
                "job": job.model_dump(mode="json"),
                "turns": [turn.model_dump(mode="json") for turn in turns],
            },
        )
        return InterviewReport.model_validate(result)
