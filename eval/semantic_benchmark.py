"""Compare lexical and semantic retrieval on paraphrased and original questions.

    python -m eval.semantic_benchmark            # tune on dev, report test
    python -m eval.semantic_benchmark --write    # also write eval/semantic_results.json

Settings are chosen on the dev split. eval/questions_paraphrase.json was committed before the
semantic index was run on it. The questions and documents share one author and are small.
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

from core.semantic import SemanticIndex

from .benchmark import ROOT, _norm


def load() -> tuple[SemanticIndex, list[dict]]:
    idx = SemanticIndex()
    for p in sorted((ROOT / "sample_docs").glob("*.pdf")):
        idx.add_pdf(str(p), p.name)
    items = [i for f in ("questions.json", "questions_paraphrase.json") for i in json.loads((ROOT / "eval" / f).read_text())]
    return idx, items


def score(idx: SemanticIndex, items: list[dict], semantic: bool, threshold: float | None = None) -> dict:
    """Outcome per question id, so two systems can be compared case by case."""
    hit1, right = {}, {}
    for it in items:
        q = it["question"]
        a = idx.answer_semantic(q, refuse_below=threshold) if semantic else idx.answer(q)
        if it["kind"] == "unanswerable":
            right[it["id"]] = a.missing
            continue
        c = a.hits[0].chunk if a.hits else None
        hit1[it["id"]] = bool(c and c.source == it["source"] and c.page == it["page"] and _norm(it["answer_term"]) in _norm(c.text))
        right[it["id"]] = not a.missing and _norm(it["answer_term"]) in _norm(a.answer) and a.cited_source == it["source"]
    return {"hit1": hit1, "right": right}


def tune(idx: SemanticIndex, dev: list[dict]) -> float:
    best = (-1.0, 0.0, 0.0, 0.0)
    for weight, share in itertools.product((0.5, 1.0, 2.0, 4.0), (0.3, 0.5, 0.7)):
        idx.embedding_weight, idx.meaning_share = weight, share
        for t in (x / 100 for x in range(10, 60, 2)):
            total = sum(score(idx, dev, True, t)["right"].values()) / len(dev)
            if total > best[0] + 1e-9:
                best = (total, weight, share, t)
    _, idx.embedding_weight, idx.meaning_share, threshold = best
    return threshold


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    idx, items = load()
    dev, test = ([i for i in items if i["split"] == s] for s in ("dev", "test"))
    threshold = tune(idx, dev)
    settings = {"embedding_weight": idx.embedding_weight, "meaning_share": idx.meaning_share, "refuse_below": threshold}
    print("tuned on dev:", settings, f"({len(dev)} dev, {len(test)} test)\n")
    kinds = {i["id"]: i["kind"] for i in test}
    old, new = score(idx, test, False), score(idx, test, True, threshold)
    rows: dict[str, dict] = {}
    print(f"{'test questions':24}{'lexical':>10}{'semantic':>10}")
    for metric, label in (("hit1", "hit@1"), ("right", "right answer")):
        for kind in ("direct", "typo", "paraphrase", "unanswerable"):
            ids = [k for k in old[metric] if kinds[k] == kind]
            if ids:
                a, b = (sum(r[metric][k] for k in ids) for r in (old, new))
                rows[f"{metric}/{kind}"] = {"n": len(ids), "lexical": a, "semantic": b}
                print(f"{label + ', ' + kind:24}{a:>7}/{len(ids)}{b:>7}/{len(ids)}")
    fixed = [k for k in old["right"] if new["right"][k] and not old["right"][k]]
    broke = [k for k in old["right"] if old["right"][k] and not new["right"][k]]
    print(f"\noverall right: {sum(old['right'].values())} -> {sum(new['right'].values())} of {len(test)}")
    print("fixed:", fixed, "\nbroke:", broke)
    if args.write:
        out = {"settings": settings, "test": rows, "fixed": fixed, "broke": broke}
        Path(ROOT / "eval" / "semantic_results.json").write_text(json.dumps(out, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
