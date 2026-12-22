"""Target-role skills compared against a student's evidence-backed profile."""

from __future__ import annotations

from nexora_career_navigator.core.schemas import SkillGapInput, SkillGapReport
from nexora_career_navigator.core.skill_graph import SkillGraph


class SkillGapAgent:
    """Report weighted, graph-aware target-role gaps."""

    def __init__(self, graph: SkillGraph, jobs: list[Job]) -> None:
        self.graph = graph
        self.jobs = jobs

    def run(self, input_data: SkillGapInput) -> SkillGapReport:
        return self.graph.rank_gaps(input_data.profile, input_data.jobs, input_data.target_job)
