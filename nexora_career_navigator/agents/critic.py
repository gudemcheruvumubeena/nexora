"""Independent realism and market-demand review of proposed jobs."""

from __future__ import annotations

from nexora_career_navigator.core.schemas import (
    CriticInput, CriticReport, CriticReview,
)


class CriticAgent:
    """Challenge unrealistic, weak, or seniority-mismatched recommendations."""

    def review(self, input_data: CriticInput) -> CriticReport:
        recommendations = input_data.recommendations
        profile = input_data.profile
        reviews: list[CriticReview] = []
        has_experience = bool(profile.experience)
        for index, item in enumerate(recommendations):
            concerns: list[str] = []
            if item.readiness.final_score < 15:
                concerns.append("Weak current skill match; present as a stretch role, not an immediate fit.")
            if item.job.demand < 0.65:
                concerns.append("Market-demand signal is relatively low compared with available alternatives.")
            if item.job.seniority == "mid" and not has_experience:
                concerns.append("Seniority may be too high for the experience shown.")
            if item.job.seniority == "junior" and not has_experience:
                concerns.append("Junior-level expectations may require more hands-on practice.")
            reviews.append(
                CriticReview(
                    recommendation_index=index,
                    concerns=concerns,
                    accepted=item.readiness.final_score >= 15 and item.job.demand >= 0.55,
                )
            )
        return CriticReport(reviews=reviews, revision_required=any(not item.accepted for item in reviews))
