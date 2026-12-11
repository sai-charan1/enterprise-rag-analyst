"""Retrieval benchmark over sample_docs with a dev/test split.

    python -m eval.benchmark            # print the table
    python -m eval.benchmark --write    # also write eval/results.json

The refusal threshold is chosen on the dev split only. Test numbers are what the README reports.
This is a small, hand-written question set (71 questions, 6 short documents). Use it to compare
retrieval modes and catch regressions, not as a claim about performance on your own documents.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.hybrid import MODES, HybridIndex

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "eval" / "questions.json"


def load_index() -> HybridIndex:
    idx = HybridIndex()
    for p in sorted((ROOT / "sample_docs").glob("*.pdf")):
        idx.add_pdf(str(p), p.name)
    return idx


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def evaluate(idx: HybridIndex, items: list[dict], mode: str, threshold: float) -> dict:
    ans = [i for i in items if i["kind"] != "unanswerable"]
    una = [i for i in items if i["kind"] == "unanswerable"]
    hit1 = hit3 = correct = 0
    rr = 0.0
    by_kind: dict[str, list[int]] = {}
    for it in ans:
        hits = idx.search(it["question"], top_k=5, mode=mode)
        rank = next((r for r, h in enumerate(hits, 1)
                     if h.chunk.source == it["source"] and h.chunk.page == it["page"]
                     and _norm(it["answer_term"]) in _norm(h.chunk.text)), None)
        hit1 += rank == 1
        hit3 += rank is not None and rank <= 3
        rr += 1 / rank if rank else 0.0
        a = idx.answer(it["question"], mode=mode, refuse_below=threshold)
        ok = (not a.missing) and _norm(it["answer_term"]) in _norm(a.answer) and it["source"] in a.answer
        correct += ok
        by_kind.setdefault(it["kind"], []).append(int(ok))
    refused = sum(idx.answer(i["question"], mode=mode, refuse_below=threshold).missing for i in una)
    wrongly_refused = sum(idx.answer(i["question"], mode=mode, refuse_below=threshold).missing for i in ans)
    n, m = len(ans), len(una)
    return {
        "answerable": n, "unanswerable": m,
        "hit_at_1": round(hit1 / n, 3), "hit_at_3": round(hit3 / n, 3), "mrr": round(rr / n, 3),
        "answer_accuracy": round(correct / n, 3),
        "answer_accuracy_by_kind": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_kind.items())},
        "correct_refusals": f"{refused}/{m}", "refusal_recall": round(refused / m, 3),
        "wrongly_refused": f"{wrongly_refused}/{n}",
        "overall": round((correct + refused) / (n + m), 3),
    }


def tune_threshold(idx: HybridIndex, dev: list[dict]) -> float:
    best, best_score = HybridIndex.refuse_below, -1.0
    for t in [x / 100 for x in range(20, 90, 2)]:
        score = evaluate(idx, dev, "hybrid", t)["overall"]
        if score > best_score + 1e-9:
            best, best_score = t, score
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    items = json.loads(QUESTIONS.read_text())
    dev = [i for i in items if i["split"] == "dev"]
    test = [i for i in items if i["split"] == "test"]
    idx = load_index()
    thr = tune_threshold(idx, dev)
    out = {"threshold_tuned_on_dev": thr, "dev_size": len(dev), "test_size": len(test), "test": {}, "dev": {}}
    print(f"refusal threshold {thr} (tuned on dev, {len(dev)} questions); test split {len(test)} questions\n")
    print(f"{'mode':8} {'hit@1':>6} {'hit@3':>6} {'MRR':>6} {'answer':>7} {'refused':>8} {'overall':>8}")
    for mode in MODES:
        r = evaluate(idx, test, mode, thr)
        out["test"][mode] = r
        out["dev"][mode] = evaluate(idx, dev, mode, thr)
        print(f"{mode:8} {r['hit_at_1']:6.2f} {r['hit_at_3']:6.2f} {r['mrr']:6.2f} {r['answer_accuracy']:7.2f} {r['correct_refusals']:>8} {r['overall']:8.2f}")
    print("\nhybrid answer accuracy by question kind (test):", out["test"]["hybrid"]["answer_accuracy_by_kind"])
    if args.write:
        (ROOT / "eval" / "results.json").write_text(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
