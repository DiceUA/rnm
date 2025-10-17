import logging
import asyncpg
from fastapi import HTTPException,APIRouter, Depends
from fastapi import HTTPException, Depends
from fastapi.responses import JSONResponse
from app.cache.lock import AdvisoryLock
from app.database.pg import get_postgres
from app.helper.characters import fetch_characters, save_characters
from app.config import ADVISORY_LOCK_KEY
from app.logger import logger

rnm_router = APIRouter()

@rnm_router.post("/sync")
async def sync_characters(db_pool: asyncpg.Pool = Depends(get_postgres)):
    try:
        async with AdvisoryLock(db_pool, lock_key=ADVISORY_LOCK_KEY, wait_timeout=5.0):
            page = 1
            while True:
                logger.debug(f"Working on page: {page}")
                data = await fetch_characters(page)
                # print(f"Using save_characters: {save_characters}, type: {type(save_characters)}")
                await save_characters(data["results"], db_pool)
                if not data.get("info") or not data["info"].get("next"):
                    break
                page += 1
            return {"status": "ok"}
    except TimeoutError:
        raise HTTPException(status_code=423, detail="Sync already running on another instance")


@rnm_router.get("/characters")
async def get_characters(sort: str = "id", db_pool: asyncpg.Pool = Depends(get_postgres)):
    try:
        VALID_SORT_FIELDS = {"id": "rick_id", "name": "name"}
        if sort not in VALID_SORT_FIELDS:
            raise HTTPException(status_code=400, detail="Invalid sort field")
        
        async with db_pool.acquire() as connection:
            order_field = VALID_SORT_FIELDS[sort]
            rows = await connection.fetch(f"SELECT rick_id, name, species, status, origin FROM characters ORDER BY {order_field}")
            return [dict(row) for row in rows]
    except Exception as e:
        logger.error(f"Characters error: {e}")
        raise HTTPException(status_code=500, detail="Characters error")

@rnm_router.get("/healthcheck")
async def healthcheck(db_pool: asyncpg.Pool = Depends(get_postgres)):
    checks = {}
    try:
        async with db_pool.acquire() as connection:
            await connection.fetchval("SELECT 1")
        checks["database"] = {"ok": True}
    except Exception as e:
        checks["database"] = {"ok": False, "error": str(e)}

    status_code = "ok" if all(v.get("ok") for v in checks.values()) else "degraded"
    return JSONResponse(status_code=200, content={"status": status_code, "checks": checks})

