"""Transparent readiness scoring."""

from __future__ import annotations

from nexora_career_navigator.core.schemas import Job, ScoreBreakdown, StudentProfile


def score_readiness(profile: StudentProfile, job: Job) -> ScoreBreakdown:
    """Score weighted skill match, evidence strength, and practical fit."""
    skills = {item.name.casefold(): item for item in profile.skills}
    project_skills = {
        skill.casefold() for project in profile.projects for skill in project.skills
    }
    experience_text = " ".join(
        f"{item.title} {item.description}" for item in profile.experience
    ).casefold()
    total_weight = sum(job.required_skills.values()) or 1.0
    matched_weight = 0.0
    evidence_weight = 0.0
    for required, weight in job.required_skills.items():
        skill = skills.get(required.casefold())
        if skill is None:
            continue
        matched_weight += weight
        evidence_weight += weight * skill.confidence
    skill_match = 100 * matched_weight / total_weight
    evidence_strength = 100 * evidence_weight / total_weight
    fit_signals = sum(
        1 for required in job.required_skills
        if required.casefold() in project_skills or required.casefold() in experience_text
    )
    practical_fit = 100 * fit_signals / max(len(job.required_skills), 1)
    final_score = 0.50 * skill_match + 0.30 * evidence_strength + 0.20 * practical_fit
    return ScoreBreakdown(
        skill_match=round(skill_match, 1),
        evidence_strength=round(evidence_strength, 1),
        project_experience_fit=round(practical_fit, 1),
        final_score=round(final_score, 1),
    )
