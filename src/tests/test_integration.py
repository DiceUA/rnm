import pytest
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient, ASGITransport
from fastapi.testclient import TestClient
from app.main import app
from app.database.pg import init_postgres, close_postgres, get_postgres

@pytest.mark.asyncio
async def test_drop_table():
    await init_postgres()
    pool = await get_postgres()
    async with pool.acquire() as connection:
        await connection.execute("DROP TABLE IF EXISTS characters")
        await connection.execute("""
            CREATE TABLE characters (
                id SERIAL PRIMARY KEY,
                rick_id INT UNIQUE,
                name TEXT,
                species TEXT,
                status TEXT,
                origin TEXT
            )
        """)
        rows = await connection.fetch(f"SELECT * FROM characters")
        assert [dict(row) for row in rows] == []
    await close_postgres()
    

@pytest.mark.asyncio
async def test_sync_and_characters():
    await init_postgres()

    async def fake_fetch_characters(page=1):
        return {
            "results": [
                {"id": 1, "name": "Rick", "species": "Human", "status": "Alive", "origin": {"name": "Earth (C-137)"}},
                {"id": 2, "name": "Morty", "species": "Human", "status": "Alive", "origin": {"name": "Mars"}}
            ],
            "info": {"next": None}
        }
    
    with patch("app.router.rnm_router.fetch_characters", side_effect=fake_fetch_characters), \
         patch("app.router.rnm_router.save_characters", new_callable=AsyncMock) as mock_save:



        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.post("/sync")
            assert response.status_code == 200

        # Check save_characters invoked
        assert mock_save.called, "save_characters was not called"

        args, kwargs = mock_save.call_args
        characters_passed = args[0]
        # Check if any from Earth
        assert any("Earth" in c["origin"]["name"] for c in characters_passed)
        # Is Rick here?
        assert any(c["name"] == "Rick" for c in characters_passed)
    await close_postgres()