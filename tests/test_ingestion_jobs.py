import pytest

from src.ingestion.job_store import StoredJob
from src.ingestion.jobs import IngestionJobManager


@pytest.mark.asyncio
async def test_submit_reuses_active_job(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = IngestionJobManager()

    state: dict[str, StoredJob] = {}

    async def fake_find_active_job(settings, folder_path: str, collection_name: str):
        del settings
        for job in state.values():
            if (
                job.folder_path == folder_path
                and job.collection_name == collection_name
                and job.status in {"queued", "running"}
            ):
                return job
        return None

    async def fake_insert_job(settings, job_id: str, folder_path: str, collection_name: str):
        del settings
        job = StoredJob(
            job_id=job_id,
            folder_path=folder_path,
            collection_name=collection_name,
            status="queued",
            progress_message="Queued",
            created_at="2026-01-01T00:00:00+00:00",
            result=None,
            error=None,
        )
        state[job_id] = job
        return job

    async def fake_defer_async(*, job_id: str, folder_path: str, collection_name: str):
        del job_id, folder_path, collection_name
        return 1

    monkeypatch.setattr("src.ingestion.jobs.find_active_job", fake_find_active_job)
    monkeypatch.setattr("src.ingestion.jobs.insert_job", fake_insert_job)
    monkeypatch.setattr("src.ingestion.jobs.process_ingest_job.defer_async", fake_defer_async)

    first, reused_first = await manager.submit("./data/documents", "rag_chunks")
    second, reused_second = await manager.submit("./data/documents", "rag_chunks")

    assert reused_first is False
    assert reused_second is True
    assert first.job_id == second.job_id
