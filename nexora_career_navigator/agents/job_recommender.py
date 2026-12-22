"""Evidence-aware ranking of local career opportunities."""

from __future__ import annotations

from nexora_career_navigator.core.schemas import JobRecommendation, JobRecommendationInput
from nexora_career_navigator.core.scoring import score_readiness


class JobRecommenderAgent:
    """Propose roles and explain both match and missing qualifications."""

    def recommend(self, input_data: JobRecommendationInput) -> list[JobRecommendation]:
        profile = input_data.profile
        jobs = input_data.jobs
        recommendations: list[JobRecommendation] = []
        owned = {skill.name.casefold(): skill for skill in profile.skills}
        project_text = " ".join(
            f"{project.name} {project.description}" for project in profile.projects
        ).casefold()
        experience_text = " ".join(
            f"{item.title} {item.description}" for item in profile.experience
        ).casefold()
        for job in jobs:
            score = score_readiness(profile, job)
            missing = [
                skill for skill in job.required_skills
                if skill.casefold() not in owned
            ]
            why = [
                f"{skill}: {owned[skill.casefold()].evidence}"
                for skill in job.required_skills
                if skill.casefold() in owned and owned[skill.casefold()].evidence
            ]
            if any(name.casefold() in project_text for name in job.required_skills):
                why.append("Your project experience contains relevant skills.")
            if any(name.casefold() in experience_text for name in job.required_skills):
                why.append("Your experience includes relevant role evidence.")
            recommendations.append(
                JobRecommendation(
                    job=job,
                    readiness=score,
                    why_this_job=why or ["This entry-level role is a practical starting point for your stated interests."],
                    missing_skills=missing,
                )
            )
        return sorted(
            recommendations,
            key=lambda item: (-item.readiness.final_score, -item.job.demand, item.job.title),
        )[:input_data.limit]
