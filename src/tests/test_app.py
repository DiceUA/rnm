import pytest
from unittest.mock import patch, AsyncMock, Mock, MagicMock
from fastapi.testclient import TestClient
from app.config import RATE_LIMIT, RICK_MORTY_API
from app.helper.characters import fetch_characters, save_characters
from app.main import app

client = TestClient(app)

def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "OK"
    assert data["RATE_LIMIT"] == 5
    assert data["RICK_MORTY_API"] == RICK_MORTY_API

def test_rate_limit():
    with patch("app.main.check_rate_limit", lambda ip, limit: False):
        response = client.get("/")
        assert response.status_code == 429
        assert response.json()["detail"] == "Rate limit exceeded. Try again later."

class DummyAcquire:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

@pytest.mark.asyncio
async def test_fetch_characters_success():
    fake_response = AsyncMock()
    fake_response.status_code = 200
    # fake_response.json.return_value = {"info": {"count": 1}, "results": [{"name": "Rick"}]}
    fake_response.json = AsyncMock(return_value={
        "info": {"count": 1},
        "results": [{"name": "Rick"}]
    })
    fake_response.raise_for_status = Mock()

    async def fake_get(*args, **kwargs):
        return fake_response

    with patch("app.helper.characters.httpx.AsyncClient.get", side_effect=fake_get):
        result = await fetch_characters(page=1)
        result = await result
        assert isinstance(result, dict)
        assert result["results"][0]["name"] == "Rick"
        fake_response.raise_for_status.assert_called_once()


@pytest.mark.asyncio
async def test_save_characters_insert():
    fake_conn = AsyncMock()
    fake_conn.fetchrow = AsyncMock(return_value=None)
    fake_conn.execute = AsyncMock()

    fake_pool = MagicMock()
    fake_pool.acquire.return_value = DummyAcquire(fake_conn)

    characters = [
        {"id": 1, "name": "Rick", "species": "Human", "status": "Alive", "origin": {"name": "Earth (C-137)"}}
    ]

    await save_characters(characters, fake_pool)

    # INSERT should be called
    fake_conn.execute.assert_any_call(
        """
                        INSERT INTO characters (rick_id, name, species, status, origin)
                        VALUES ($1, $2, $3, $4, $5)
                        """,
        1, "Rick", "Human", "Alive", "Earth (C-137)"
    )


@pytest.mark.asyncio
async def test_save_characters_update():
    fake_conn = AsyncMock()
    fake_conn.fetchrow = AsyncMock(return_value={
        "name": "Morty", "species": "Human", "status": "Alive", "origin": "Earth (C-137)"
    })
    fake_conn.execute = AsyncMock()

    fake_pool = MagicMock()
    fake_pool.acquire.return_value = DummyAcquire(fake_conn)

    characters = [
        {"id": 2, "name": "Morty Updated", "species": "Human", "status": "Alive", "origin": {"name": "Earth (C-137)"}}
    ]

    await save_characters(characters, fake_pool)

    # UPDATE should be called at least 1 time
    update_calls = [call for call in fake_conn.execute.call_args_list if "UPDATE characters" in call[0][0]]
    assert len(update_calls) > 0

@pytest.mark.asyncio
async def test_save_characters_skips_non_earth():
    fake_conn = AsyncMock()
    fake_conn.fetchrow = AsyncMock(return_value=None)
    fake_conn.execute = AsyncMock()

    fake_pool = MagicMock()
    fake_pool.acquire.return_value = DummyAcquire(fake_conn)


    characters = [
        {"id": 1, "name": "Alien", "species": "Alien", "status": "Alive", "origin": {"name": "Mars"}}
    ]

    await save_characters(characters, fake_pool)

    # EXECUTE should not be called
    fake_conn.execute.assert_not_called()

@pytest.mark.asyncio
async def test_save_characters_no_update_if_same():
    fake_conn = AsyncMock()
    fake_conn.fetchrow = AsyncMock(return_value={
        "name": "Morty", "species": "Human", "status": "Alive", "origin": "Earth (C-137)"
    })
    fake_conn.execute = AsyncMock()

    fake_pool = MagicMock()
    fake_pool.acquire.return_value = DummyAcquire(fake_conn)

    characters = [
        {"id": 2, "name": "Morty", "species": "Human", "status": "Alive", "origin": {"name": "Earth (C-137)"}}
    ]

    await save_characters(characters, fake_pool)
    
    # UPDATE should not be called
    update_calls = [call for call in fake_conn.execute.call_args_list if "UPDATE characters" in call[0][0]]
    assert len(update_calls) == 0

    # INSERT should not be called
    insert_calls = [call for call in fake_conn.execute.call_args_list if "INSERT INTO characters" in call[0][0]]
    assert len(insert_calls) == 0