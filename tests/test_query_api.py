from dataclasses import dataclass

from src.api.query import _append_citations_if_missing, _sources_from_response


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
    sources = _sources_from_response(DummyResponse(), top_k=1)
    assert len(sources) == 1
    assert sources[0].citation_label == "Doc.pdf > Intro"
    assert sources[0].citation_index == 1


def test_append_citations() -> None:
    sources = _sources_from_response(DummyResponse(), top_k=1)
    answer = _append_citations_if_missing("Answer without explicit citation", sources, 1)
    assert "[1]" in answer
