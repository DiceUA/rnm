import pytest
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient, ASGITransport
from fastapi.testclient import TestClient
from app.main import app
from app.database.pg import init_postgres, close_postgres
import asyncpg

DATABASE_URL = "postgresql://postgres:123456@192.168.2.17:5432/rickandmorty_test"

@pytest.mark.asyncio
async def test_drop_table():
    async with asyncpg.create_pool(DATABASE_URL) as pool:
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
    

    # Мокаем fetch_characters и save_characters
    with patch("app.router.rnm_router.fetch_characters", side_effect=fake_fetch_characters), \
         patch("app.router.rnm_router.save_characters", new_callable=AsyncMock) as mock_save:



        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.post("/sync")
            assert response.status_code == 200

        # with TestClient(app=app) as client:
        #     resp = client.post("/sync")
        #     assert resp.status_code == 200
            

        # Проверяем, что save_characters вызвался
        assert mock_save.called, "save_characters was not called"

        # Проверяем, что передали только персонажей с Earth
        args, kwargs = mock_save.call_args
        characters_passed = args[0]
        # Проверяем, что хотя бы один персонаж с Earth
        assert any("Earth" in c["origin"]["name"] for c in characters_passed)
        # Проверяем, что Rick присутствует
        assert any(c["name"] == "Rick" for c in characters_passed)
    await close_postgres()