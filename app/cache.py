"""
Cache en memoria sobre `cachetools.TTLCache`.

Todos los datos que consume el dashboard son de carreras ya corridas, por lo
que son inmutables: un solo cache con TTL largo (`settings.cache_ttl`)
alcanza. Cambiar de carrera en el selector y volver a una ya vista no
vuelve a consultar OpenF1 hasta que expire el TTL.

`get_or_fetch` es la función de entrada: dado un `key`, devuelve el valor
cacheado si todavía es válido, o lo obtiene ejecutando la corrutina `fetch`
y lo guarda. Se usa un lock por key para que, si dos requests pisan un
cache-miss al mismo tiempo, no se dispare la misma consulta a OpenF1 dos
veces en paralelo.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from cachetools import TTLCache

from app.config import settings

_cache: TTLCache = TTLCache(maxsize=256, ttl=settings.cache_ttl)

_locks: dict[str, asyncio.Lock] = {}


def _lock_for(key: str) -> asyncio.Lock:
    lock = _locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _locks[key] = lock
    return lock


async def get_or_fetch[T](key: str, fetch: Callable[[], Awaitable[T]]) -> T:
    """Devuelve `cache[key]` si es válido, si no llama a `fetch()` y cachea el resultado."""
    if key in _cache:
        return _cache[key]

    async with _lock_for(key):
        if key in _cache:  # otro request pudo haber llenado el cache mientras esperábamos
            return _cache[key]
        value = await fetch()
        _cache[key] = value
        return value


def clear() -> None:
    """Vacía el cache. Pensado para tests."""
    _cache.clear()
    _locks.clear()
