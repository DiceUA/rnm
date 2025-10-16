import asyncio
import os
import logging
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
import httpx
from lock import AdvisoryLock
from cache import check_rate_limit
from contextlib import asynccontextmanager
import asyncpg

app = FastAPI(title="Rick and Morty API Sync")
logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:password@localhost:5432/rickandmorty")
RICK_MORTY_API = os.getenv("RICK_MORTY_API", "https://rickandmortyapi.com/api/character")
RATE_LIMIT = int(os.getenv("RATE_LIMIT", 5))
ADVISORY_LOCK_KEY = 987654321

async def fetch_characters(page=1):
    params = {"species": "Human", "status": "Alive", "page": page}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(RICK_MORTY_API, params=params)
        if resp.status_code == 429:
            await asyncio.sleep(1)  # rate limit retry
            return await fetch_characters(page)
        resp.raise_for_status()
        return resp.json()

async def save_characters(characters):
    pool = await asyncpg.create_pool(DATABASE_URL)
    async with pool.acquire() as connection:
        for c in characters:
            origin = c.get("origin", {}).get("name", "")
            if "Earth" not in origin:
                continue

            existing = await connection.fetchrow(
                "SELECT name, species, status, origin FROM characters WHERE rick_id=$1",
                c["id"]
            )

            if existing:
                updates = {}
                if existing["name"] != c["name"]:
                    updates["name"] = c["name"]
                if existing["species"] != c["species"]:
                    updates["species"] = c["species"]
                if existing["status"] != c["status"]:
                    updates["status"] = c["status"]
                if existing["origin"] != origin:
                    updates["origin"] = origin

                if updates:
                    set_clause = ", ".join([f"{k} = ${i+2}" for i, k in enumerate(updates.keys())])
                    values = list(updates.values())
                    await connection.execute(
                        f"UPDATE characters SET {set_clause} WHERE rick_id=$1",
                        c["id"], *values
                    )
            else:
                await connection.execute(
                    """
                    INSERT INTO characters (rick_id, name, species, status, origin)
                    VALUES ($1, $2, $3, $4, $5)
                    """,
                    c["id"], c["name"], c["species"], c["status"], origin
                )
@app.get("/")
def get_root():
    POD_NAME = os.getenv("POD_NAME", "OK!")
    return {
        "status": "OK",
        "POD_NAME": POD_NAME,
        "RATE_LIMIT": RATE_LIMIT,
        "RICK_MORTY_API": RICK_MORTY_API
    }
@app.post("/sync")
async def sync_characters():
    try:
        async with asyncpg.create_pool(DATABASE_URL) as pool:
            async with AdvisoryLock(pool, lock_key=ADVISORY_LOCK_KEY, wait_timeout=5.0):
                page = 1
                while True:
                    data = await fetch_characters(page)
                    await save_characters(data["results"])
                    if not data.get("info") or not data["info"].get("next"):
                        break
                    page += 1
                return {"status": "ok"}
    except TimeoutError:
        raise HTTPException(status_code=423, detail="Sync already running on another instance")

@app.get("/characters")
async def get_characters(sort: str = "id"):
    try:
        VALID_SORT_FIELDS = {"id": "rick_id", "name": "name"}
        if sort not in VALID_SORT_FIELDS:
            raise HTTPException(status_code=400, detail="Invalid sort field")
        async with asyncpg.create_pool(DATABASE_URL) as pool:
            async with pool.acquire() as connection:
                order_field = VALID_SORT_FIELDS[sort]
                rows = await connection.fetch(f"SELECT rick_id, name, species, status, origin FROM characters ORDER BY {order_field}")
                return [dict(row) for row in rows]
    except Exception as e:
        logger.error(f"Characters error: {e}")
        raise HTTPException(status_code=500, detail="Characters error")

@app.get("/healthcheck")
async def healthcheck():
    checks = {}
    try:
        async with asyncpg.create_pool(DATABASE_URL) as pool:
            async with pool.acquire() as connection:
                await connection.fetchval("SELECT 1")
        checks["database"] = {"ok": True}
    except Exception as e:
        checks["database"] = {"ok": False, "error": str(e)}

    status_code = "ok" if all(v.get("ok") for v in checks.values()) else "degraded"
    return JSONResponse(status_code=200, content={"status": status_code, "checks": checks})

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    try:
        client_ip = request.client.host
        if not check_rate_limit(client_ip, RATE_LIMIT):
            return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Try again later."}
                )
        response = await call_next(request)
        return response
    except Exception as e:
        logger.error(f"Rate limit middleware error: {e}")
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error in rate limit middleware."}
        )
