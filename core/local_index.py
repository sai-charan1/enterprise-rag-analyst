"""Keyless local retrieval: PDF/text -> chunks -> BM25 -> extractive answer.

Runs with no API keys and no model download, so the project is usable (and
testable) on any machine. The Azure OpenAI agent pipeline stays available as a
second mode in the UI.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = {
    "a", "an", "the", "is", "are", "was", "were", "of", "to", "in", "on", "for", "and", "or",
    "how", "what", "when", "which", "who", "do", "does", "can", "i", "my", "it", "be", "by",
    "with", "at", "as", "that", "this", "from", "long", "many", "much",
}


def _stem(w: str) -> str:
    for suf in ("ement", "ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP]


@dataclass
class Chunk:
    source: str
    page: int
    text: str


@dataclass
class Hit:
    chunk: Chunk
    score: float


@dataclass
class Answer:
    question: str
    answer: str
    confidence: float
    hits: list[Hit] = field(default_factory=list)
    missing: bool = False


def read_pdf(path_or_file, name: str | None = None) -> list[tuple[int, str]]:
    from pypdf import PdfReader

    reader = PdfReader(path_or_file)
    return [(i + 1, (p.extract_text() or "").strip()) for i, p in enumerate(reader.pages)]


def split_text(text: str, max_chars: int = 260, overlap_sentences: int = 1) -> list[str]:
    # PDF text wraps lines mid-sentence, so collapse every run of whitespace inside a sentence
    sentences = [" ".join(s.split()) for s in re.split(r"(?<=[.!?])\s+|\n{2,}", text) if s.strip()]
    chunks: list[str] = []
    cur: list[str] = []
    size = 0
    for s in sentences:
        if cur and size + len(s) > max_chars:
            chunks.append(" ".join(cur))
            cur = cur[-overlap_sentences:] if overlap_sentences else []
            size = sum(len(x) for x in cur)
        cur.append(s)
        size += len(s)
    if cur:
        chunks.append(" ".join(cur))
    return chunks


class BM25:
    """Small BM25 with a smoothed IDF, so tiny corpora never get negative scores."""

    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg = (sum(self.len) / len(docs)) if docs else 0.0
        df: Counter[str] = Counter()
        for t in self.tf:
            df.update(t.keys())
        n = len(docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for tf, ln in zip(self.tf, self.len):
            s = 0.0
            for w in query:
                f = tf.get(w, 0)
                if f:
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * ln / (self.avg or 1)))
            out.append(s)
        return out


class LocalIndex:
    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self._bm25: BM25 | None = None

    def add_pages(self, source: str, pages: list[tuple[int, str]]) -> int:
        before = len(self.chunks)
        for page, text in pages:
            for piece in split_text(text):
                self.chunks.append(Chunk(source, page, piece))
        self._bm25 = None
        return len(self.chunks) - before

    def add_pdf(self, path_or_file, name: str | None = None) -> int:
        label = name or Path(str(path_or_file)).name
        return self.add_pages(label, read_pdf(path_or_file))

    def add_text_file(self, path: Path) -> int:
        return self.add_pages(path.name, [(1, path.read_text(encoding="utf-8", errors="ignore"))])

    def _ensure(self) -> BM25 | None:
        if self._bm25 is None and self.chunks:
            self._bm25 = BM25([tokenize(c.text) or [""] for c in self.chunks])
        return self._bm25

    def search(self, query: str, top_k: int = 5) -> list[Hit]:
        bm25 = self._ensure()
        q = tokenize(query)
        if bm25 is None or not q:
            return []
        scores = bm25.scores(q)
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
        return [Hit(self.chunks[i], float(scores[i])) for i in order if scores[i] > 0]

    def answer(self, question: str, top_k: int = 4, min_score: float = 0.3) -> Answer:
        hits = self.search(question, top_k)
        if not hits or hits[0].score < min_score:
            return Answer(question, "The indexed documents do not contain this information.", 0.0, hits, True)
        q = set(tokenize(question))
        idf = self._ensure().idf  # type: ignore[union-attr]
        total = sum(idf.get(w, 1.0) for w in q) or 1.0
        best, best_overlap = "", -1.0
        for h in hits[:2]:
            for sent in re.split(r"(?<=[.!?])\s+", h.chunk.text):
                overlap = sum(idf.get(w, 1.0) for w in q & set(tokenize(sent))) / total
                if overlap > best_overlap:
                    best, best_overlap = f"{sent.strip()} [{h.chunk.source} p.{h.chunk.page}]", overlap
        confidence = round(min(1.0, best_overlap), 2)
        return Answer(question, best, confidence, hits, confidence < 0.34)
