"""Hybrid retrieval without any model download.

Three signals, all computed locally:

* BM25 over stemmed words (exact vocabulary match).
* Character n-gram TF-IDF with cosine similarity (partial words, spelling variants).
* Query correction: words that are not in the corpus vocabulary are mapped to the closest
  vocabulary word (edit distance), so "passwrods" still finds "passwords".

BM25 and n-gram rankings are merged with reciprocal rank fusion (RRF). Whether to answer or
refuse is decided from evidence coverage: the IDF-weighted share of the question's words that
the best sentence contains. Words that do not exist anywhere in the corpus count as missing
evidence, which is what makes "What is the dental deductible?" refuse.

This is lexical. It does not know that "pension" and "retirement" are related. An embedding model
would, and is the next step; see the README for measured results.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .local_index import Answer, Hit, LocalIndex, tokenize

_NUMERIC_Q = re.compile(r"\bhow (many|much|long|often|fast|quickly|soon|far|old)\b|\bwhen\b|\bwhat (time|percent|share|amount|rate)\b|\bup to what\b|\babove what\b", re.IGNORECASE)
MODES = ("hybrid", "keyword", "fuzzy")
RRF_K = 60


def _grams(word: str, n: int = 3) -> set[str]:
    w = f"#{word}#"
    return {w[i : i + n] for i in range(max(1, len(w) - n + 1))}


def _dice(a: set[str], b: set[str]) -> float:
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0


def edit_distance(a: str, b: str) -> int:
    """Optimal string alignment distance: insert, delete, substitute, swap adjacent."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


class NgramIndex:
    """Character trigram TF-IDF, cosine similarity."""

    def __init__(self, texts: list[str]) -> None:
        self.vecs: list[dict[str, float]] = []
        df: Counter[str] = Counter()
        raw: list[Counter[str]] = []
        for t in texts:
            c: Counter[str] = Counter()
            for w in re.findall(r"[a-z0-9]+", t.lower()):
                c.update(_grams(w))
            raw.append(c)
            df.update(c.keys())
        n = max(1, len(texts))
        self.idf = {g: math.log(1 + n / f) for g, f in df.items()}
        for c in raw:
            self.vecs.append(self._norm({g: (1 + math.log(f)) * self.idf[g] for g, f in c.items()}))

    @staticmethod
    def _norm(v: dict[str, float]) -> dict[str, float]:
        mag = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {k: x / mag for k, x in v.items()}

    def scores(self, query: str) -> list[float]:
        c: Counter[str] = Counter()
        for w in re.findall(r"[a-z0-9]+", query.lower()):
            c.update(_grams(w))
        q = self._norm({g: (1 + math.log(f)) * self.idf[g] for g, f in c.items() if g in self.idf})
        return [sum(w * v.get(g, 0.0) for g, w in q.items()) for v in self.vecs]


def rrf(rankings: list[list[int]], k: int = RRF_K) -> dict[int, float]:
    fused: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, idx in enumerate(ranking):
            fused[idx] += 1.0 / (k + rank + 1)
    return fused


@dataclass
class HybridHit(Hit):
    matched: list[str] = field(default_factory=list)


@dataclass
class HybridAnswer(Answer):
    mode: str = "hybrid"
    corrected: dict[str, str] = field(default_factory=dict)
    matched: list[str] = field(default_factory=list)
    text: str = ""  # the answer sentence without the citation tag
    cited_source: str | None = None
    cited_page: int | None = None


