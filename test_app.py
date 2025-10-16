import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import app, RATE_LIMIT, RICK_MORTY_API

client = TestClient(app)

def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "OK"
    assert data["RATE_LIMIT"] == RATE_LIMIT
    assert data["RICK_MORTY_API"] == RICK_MORTY_API

def test_rate_limit():
    with patch("app.check_rate_limit", lambda ip, limit: False):
        response = client.get("/")
        assert response.status_code == 429
        assert response.json()["detail"] == "Rate limit exceeded. Try again later."
