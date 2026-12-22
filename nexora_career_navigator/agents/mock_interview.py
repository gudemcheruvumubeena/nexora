"""Adaptive one-question-at-a-time mock interview and evaluation."""

from __future__ import annotations

from nexora_career_navigator.core.schemas import (
    AnswerEvaluation, InterviewEvaluationInput, InterviewQuestion,
    InterviewQuestionInput, InterviewReport, InterviewReportInput, InterviewTurn,
)
from nexora_career_navigator.llm.client import MockLLM, StructuredLLM
from nexora_career_navigator.llm.prompts import ANSWER_EVALUATION


class MockInterviewAgent:
    """Ask adaptive questions and score answers across three dimensions."""

    def __init__(self, llm: StructuredLLM | None = None) -> None:
        self.llm = llm or StructuredLLM()

    def next_question(self, input_data: InterviewQuestionInput) -> InterviewQuestion:
        job = input_data.job
        turn_number = input_data.turn_number
        previous_score = input_data.previous_score
        difficulty = "beginner" if previous_score is None or previous_score < 45 else (
            "intermediate" if previous_score < 78 else "advanced"
        )
        if turn_number % 2:
            return InterviewQuestion(
                prompt=f"Tell me about a time you learned something relevant to {job.title}. What did you do and what changed?",
                category="behavioral",
                difficulty=difficulty,
                evaluates=["communication", "reflection"],
            )
        skill = list(job.required_skills)[(turn_number // 2) % len(job.required_skills)]
        return InterviewQuestion(
            prompt=f"How would you use {skill} to solve a realistic problem in a {job.title} role?",
            category="technical",
            difficulty=difficulty,
            evaluates=[skill],
        )

    def evaluate(self, input_data: InterviewEvaluationInput) -> AnswerEvaluation:
        question = input_data.question
        answer = input_data.answer
        prompt = f"{ANSWER_EVALUATION}\nQuestion: {question.prompt}\nAnswer: {answer}\nEvaluates: {question.evaluates}"
        evaluation = self.llm.generate(prompt, AnswerEvaluation)
        if not answer.strip():
            return AnswerEvaluation(
                correctness=0, clarity=0, depth=0,
                feedback="No answer was provided. Try a short, specific example.",
                improvement_skills=question.evaluates,
            )
        if isinstance(self.llm.provider, MockLLM):
            # Mock provider values are intentionally conservative; enrich them with a simple rubric.
            words = len(answer.split())
            score = min(90, 25 + words * 1.5)
            evaluation = AnswerEvaluation(
                correctness=min(75, score),
                clarity=min(85, 35 + min(words, 50)),
                depth=min(80, 20 + words),
                feedback="Add a concrete example, explain your reasoning, and state the outcome.",
                demonstrated_skills=question.evaluates if words >= 12 else [],
                improvement_skills=[] if words >= 12 else question.evaluates,
            )
        return evaluation

    def report(self, input_data: InterviewReportInput) -> InterviewReport:
        job = input_data.job
        turns = input_data.turns
        values = [
            (turn.evaluation.correctness + turn.evaluation.clarity + turn.evaluation.depth) / 3
            for turn in turns
        ]
        demonstrated = sorted({
            skill for turn in turns for skill in turn.evaluation.demonstrated_skills
        })
        improve = sorted({
            skill for turn in turns for skill in turn.evaluation.improvement_skills
        })
        return InterviewReport(
            target_job=job.title,
            turns=turns,
            overall_score=round(sum(values) / len(values), 1) if values else 0,
            strengths=demonstrated,
            practice_next=improve,
        )
