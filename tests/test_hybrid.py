import json
from pathlib import Path

from core.hybrid import HybridIndex, NgramIndex, edit_distance, rrf


def build() -> HybridIndex:
    idx = HybridIndex()
    idx.add_pages("leave.pdf", [(1, "Annual leave is 24 days per year. Up to 5 unused days carry over.")])
    idx.add_pages("it.pdf", [(1, "Passwords must be changed every 90 days. Report phishing to security.")])
    idx.add_pages("exp.pdf", [(1, "Meals are reimbursed up to 40 dollars per day with receipts.")])
    return idx


def test_edit_distance_counts_swaps_as_one():
    assert edit_distance("chnag", "chang") == 1
    assert edit_distance("equipement", "equipment") == 1
    assert edit_distance("abc", "xyz") == 3


def test_rrf_rewards_agreement_between_rankings():
    fused = rrf([[1, 2, 3], [2, 1, 3]])
    assert fused[1] == fused[2] > fused[3]
    assert rrf([[5], [5]])[5] > rrf([[5]])[5]


def test_ngram_index_matches_partial_words():
    ng = NgramIndex(["reimbursement of travel meals", "password rotation policy"])
    s = ng.scores("reimburse")
    assert s[0] > s[1]


def test_query_correction_fixes_typos_but_not_real_words():
    idx = build()
    idx._ensure_all()
    assert idx.correct("passwrod") == "password"
    assert idx.correct("often") == "often"  # not in corpus but not close to a corpus word either
    assert idx.correct("xyz") == "xyz"


def test_typo_question_still_answers_with_citation():
    a = build().answer("how often must passwrods be chnaged")
    assert not a.missing and "90 days" in a.answer and "it.pdf p.1" in a.answer
    assert a.corrected.get("passwrod") == "password"


def test_modes_and_validation():
    idx = build()
    for mode in ("hybrid", "keyword", "fuzzy"):
        assert idx.search("annual leave days", mode=mode)[0].chunk.source == "leave.pdf"
    try:
        idx.search("x", mode="bogus")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_refuses_when_evidence_is_missing_and_reports_confidence():
    a = build().answer("What is the dental insurance deductible?")
    assert a.missing and a.confidence < 0.5


def test_empty_and_stopword_only_queries_are_safe():
    idx = build()
    assert idx.search("the of and") == []
    assert idx.answer("").missing
    assert HybridIndex().answer("anything").missing


def test_numeric_questions_prefer_the_sentence_with_the_number():
    idx = HybridIndex()
    idx.add_pages("r.pdf", [(1, "Core hours apply to everyone. Core hours are 10:00 to 15:00 local time.")])
    assert "10:00" in idx.answer("When are the core hours?").answer


def test_benchmark_questions_are_consistent_with_the_sample_docs():
    from pypdf import PdfReader

    root = Path(__file__).resolve().parent.parent
    items = json.loads((root / "eval" / "questions.json").read_text())
    assert {i["split"] for i in items} == {"dev", "test"}
    for it in items:
        if it["kind"] == "unanswerable":
            continue
        page = PdfReader(str(root / "sample_docs" / it["source"])).pages[it["page"] - 1].extract_text()
        assert it["answer_term"].lower() in " ".join(page.split()).lower(), it["id"]


def test_hybrid_beats_floor_on_the_benchmark():
    from eval.benchmark import evaluate, load_index

    items = json.loads((Path(__file__).resolve().parent.parent / "eval" / "questions.json").read_text())
    test = [i for i in items if i["split"] == "test"]
    r = evaluate(load_index(), test, "hybrid", HybridIndex.refuse_below)
    assert r["hit_at_3"] >= 0.95 and r["answer_accuracy"] >= 0.75  # regression floor, not a target
