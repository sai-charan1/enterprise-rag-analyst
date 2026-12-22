import io
import json
import threading

import pytest
from fake_llm import start
from fastapi.testclient import TestClient

from core.generate import Generator, check
from server.app import create_app

P = ["Annual leave is 24 days per year.", "Sick leave is 10 days per year. Capped at 1,200 dollars."]


def test_check_accepts_supported_sentences():
    assert check("You get 24 days. [1] Sick leave is 10 days [2].", P) == {"cited": [1, 2], "problems": []}
    assert check("It is capped at 1200 dollars [2].", P)["problems"] == []
    assert check("Asking for 30 days is over the 24 days allowed [1].", P, "Can I take 30 days?")["problems"] == []


def test_check_reports_wrong_numbers_missing_and_invented_citations():
    assert check("You get 27 days [1].", P)["problems"] == ["27 is not in the cited passage"]
    assert check("You get 24 days [2].", P)["problems"] == ["24 is not in the cited passage"]  # right number, wrong passage
    assert "no source for: You also get a car." in check("You get 24 days [1]. You also get a car.", P)["problems"]
    assert check("You get 24 days [9].", P)["cited"] == []


@pytest.fixture
def llm():
    server = start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def client(tmp_path, llm):
    return TestClient(create_app(tmp_path / "t.sqlite3", generator=Generator(llm.url, "m", "k")))


def ask(client, question="How many days of annual leave?"):
    if not client.get("/api/workspaces").json():
        client.post("/api/workspaces", json={"name": "W"})
        client.post("/api/workspaces/1/documents", files=[("files", ("leave.txt", io.BytesIO(P[0].encode()), "text/plain"))])
    r = client.post("/api/workspaces/1/ask/stream", json={"question": question})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    return [(e.split("\n")[0][7:], json.loads(e.split("\n")[1][6:])) for e in r.text.strip().split("\n\n")]


def test_stream_sends_tokens_then_a_checked_answer_and_logs_it(client, llm):
    llm.reply = "You get 24 days per year [1]."
    events = ask(client)
    assert events[0][0] == "evidence" and events[-1][0] == "done"
    assert "".join(d["text"] for n, d in events if n == "token") == llm.reply
    done = events[-1][1]
    assert done["answer"] == llm.reply and done["problems"] == [] and done["cited_passages"] == [1]
    assert done["citations"] == [{"source": "leave.txt", "text": P[0]}] and done["mode"] == "ai"
    body, auth = llm.seen[0]
    assert auth == "Bearer k" and json.loads(body["messages"][1]["content"])["passages"][0]["text"] == P[0]
    assert client.get("/api/workspaces/1/history").json()[0]["mode"] == "ai"


def test_wrong_number_is_shown_as_a_problem(client, llm):
    llm.reply = "You get 27 days per year [1]."
    assert ask(client)[-1][1]["problems"] == ["27 is not in the cited passage"]


def test_model_can_refuse(client, llm):
    llm.reply = "NOT_FOUND"
    done = ask(client, "What is the dress code for annual events?")[-1][1]
    assert done["refused"] and done["citations"] == [] and "NOT_FOUND" not in done["answer"]


@pytest.mark.parametrize("change", [{"status": 500}, {"finish": False}, {"reply": "You get 24 days."}])
def test_failures_fall_back_to_the_extracted_answer(client, llm, change):
    llm.reply = "You get 24 days [1]."
    for k, v in change.items():
        setattr(llm, k, v)
    done = ask(client)[-1][1]
    assert done["fallback"] and "24 days" in done["answer"] and done["citation"]["source"] == "leave.txt"


def test_daily_limit_and_missing_model(tmp_path, llm, monkeypatch):
    monkeypatch.setenv("DOCQA_AI_DAILY_LIMIT", "1")
    limited = TestClient(create_app(tmp_path / "a.sqlite3", generator=Generator(llm.url, "m")))
    llm.reply = "You get 24 days [1]."
    ask(limited)
    assert limited.post("/api/workspaces/1/ask/stream", json={"question": "Again please"}).status_code == 429
    monkeypatch.delenv("DOCQA_LLM_URL", raising=False)
    plain = TestClient(create_app(tmp_path / "b.sqlite3"))
    assert plain.get("/api/health").json()["ai"] is False
    plain.post("/api/workspaces", json={"name": "W"})
    assert plain.post("/api/workspaces/1/ask/stream", json={"question": "Hello there"}).status_code == 503
