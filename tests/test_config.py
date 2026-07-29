from src.config import Settings


def test_postgres_dsn_escapes_credentials() -> None:
    settings = Settings(
        _env_file=None,
        database_url=None,
        POSTGRES_HOST="db",
        POSTGRES_PORT=5433,
        POSTGRES_DB="knowledge",
        POSTGRES_USER="user@example.com",
        POSTGRES_PASSWORD="p@ss/word",
    )

    assert (
        settings.postgres_dsn == "postgresql://user%40example.com:p%40ss%2Fword@db:5433/knowledge"
    )


def test_explicit_database_url_takes_precedence() -> None:
    database_url = "postgresql://service:secret@postgres:5432/rag"
    settings = Settings(
        _env_file=None,
        PGVECTOR_DATABASE_URL=database_url,
        POSTGRES_HOST="ignored",
    )

    assert settings.postgres_dsn == database_url


def test_runtime_defaults_do_not_require_aws() -> None:
    settings = Settings(_env_file=None)

    assert settings.embed_model == "BAAI/bge-m3"
    assert settings.max_query_length == 2000
    assert not hasattr(settings, "bedrock_api_key")
    assert not hasattr(settings, "llm_model")
