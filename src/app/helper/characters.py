import asyncio
import httpx
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from app.config import RICK_MORTY_API
from app.logger import logger

async def fetch_characters(page=1):
    params = {"species": "Human", "status": "Alive", "page": page}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(RICK_MORTY_API, params=params)
        if resp.status_code == 429:
            await asyncio.sleep(1)  # rate limit retry
            return await fetch_characters(page)
        if resp.status_code >= 500:
            return JSONResponse(
                status_code=500,
                content={"detail": "External Server Error {resp.status_code}."}
            )
        resp.raise_for_status()
        return resp.json()

async def save_characters(characters, db_pool):
    try:
        async with db_pool.acquire() as connection:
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
    except Exception as e:
        logger.error(f"Error during character creation: {e}")
        raise HTTPException(
            status_code=500, detail="Internal server error during character save"
        )