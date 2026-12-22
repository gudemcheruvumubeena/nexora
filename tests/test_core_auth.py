import json

import pytest
from pydantic import BaseModel

from nexora_career_navigator.auth import db
from nexora_career_navigator.auth.security import hash_password, verify_password
from nexora_career_navigator.core.schemas import (
    EvidenceSkill,
    Job,
    StudentProfile,
    revalidate_model,
)
from nexora_career_navigator.core.scoring import score_readiness
from nexora_career_navigator.core.skill_graph import SkillGraph


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "users.db"))
    monkeypatch.setenv("MONGODB_URI", "")
    db.init_db()


def test_bcrypt_hash_and_authentication():
    stored = hash_password("safe-passphrase")
    assert stored != "safe-passphrase"
    assert verify_password("safe-passphrase", stored)
    assert not verify_password("wrong", stored)
    account = db.signup("alex", "safe-passphrase")
    assert db.authenticate("alex", "safe-passphrase")["id"] == account["id"]


def test_wrong_password_duplicate_and_lockout(monkeypatch):
    db.signup("alex", "correct-password")
    with pytest.raises(db.AuthError, match="Incorrect"):
        db.authenticate("alex", "wrong")
    with pytest.raises(db.AuthError, match="already exists"):
        db.signup("ALEX", "other-password")
    for _ in range(3):
        with pytest.raises(db.AuthError):
            db.authenticate("alex", "wrong")
    with pytest.raises(db.AuthError, match="locked for 30 seconds"):
        db.authenticate("alex", "wrong")
    with pytest.raises(db.AuthError, match="Try again"):
        db.authenticate("alex", "correct-password")


def test_user_data_is_scoped_to_account():
    one = db.signup("one", "password-one")
    two = db.signup("two", "password-two")
    db.save_user_data(one["id"], "profile", json.dumps({"skills": ["Python"]}))
    assert db.load_user_data(two["id"], "profile") is None


def test_evidence_schema_marks_unsubstantiated_skills():
    claimed = EvidenceSkill(name="Python", confidence=0.9)
    evidenced = EvidenceSkill(name="SQL", evidence="Used SQL in a project", confidence=0.8)
    assert claimed.status == "claimed, unverified"
    assert claimed.confidence == 0
    assert evidenced.status == "verified"
    with pytest.raises(ValueError):
        EvidenceSkill(name="bad", confidence=1.1)


def test_stale_profile_instance_can_be_revalidated_after_hot_reload():
    class PreviousStudentProfile(BaseModel):
        education: list[str]
        skills: list[dict]
        projects: list[dict]
        experience: list[dict]
        interests: list[str]
        source_name: str

    old_profile = PreviousStudentProfile(
        education=["Computer Science student"],
        skills=[],
        projects=[],
        experience=[],
        interests=[],
        source_name="resume.pdf",
    )
    refreshed = revalidate_model(StudentProfile, old_profile)
    assert isinstance(refreshed, StudentProfile)
    assert refreshed.education == ["Computer Science student"]


def test_readiness_transparently_weights_evidence_and_practical_fit():
    job = Job(
        id="analyst", title="Analyst", category="Data",
        required_skills={"Python": 1.0, "SQL": 1.0},
    )
    profile = StudentProfile(
        skills=[EvidenceSkill(name="Python", evidence="Built a Python app", confidence=1)],
    )
    score = score_readiness(profile, job)
    assert score.skill_match == 50
    assert score.evidence_strength == 50
    assert score.final_score == 40


def test_gap_ranking_uses_number_of_jobs_unlocked():
    graph = SkillGraph({"python": [], "sql": []})
    python_jobs = [
        Job(id="1", title="Data", category="Data", required_skills={"Python": 1}),
        Job(id="2", title="ML", category="AI", required_skills={"Python": 1}),
        Job(id="3", title="Web", category="Software", required_skills={"SQL": 1}),
    ]
    report = graph.rank_gaps(StudentProfile(), python_jobs, python_jobs[0])
    assert report.missing_skills[0].skill == "Python"
    assert report.missing_skills[0].unlock_value == 2
