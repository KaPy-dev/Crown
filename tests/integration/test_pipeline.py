import os
import uuid

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_INTEGRATION") != "1", reason="integration tests require postgres"
)


@pytest.mark.asyncio
async def test_ingest_search_and_answer(tmp_path):
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    sample = "data/samples/procurement_regulation.md"
    with open(sample, "rb") as handle:
        payload = handle.read()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        upload = await client.post(
            "/documents",
            files={"file": (f"{uuid.uuid4()}.md", payload, "text/markdown")},
            data={"title": "regulation"},
        )
        assert upload.status_code in (200, 202)
        document_id = upload.json()["document_id"]

        detail = await client.get(f"/documents/{document_id}")
        assert detail.status_code == 200

        search = await client.post(
            "/search",
            json={"question": "Какая пеня за просрочку исполнения обязательства?", "top_k": 5},
        )
        assert search.status_code == 200
        assert search.json()["hits"]

        answer = await client.post(
            "/query", json={"question": "Какая пеня за просрочку исполнения обязательства?"}
        )
        assert answer.status_code == 200

        deleted = await client.delete(f"/documents/{document_id}")
        assert deleted.status_code == 204
