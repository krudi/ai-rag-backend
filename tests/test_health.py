from src.health import DependencyHealth, check_readiness


def test_readiness_requires_all_dependencies(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.health.check_postgres",
        lambda: DependencyHealth(ok=True, detail="available"),
    )
    monkeypatch.setattr(
        "src.health.check_redis",
        lambda: DependencyHealth(ok=False, detail="ConnectionError"),
    )

    report = check_readiness()

    assert report.ready is False
    assert report.postgres.ok is True
    assert report.redis.ok is False
    assert "postgresql://" not in report.model_dump_json()
