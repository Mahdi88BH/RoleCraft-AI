from state import CVData, JobAnalysis, WorkExperience


def test_alias_matches_js_to_javascript():
    cv = CVData(
        name="Alex",
        summary="Frontend engineer using JS and React.",
        work_experience=[
            WorkExperience(
                title="Engineer",
                company="Acme",
                dates="2020 - Present",
                bullet_points=["Built React interfaces with JS."],
            )
        ],
    )
    job = JobAnalysis(
        must_have_skills=["JavaScript"],
        keywords=["React", "Kubernetes"],
        key_requirements=[],
    )
    from gap_analysis import build_match_plan

    plan = build_match_plan(cv, job)
    assert "JavaScript" in plan.supported_keywords
    assert "Kubernetes" in plan.unsupported_keywords
    assert 0 < plan.match_score_before < 100


def test_known_alias_does_not_match_inside_another_word():
    cv = CVData(name="Alex", summary="I enjoy going to the theatre.")
    job = JobAnalysis(must_have_skills=["Go"])
    from gap_analysis import build_match_plan

    plan = build_match_plan(cv, job)
    assert "Go" in plan.unsupported_keywords
