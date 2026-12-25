import math
import re
from collections import Counter
from typing import Dict, FrozenSet, List, Optional, Tuple

from app.schemas.evals import RelevanceScoreResult

# Retain technical tokens such as c++, c#, node.js, ci/cd, and .net while ignoring plain punctuation.
_TOKEN_PATTERN = r"(?u)[A-Za-z0-9][A-Za-z0-9+#./_-]*[A-Za-z0-9+#]|[A-Za-z0-9+#]"
_EDGE_PUNCT_RE = re.compile(r"^[^A-Za-z0-9+#]+|[^A-Za-z0-9+#]+$")

_BASELINE_NOTE = (
    "Lexical TF-IDF baseline only: measures term overlap and does not verify demonstrated "
    "experience, synonyms, or context."
)

# Compact fallback stop-word set used only on slim cloud hosts without scikit-learn.
_FALLBACK_STOP_WORDS: FrozenSet[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
        "has", "have", "in", "into", "is", "it", "its", "of", "on", "or", "our",
        "such", "that", "the", "their", "then", "there", "these", "they", "this",
        "to", "was", "we", "were", "will", "with", "you", "your",
    }
)


def _get_stop_words() -> FrozenSet[str]:
    try:
        from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

        return frozenset(ENGLISH_STOP_WORDS)
    except ImportError:
        return _FALLBACK_STOP_WORDS


def tokenize_terms(text: str) -> List[str]:
    """Extract normalized lowercase terms excluding standard English stop words."""
    if not text or not text.strip():
        return []
    stop_words = _get_stop_words()
    tokens: List[str] = []
    for raw in re.findall(_TOKEN_PATTERN, text.lower()):
        cleaned = _EDGE_PUNCT_RE.sub("", raw)
        if not cleaned or cleaned in stop_words:
            continue
        if len(cleaned) == 1 and not cleaned.isalpha():
            continue
        if cleaned.isdigit():
            continue
        tokens.append(cleaned)
    return tokens


def _pure_python_tfidf_pair(
    tokens_a: List[str],
    tokens_b: List[str],
) -> Tuple[float, Dict[str, float], Dict[str, float]]:
    """Compute scikit-learn-equivalent sublinear TF-IDF cosine similarity without sklearn."""
    counts_a = Counter(tokens_a)
    counts_b = Counter(tokens_b)
    vocab = sorted(set(counts_a.keys()).union(counts_b.keys()))
    if not vocab:
        return 0.0, {}, {}

    # Smooth IDF formula matching sklearn TfidfVectorizer(smooth_idf=True, sublinear_tf=True).
    weights_a: Dict[str, float] = {}
    weights_b: Dict[str, float] = {}
    for term in vocab:
        df = (1 if term in counts_a else 0) + (1 if term in counts_b else 0)
        idf = math.log((1.0 + 2.0) / (1.0 + df)) + 1.0
        tf_a = (1.0 + math.log(counts_a[term])) if term in counts_a else 0.0
        tf_b = (1.0 + math.log(counts_b[term])) if term in counts_b else 0.0
        weights_a[term] = tf_a * idf
        weights_b[term] = tf_b * idf

    norm_a = math.sqrt(sum(v * v for v in weights_a.values()))
    norm_b = math.sqrt(sum(v * v for v in weights_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0, {}, {}

    vec_a = {t: v / norm_a for t, v in weights_a.items()}
    vec_b = {t: v / norm_b for t, v in weights_b.items()}
    sim = sum(vec_a[t] * vec_b[t] for t in vocab)
    return max(0.0, min(1.0, sim)), vec_a, vec_b


def _compute_tfidf_pair(
    text_a: str,
    text_b: str,
    tokens_a: Optional[List[str]] = None,
    tokens_b: Optional[List[str]] = None,
) -> Tuple[float, Dict[str, float], Dict[str, float]]:
    toks_a = tokens_a if tokens_a is not None else tokenize_terms(text_a)
    toks_b = tokens_b if tokens_b is not None else tokenize_terms(text_b)
    if not toks_a or not toks_b:
        return 0.0, {}, {}

    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
    except ImportError:
        return _pure_python_tfidf_pair(toks_a, toks_b)

    vectorizer = TfidfVectorizer(
        tokenizer=lambda value: tokenize_terms(value),
        preprocessor=None,
        token_pattern=None,
        lowercase=False,
        sublinear_tf=True,
    )
    matrix = vectorizer.fit_transform([text_a, text_b])
    sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
    feature_names = vectorizer.get_feature_names_out()
    row_a = matrix[0].toarray()[0]
    row_b = matrix[1].toarray()[0]
    vec_a = {str(term): float(row_a[idx]) for idx, term in enumerate(feature_names)}
    vec_b = {str(term): float(row_b[idx]) for idx, term in enumerate(feature_names)}
    return max(0.0, min(1.0, sim)), vec_a, vec_b


def compute_tfidf_similarity(text_a: str, text_b: str) -> float:
    """Compute cosine similarity in [0.0, 1.0] between two texts using TF-IDF."""
    sim, _, _ = _compute_tfidf_pair(text_a, text_b)
    return round(sim, 4)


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

    sim, resume_weights, jd_weights = _compute_tfidf_pair(
        resume_text,
        job_description,
        tokens_a=resume_tokens,
        tokens_b=jd_tokens,
    )
    sim_score = round(sim, 4)

    jd_ranked: List[Tuple[str, float, bool]] = []
    for term, jd_w in jd_weights.items():
        if jd_w <= 0.0:
            continue
        in_resume = resume_weights.get(term, 0.0) > 0.0
        jd_ranked.append((term, jd_w, in_resume))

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
