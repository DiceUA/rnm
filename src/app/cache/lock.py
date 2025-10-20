import asyncio
from app.logger import logger
from typing import Optional

class AdvisoryLock:
    def __init__(self, pool, lock_key: int = 1, wait_timeout: float = 10.0, backoff: float = 0.5):
        """
        :param pool: asyncpg pool
        :param lock_key: 
        :param wait_timeout: how much to wait s
        :param backoff: retry int
        """
        self.pool = pool
        self.lock_key = int(lock_key)
        self.wait_timeout = float(wait_timeout)
        self.backoff = float(backoff)
        self._conn = None
        self._locked = False

    async def acquire(self) -> bool:
        if self._locked:
            return True

        self._conn = await self.pool.acquire()
        deadline = asyncio.get_event_loop().time() + self.wait_timeout

        try:
            while True:
                try:
                    got = await self._conn.fetchval("SELECT pg_try_advisory_lock($1)", self.lock_key)
                except Exception as e:
                    logger.exception("AdvisoryLock: error while trying to fetch pg_try_advisory_lock: %s", e)
                    # если transient — попробуем ещё раз (можно настроить)
                    got = False

                if got:
                    self._locked = True
                    logger.debug("AdvisoryLock: acquired lock %s", self.lock_key)
                    return True

                if asyncio.get_event_loop().time() >= deadline:
                    logger.debug("AdvisoryLock: timeout while waiting for lock %s", self.lock_key)
                    await self.pool.release(self._conn)
                    self._conn = None
                    return False

                await asyncio.sleep(self.backoff)
        except Exception:
            if self._conn:
                try:
                    await self.pool.release(self._conn)
                except Exception:
                    pass
                self._conn = None
            raise

    async def release(self) -> None:
        
        if not self._locked or self._conn is None:
            return

        try:
            await self._conn.execute("SELECT pg_advisory_unlock($1)", self.lock_key)
            logger.debug("AdvisoryLock: released lock %s", self.lock_key)
        except Exception as e:
            logger.exception("AdvisoryLock: error while releasing lock: %s", e)
        finally:
            try:
                await self.pool.release(self._conn)
            except Exception:
                logger.exception("AdvisoryLock: error while releasing connection to pool")
            finally:
                self._conn = None
                self._locked = False

    async def __aenter__(self):
        ok = await self.acquire()
        if not ok:
            raise TimeoutError(f"Could not acquire advisory lock {self.lock_key} within {self.wait_timeout}s")
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.release()
