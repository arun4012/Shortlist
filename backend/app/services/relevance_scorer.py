import re
from typing import List, Tuple

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.schemas.evals import RelevanceScoreResult

# Retain technical tokens such as c++, c#, node.js, ci/cd, and .net while ignoring plain punctuation.
_TOKEN_PATTERN = r"(?u)[A-Za-z0-9][A-Za-z0-9+#./_-]*[A-Za-z0-9+#]|[A-Za-z0-9+#]"
_EDGE_PUNCT_RE = re.compile(r"^[^A-Za-z0-9+#]+|[^A-Za-z0-9+#]+$")

_BASELINE_NOTE = (
    "Lexical TF-IDF baseline only: measures term overlap and does not verify demonstrated "
    "experience, synonyms, or context."
)


def tokenize_terms(text: str) -> List[str]:
    """Extract normalized lowercase terms excluding standard English stop words."""
    if not text or not text.strip():
        return []
    tokens: List[str] = []
    for raw in re.findall(_TOKEN_PATTERN, text.lower()):
        cleaned = _EDGE_PUNCT_RE.sub("", raw)
        if not cleaned or cleaned in ENGLISH_STOP_WORDS:
            continue
        if len(cleaned) == 1 and not cleaned.isalpha():
            continue
        if cleaned.isdigit():
            continue
        tokens.append(cleaned)
    return tokens


def compute_tfidf_similarity(text_a: str, text_b: str) -> float:
    """Compute cosine similarity in [0.0, 1.0] between two texts using TF-IDF."""
    tokens_a = tokenize_terms(text_a)
    tokens_b = tokenize_terms(text_b)
    if not tokens_a or not tokens_b:
        return 0.0

    vectorizer = TfidfVectorizer(
        tokenizer=lambda value: tokenize_terms(value),
        preprocessor=None,
        token_pattern=None,
        lowercase=False,
        sublinear_tf=True,
    )
    matrix = vectorizer.fit_transform([text_a, text_b])
    score = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
    clamped = max(0.0, min(1.0, score))
    return round(clamped, 4)


def compute_term_recall(reference_text: str, candidate_text: str) -> float:
    """Return fraction of unique reference terms present in candidate_text."""
    ref_terms = set(tokenize_terms(reference_text))
    if not ref_terms:
        return 0.0
    cand_terms = set(tokenize_terms(candidate_text))
    return round(len(ref_terms.intersection(cand_terms)) / len(ref_terms), 4)


def score_resume_against_jd(
    resume_text: str,
    job_description: str,
    *,
    max_terms: int = 20,
) -> RelevanceScoreResult:
    """Score resume vs job description with traditional TF-IDF similarity and term overlap."""
    if max_terms <= 0:
        raise ValueError("max_terms must be positive")

    notes: List[str] = [_BASELINE_NOTE]
    resume_tokens = tokenize_terms(resume_text)
    jd_tokens = tokenize_terms(job_description)

    if not resume_tokens:
        notes.append("Resume text contains no indexable terms.")
    if not jd_tokens:
        notes.append("Job description contains no indexable terms.")
    if not resume_tokens or not jd_tokens:
        return RelevanceScoreResult(
            similarity_score=0.0,
            jd_term_coverage=0.0,
            matched_terms=[],
            missing_terms=[],
            notes=notes,
        )

    vectorizer = TfidfVectorizer(
        tokenizer=lambda value: tokenize_terms(value),
        preprocessor=None,
        token_pattern=None,
        lowercase=False,
        sublinear_tf=True,
    )
    matrix = vectorizer.fit_transform([resume_text, job_description])
    sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
    sim_score = round(max(0.0, min(1.0, sim)), 4)

    feature_names = vectorizer.get_feature_names_out()
    resume_weights = matrix[0].toarray()[0]
    jd_weights = matrix[1].toarray()[0]

    jd_ranked: List[Tuple[str, float, bool]] = []
    for idx, term in enumerate(feature_names):
        jd_w = float(jd_weights[idx])
        if jd_w <= 0.0:
            continue
        in_resume = float(resume_weights[idx]) > 0.0
        jd_ranked.append((str(term), jd_w, in_resume))

    # Deterministic ordering: highest JD TF-IDF weight first, then alphabetical.
    jd_ranked.sort(key=lambda item: (-item[1], item[0]))

    matched = [term for term, _, present in jd_ranked if present]
    missing = [term for term, _, present in jd_ranked if not present]
    coverage = round(len(matched) / len(jd_ranked), 4) if jd_ranked else 0.0

    return RelevanceScoreResult(
        similarity_score=sim_score,
        jd_term_coverage=coverage,
        matched_terms=matched[:max_terms],
        missing_terms=missing[:max_terms],
        notes=notes,
    )
