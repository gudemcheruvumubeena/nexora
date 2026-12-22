"""Prerequisite graph helpers and cross-job unlock ranking."""

from __future__ import annotations

import json
from pathlib import Path

from nexora_career_navigator.core.schemas import Job, MissingSkill, SkillGapReport, StudentProfile


class SkillGraph:
    """A directed graph represented as skill-to-prerequisites adjacency."""

    def __init__(self, prerequisites: dict[str, list[str]]) -> None:
        self.prerequisites = {
            skill.casefold(): [item.casefold() for item in required]
            for skill, required in prerequisites.items()
        }

    @classmethod
    def from_file(cls, path: Path | None = None) -> "SkillGraph":
        data_path = path or Path(__file__).parents[1] / "data" / "skill_graph.json"
        with data_path.open(encoding="utf-8") as file:
            raw = json.load(file)
        return cls(raw["prerequisites"])

    def prerequisites_for(self, skill: str) -> list[str]:
        """Return immediate prerequisites, preserving display capitalization."""
        key = skill.casefold()
        return self.prerequisites.get(key, [])

    def rank_gaps(
        self, profile: StudentProfile, jobs: list[Job], target_job: Job | None = None
    ) -> SkillGapReport:
        """Rank target-job gaps by number of jobs each skill can help unlock."""
        target = target_job or (jobs[0] if jobs else None)
        if target is None:
            raise ValueError("At least one target job is required.")
        known = {skill.name.casefold() for skill in profile.skills}
        job_skill_sets = {
            job.title: {skill.casefold() for skill in job.required_skills}
            for job in jobs
        }
        missing = [
            skill for skill in target.required_skills if skill.casefold() not in known
        ]
        ranked: list[MissingSkill] = []
        for skill in missing:
            key = skill.casefold()
            opened = [
                title for title, required in job_skill_sets.items() if key in required
            ]
            prerequisite_keys = self.prerequisites_for(skill)
            display_lookup = {
                item.casefold(): item for job in jobs for item in job.required_skills
            }
            ranked.append(
                MissingSkill(
                    skill=skill,
                    unlock_value=len(opened),
                    prerequisites=[
                        display_lookup.get(item, item.title())
                        for item in prerequisite_keys
                    ],
                    target_jobs=opened,
                    priority=round(
                        len(opened) * target.required_skills[skill], 3
                    ),
                )
            )
        ranked.sort(key=lambda gap: (-gap.unlock_value, -gap.priority, gap.skill))
        return SkillGapReport(
            target_job=target.title,
            matched_skills=[
                skill for skill in target.required_skills
                if skill.casefold() in known
            ],
            missing_skills=ranked,
        )
