import pytest
import asyncio
from httpx import AsyncClient
from fastapi.testclient import TestClient
from app import app
import asyncpg
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:password@localhost:5433/rickandmorty_test")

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
async def test_sync_and_characters(monkeypatch):

    # Подменим fetch_characters на тестовые данные
    async def fake_fetch_characters(page=1):
        return {
            "results": [
                {"id": 1, "name": "Rick", "species": "Human", "status": "Alive", "origin": {"name": "Earth (C-137)"}},
                {"id": 2, "name": "Morty", "species": "Human", "status": "Alive", "origin": {"name": "Mars"}}
            ],
            "info": {"next": None}
        }

    monkeypatch.setattr("app.fetch_characters", fake_fetch_characters)

    with TestClient(app=app, base_url="http://test") as client:
        # Запускаем sync
        resp = client.post("/sync")
        assert resp.status_code == 200

        # Проверяем, что в базе только персонажи с Earth
        resp = client.get("/characters")
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "Rick"
