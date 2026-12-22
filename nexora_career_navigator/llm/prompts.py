"""Prompt fragments used by the structured language-model client."""

RESUME_EXTRACTION = (
    "Extract a student career profile only from facts in the supplied resume. "
    "For every skill include a short exact evidence quote and a confidence from 0 to 1. "
    "Never invent evidence; skills without quotes must be marked claimed, unverified."
)
ANSWER_EVALUATION = (
    "Evaluate the interview answer for correctness, clarity, and depth from 0 to 100. "
    "Be supportive, specific, and list demonstrated and improvable skills."
)
