"""Keyless retrieval eval over sample_docs. Usage: python -m eval.local_eval"""
from pathlib import Path

from core.local_index import LocalIndex

CASES = [
    ("How many days of annual leave do I get?", "24 days", "leave_policy.pdf"),
    ("How often must passwords be changed?", "90 days", "it_security_policy.pdf"),
    ("What is the daily meal reimbursement limit?", "40 dollars", "expense_policy.pdf"),
    ("When must expense reports be submitted?", "30 days", "expense_policy.pdf"),
    ("How fast must a lost laptop be reported?", "2 hours", "it_security_policy.pdf"),
    ("Is a medical note needed for sick leave?", "3 consecutive days", "leave_policy.pdf"),
]
UNANSWERABLE = ["What is the CEO salary?", "Which cloud provider hosts the website?"]


def main() -> int:
    idx = LocalIndex()
    for p in sorted(Path(__file__).resolve().parent.parent.joinpath("sample_docs").glob("*.pdf")):
        idx.add_pdf(str(p), p.name)
    ok = 0
    for q, term, src in CASES:
        a = idx.answer(q)
        good = term in a.answer and src in a.answer
        ok += good
        print(("PASS" if good else "FAIL"), q, "->", a.answer)
    refused = sum(idx.answer(q).missing for q in UNANSWERABLE)
    print(f"answerable {ok}/{len(CASES)}, correctly refused {refused}/{len(UNANSWERABLE)}")
    return 0 if ok == len(CASES) and refused == len(UNANSWERABLE) else 1


if __name__ == "__main__":
    raise SystemExit(main())
