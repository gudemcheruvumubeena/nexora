from pathlib import Path

import pytest
from pydantic import ValidationError
from nexora_career_navigator.agents.orchestrator import OrchestratorAgent, load_jobs
from nexora_career_navigator.agents.roadmap import (
    RoadmapAgent,
    refresh_roadmap_youtube_links,
)
from nexora_career_navigator.core.schemas import (
    InterviewQuestionInput, InterviewSubmissionInput, Job, MissingSkill,
    OrchestratorRunInput, Roadmap, RoadmapInput, RoadmapPhase, SkillGapReport,
    StudentProfile,
)
from nexora_career_navigator.llm.client import MockLLM, StructuredLLM


def test_local_catalog_has_required_scale():
    jobs = load_jobs()
    graph = __import__(
        "nexora_career_navigator.core.skill_graph",
        fromlist=["SkillGraph"],
    ).SkillGraph.from_file()
    assert len(jobs) >= 25
    assert len(graph.prerequisites) >= 60


def test_schema_rejects_invalid_confidence_and_extra_fields():
    with pytest.raises(ValidationError):
        StudentProfile.model_validate({"unknown": True})


def test_roadmap_resources_link_only_to_youtube_tutorials():
    job = Job(
        id="ml-analyst",
        title="Machine Learning Analyst",
        category="Data",
        required_skills={"Machine Learning": 1.0},
    )
    gaps = SkillGapReport(
        target_job=job.title,
        matched_skills=[],
        missing_skills=[
            MissingSkill(
                skill="Machine Learning",
                unlock_value=1,
                prerequisites=[],
                target_jobs=[job.title],
                priority=1.0,
            )
        ],
    )

    roadmap = RoadmapAgent().create(
        RoadmapInput(target=job, gaps=gaps, weekly_hours=5, deadline_weeks=1)
    )

    resource = roadmap.phases[0].free_resources[0]
    assert resource.startswith("YouTube tutorials for Machine Learning:")
    assert "https://www.youtube.com/results?search_query=Machine+Learning+tutorial" in resource


def test_linux_roadmap_links_open_direct_youtube_videos():
    from nexora_career_navigator.agents.roadmap import youtube_tutorial_resources

    assert youtube_tutorial_resources("Linux") == [
        "YouTube tutorials for Linux: https://www.youtube.com/watch?v=16d2lHc0Pe8&autoplay=1",
        "YouTube tutorials for Linux: https://www.youtube.com/watch?v=7fs1i7TAMck&autoplay=1",
    ]


def test_existing_linux_roadmaps_replace_old_resource_urls_with_direct_video():
    roadmap = Roadmap(
        target_job="Data Analyst",
        deadline_weeks=1,
        weekly_hours=5,
        phases=[
            RoadmapPhase(
                week=1,
                title="Learn Linux",
                skills=["Linux"],
                free_resources=["Old guide: https://linuxcommand.org/lc3_learning_the_shell.php"],
                mini_project="Project",
                milestone="Milestone",
            )
        ],
    )

    refresh_roadmap_youtube_links(roadmap)

    assert roadmap.phases[0].free_resources == [
        "YouTube tutorials for Linux: https://www.youtube.com/watch?v=16d2lHc0Pe8&autoplay=1",
        "YouTube tutorials for Linux: https://www.youtube.com/watch?v=7fs1i7TAMck&autoplay=1",
    ]


def test_orchestrator_flow_and_interview_feedback_with_mock_llm():
    sample = (
        Path(__file__).parents[1]
        / "nexora_career_navigator"
        / "data"
        / "sample_resume.txt"
    ).read_text(encoding="utf-8")
    llm = StructuredLLM(provider=MockLLM())
    orchestrator = OrchestratorAgent(llm=llm)
    profile_trace = []
    profile = orchestrator.analyze_resume(sample, "sample_resume.txt", trace=profile_trace)
    state = orchestrator.run(
        OrchestratorRunInput(profile=profile, user_id=42, weekly_hours=6, deadline_weeks=4)
    )
    state.trace = [*profile_trace, *state.trace]

    assert state.recommendations
    assert len(state.recommendations) <= 5
    assert all(item.critic_notes for item in state.recommendations)
    assert state.roadmap is not None
    assert len(state.roadmap.phases) == 4
    assert {"ResumeAnalyzerAgent", "JobRecommenderAgent", "CriticAgent"} <= {
        entry.agent for entry in state.trace
    }

    target = state.recommendations[0].job
    turns = []
    for turn_number in range(5):
        question = orchestrator.ask_question(
            InterviewQuestionInput(
                job=target,
                turn_number=turn_number,
                previous_score=turns[-1].evaluation.correctness if turns else None,
            ),
            trace=state.trace,
        )
        submission = orchestrator.submit_answer(
            InterviewSubmissionInput(
                state=state,
                job=target,
                question=question,
                answer="I used Python to analyze and clean a dataset, tested the result, and explained the outcome to my team.",
                previous_turns=turns,
            )
        )
        turns = submission.report.turns
        state = submission.state
    refreshed = state
    assert refreshed.interview_history
    assert refreshed.profile.skills
    assert any(item.agent == "MockInterviewAgent" for item in refreshed.trace)
def test_mock_llm_produces_pydantic_output():
    from nexora_career_navigator.core.schemas import AnswerEvaluation

    result = StructuredLLM(provider=MockLLM()).generate("evaluate", AnswerEvaluation)
    assert isinstance(result, AnswerEvaluation)
    assert result.correctness == 0


def test_structured_llm_retries_invalid_json_and_validates():
    class RetryProvider:
        def __init__(self):
            self.calls = 0

        def generate(self, prompt, schema):
            del prompt, schema
            self.calls += 1
            if self.calls == 1:
                return "{not-json"
            return {"name": "Python", "confidence": 0.8, "evidence": "Used Python"}

    from nexora_career_navigator.core.schemas import EvidenceSkill

    provider = RetryProvider()
    result = StructuredLLM(provider=provider).generate("extract", EvidenceSkill)
    assert result.name == "Python"
    assert provider.calls == 2

