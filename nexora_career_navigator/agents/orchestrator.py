"""Coordinate agent work, bounded critic revisions, and feedback updates."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from nexora_career_navigator.agents.critic import CriticAgent
from nexora_career_navigator.agents.job_recommender import JobRecommenderAgent
from nexora_career_navigator.agents.mock_interview import MockInterviewAgent
from nexora_career_navigator.agents.resume_analyzer import ResumeAnalyzerAgent
from nexora_career_navigator.agents.roadmap import RoadmapAgent
from nexora_career_navigator.agents.skill_gap import SkillGapAgent
from nexora_career_navigator.core.schemas import (
    CriticInput, EvidenceSkill, InterviewEvaluationInput, InterviewQuestion,
    InterviewQuestionInput, InterviewReport, InterviewReportInput,
    InterviewSubmissionInput, InterviewSubmissionOutput, InterviewTurn, Job,
    JobRecommendationInput, OrchestratorRunInput, RoadmapInput, SkillGapInput,
    StudentProfile, StudentState,
)
from nexora_career_navigator.core.skill_graph import SkillGraph
from nexora_career_navigator.core.tracing import timed_trace
from nexora_career_navigator.llm.client import StructuredLLM

logger = logging.getLogger(__name__)
DATA_DIR = Path(__file__).parents[1] / "data"


def load_jobs(path: Path | None = None) -> list[Job]:
    """Load and validate the bundled job catalog."""
    jobs_path = path or DATA_DIR / "jobs.json"
    raw = json.loads(jobs_path.read_text(encoding="utf-8"))
    return [Job.model_validate(item) for item in raw]


class OrchestratorAgent:
    """Run recommendation, gap, roadmap, and interview feedback workflows."""

    def __init__(
        self,
        jobs: list[Job] | None = None,
        graph: SkillGraph | None = None,
        llm: StructuredLLM | None = None,
    ) -> None:
        self.jobs = jobs or load_jobs()
        self.graph = graph or SkillGraph.from_file()
        self.resume_analyzer = ResumeAnalyzerAgent()
        self.recommender = JobRecommenderAgent()
        self.critic = CriticAgent()
        self.skill_gap = SkillGapAgent(self.graph, self.jobs)
        self.roadmap_agent = RoadmapAgent()
        self.interview_agent = MockInterviewAgent(llm)
        self.llm = llm

    def analyze_resume(
        self, content: str, source_name: str = "resume.txt", trace: list | None = None
    ) -> StudentProfile:
        """Analyze extracted resume text and record the handoff."""
        target_trace = trace if trace is not None else []
        with timed_trace(target_trace, "ResumeAnalyzerAgent", f"source={source_name}") as result:
            profile = self.resume_analyzer.analyze_text(content, source_name)
            result["output"] = f"{len(profile.skills)} evidence-backed skills"
        return profile

    def run(self, input_data: OrchestratorRunInput) -> StudentState:
        """Recommend roles, debate realism, and create the leading role's roadmap."""
        profile = input_data.profile
        user_id = input_data.user_id
        weekly_hours = input_data.weekly_hours
        deadline_weeks = input_data.deadline_weeks
        state = StudentState(user_id=user_id, profile=profile)
        with timed_trace(state.trace, "JobRecommenderAgent", f"skills={len(profile.skills)}") as result:
            ranked = self.recommender.recommend(
                JobRecommendationInput(profile=profile, jobs=self.jobs, limit=len(self.jobs))
            )
            result["output"] = f"ranked {len(ranked)} roles"
        remaining = ranked
        approved_by_id = {}
        # A maximum of two passes enforces a strict critic-review budget.
        for round_number in range(2):
            batch = remaining[:5]
            if not batch:
                break
            with timed_trace(
                state.trace, "CriticAgent", f"round={round_number + 1}; candidates={len(batch)}"
            ) as result:
                review = self.critic.review(CriticInput(recommendations=batch, profile=profile))
                result["output"] = (
                    f"accepted={sum(item.accepted for item in review.reviews)}; "
                    f"revision_required={review.revision_required}"
                )
            rejected_ids: set[str] = set()
            for recommendation, verdict in zip(batch, review.reviews):
                recommendation.critic_notes = verdict.concerns or [
                    "Reviewed: role fit, seniority, and market demand are reasonable."
                ]
                if verdict.accepted:
                    approved_by_id[recommendation.job.id] = recommendation
                else:
                    rejected_ids.add(recommendation.job.id)
            if len(approved_by_id) >= 5 or not rejected_ids:
                break
            remaining = [
                item for item in remaining
                if item.job.id not in rejected_ids and item.job.id not in {
                    accepted_id for accepted_id in approved_by_id
                }
            ]
        state.recommendations = sorted(
            approved_by_id.values(),
            key=lambda item: (-item.readiness.final_score, -item.job.demand),
        )[:5]
        if not state.recommendations:
            logger.info("Critic rejected every initial role; no recommendations shown.")
            return state
        target = state.recommendations[0].job
        with timed_trace(state.trace, "SkillGapAgent", f"target={target.title}") as result:
            gaps = self.skill_gap.run(
                SkillGapInput(profile=profile, jobs=self.jobs, target_job=target)
            )
            result["output"] = f"{len(gaps.missing_skills)} ranked gaps"
        with timed_trace(state.trace, "RoadmapAgent", f"hours={weekly_hours}; weeks={deadline_weeks}") as result:
            state.roadmap = self.roadmap_agent.create(
                RoadmapInput(
                    target=target,
                    gaps=gaps,
                    weekly_hours=weekly_hours,
                    deadline_weeks=deadline_weeks,
                )
            )
            result["output"] = f"{len(state.roadmap.phases)} roadmap phases"
        return state

    def ask_question(
        self, input_data: InterviewQuestionInput, trace: list | None = None,
    ) -> InterviewQuestion:
        """Return one adaptive interview question."""
        target_trace = trace if trace is not None else []
        with timed_trace(
            target_trace,
            "MockInterviewAgent",
            f"job={input_data.job.title}; turn={input_data.turn_number}",
        ) as result:
            question = self.interview_agent.next_question(
                input_data
            )
            result["output"] = question.prompt
        return question

    def submit_answer(
        self,
        input_data: InterviewSubmissionInput,
    ) -> InterviewSubmissionOutput:
        """Score one response, feed evidence into the profile, then refresh guidance."""
        state = input_data.state
        job = input_data.job
        question = input_data.question
        answer = input_data.answer
        previous_turns = input_data.previous_turns
        weekly_hours = input_data.weekly_hours
        deadline_weeks = input_data.deadline_weeks
        with timed_trace(state.trace, "MockInterviewAgent", f"answer_words={len(answer.split())}") as result:
            evaluation = self.interview_agent.evaluate(
                InterviewEvaluationInput(question=question, answer=answer)
            )
            result["output"] = (
                f"correctness={evaluation.correctness:.0f}; "
                f"clarity={evaluation.clarity:.0f}; depth={evaluation.depth:.0f}"
            )
        turn = InterviewTurn(question=question, answer=answer, evaluation=evaluation)
        turns = [*previous_turns, turn]
        report = self.interview_agent.report(InterviewReportInput(job=job, turns=turns))
        by_name = {item.name.casefold(): item for item in state.profile.skills}
        for skill in evaluation.demonstrated_skills:
            by_name[skill.casefold()] = EvidenceSkill(
                name=skill,
                evidence=f"Mock interview answer: {answer[:220]}",
                confidence=min(0.9, max(0.55, evaluation.correctness / 100)),
            )
        state.profile.skills = list(by_name.values())
        if len(turns) >= 5:
            state.interview_history.append(report)
        old_roadmap = state.roadmap
        refreshed = self.run(
            OrchestratorRunInput(
                profile=state.profile,
                user_id=state.user_id,
                weekly_hours=(
                    old_roadmap.weekly_hours if old_roadmap else weekly_hours
                ),
                deadline_weeks=(
                    old_roadmap.deadline_weeks if old_roadmap else deadline_weeks
                ),
            )
        )
        if old_roadmap and refreshed.roadmap:
            completed_skills = {
                skill.casefold()
                for phase in old_roadmap.phases if phase.completed
                for skill in phase.skills
            }
            for phase in refreshed.roadmap.phases:
                phase.completed = bool(phase.skills) and all(
                    skill.casefold() in completed_skills for skill in phase.skills
                )
        # Keep the existing interview traces alongside the refresh handoffs.
        refreshed.trace = [*state.trace, *refreshed.trace]
        refreshed.interview_history = state.interview_history
        return InterviewSubmissionOutput(report=report, state=refreshed)
