"""
Cliente tipado para la API pública de OpenF1 (https://api.openf1.org/v1).

Recibe el `httpx.AsyncClient` compartido de la app (creado en el lifespan
de `app.main`, con base_url ya seteada) y expone un método async por
endpoint, cada uno devolviendo una lista de modelos Pydantic.

OpenF1 aplica rate limiting a los requests sin cuenta, y cargar una carrera
implica pegarle a ~10 endpoints: para no comernos un 429 Too Many Requests,
un semáforo global limita la concurrencia contra la API y, si aun así llega
un 429, se reintenta con backoff exponencial (respetando `Retry-After`).
"""

from __future__ import annotations

import asyncio

import httpx

from app.models import (
    Driver,
    Interval,
    Lap,
    Pit,
    Position,
    RaceControlMessage,
    Session,
    Stint,
    TeamRadio,
    Weather,
)


class OpenF1Error(Exception):
    """Error al consultar la API de OpenF1 (red, timeout, status >= 400, etc.)."""


# Máximo de requests simultáneos contra OpenF1, compartido por toda la app.
MAX_CONCURRENT_REQUESTS = 3
# Reintentos ante 429, con backoff exponencial: 1s, 2s, 4s.
MAX_RETRIES_429 = 3
BACKOFF_BASE_SECONDS = 1.0

_semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    """Cuánto esperar antes de reintentar: Retry-After si viene, si no backoff exponencial."""
    retry_after = response.headers.get("Retry-After")
    if retry_after is not None:
        try:
            return max(float(retry_after), 0.0)
        except ValueError:
            pass
    return BACKOFF_BASE_SECONDS * (2**attempt)


class OpenF1Client:
    """Wrapper fino sobre httpx para consultar OpenF1 con modelos tipados."""

    def __init__(self, http_client: httpx.AsyncClient):
        self._client = http_client

    async def _get(self, path: str, params: dict | None = None) -> list[dict]:
        """GET genérico contra OpenF1. Propaga OpenF1Error ante cualquier falla."""
        try:
            for attempt in range(MAX_RETRIES_429 + 1):
                async with _semaphore:
                    response = await self._client.get(path, params=params or {})
                if response.status_code == 429 and attempt < MAX_RETRIES_429:
                    await asyncio.sleep(_retry_delay(response, attempt))
                    continue
                response.raise_for_status()
                break
        except httpx.HTTPError as e:
            raise OpenF1Error(f"Error consultando OpenF1 en {path}: {e}") from e
        return response.json()

    async def get_sessions_by_year(self, year: int) -> list[Session]:
        data = await self._get("/sessions", {"year": year})
        return [Session.model_validate(item) for item in data]

    async def get_drivers(self, session_key: str | int) -> list[Driver]:
        data = await self._get("/drivers", {"session_key": session_key})
        return [Driver.model_validate(item) for item in data]

    async def get_positions(self, session_key: str | int) -> list[Position]:
        data = await self._get("/position", {"session_key": session_key})
        return [Position.model_validate(item) for item in data]

    async def get_intervals(self, session_key: str | int) -> list[Interval]:
        data = await self._get("/intervals", {"session_key": session_key})
        return [Interval.model_validate(item) for item in data]

    async def get_laps(self, session_key: str | int) -> list[Lap]:
        data = await self._get("/laps", {"session_key": session_key})
        return [Lap.model_validate(item) for item in data]

    async def get_stints(self, session_key: str | int) -> list[Stint]:
        data = await self._get("/stints", {"session_key": session_key})
        return [Stint.model_validate(item) for item in data]

    async def get_pit_stops(self, session_key: str | int) -> list[Pit]:
        data = await self._get("/pit", {"session_key": session_key})
        return [Pit.model_validate(item) for item in data]

    async def get_race_control(self, session_key: str | int) -> list[RaceControlMessage]:
        data = await self._get("/race_control", {"session_key": session_key})
        return [RaceControlMessage.model_validate(item) for item in data]

    async def get_weather(self, session_key: str | int) -> list[Weather]:
        data = await self._get("/weather", {"session_key": session_key})
        return [Weather.model_validate(item) for item in data]

    async def get_team_radio(self, session_key: str | int) -> list[TeamRadio]:
        data = await self._get("/team_radio", {"session_key": session_key})
        return [TeamRadio.model_validate(item) for item in data]
