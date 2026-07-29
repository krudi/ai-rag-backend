import pytest

from src.tenancy import tenant_storage, validate_organization_id


def test_tenant_storage_is_stable_and_isolated() -> None:
    first = tenant_storage("organization-1", "documents", "rag")
    repeated = tenant_storage("organization-1", "documents", "rag")
    second = tenant_storage("organization-2", "documents", "rag")

    assert first == repeated
    assert first != second
    assert "organization-1" not in first.table_name
    assert "organization-1" not in first.redis_namespace


@pytest.mark.parametrize("value", ["", "   ", "a" * 129, "organization\n1"])
def test_invalid_organization_ids_are_rejected(value: str) -> None:
    with pytest.raises(ValueError):
        validate_organization_id(value)
