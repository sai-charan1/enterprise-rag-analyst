import pytest

pytest.importorskip("wordllama")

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
