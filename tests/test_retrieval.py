from dataclasses import dataclass
from typing import Any

import pytest

from src.query.engine import KnowledgeRetriever


@dataclass
class FakeNode:
    metadata: dict[str, Any]
    ref_doc_id: str
    content: str

    def get_content(self) -> str:
        return self.content


@dataclass
class FakeNodeWithScore:
    node: FakeNode
    score: float

    def get_score(self) -> float:
        return self.score


class FakeRetriever:
    def __init__(self, nodes: list[FakeNodeWithScore]) -> None:
        self.nodes = nodes
        self.received_query: str | None = None

    def retrieve(self, query: str) -> list[FakeNodeWithScore]:
        self.received_query = query
        return self.nodes


class FakeReranker:
    def postprocess_nodes(
        self,
        nodes: list[FakeNodeWithScore],
        *,
        query_str: str,
    ) -> list[FakeNodeWithScore]:
        assert query_str == "contract duration"
        return nodes


def test_retrieval_returns_ranked_structured_evidence() -> None:
    nodes = [
        FakeNodeWithScore(
            node=FakeNode(
                metadata={
                    "file_name": "contract.pdf",
                    "file_path": "/documents/contract.pdf",
                    "page_label": "3",
                    "headings": ["Terms", "Duration"],
                },
                ref_doc_id="doc-1",
                content="The contract is valid for twelve months.",
            ),
            score=0.92,
        ),
        FakeNodeWithScore(
            node=FakeNode(
                metadata={"file_name": "appendix.pdf"},
                ref_doc_id="doc-2",
                content="Unrelated appendix.",
            ),
            score=0.2,
        ),
    ]
    raw_retriever = FakeRetriever(nodes)
    retriever = KnowledgeRetriever(
        retriever=raw_retriever,  # type: ignore[arg-type]
        reranker=FakeReranker(),  # type: ignore[arg-type]
        minimum_score=0.5,
    )

    response = retriever.search("  contract duration  ")

    assert raw_retriever.received_query == "contract duration"
    assert response.result_count == 1
    assert response.results[0].document_id == "doc-1"
    assert response.results[0].page_number == 3
    assert response.results[0].headings == ["Terms", "Duration"]


def test_retrieval_rejects_empty_query() -> None:
    retriever = KnowledgeRetriever(
        retriever=FakeRetriever([]),  # type: ignore[arg-type]
        reranker=FakeReranker(),  # type: ignore[arg-type]
    )

    with pytest.raises(ValueError, match="must not be empty"):
        retriever.search("   ")
