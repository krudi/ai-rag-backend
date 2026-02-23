from dataclasses import dataclass

from src.api.query import (
    _append_citations_if_missing,
    _append_no_confident_sources_note_if_needed,
    _history_aware_question,
    _sources_from_response,
)


@dataclass
class DummyNode:
    node_id: str
    metadata: dict[str, object]
    text: str

    def get_content(self) -> str:
        return self.text


@dataclass
class DummyNodeWithScore:
    node: DummyNode
    score: float

    def get_score(self) -> float:
        return self.score


class DummyResponse:
    def __init__(self) -> None:
        self.source_nodes = [
            DummyNodeWithScore(
                node=DummyNode(
                    node_id="1",
                    metadata={"file_name": "Doc.pdf", "file_path": "/tmp/Doc.pdf", "headings": ["Intro"]},
                    text="Important internal information.",
                ),
                score=0.9,
            )
        ]


def test_sources_mapping() -> None:
    sources = _sources_from_response(DummyResponse(), top_k=1, min_score=0.0)
    assert len(sources) == 1
    assert sources[0].citation_label == "Doc.pdf > Intro"
    assert sources[0].citation_index == 1


def test_append_citations() -> None:
    sources = _sources_from_response(DummyResponse(), top_k=1, min_score=0.0)
    answer = _append_citations_if_missing("Answer without explicit citation", sources, 1)
    assert "[1]" in answer


def test_sources_mapping_applies_min_score() -> None:
    sources = _sources_from_response(DummyResponse(), top_k=1, min_score=0.95)
    assert sources == []


def test_append_no_confident_sources_note() -> None:
    answer = _append_no_confident_sources_note_if_needed("Answer body", [])
    assert "No confident sources found." in answer


def test_history_aware_question_uses_recent_turns() -> None:
    history = [
        type("Msg", (), {"role": "user", "content": "old"})(),
        type("Msg", (), {"role": "assistant", "content": "older"})(),
        type("Msg", (), {"role": "user", "content": "latest user"})(),
        type("Msg", (), {"role": "assistant", "content": "latest assistant"})(),
    ]
    result = _history_aware_question("current question", history, max_turns=2)
    assert "old" not in result
    assert "latest user" in result
    assert "latest assistant" in result
    assert "Current user question: current question" in result
