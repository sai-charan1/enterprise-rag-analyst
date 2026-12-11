from core.local_index import LocalIndex


def build() -> LocalIndex:
    idx = LocalIndex()
    idx.add_pages("leave.pdf", [(1, "Annual leave is 24 days per year. Up to 5 unused days carry over.")])
    idx.add_pages("it.pdf", [(1, "Passwords must be rotated every 90 days. Report phishing to security.")])
    return idx


def test_finds_relevant_source_with_citation() -> None:
    ans = build().answer("How many days of annual leave do I get?")
    assert "24 days" in ans.answer and "leave.pdf p.1" in ans.answer
    assert not ans.missing


def test_refuses_when_not_in_documents() -> None:
    ans = build().answer("What is the CEO salary?")
    assert ans.missing and ans.confidence == 0.0


def test_empty_index_is_safe() -> None:
    assert LocalIndex().search("anything") == []



def test_pdf_line_wraps_do_not_leak_into_chunks() -> None:
    idx = LocalIndex()
    idx.add_pages("a.pdf", [(1, "A severity 1 incident must be acknowledged within 15\nminutes. Other text follows here.")])
    assert "15 minutes." in idx.chunks[0].text and "\n" not in idx.chunks[0].text