class HybridIndex(LocalIndex):
    """LocalIndex plus n-gram retrieval, query correction and coverage-based refusal."""

    refuse_below: float = 0.28  # tuned on the dev split, see eval/benchmark.py

    def __init__(self) -> None:
        super().__init__()
        self._ngram: NgramIndex | None = None
        self._vocab: set[str] = set()
        self._gram_index: dict[str, set[str]] = {}

    def add_pages(self, source: str, pages: list[tuple[int, str]]) -> int:
        self._ngram = None
        return super().add_pages(source, pages)

    # -- index preparation -------------------------------------------------
    def _ensure_all(self) -> None:
        bm25 = self._ensure()
        if bm25 is None:
            return
        if self._ngram is None:
            self._ngram = NgramIndex([c.text for c in self.chunks])
            self._vocab = set(bm25.idf)
            self._gram_index = defaultdict(set)
            for term in self._vocab:
                for g in _grams(term):
                    self._gram_index[g].add(term)

    def correct(self, token: str) -> str:
        """Map a word that is not in the corpus to the nearest corpus word, if one is close."""
        if token in self._vocab or len(token) < 5:
            return token
        limit = 1  # one edit or one adjacent swap; two edits turn real words like "often" into "after"
        candidates: set[str] = set()
        for g in _grams(token):
            candidates |= self._gram_index.get(g, set())
        best, best_key = token, None
        for cand in candidates:
            if abs(len(cand) - len(token)) > limit:
                continue
            dist = edit_distance(token, cand)
            if dist <= limit:
                key = (dist, -_dice(_grams(token), _grams(cand)))
                if best_key is None or key < best_key:
                    best, best_key = cand, key
        return best

    # -- retrieval -----------------------------------------------------------
    def _rank(self, query: str, mode: str) -> tuple[list[int], dict[str, str], list[str], dict[int, float]]:
        self._ensure_all()
        raw = tokenize(query)
        corrected_map: dict[str, str] = {}
        tokens = raw
        if mode != "keyword":
            tokens = []
            for t in raw:
                c = self.correct(t)
                if c != t:
                    corrected_map[t] = c
                tokens.append(c)
        rankings: list[list[int]] = []
        if mode in ("hybrid", "keyword") and tokens:
            s = self._bm25.scores(tokens)  # type: ignore[union-attr]
            rankings.append([i for i in sorted(range(len(s)), key=lambda i: s[i], reverse=True) if s[i] > 0])
        if mode in ("hybrid", "fuzzy") and self._ngram is not None:
            s = self._ngram.scores(query)
            rankings.append([i for i in sorted(range(len(s)), key=lambda i: s[i], reverse=True) if s[i] > 0.05])
        fused = rrf(rankings)
        order = sorted(fused, key=lambda i: fused[i], reverse=True)
        return order, corrected_map, tokens, fused

    def search_hybrid(self, query: str, top_k: int = 5, mode: str = "hybrid") -> tuple[list[HybridHit], dict[str, str], list[str]]:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if not self.chunks or not tokenize(query):
            return [], {}, []
        order, corrected, tokens, order_scores = self._rank(query, mode)
        qset = set(tokens)
        hits = []
        for i in order[:top_k]:
            chunk_terms = set(tokenize(self.chunks[i].text))
            hits.append(HybridHit(self.chunks[i], round(order_scores[i], 5), sorted(qset & chunk_terms)))
        return hits, corrected, tokens

    def search(self, query: str, top_k: int = 5, mode: str = "hybrid") -> list[Hit]:  # type: ignore[override]
        return self.search_hybrid(query, top_k, mode)[0]

    # -- answering -------------------------------------------------------------
    def answer(self, question: str, top_k: int = 4, mode: str = "hybrid", refuse_below: float | None = None) -> HybridAnswer:  # type: ignore[override]
        threshold = self.refuse_below if refuse_below is None else refuse_below
        hits, corrected, tokens = self.search_hybrid(question, top_k, mode)
        none = "The indexed documents do not contain this information."
        if not hits or not tokens:
            return HybridAnswer(question, none, 0.0, hits, True, mode, corrected, [])
        idf = self._bm25.idf  # type: ignore[union-attr]
        unknown_weight = math.log(1 + (len(self.chunks) + 0.5) / 0.5)
        qset = set(tokens)
        wants_number = bool(_NUMERIC_Q.search(question))
        total = sum(idf.get(w, unknown_weight) for w in qset) or 1.0
        best, best_cov, best_rank, best_hit, best_matched = "", -1.0, -1.0, hits[0], []
        for h in hits[:3]:
            for sent in re.split(r"(?<=[.!?])\s+", h.chunk.text):
                sent_tokens = tokenize(sent)
                present = qset & set(sent_tokens)
                cov = sum(idf[w] for w in present if w in idf) / total
                rank_score = cov + 0.1 * len(present) / max(1, len(sent_tokens))  # tie-break toward focused sentences
                if wants_number and re.search(r"\d", sent):
                    rank_score += 0.15  # the question asks for a quantity or a time
                if rank_score > best_rank:
                    best, best_cov, best_rank, best_hit, best_matched = sent.strip(), cov, rank_score, h, sorted(present)
        confidence = round(min(1.0, best_cov), 2)
        if confidence < threshold:
            return HybridAnswer(question, none, confidence, hits, True, mode, corrected, best_matched)
        text = f"{best} [{best_hit.chunk.source} p.{best_hit.chunk.page}]"
        return HybridAnswer(question, text, confidence, hits, False, mode, corrected, best_matched,
                            best, best_hit.chunk.source, best_hit.chunk.page)
