"""Synchronous HTTP client used by Streamlit to call the FastAPI backend."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit, urlunsplit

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

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class CareerAPIClient:
    """Authenticated API facade for Streamlit workflows."""

    def __init__(
        self,
        token: str | None = None,
        base_url: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        configured_url = base_url or os.getenv("NEXORA_API_URL", "").strip()
        self._configuration_error: str | None = None
        if configured_url:
            self.base_url: str | None = self._normalize_base_url(configured_url)
        elif self._is_render_environment():
            self.base_url = None
            self._configuration_error = (
                "NEXORA_API_URL is not configured on Render. Set it to the "
                "deployed FastAPI service URL."
            )
        else:
            self.base_url = "http://127.0.0.1:8000"
        self.token = token
        self._client = httpx.Client(
            base_url=self.base_url or "",
            timeout=float(os.getenv("NEXORA_API_TIMEOUT", "90")),
            transport=transport,
        )

    @staticmethod
    def _is_render_environment() -> bool:
        return (
            os.getenv("RENDER", "").strip().casefold() == "true"
            or bool(os.getenv("RENDER_SERVICE_ID", "").strip())
        )

    @staticmethod
    def _normalize_base_url(configured_url: str) -> str:
        """Accept Render service hostnames as well as fully qualified URLs."""
        value = configured_url.strip()
        if not value:
            raise ValueError("NEXORA_API_URL must not be empty.")
        if "://" not in value:
            scheme = "http" if value.startswith(("localhost", "127.0.0.1")) else "https"
            value = f"{scheme}://{value}"
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("NEXORA_API_URL must be an HTTP(S) URL or service hostname.")
        return urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", "")
        )

    def close(self) -> None:
        self._client.close()

    def _request(
        self, method: str, path: str, *, payload: dict[str, Any] | None = None
    ) -> Any:
        if self._configuration_error:
            raise APIClientError(self._configuration_error)
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            response = self._client.request(
                method, path, json=payload, headers=headers
            )
        except httpx.RequestError as exc:
            raise APIClientError(
                "Cannot reach the career API. Check NEXORA_API_URL and confirm "
                "the FastAPI service is running."
            ) from exc
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.is_error:
            detail = body.get("detail") if isinstance(body, dict) else None
            raise APIClientError(
                str(detail or f"Career API returned HTTP {response.status_code}."),
                status_code=response.status_code,
            )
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
