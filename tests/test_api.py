import io

import pytest
from fastapi.testclient import TestClient

from server.app import create_app


@pytest.fixture()
def client(tmp_path):
    return TestClient(create_app(tmp_path / "t.sqlite3"))


def ws(client, name="Demo"):
    return client.post("/api/workspaces", json={"name": name}).json()["id"]


def upload_text(client, wid, name, text):
    return client.post(f"/api/workspaces/{wid}/documents", files=[("files", (name, io.BytesIO(text.encode()), "text/plain"))])


def test_workspace_lifecycle_and_duplicates(client):
    wid = ws(client)
    assert client.post("/api/workspaces", json={"name": "Demo"}).status_code == 409
    assert client.post("/api/workspaces", json={"name": "  "}).status_code in (409, 422)
    assert [w["name"] for w in client.get("/api/workspaces").json()] == ["Demo"]
    assert client.delete(f"/api/workspaces/{wid}").status_code == 204
    assert client.get(f"/api/workspaces/{wid}/documents").status_code == 404


def test_upload_ask_cites_and_logs(client):
    wid = ws(client)
    r = upload_text(client, wid, "leave.txt", "Annual leave is 24 days per year. Sick leave is 10 days.")
    assert r.status_code == 201 and r.json()["added"][0]["chunks"] == 1
    a = client.post(f"/api/workspaces/{wid}/ask", json={"question": "How many days of annual leave?"}).json()
    assert not a["refused"] and a["citation"] == {"source": "leave.txt", "page": 1}
    assert "24 days" in a["answer"] and a["evidence"][0]["source"] == "leave.txt" and a["latency_ms"] >= 0
    hist = client.get(f"/api/workspaces/{wid}/history").json()
    assert hist[0]["question"].startswith("How many") and hist[0]["cited_source"] == "leave.txt"


def test_refusal_is_flagged_and_has_no_citation(client):
    wid = ws(client)
    upload_text(client, wid, "a.txt", "Annual leave is 24 days per year.")
    a = client.post(f"/api/workspaces/{wid}/ask", json={"question": "What is the dental insurance deductible?"}).json()
    assert a["refused"] and a["citation"] is None


def test_ask_validation_and_empty_workspace(client):
    wid = ws(client)
    assert client.post(f"/api/workspaces/{wid}/ask", json={"question": "anything here"}).status_code == 409
    upload_text(client, wid, "a.txt", "Leave is 24 days.")
    assert client.post(f"/api/workspaces/{wid}/ask", json={"question": "x"}).status_code == 422
    assert client.post(f"/api/workspaces/{wid}/ask", json={"question": "valid question", "mode": "bogus"}).status_code == 422
    assert client.post("/api/workspaces/999/ask", json={"question": "valid question"}).status_code == 404


def test_bad_uploads_are_rejected_with_reasons(client):
    wid = ws(client)
    r = client.post(f"/api/workspaces/{wid}/documents", files=[("files", ("x.exe", io.BytesIO(b"abc"), "application/octet-stream"))])
    assert r.status_code == 422 and "unsupported" in r.json()["detail"]
    r = client.post(f"/api/workspaces/{wid}/documents", files=[("files", ("bad.pdf", io.BytesIO(b"not a pdf"), "application/pdf"))])
    assert r.status_code == 422 and "readable PDF" in r.json()["detail"]
    r = client.post(f"/api/workspaces/{wid}/documents", files=[("files", ("e.txt", io.BytesIO(b""), "text/plain"))])
    assert r.status_code == 422
    mixed = client.post(f"/api/workspaces/{wid}/documents", files=[
        ("files", ("ok.txt", io.BytesIO(b"Valid text here."), "text/plain")),
        ("files", ("bad.exe", io.BytesIO(b"abc"), "application/octet-stream"))])
    assert mixed.status_code == 201 and len(mixed.json()["added"]) == 1 and len(mixed.json()["errors"]) == 1


def test_path_traversal_filenames_are_flattened(client):
    wid = ws(client)
    r = upload_text(client, wid, "../../etc/passwd.txt", "Some harmless text here.")
    assert r.json()["added"][0]["name"] == "passwd.txt"


def test_reupload_replaces_and_delete_updates_answers(client):
    wid = ws(client)
    upload_text(client, wid, "p.txt", "Annual leave is 24 days per year.")
    assert upload_text(client, wid, "p.txt", "Annual leave is 30 days per year.").json()["added"][0]["replaced"]
    a = client.post(f"/api/workspaces/{wid}/ask", json={"question": "How many days of annual leave?"}).json()
    assert "30 days" in a["answer"]
    doc = client.get(f"/api/workspaces/{wid}/documents").json()[0]
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert client.post(f"/api/workspaces/{wid}/ask", json={"question": "How many days of annual leave?"}).status_code == 409


def test_feedback_and_stats(client):
    wid = ws(client)
    client.post(f"/api/workspaces/{wid}/samples")
    q = client.post(f"/api/workspaces/{wid}/ask", json={"question": "How often must passwords be changed?"}).json()
    client.post(f"/api/workspaces/{wid}/ask", json={"question": "Who is the head of HR?"})
    assert client.post(f"/api/queries/{q['id']}/feedback", json={"value": 1}).json()["feedback"] == 1
    assert client.post("/api/queries/9999/feedback", json={"value": 1}).status_code == 404
    s = client.get(f"/api/workspaces/{wid}/stats").json()
    assert s["queries"] == 2 and s["helpful"] == 1 and s["documents"] == 6 and 0 <= s["refusal_rate"] <= 1
    assert s["latency_p95_ms"] >= s["latency_p50_ms"]


def test_sample_documents_and_modes(client):
    wid = ws(client)
    added = client.post(f"/api/workspaces/{wid}/samples").json()["added"]
    assert len(added) == 6
    for mode in ("hybrid", "keyword", "fuzzy"):
        a = client.post(f"/api/workspaces/{wid}/ask", json={"question": "How long is parental leave?", "mode": mode}).json()
        assert a["mode"] == mode and a["evidence"]


def test_token_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCQA_TOKEN", "secret")
    c = TestClient(create_app(tmp_path / "a.sqlite3"))
    assert c.get("/api/health").json()["auth_required"] is True
    assert c.get("/api/workspaces").status_code == 401
    assert c.get("/api/workspaces", headers={"Authorization": "Bearer secret"}).status_code == 200


def test_history_persists_across_app_restarts(tmp_path):
    path = tmp_path / "p.sqlite3"
    c1 = TestClient(create_app(path))
    wid = c1.post("/api/workspaces", json={"name": "W"}).json()["id"]
    upload_text(c1, wid, "a.txt", "Annual leave is 24 days per year.")
    c1.post(f"/api/workspaces/{wid}/ask", json={"question": "annual leave days"})
    c2 = TestClient(create_app(path))
    assert len(c2.get(f"/api/workspaces/{wid}/history").json()) == 1
    assert c2.post(f"/api/workspaces/{wid}/ask", json={"question": "annual leave days"}).status_code == 200
