import re

from graph import _cv_quality_issues
from state import CVData, JobAnalysis
from verification import compute_change_fraction, truthfulness_issues, verify_rewrite


def changed_cv(original: CVData) -> CVData:
    payload = original.model_dump()
    payload["summary"] = (
        "Backend engineer focused on reliable Python APIs and PostgreSQL delivery."
    )
    for job in payload["work_experience"]:
        rewritten = []
        for bullet in job["bullet_points"]:
            numbers = re.findall(r"\d[\d,.]*(?:\s?%|\s?(?:k|m|bn|x)\b)?", bullet)
            if numbers:
                rewritten.append(
                    "Improved delivery reliability for " + ", ".join(numbers) + "."
                )
            else:
                rewritten.append("Improved delivery reliability and documentation.")
        job["bullet_points"] = rewritten
    return CVData.model_validate(payload)


def test_quality_gate_requires_name_and_experience_or_education():
    assert _cv_quality_issues(CVData(name=""))
    assert _cv_quality_issues(CVData(name="Only Name"))
    assert _cv_quality_issues(CVData(name="Only Name", education=[]))
    assert not _cv_quality_issues(
        CVData(
            name="Valid",
            education=[
                {
                    "degree": "BSc",
                    "institution": "University",
                    "dates": "2020",
                }
            ],
        )
    )


def test_truthfulness_rejects_invented_employer_date_skill_and_number(base_cv):
    rebuilt = changed_cv(base_cv)
    rebuilt.work_experience[0].company = "Globex"
    rebuilt.work_experience[0].dates = "2022 - Present"
    rebuilt.skills.append("Kubernetes")
    rebuilt.work_experience[0].bullet_points.append(
        "Increased revenue by 87%."
    )
    issues = truthfulness_issues(base_cv, rebuilt, original_raw_text="")
    joined = "\n".join(issues)
    assert "companies" in joined
    assert "employment dates" in joined
    assert "new skill" in joined
    assert "87%" in joined


def test_change_checker_detects_unchanged_and_rewritten_bullets(base_cv):
    unchanged_fraction = compute_change_fraction(base_cv, base_cv)
    assert unchanged_fraction == 0.0

    rebuilt = changed_cv(base_cv)
    changed_fraction = compute_change_fraction(base_cv, rebuilt)
    assert changed_fraction == 1.0

    unchanged = verify_rewrite(base_cv, base_cv, JobAnalysis())
    assert not unchanged.change_ok
    assert not unchanged.summary_changed
    assert not unchanged.ok

    changed = verify_rewrite(base_cv, rebuilt, JobAnalysis())
    assert changed.change_ok
    assert changed.summary_changed
    assert changed.truthfulness_ok
