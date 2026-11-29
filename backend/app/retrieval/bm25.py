"""Lightweight pure-Python BM25 scorer for property text retrieval."""

import math
import re
from collections import Counter


def tokenize(text: str) -> list[str]:
    """Tokenize English, Roman Urdu, and Urdu script terms."""
    return re.findall(r"[\w\u0600-\u06FF]+", text.lower())


class BM25Scorer:
    """Okapi BM25 over a list of documents."""

    def __init__(self, documents: list[str], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.docs_tokens = [tokenize(doc) for doc in documents]
        self.n_docs = len(self.docs_tokens)
        self.avg_dl = (
            sum(len(t) for t in self.docs_tokens) / self.n_docs if self.n_docs > 0 else 1.0
        )
        self.doc_freqs: Counter[str] = Counter()
        self.term_freqs: list[Counter[str]] = []
        for tokens in self.docs_tokens:
            tf = Counter(tokens)
            self.term_freqs.append(tf)
            for term in tf:
                self.doc_freqs[term] += 1

    def score_all(self, query: str) -> list[float]:
        """Score every document against the query."""
        q_tokens = tokenize(query)
        if not q_tokens or self.n_docs == 0:
            return [0.0] * self.n_docs

        scores = [0.0] * self.n_docs
        for term in q_tokens:
            df = self.doc_freqs.get(term, 0)
            if df == 0:
                continue
            idf = math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)
            for idx, tf in enumerate(self.term_freqs):
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                dl = len(self.docs_tokens[idx])
                denom = freq + self.k1 * (1.0 - self.b + self.b * (dl / max(self.avg_dl, 1.0)))
                scores[idx] += idf * ((freq * (self.k1 + 1.0)) / denom)
        return scores
