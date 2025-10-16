# import asyncio

# sync_lock = asyncio.Lock()

# async def acquire_lock():
#     if sync_lock.locked():
#         raise RuntimeError("Sync is already running")
#     await sync_lock.acquire()

# def release_lock():
#     if sync_lock.locked():
#         sync_lock.release()
# advisory_lock.py
import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)

class AdvisoryLock:
    """
    Advisory lock через Postgres pg_try_advisory_lock / pg_advisory_unlock.

    Принцип:
    - acquire() берёт отдельное соединение из пула и пытается взять лок.
    - пока лок удерживается, нужно держать это соединение — unlock должен выполняться
      на том же соединении или через pg_advisory_unlock с тем же ключом.
    - release() освобождает лок и возвращает соединение в пул.
    """

    def __init__(self, pool, lock_key: int = 1, wait_timeout: float = 10.0, backoff: float = 0.5):
        """
        :param pool: asyncpg pool
        :param lock_key: числовой ключ локa (bigint). Используй проект-уникальные значения.
        :param wait_timeout: сколько секунд ждать, если лок занят
        :param backoff: интервал между попытками (сек)
        """
        self.pool = pool
        self.lock_key = int(lock_key)
        self.wait_timeout = float(wait_timeout)
        self.backoff = float(backoff)
        self._conn = None
        self._locked = False

    async def acquire(self) -> bool:
        """
        Пытаемся получить лок, ожидая не дольше wait_timeout.
        Возвращает True если получили, False если таймаут.
        """
        if self._locked:
            return True

        # получаем отдельное соединение — оно будет держать лок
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

                # не получили — проверяем таймаут
                if asyncio.get_event_loop().time() >= deadline:
                    logger.debug("AdvisoryLock: timeout while waiting for lock %s", self.lock_key)
                    # вернём соединение в пул — мы не держим лок
                    await self.pool.release(self._conn)
                    self._conn = None
                    return False

                await asyncio.sleep(self.backoff)
        except Exception:
            # в случае исключения — аккуратно освобождаем соединение
            if self._conn:
                try:
                    await self.pool.release(self._conn)
                except Exception:
                    pass
                self._conn = None
            raise

    async def release(self) -> None:
        """
        Освобождаем лок и возвращаем соединение в пул.
        """
        if not self._locked or self._conn is None:
            return

        try:
            # Попытка безопасно разлочить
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
