"""Validated input and output contracts shared by agents and APIs."""

from __future__ import annotations

from typing import Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


ModelT = TypeVar("ModelT", bound=BaseModel)


def revalidate_model(model_type: type[ModelT], value: BaseModel | dict) -> ModelT:
    """Rebuild a model instance from data, including instances from a prior hot reload."""
    payload = value.model_dump(mode="python") if isinstance(value, BaseModel) else value
    return model_type.model_validate(payload)


class EvidenceSkill(StrictModel):
    name: str = Field(min_length=1)
    evidence: str | None = None
    confidence: float = Field(ge=0, le=1)
    status: Literal["verified", "claimed, unverified"] = "claimed, unverified"

    @model_validator(mode="after")
    def evidence_matches_status(self) -> "EvidenceSkill":
        if self.evidence and self.confidence > 0 and self.status != "verified":
            self.status = "verified"
        if not self.evidence:
            self.confidence = 0.0
            self.status = "claimed, unverified"
        return self


class Project(StrictModel):
    name: str
    description: str
    skills: list[str] = Field(default_factory=list)


class Experience(StrictModel):
    title: str
    organization: str = ""
    description: str = ""
    years: float = Field(default=0, ge=0)


class StudentProfile(StrictModel):
    education: list[str] = Field(default_factory=list)
    skills: list[EvidenceSkill] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    source_name: str = ""


class ResumeAnalysisInput(StrictModel):
    text: str
    source_name: str = "resume"


class Job(StrictModel):
    id: str
    title: str
    category: str
    required_skills: dict[str, float]
    responsibilities: list[str] = Field(default_factory=list)
    seniority: Literal["entry", "junior", "mid"] = "entry"
    demand: float = Field(default=0.7, ge=0, le=1)


class SkillGapInput(StrictModel):
    profile: StudentProfile
    jobs: list[Job]
    target_job: Job


class JobRecommendationInput(StrictModel):
    profile: StudentProfile
    jobs: list[Job]
    limit: int = Field(default=5, ge=1, le=100)


class ScoreBreakdown(StrictModel):
    skill_match: float = Field(ge=0, le=100)
    evidence_strength: float = Field(ge=0, le=100)
    project_experience_fit: float = Field(ge=0, le=100)
    final_score: float = Field(ge=0, le=100)


class JobRecommendation(StrictModel):
    job: Job
    readiness: ScoreBreakdown
    why_this_job: list[str]
    missing_skills: list[str]
    critic_notes: list[str] = Field(default_factory=list)


class CriticInput(StrictModel):
    recommendations: list[JobRecommendation]
    profile: StudentProfile


class MissingSkill(StrictModel):
    skill: str
    unlock_value: int = Field(ge=0)
    prerequisites: list[str] = Field(default_factory=list)
    target_jobs: list[str] = Field(default_factory=list)
    priority: float = Field(ge=0)


class SkillGapReport(StrictModel):
    target_job: str
    matched_skills: list[str]
    missing_skills: list[MissingSkill]


class RoadmapPhase(StrictModel):
    week: int = Field(ge=1)
    title: str
    skills: list[str]
    free_resources: list[str]
    mini_project: str
    milestone: str
    completed: bool = False


class Roadmap(StrictModel):
    target_job: str
    deadline_weeks: int = Field(ge=1)
    weekly_hours: int = Field(ge=1)
    phases: list[RoadmapPhase]


class RoadmapInput(StrictModel):
    target: Job
    gaps: SkillGapReport
    weekly_hours: int = Field(ge=1, le=80)
    deadline_weeks: int = Field(ge=1, le=52)


class InterviewQuestion(StrictModel):
    prompt: str
    category: Literal["technical", "behavioral"]
    difficulty: Literal["beginner", "intermediate", "advanced"]
    evaluates: list[str]


class InterviewQuestionInput(StrictModel):
    job: Job
    turn_number: int = Field(ge=0)
    previous_score: float | None = Field(default=None, ge=0, le=100)


class AnswerEvaluation(StrictModel):
    correctness: float = Field(ge=0, le=100)
    clarity: float = Field(ge=0, le=100)
    depth: float = Field(ge=0, le=100)
    feedback: str
    demonstrated_skills: list[str] = Field(default_factory=list)
    improvement_skills: list[str] = Field(default_factory=list)


class InterviewEvaluationInput(StrictModel):
    question: InterviewQuestion
    answer: str


class InterviewTurn(StrictModel):
    question: InterviewQuestion
    answer: str
    evaluation: AnswerEvaluation


class InterviewReportInput(StrictModel):
    job: Job
    turns: list[InterviewTurn]


class InterviewReport(StrictModel):
    target_job: str
    turns: list[InterviewTurn]
    overall_score: float = Field(ge=0, le=100)
    strengths: list[str]
    practice_next: list[str]


class AgentTraceEntry(StrictModel):
    agent: str
    input_summary: str
    output_summary: str
    latency_ms: float = Field(ge=0)
    status: Literal["success", "error"] = "success"


class StudentState(StrictModel):
    user_id: int
    profile: StudentProfile = Field(default_factory=StudentProfile)
    recommendations: list[JobRecommendation] = Field(default_factory=list)
    roadmap: Roadmap | None = None
    interview_history: list[InterviewReport] = Field(default_factory=list)
    trace: list[AgentTraceEntry] = Field(default_factory=list)


class OrchestratorRunInput(StrictModel):
    profile: StudentProfile
    user_id: int = Field(gt=0)
    weekly_hours: int = Field(default=8, ge=1, le=80)
    deadline_weeks: int = Field(default=8, ge=1, le=52)


class InterviewSubmissionInput(StrictModel):
    state: StudentState
    job: Job
    question: InterviewQuestion
    answer: str
    previous_turns: list[InterviewTurn] = Field(default_factory=list)
    weekly_hours: int = Field(default=8, ge=1, le=80)
    deadline_weeks: int = Field(default=8, ge=1, le=52)


class InterviewSubmissionOutput(StrictModel):
    report: InterviewReport
    state: StudentState


class CriticReview(StrictModel):
    recommendation_index: int = Field(ge=0)
    concerns: list[str] = Field(default_factory=list)
    accepted: bool


class CriticReport(StrictModel):
    reviews: list[CriticReview]
    revision_required: bool = False
