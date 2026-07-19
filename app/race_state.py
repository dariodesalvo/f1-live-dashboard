"""
`RaceStateService`: compone `OpenF1Client` + cache y arma los datos ya
"masticados" que consumen los templates (leaderboard, info de sesión,
race control, clima, team radio) para una carrera ya corrida.

OpenF1 expone streams completos (todas las posiciones registradas durante
la sesión, no sólo la final), así que buena parte del trabajo acá es
reducir esos streams a "el último registro por piloto".

`RaceCatalog` resuelve qué carreras ofrecer en el selector: la última
corrida y las 10 anteriores, según el calendario de OpenF1.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta, timezone

from app.cache import get_or_fetch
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
from app.openf1 import OpenF1Client

GMT3 = timezone(timedelta(hours=-3))
_WEEKDAYS_ES = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def _latest_by_driver[T](records: list[T], date_field: str = "date") -> dict[int, T]:
    """
    Reduce un stream (lista con `driver_number` y `date`) al último registro
    por piloto. OpenF1 normalmente ya devuelve los streams en orden
    cronológico, pero comparamos fechas explícitamente por las dudas.
    """
    latest: dict[int, T] = {}
    for record in records:
        driver_number = record.driver_number  # type: ignore[attr-defined]
        current = latest.get(driver_number)
        if current is None:
            latest[driver_number] = record
            continue
        record_date = getattr(record, date_field, None)
        current_date = getattr(current, date_field, None)
        if record_date is None or (current_date is not None and record_date < current_date):
            continue
        latest[driver_number] = record
    return latest


def _format_gap(value: float | str | None) -> str:
    """Formatea gap/interval, que puede ser float (segundos), string ("+1 LAP") o None."""
    if value is None:
        return "—"
    if isinstance(value, str):
        return value
    return f"+{value:.3f}"


def _parse_date(value: str | None) -> datetime | None:
    """Parsea fechas ISO 8601 de OpenF1, tolerando None y formatos inválidos."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def format_gmt3(value: str | None) -> str | None:
    """Formatea una fecha ISO de OpenF1 como "vie 04/07 15:00" en GMT-3."""
    parsed = _parse_date(value)
    if parsed is None:
        return None
    local = parsed.astimezone(GMT3)
    return f"{_WEEKDAYS_ES[local.weekday()]} {local:%d/%m %H:%M}"


def format_day_gmt3(value: str | None) -> str | None:
    """Formatea una fecha ISO de OpenF1 como "07/12/2025" (día en GMT-3), para el selector."""
    parsed = _parse_date(value)
    if parsed is None:
        return None
    return f"{parsed.astimezone(GMT3):%d/%m/%Y}"


class RaceCatalog:
    """
    Lista de carreras disponibles para el selector: los Grandes Premios ya
    corridos (session_name == "Race"), del más reciente al más viejo, a
    partir del calendario anual de OpenF1 (cacheado).
    """

    def __init__(self, client: OpenF1Client):
        self._client = client

    async def _calendar(self, year: int) -> list[Session]:
        return await get_or_fetch(
            f"calendar:{year}",
            lambda: self._client.get_sessions_by_year(year),
        )

    async def recent_races(self, limit: int = 11) -> list[Session]:
        """
        Las últimas `limit` carreras ya largadas, más reciente primero.
        Si el año en curso no llega a `limit`, completa con el anterior.
        """
        now = datetime.now(UTC)
        races: list[Session] = []
        for year in (now.year, now.year - 1):
            sessions = await self._calendar(year)
            races.extend(
                s
                for s in sessions
                if s.session_name == "Race"
                and (start := _parse_date(s.date_start))
                and start <= now
            )
            if len(races) >= limit:
                break
        races.sort(key=lambda s: s.date_start or "", reverse=True)
        return races[:limit]


