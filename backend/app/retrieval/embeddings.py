"""Deterministic multilingual 384-d feature-hashing embeddings (offline-safe)."""

import hashlib
import math
import re

from app.retrieval.query_parser import _preprocess_urdu_and_roman

EMBEDDING_DIM = 384


def embed_text(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Compute a normalized 384-d vector using multilingual token + char-trigram hashing."""
    preprocessed = _preprocess_urdu_and_roman(text).lower()
    tokens = re.findall(r"[\w\u0600-\u06FF]+", preprocessed)
    vec = [0.0] * dim

    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((f"w:{tok}", 2.0))
        if len(tok) >= 3:
            for i in range(len(tok) - 2):
                features.append((f"c:{tok[i : i + 3]}", 0.5))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dim
        sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0:
        vec = [x / norm for x in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two unit-normalized vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=False))
