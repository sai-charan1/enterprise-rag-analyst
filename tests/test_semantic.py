import pytest

pytest.importorskip("wordllama")

from core import semantic
from core.semantic import SemanticIndex


@pytest.fixture(scope="module")
def idx():
    i = SemanticIndex()
    i.add_pages("benefits.txt", [(1, "The retirement plan matches employee contributions up to 4 percent of salary.")])
    i.add_pages("it.txt", [(1, "USB storage devices must be encrypted before they hold company data.")])
    return i


def test_finds_meaning_without_shared_words(idx):
    assert idx.answer("pension").missing
    assert idx.search_semantic("pension")[0][0].chunk.source == "benefits.txt"


def test_refuses_an_unrelated_question_and_an_empty_index(idx):
    assert idx.answer_semantic("Who won the football match yesterday?").missing
    assert SemanticIndex().answer_semantic("anything").missing


def test_a_model_that_does_not_load_turns_the_mode_off(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from server.app import create_app

    def broken():
        raise AttributeError("incompatible version")

    monkeypatch.setattr(semantic, "_model", broken)
    semantic.available.cache_clear()
    try:
        assert "semantic" not in TestClient(create_app(tmp_path / "t.sqlite3")).get("/api/health").json()["modes"]
    finally:
        semantic.available.cache_clear()
