import src.query.engine as engine


def test_build_metadata_filters_returns_none_when_no_filters() -> None:
    assert engine._build_metadata_filters(None) is None
    assert engine._build_metadata_filters({}) is None


def test_build_metadata_filters_maps_file_fields_to_in_operator() -> None:
    result = engine._build_metadata_filters(
        {"file_names": ["Guide.pdf"], "file_paths": ["/tmp/guide.pdf"], "headings": []}
    )
    assert result is not None
    assert len(result.filters) == 2
    assert result.filters[0].key == "file_name"
    assert result.filters[0].operator.value == "in"
    assert result.filters[1].key == "file_path"
    assert result.filters[1].operator.value == "in"


def test_build_metadata_filters_maps_headings_to_any_operator() -> None:
    result = engine._build_metadata_filters({"headings": ["Intro", "Setup"]})
    assert result is not None
    assert len(result.filters) == 1
    assert result.filters[0].key == "headings"
    assert result.filters[0].operator.value == "any"
    assert result.filters[0].value == ["Intro", "Setup"]
