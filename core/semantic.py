"""Semantic retrieval: static word embeddings fused with BM25 and character n-grams.

BM25 and n-grams cannot connect "pension" to "retirement plan". WordLlama can: it is a 16 MB
table of 256-dimension token vectors distilled from a language model, so a query costs a table
lookup and a dot product on CPU. It averages word vectors and ignores word order, which makes it
weaker than a transformer encoder.

Install with `pip install -r requirements-semantic.txt`. Without it the app runs in the lexical modes.
"""

from __future__ import annotations

import importlib.util
import logging
import re
from functools import lru_cache

from .hybrid import _NUMERIC_Q, HybridAnswer, HybridHit, HybridIndex, rrf
from .local_index import tokenize

logger = logging.getLogger(__name__)
NOT_FOUND = "The indexed documents do not contain this information."
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@lru_cache(maxsize=1)
def _model():
    from wordllama import WordLlama

    return WordLlama.load()


@lru_cache(maxsize=1)
def available() -> bool:
    """True if the model is installed and loads. A broken optional model must not break the app."""
    if importlib.util.find_spec("wordllama") is None:
        return False
    try:
        _model()
    except Exception:  # noqa: BLE001 - missing file, no network, incompatible version
        logger.warning("semantic search is off because the embedding model did not load", exc_info=True)
        return False
    return True


def embed(texts: list[str]):
    """Unit-length vectors, one row per text."""
    return _model().embed(texts, norm=True)


class SemanticIndex(HybridIndex):
    """HybridIndex plus an embedding ranking, and answer selection that also looks at meaning."""

    # Chosen on the dev questions only, see eval/semantic_benchmark.py
    embedding_weight: float = 0.5
    meaning_share: float = 0.7
    refuse_below_semantic: float = 0.38

    def __init__(self) -> None:
        super().__init__()
        self._vectors = None

    def add_pages(self, source: str, pages: list[tuple[int, str]]) -> int:
        self._vectors = None
        return super().add_pages(source, pages)

    def search_semantic(self, query: str, top_k: int = 5) -> tuple[list[HybridHit], dict[str, str], list[str]]:
        if not self.chunks or not query.strip():
            return [], {}, []
        _, corrected, tokens, lexical = self._rank(query, "hybrid")
        if self._vectors is None or len(self._vectors) != len(self.chunks):
            self._vectors = embed([c.text for c in self.chunks])
        similarity = self._vectors @ embed([query])[0]
        by_meaning = sorted(range(len(self.chunks)), key=lambda i: float(similarity[i]), reverse=True)
        fused = dict(lexical)
        for i, score in rrf([by_meaning]).items():
            fused[i] = fused.get(i, 0.0) + self.embedding_weight * score
        qset = set(tokens)
        best = sorted(fused, key=lambda i: fused[i], reverse=True)[:top_k]
        return (
            [HybridHit(self.chunks[i], round(fused[i], 5), sorted(qset & set(tokenize(self.chunks[i].text)))) for i in best],
            corrected,
            tokens,
        )

    def answer_semantic(self, question: str, top_k: int = 4, refuse_below: float | None = None) -> HybridAnswer:
        """Pick the sentence that best covers the question by words and by meaning, or refuse."""
        threshold = self.refuse_below_semantic if refuse_below is None else refuse_below
        hits, corrected, tokens = self.search_semantic(question, top_k)
        if not hits:
            return HybridAnswer(question, NOT_FOUND, 0.0, hits, True, "semantic", corrected, [])
        candidates = [(h, s.strip()) for h in hits[:3] for s in _SENTENCE.split(h.chunk.text) if s.strip()]
        meaning = embed([s for _, s in candidates]) @ embed([question])[0]
        idf = self._bm25.idf  # type: ignore[union-attr]
        qset = set(tokens)
        total = sum(idf.get(w, max(idf.values())) for w in qset) or 1.0
        wants_number = bool(_NUMERIC_Q.search(question))
        best = None
        for (hit, sentence), similarity in zip(candidates, meaning):
            present = qset & set(tokenize(sentence))
            coverage = sum(idf[w] for w in present if w in idf) / total
            evidence = (1 - self.meaning_share) * coverage + self.meaning_share * max(0.0, float(similarity))
            rank = evidence + (0.15 if wants_number and re.search(r"\d", sentence) else 0.0)
            if best is None or rank > best[0]:
                best = (rank, evidence, hit, sentence, sorted(present))
        _, evidence, hit, sentence, matched = best
        confidence = round(min(1.0, evidence), 2)
        if confidence < threshold:
            return HybridAnswer(question, NOT_FOUND, confidence, hits, True, "semantic", corrected, matched)
        c = hit.chunk
        return HybridAnswer(question, f"{sentence} [{c.source} p.{c.page}]", confidence, hits, False, "semantic",
                            corrected, matched, sentence, c.source, c.page)
