import asyncio

import pytest

from examples import research
from portable_pg import Manager


def test_example_api(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    import httpx

    monkeypatch.chdir(tmp_path)
    from examples.fastapi_app import app

    research.main()
    pg = Manager()
    assert pg.status()["state"] == "stopped"
    try:
        pg.start()
        research.main()

        async def read():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.get("/scores")
            assert response.status_code == 200
            assert response.json() == [{"cohort": "A", "gain": 22.0}, {"cohort": "B", "gain": 7.8}]

        asyncio.run(read())
    finally:
        pg.stop()
