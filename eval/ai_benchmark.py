"""Measure LLM-written answers on the test questions. Needs a real endpoint:

    export DOCQA_LLM_URL=https://api.groq.com/openai/v1/chat/completions
    export DOCQA_LLM_MODEL=llama-3.3-70b-versatile DOCQA_LLM_API_KEY=...
    python -m eval.ai_benchmark --write

A right answer contains the expected value and cites a passage from the expected file. An unanswerable
question is right only if the model refuses. Settings are not tuned on these questions.
"""
from __future__ import annotations

import argparse
import json
import time

from core.generate import NOT_FOUND, GenerationError, Generator, check
from core.semantic import available

from .benchmark import ROOT, _norm
from .semantic_benchmark import load


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between calls, for free-tier rate limits")
    args = ap.parse_args()
    generator = Generator.from_env()
    if generator is None:
        print(__doc__)
        return 2
    idx, items = load()
    rows, first, total = [], [], []
    for it in (i for i in items if i["split"] == "test"):
        hits = idx.search_semantic(it["question"], 6)[0] if available() else idx.search_hybrid(it["question"], 6)[0]
        passages, t0, parts, error = [h.chunk.text for h in hits], time.perf_counter(), [], None
        try:
            for text in generator.stream(it["question"], passages):
                if not parts:
                    first.append(time.perf_counter() - t0)
                parts.append(text)
            total.append(time.perf_counter() - t0)
        except GenerationError as exc:
            error = str(exc)
        answer = "".join(parts).strip()
        refused = answer.rstrip(".") == NOT_FOUND
        report = check(answer, passages, it["question"]) if answer and not refused else {"cited": [], "problems": []}
        if error:
            right = False
        elif it["kind"] == "unanswerable":
            right = refused
        else:
            sources = {hits[n - 1].chunk.source for n in report["cited"]}
            right = not refused and _norm(it["answer_term"]) in _norm(answer) and it["source"] in sources
        rows.append({"id": it["id"], "kind": it["kind"], "right": right, "answer": answer, "problems": report["problems"], "error": error})
        time.sleep(args.pause)
    for kind in ("direct", "typo", "paraphrase", "unanswerable"):
        group = [r["right"] for r in rows if r["kind"] == kind]
        print(f"{kind:14}{sum(group):>4}/{len(group)}")
    print(f"{'all':14}{sum(r['right'] for r in rows):>4}/{len(rows)}   errors: {sum(bool(r['error']) for r in rows)}")
    print(f"answers with a flagged problem: {sum(bool(r['problems']) for r in rows)}")
    if total:
        mid = len(total) // 2
        print(f"median first token {sorted(first)[len(first) // 2]:.2f}s, median full answer {sorted(total)[mid]:.2f}s")
    if args.write:
        (ROOT / "eval" / "ai_results.json").write_text(json.dumps({"model": generator.model, "rows": rows}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
