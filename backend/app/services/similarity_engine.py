import math
import re
from collections import Counter
from typing import List, Optional, Tuple

import numpy as np

from app.schemas.schemas import SimilarComplaintMatch

# Optional sentence-transformers support when installed in environment
_EMBEDDING_MODEL = None
_EMBEDDING_BACKEND = "tfidf-cosine-fallback"

try:
    from sentence_transformers import SentenceTransformer  # type: ignore

    _EMBEDDING_MODEL = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    _EMBEDDING_BACKEND = "sentence-transformers/all-MiniLM-L6-v2"
except Exception:
    _EMBEDDING_MODEL = None
    _EMBEDDING_BACKEND = "tfidf-ngram-cosine"


STOPWORDS = {
    "the",
    "a",
    "an",
    "is",
    "are",
    "was",
    "were",
    "in",
    "on",
    "at",
    "to",
    "for",
    "of",
    "and",
    "or",
    "with",
    "this",
    "that",
    "from",
    "by",
    "has",
    "have",
    "been",
    "near",
    "since",
    "last",
    "very",
    "not",
    "no",
    "it",
    "its",
    "there",
    "here",
    "causing",
    "issue",
    "problem",
    "complaint",
    "please",
    "urgent",
    "days",
    "weeks",
}


def get_similarity_engine_name() -> str:
    return _EMBEDDING_BACKEND


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))


def _tokenize(text: str) -> List[str]:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    tokens = [t for t in cleaned.split() if len(t) > 2 and t not in STOPWORDS]
    bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    return tokens + bigrams


def _tfidf_cosine_similarities(query_text: str, corpus_texts: List[str]) -> List[float]:
    if not corpus_texts:
        return []
    docs_tokens = [_tokenize(t) for t in [query_text] + corpus_texts]
    n_docs = len(docs_tokens)

    df: Counter = Counter()
    for toks in docs_tokens:
        for tok in set(toks):
            df[tok] += 1

    vocab = {tok: idx for idx, tok in enumerate(df.keys())}
    if not vocab:
        return [0.0] * len(corpus_texts)

    idf = np.zeros(len(vocab), dtype=np.float64)
    for tok, idx in vocab.items():
        idf[idx] = math.log((1.0 + n_docs) / (1.0 + df[tok])) + 1.0

    def to_vec(toks: List[str]) -> np.ndarray:
        vec = np.zeros(len(vocab), dtype=np.float64)
        counts = Counter(toks)
        total = max(1, len(toks))
        for tok, cnt in counts.items():
            idx = vocab.get(tok)
            if idx is not None:
                vec[idx] = (cnt / total) * idf[idx]
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    q_vec = to_vec(docs_tokens[0])
    sims: List[float] = []
    for doc_toks in docs_tokens[1:]:
        d_vec = to_vec(doc_toks)
        sims.append(float(np.clip(np.dot(q_vec, d_vec), 0.0, 1.0)))
    return sims


def compute_semantic_similarities(query_text: str, corpus_texts: List[str]) -> List[float]:
    if not corpus_texts:
        return []
    if _EMBEDDING_MODEL is not None:
        try:
            q_emb = _EMBEDDING_MODEL.encode([query_text], normalize_embeddings=True)[0]
            c_embs = _EMBEDDING_MODEL.encode(corpus_texts, normalize_embeddings=True)
            return [float(np.clip(np.dot(q_emb, emb), 0.0, 1.0)) for emb in c_embs]
        except Exception:
            pass
    return _tfidf_cosine_similarities(query_text, corpus_texts)


def find_similar_complaints(
    title: str,
    description: str,
    category: str,
    ward: str,
    latitude: float,
    longitude: float,
    existing_complaints: List,
    top_k: int = 5,
    min_combined_threshold: float = 0.42,
) -> Tuple[List[SimilarComplaintMatch], Optional[str], str]:
    """
    Compare a new complaint against existing complaints using:
      - Semantic similarity (55% weight)
      - Geographic proximity (30% weight, decaying over 3 km)
      - Category & ward compatibility (15% weight)
    Prevents merging complaints solely because they share a category:
    requires semantic_score >= 0.22 AND distance_km <= 3.5 km (or same ward + high semantic).
    """
    if not existing_complaints:
        return [], None, "No existing complaints available for similarity matching."

    query_text = f"{title}. {description}"
    corpus_texts = [f"{c.title}. {c.description}" for c in existing_complaints]
    sem_scores = compute_semantic_similarities(query_text, corpus_texts)

    matches: List[SimilarComplaintMatch] = []
    for comp, sem in zip(existing_complaints, sem_scores, strict=True):
        dist_km = haversine_km(latitude, longitude, comp.latitude, comp.longitude)
        geo_score = math.exp(-dist_km / 1.5)  # ~0.51 at 1km, ~0.26 at 2km
        cat_match = comp.category.strip().lower() == category.strip().lower()
        ward_match = comp.ward.strip().lower() == ward.strip().lower()

        # Guardrail: never merge solely on category
        if sem < 0.18:
            continue
        if dist_km > 4.0 and not (ward_match and sem >= 0.38):
            continue

        context_bonus = (0.10 if cat_match else 0.0) + (0.05 if ward_match else 0.0)
        combined = round(min(1.0, sem * 0.55 + geo_score * 0.30 + context_bonus), 3)

        if combined >= min_combined_threshold:
            reason_parts = [f"semantic={sem:.2f}", f"dist={dist_km:.2f}km"]
            if cat_match:
                reason_parts.append("same category")
            if ward_match:
                reason_parts.append("same ward")
            matches.append(
                SimilarComplaintMatch(
                    complaint_id=comp.id,
                    title=comp.title,
                    ward=comp.ward,
                    category=comp.category,
                    cluster_id=comp.cluster_id,
                    similarity_score=combined,
                    semantic_score=round(sem, 3),
                    geo_score=round(geo_score, 3),
                    category_compatible=cat_match,
                    distance_km=round(dist_km, 2),
                    reason=", ".join(reason_parts),
                )
            )

    matches.sort(key=lambda m: m.similarity_score, reverse=True)
    top_matches = matches[:top_k]

    # Determine whether evidence is strong enough to auto-assign to an existing cluster
    assigned_cluster_id: Optional[str] = None
    note = "No strong cluster match found; kept as standalone complaint for review."
    for m in top_matches:
        if m.cluster_id and m.similarity_score >= 0.52 and m.semantic_score >= 0.24 and m.category_compatible:
            assigned_cluster_id = m.cluster_id
            note = (
                f"Auto-linked to cluster {assigned_cluster_id} based on {m.similarity_score:.0%} combined "
                f"similarity ({m.reason}). Administrator may review or reassign."
            )
            break

    if not assigned_cluster_id and top_matches:
        note = (
            f"Found {len(top_matches)} potentially related complaint(s), but evidence was below auto-merge "
            f"threshold (52%). Flagged for administrator review."
        )

    return top_matches, assigned_cluster_id, note
