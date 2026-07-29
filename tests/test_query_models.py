import pytest
from pydantic import ValidationError

from src.query.models import SearchResponse, SearchResult


def test_search_response_is_strict_and_serializable() -> None:
    result = SearchResult(
        document_id="doc-1",
        file_name="contract.pdf",
        page_number=2,
        headings=["Terms"],
        text="The agreement remains valid for twelve months.",
        score=0.91,
    )
    response = SearchResponse(query="How long is the agreement?", results=[result], result_count=1)

    payload = response.model_dump()

    assert payload["result_count"] == 1
    assert payload["results"][0]["page_number"] == 2


def test_search_result_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        SearchResult(
            file_name="contract.pdf",
            text="content",
            score=0.9,
            unexpected="value",
        )
