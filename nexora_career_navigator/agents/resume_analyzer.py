"""Resume parsing and evidence-backed skill extraction."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from nexora_career_navigator.core.schemas import (
    EvidenceSkill, Experience, Project, ResumeAnalysisInput, StudentProfile,
)

KNOWN_SKILLS = {
    "python", "sql", "excel", "statistics", "pandas", "numpy",
    "data visualization", "matplotlib", "seaborn", "machine learning",
    "scikit-learn", "pytorch", "nlp", "deep learning", "a/b testing",
    "javascript", "html", "css", "react", "typescript", "node.js",
    "rest apis", "git", "testing", "docker", "ci/cd", "linux",
    "networking", "aws", "cloud", "kubernetes", "cybersecurity",
    "security", "postgresql", "etl", "airflow", "spark", "dbt",
    "figma", "user research", "prototyping", "accessibility",
    "communication", "requirements analysis", "research",
    "technical writing", "troubleshooting", "kotlin", "android",
    "java", "c", "c++", "c#", "unity", "3d math", "electronics",
    "swift", "ios", "r", "tableau", "power bi", "product analytics",
    "ux design", "prompt engineering", "vector databases", "mlops",
    "terraform", "graphql", "redis", "fastapi", "django",
}


def extract_text(path: Path) -> str:
    """Read supported PDF, DOCX, or plain-text resumes."""
    suffix = path.suffix.casefold()
    if suffix == ".pdf":
        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    if suffix == ".docx":
        return "\n".join(paragraph.text for paragraph in Document(path).paragraphs)
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="replace")
    raise ValueError("Upload a PDF, DOCX, or TXT resume.")


class ResumeAnalyzerAgent:
    """Extract explicit resume facts and quote evidence for each skill."""

    def analyze(self, path: Path) -> StudentProfile:
        text = extract_text(path)
        return self.analyze_text(text, path.name)

    def analyze_text(self, text: str, source_name: str = "resume") -> StudentProfile:
        return self.run(ResumeAnalysisInput(text=text, source_name=source_name))

    def run(self, input_data: ResumeAnalysisInput) -> StudentProfile:
        """Parse resume text into the validated profile output contract."""
        text = input_data.text
        lines = [line.strip(" -\t") for line in text.splitlines() if line.strip()]
        folded = text.casefold()
        skills: list[EvidenceSkill] = []
        for skill in sorted(KNOWN_SKILLS, key=lambda value: (-len(value), value)):
            match = re.search(rf"(?<![\w+#]){re.escape(skill)}(?![\w+#])", folded)
            if match:
                start = text.rfind("\n", 0, match.start()) + 1
                end = text.find("\n", match.end())
                evidence = text[start : len(text) if end < 0 else end].strip()
                skills.append(
                    EvidenceSkill(
                        name=skill.title() if skill not in {"sql", "nlp", "html", "css", "aws", "git", "ios", "etl"} else skill.upper(),
                        evidence=evidence[:300],
                        confidence=0.85,
                    )
                )
        education = [
            line for line in lines
            if re.search(r"\b(student|university|college|bachelor|master|degree|graduat)\b", line, re.I)
        ]
        projects: list[Project] = []
        for line in lines:
            if re.match(r"(?:[-*]\s*)?[^:]{2,60}:", line):
                title, description = line.split(":", 1)
                if any(word in title.casefold() for word in ("project", "planner", "explorer", "dashboard", "app")):
                    associated = [item.name for item in skills if item.name.casefold() in line.casefold()]
                    projects.append(Project(name=title.strip(" -*"), description=description.strip(), skills=associated))
        experiences: list[Experience] = []
        for line in lines:
            if re.search(r"\b(intern|tutor|engineer|analyst|assistant|developer)\b", line, re.I) and not line.startswith("-"):
                experiences.append(Experience(title=line[:120], description=line))
        interests: list[str] = []
        for line in lines:
            if line.casefold().startswith("interests:"):
                interests = [part.strip() for part in line.split(":", 1)[1].split(",") if part.strip()]
        return StudentProfile(
            education=education,
            skills=skills,
            projects=projects,
            experience=experiences,
            interests=interests,
            source_name=input_data.source_name,
        )
