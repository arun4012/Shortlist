import pytest

from app.services.relevance_scorer import (
    compute_term_recall,
    compute_tfidf_similarity,
    score_resume_against_jd,
    tokenize_terms,
)


def test_tokenize_terms_preserves_technical_tokens() -> None:
    tokens = tokenize_terms("Built Node.js, C++, C#, and CI/CD pipelines with FastAPI.")
    assert "node.js" in tokens
    assert "c++" in tokens
    assert "c#" in tokens
    assert "ci/cd" in tokens
    assert "fastapi" in tokens
    assert "and" not in tokens


def test_strong_match_scores_higher_than_partial_and_unrelated() -> None:
    jd = (
        "Seeking a Python FastAPI backend engineer experienced with PostgreSQL, "
        "Docker containers, Kubernetes deployments, and REST API testing."
    )
    strong_resume = (
        "Senior backend engineer building Python FastAPI REST APIs backed by PostgreSQL, "
        "deployed in Docker and Kubernetes with automated pytest testing."
    )
    partial_resume = (
        "Software engineer working with Python scripts and basic SQL databases."
    )
    unrelated_resume = (
        "Pastry chef specializing in sourdough baking, chocolate tempering, and menu planning."
    )

    strong = score_resume_against_jd(strong_resume, jd)
    partial = score_resume_against_jd(partial_resume, jd)
    unrelated = score_resume_against_jd(unrelated_resume, jd)

    assert strong.similarity_score > partial.similarity_score > unrelated.similarity_score
    assert strong.jd_term_coverage > partial.jd_term_coverage
    assert unrelated.similarity_score == 0.0
    assert unrelated.jd_term_coverage == 0.0
    assert "fastapi" in strong.matched_terms
    assert "kubernetes" in partial.missing_terms
    assert any("baseline" in note.lower() for note in strong.notes)


def test_edge_cases_empty_and_punctuation_only() -> None:
    empty_res = score_resume_against_jd("   !!!   ", "Python FastAPI engineer")
    assert empty_res.similarity_score == 0.0
    assert empty_res.jd_term_coverage == 0.0
    assert empty_res.matched_terms == []
    assert empty_res.missing_terms == []
    assert any("no indexable terms" in note.lower() for note in empty_res.notes)

    assert compute_tfidf_similarity("", "hello world") == 0.0
    assert compute_term_recall("", "python") == 0.0
    assert compute_term_recall("python fastapi sql", "python sql") == pytest.approx(2 / 3, abs=0.001)


def test_scoring_is_deterministic_and_respects_max_terms() -> None:
    jd = "Python FastAPI PostgreSQL Docker Kubernetes Terraform Redis Celery GraphQL gRPC"
    resume = "Python FastAPI Docker Redis"

    first = score_resume_against_jd(resume, jd, max_terms=3)
    second = score_resume_against_jd(resume, jd, max_terms=3)

    assert first == second
    assert len(first.matched_terms) <= 3
    assert len(first.missing_terms) <= 3

    with pytest.raises(ValueError, match="max_terms must be positive"):
        score_resume_against_jd(resume, jd, max_terms=0)
