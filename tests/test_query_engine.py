from types import SimpleNamespace

import src.query.engine as engine


class _FakeIndex:
    def as_retriever(self, similarity_top_k: int, filters=None) -> str:
        return f"vector:{similarity_top_k}:{'filtered' if filters else 'plain'}"


def _base_patches(monkeypatch) -> dict[str, object]:
    captured: dict[str, object] = {}

    monkeypatch.setattr(engine, "Settings", SimpleNamespace(embed_model=None, llm=None))
    monkeypatch.setattr(engine, "_register_openai_compatible_local_model", lambda _model: None)
    monkeypatch.setattr(engine, "build_embed_model", lambda: "embed-model")
    monkeypatch.setattr(engine, "build_vector_store", lambda table_name=None: {"table": table_name})
    monkeypatch.setattr(engine, "build_docstore", lambda namespace=None: {"ns": namespace})

    monkeypatch.setattr(
        engine,
        "VectorStoreIndex",
        SimpleNamespace(from_vector_store=lambda vector_store: _FakeIndex()),
    )
    monkeypatch.setattr(engine, "OpenAI", lambda **kwargs: {"llm": kwargs["model"]})
    monkeypatch.setattr(engine, "SentenceTransformerRerank", lambda **kwargs: {"rerank": kwargs})

    def _from_args(*, retriever, node_postprocessors, llm, **kwargs):
        captured["retriever"] = retriever
        captured["postprocessors"] = node_postprocessors
        captured["llm"] = llm
        captured["from_args_kwargs"] = kwargs
        return {"retriever": retriever}

    monkeypatch.setattr(engine, "RetrieverQueryEngine", SimpleNamespace(from_args=_from_args))
    return captured


def test_build_query_engine_uses_hybrid_when_bm25_available(monkeypatch) -> None:
    captured = _base_patches(monkeypatch)
    monkeypatch.setattr(engine, "BM25Retriever", SimpleNamespace(from_defaults=lambda **kwargs: "bm25"))
    monkeypatch.setattr(engine, "QueryFusionRetriever", lambda retrievers, **kwargs: ("hybrid", retrievers, kwargs))

    result = engine.build_query_engine(similarity_top_k=3, table_name="docs", redis_namespace="rag:docs")

    assert result["retriever"][0] == "hybrid"
    assert result["retriever"][1] == ["vector:3:plain", "bm25"]
    assert captured["retriever"][0] == "hybrid"


def test_build_query_engine_falls_back_to_vector_when_bm25_fails(monkeypatch) -> None:
    captured = _base_patches(monkeypatch)

    def _bm25_raise(**kwargs):
        raise RuntimeError("empty docstore")

    monkeypatch.setattr(engine, "BM25Retriever", SimpleNamespace(from_defaults=_bm25_raise))
    monkeypatch.setattr(engine, "QueryFusionRetriever", lambda retrievers, **kwargs: ("hybrid", retrievers, kwargs))

    result = engine.build_query_engine(similarity_top_k=2, table_name="docs", redis_namespace="rag:docs")

    assert result["retriever"] == "vector:2:plain"
    assert captured["retriever"] == "vector:2:plain"


def test_build_query_engine_skips_rerank_when_model_init_fails(monkeypatch) -> None:
    captured = _base_patches(monkeypatch)
    monkeypatch.setattr(engine, "BM25Retriever", SimpleNamespace(from_defaults=lambda **kwargs: "bm25"))
    monkeypatch.setattr(engine, "QueryFusionRetriever", lambda retrievers, **kwargs: ("hybrid", retrievers, kwargs))

    def _raise_reranker(**kwargs):
        raise RuntimeError("model missing")

    monkeypatch.setattr(engine, "SentenceTransformerRerank", _raise_reranker)

    engine.build_query_engine(similarity_top_k=3, table_name="docs", redis_namespace="rag:docs")
    assert captured["postprocessors"] == []


def test_build_query_engine_caps_retrieval_candidates(monkeypatch) -> None:
    captured = _base_patches(monkeypatch)
    monkeypatch.setattr(
        engine,
        "settings",
        SimpleNamespace(
            llm_model="local-model",
            openai_api_key="",
            openai_base_url=None,
            rerank_model="rerank-model",
            rerank_top_n=5,
            rerank_max_candidates=2,
            similarity_top_k=10,
        ),
    )
    monkeypatch.setattr(engine, "BM25Retriever", SimpleNamespace(from_defaults=lambda **kwargs: "bm25"))
    monkeypatch.setattr(engine, "QueryFusionRetriever", lambda retrievers, **kwargs: ("hybrid", retrievers, kwargs))

    result = engine.build_query_engine(similarity_top_k=5, table_name="docs", redis_namespace="rag:docs")

    assert result["retriever"][1] == ["vector:2:plain", "bm25"]