class RaceStateService:
    """Servicio de alto nivel: arma la data lista para renderizar en los templates."""

    def __init__(self, client: OpenF1Client, session_key: str | int):
        self._client = client
        self._session_key = session_key

    # ─── Fetchers cacheados ────────────────────────────────────────────

    async def _fetch_drivers(self) -> dict[int, Driver]:
        drivers = await get_or_fetch(
            f"drivers:{self._session_key}",
            lambda: self._client.get_drivers(self._session_key),
        )
        return {d.driver_number: d for d in drivers}

    async def _fetch_positions(self) -> list[Position]:
        return await get_or_fetch(
            f"positions:{self._session_key}",
            lambda: self._client.get_positions(self._session_key),
        )

    async def _fetch_intervals(self) -> list[Interval]:
        return await get_or_fetch(
            f"intervals:{self._session_key}",
            lambda: self._client.get_intervals(self._session_key),
        )

    async def _fetch_stints(self) -> list[Stint]:
        return await get_or_fetch(
            f"stints:{self._session_key}",
            lambda: self._client.get_stints(self._session_key),
        )

    async def _fetch_laps(self) -> list[Lap]:
        return await get_or_fetch(
            f"laps:{self._session_key}",
            lambda: self._client.get_laps(self._session_key),
        )

    async def _fetch_pits(self) -> list[Pit]:
        return await get_or_fetch(
            f"pits:{self._session_key}",
            lambda: self._client.get_pit_stops(self._session_key),
        )

    async def _fetch_race_control(self) -> list[RaceControlMessage]:
        return await get_or_fetch(
            f"race_control:{self._session_key}",
            lambda: self._client.get_race_control(self._session_key),
        )

    async def _fetch_weather(self) -> list[Weather]:
        return await get_or_fetch(
            f"weather:{self._session_key}",
            lambda: self._client.get_weather(self._session_key),
        )

    async def _fetch_team_radio(self) -> list[TeamRadio]:
        return await get_or_fetch(
            f"team_radio:{self._session_key}",
            lambda: self._client.get_team_radio(self._session_key),
        )

    # ─── API pública ───────────────────────────────────────────────────

    async def get_leaderboard(self) -> list[dict]:
        """
        Arma la tabla de posiciones finales: merge de la última posición e
        interval de cada piloto, con nombre/equipo/color, último stint
        (compuesto + vueltas con esa goma) y cantidad de pits.
        """
        positions, intervals, drivers, stints, laps, pits = await asyncio.gather(
            self._fetch_positions(),
            self._fetch_intervals(),
            self._fetch_drivers(),
            self._fetch_stints(),
            self._fetch_laps(),
            self._fetch_pits(),
        )

        latest_positions = _latest_by_driver(positions)
        latest_intervals = _latest_by_driver(intervals)

        # Stint final = el de mayor stint_number para ese piloto.
        current_stints: dict[int, Stint] = {}
        for stint in stints:
            current = current_stints.get(stint.driver_number)
            if current is None or (stint.stint_number or 0) >= (current.stint_number or 0):
                current_stints[stint.driver_number] = stint

        # Última vuelta conocida por piloto, para estimar la edad de la goma
        # final cuando el stint quedó abierto (lap_end == None).
        last_lap_number: dict[int, int] = {}
        for lap in laps:
            if lap.lap_number is None:
                continue
            if lap.lap_number > last_lap_number.get(lap.driver_number, 0):
                last_lap_number[lap.driver_number] = lap.lap_number

        pit_counts: dict[int, int] = {}
        for pit in pits:
            pit_counts[pit.driver_number] = pit_counts.get(pit.driver_number, 0) + 1

        rows = []
        for driver_number, position in latest_positions.items():
            driver = drivers.get(driver_number)
            interval = latest_intervals.get(driver_number)
            stint = current_stints.get(driver_number)

            tyre_laps = None
            if stint is not None:
                tyre_laps = stint.tyre_age_at_start or 0
                current_lap = last_lap_number.get(driver_number)
                if stint.lap_start is not None and current_lap is not None:
                    tyre_laps += max(0, current_lap - stint.lap_start)

            acronym = (driver.name_acronym if driver else None) or f"#{driver_number}"
            full_name = (driver.full_name if driver else None) or f"Piloto {driver_number}"
            rows.append(
                {
                    "position": position.position,
                    "driver_number": driver_number,
                    "acronym": acronym,
                    "full_name": full_name,
                    "team_name": driver.team_name if driver else None,
                    "team_colour": (driver.team_colour if driver else None) or "808080",
                    "gap_to_leader": _format_gap(interval.gap_to_leader) if interval else "—",
                    "interval": _format_gap(interval.interval) if interval else "—",
                    "compound": stint.compound if stint else None,
                    "tyre_laps": tyre_laps,
                    "pit_count": pit_counts.get(driver_number, 0),
                }
            )

        rows.sort(key=lambda r: (r["position"] is None, r["position"] or 0))
        return rows

    async def get_race_control(self, limit: int = 10) -> list[RaceControlMessage]:
        """Últimos `limit` mensajes de dirección de carrera, más recientes primero."""
        messages = await self._fetch_race_control()
        ordered = sorted(messages, key=lambda m: m.date or "", reverse=True)
        return ordered[:limit]

    async def get_weather(self) -> Weather | None:
        """Último registro de clima disponible, o None si no hay datos."""
        records = await self._fetch_weather()
        if not records:
            return None
        latest = max(records, key=lambda w: w.date or "")
        return latest

    async def get_team_radio(self, limit: int = 5) -> list[dict]:
        """Últimos `limit` audios de radio, con el nombre del piloto resuelto."""
        radios, drivers = await asyncio.gather(self._fetch_team_radio(), self._fetch_drivers())
        ordered = sorted(radios, key=lambda r: r.date or "", reverse=True)[:limit]
        result = []
        for radio in ordered:
            driver = drivers.get(radio.driver_number)
            acronym = (driver.name_acronym if driver else None) or f"#{radio.driver_number}"
            full_name = (driver.full_name if driver else None) or f"Piloto {radio.driver_number}"
            result.append(
                {
                    "date": radio.date,
                    "driver_number": radio.driver_number,
                    "acronym": acronym,
                    "full_name": full_name,
                    "recording_url": radio.recording_url,
                }
            )
        return result
