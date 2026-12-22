"""Deadline- and time-aware learning plan generation."""

from __future__ import annotations

from urllib.parse import quote_plus

from nexora_career_navigator.core.schemas import Roadmap, RoadmapInput, RoadmapPhase

DIRECT_YOUTUBE_VIDEOS = {
    "bash": (
        "https://www.youtube.com/watch?v=16d2lHc0Pe8&autoplay=1",
        "https://www.youtube.com/watch?v=7fs1i7TAMck&autoplay=1",
    ),
    "command line": (
        "https://www.youtube.com/watch?v=16d2lHc0Pe8&autoplay=1",
        "https://www.youtube.com/watch?v=7fs1i7TAMck&autoplay=1",
    ),
    "linux": (
        "https://www.youtube.com/watch?v=16d2lHc0Pe8&autoplay=1",
        "https://www.youtube.com/watch?v=7fs1i7TAMck&autoplay=1",
    ),
    "shell": (
        "https://www.youtube.com/watch?v=16d2lHc0Pe8&autoplay=1",
        "https://www.youtube.com/watch?v=7fs1i7TAMck&autoplay=1",
    ),
    "terminal": (
        "https://www.youtube.com/watch?v=16d2lHc0Pe8&autoplay=1",
        "https://www.youtube.com/watch?v=7fs1i7TAMck&autoplay=1",
    ),
}


def youtube_tutorial_url(skill: str) -> str:
    """Return a direct YouTube video when curated, otherwise a skill search."""
    direct_videos = DIRECT_YOUTUBE_VIDEOS.get(skill.strip().casefold())
    if direct_videos:
        return direct_videos[0]
    return (
        "https://www.youtube.com/results?search_query="
        f"{quote_plus(skill + ' tutorial')}"
    )


def youtube_tutorial_resources(skill: str) -> list[str]:
    """Provide direct play links for curated skills or a YouTube search fallback."""
    videos = DIRECT_YOUTUBE_VIDEOS.get(skill.strip().casefold())
    urls = videos or (youtube_tutorial_url(skill),)
    return [f"YouTube tutorials for {skill}: {url}" for url in urls]


def refresh_roadmap_youtube_links(roadmap: Roadmap) -> None:
    """Replace old persisted resources with current YouTube video links."""
    for phase in roadmap.phases:
        phase.free_resources = [
            resource
            for skill in phase.skills
            for resource in youtube_tutorial_resources(skill)
        ]


class RoadmapAgent:
    """Build practical learning phases with free references and checkable milestones."""

    def create(self, input_data: RoadmapInput) -> Roadmap:
        target = input_data.target
        gaps = input_data.gaps
        weekly_hours = input_data.weekly_hours
        deadline_weeks = input_data.deadline_weeks
        if weekly_hours < 1 or deadline_weeks < 1:
            raise ValueError("Weekly hours and deadline must both be at least one.")
        skills = [item.skill for item in gaps.missing_skills] or list(target.required_skills)
        chunk_size = max(1, (len(skills) + deadline_weeks - 1) // deadline_weeks)
        phases: list[RoadmapPhase] = []
        for week in range(1, deadline_weeks + 1):
            phase_skills = skills[(week - 1) * chunk_size : week * chunk_size]
            if not phase_skills:
                phase_skills = [target.title]
            focus = ", ".join(phase_skills)
            phases.append(
                RoadmapPhase(
                    week=week,
                    title=f"Week {week}: Build {focus}",
                    skills=phase_skills,
                    free_resources=[
                        resource
                        for skill in phase_skills
                        for resource in youtube_tutorial_resources(skill)
                    ],
                    mini_project=f"Create a small {target.category.lower()} project demonstrating {focus}.",
                    milestone=f"Publish one working project artifact and explain {focus} in a short README.",
                )
            )
        return Roadmap(
            target_job=target.title,
            deadline_weeks=deadline_weeks,
            weekly_hours=weekly_hours,
            phases=phases,
        )
