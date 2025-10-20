import logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from app.database.pg import init_postgres, close_postgres
# from router.product_router import product_router
from app.router.rnm_router import rnm_router
from app.cache.cache import check_rate_limit
from app.config import POD_NAME, RATE_LIMIT, RICK_MORTY_API
from app.logger import logger
import uvicorn

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_postgres()
    yield
    await close_postgres()

app: FastAPI = FastAPI(lifespan=lifespan, title="Async FastAPI PostgreSQL Inventory Manager")
# app.include_router(product_router)
app.include_router(rnm_router)



@app.get("/")
def get_root():
    return {
        "status": "OK",
        "POD_NAME": POD_NAME,
        "RATE_LIMIT": RATE_LIMIT,
        "RICK_MORTY_API": RICK_MORTY_API
    }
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

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)