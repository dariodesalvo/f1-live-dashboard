"""
Tests unitarios de `RaceStateService` y `RaceCatalog`: merge del leaderboard,
reducción de streams a "último registro por piloto", listado de carreras
recientes para el selector, formateo de fechas y retry ante 429 de OpenF1.
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from app import cache
from app.config import settings
from app.models import Position
from app.openf1 import OpenF1Client, OpenF1Error
from app.race_state import (
    RaceCatalog,
    RaceStateService,
    _latest_by_driver,
    format_day_gmt3,
    format_gmt3,
)

BASE_URL = settings.openf1_base_url

SESSION_KEY = 9839


@pytest.fixture(autouse=True)
def _clear_cache():
    """Cada test arranca con el cache vacío para no pisarse con otros tests."""
    cache.clear()
    yield
    cache.clear()


def _client() -> OpenF1Client:
    return OpenF1Client(httpx.AsyncClient(base_url=BASE_URL))


def _service() -> RaceStateService:
    return RaceStateService(_client(), SESSION_KEY)


def test_latest_by_driver_toma_el_registro_mas_reciente_por_fecha():
    records = [
        Position(date="2025-01-01T10:00:00Z", driver_number=1, position=3),
        Position(date="2025-01-01T10:05:00Z", driver_number=1, position=1),
        Position(date="2025-01-01T09:00:00Z", driver_number=1, position=5),
        Position(date="2025-01-01T09:30:00Z", driver_number=44, position=2),
    ]
    latest = _latest_by_driver(records)
    assert latest[1].position == 1
    assert latest[44].position == 2


@respx.mock
async def test_leaderboard_hace_merge_de_todas_las_fuentes():
    respx.get(f"{BASE_URL}/position").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"date": "2025-01-01T10:00:00Z", "driver_number": 1, "position": 2},
                {"date": "2025-01-01T10:05:00Z", "driver_number": 1, "position": 1},
                {"date": "2025-01-01T10:00:00Z", "driver_number": 44, "position": 1},
                {"date": "2025-01-01T10:05:00Z", "driver_number": 44, "position": 2},
            ],
        )
    )
    respx.get(f"{BASE_URL}/intervals").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "date": "2025-01-01T10:05:00Z",
                    "driver_number": 1,
                    "gap_to_leader": None,
                    "interval": None,
                },
                {
                    "date": "2025-01-01T10:05:00Z",
                    "driver_number": 44,
                    "gap_to_leader": 1.234,
                    "interval": 1.234,
                },
            ],
        )
    )
    respx.get(f"{BASE_URL}/drivers").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "driver_number": 1,
                    "full_name": "Max Verstappen",
                    "name_acronym": "VER",
                    "team_name": "Red Bull",
                    "team_colour": "3671C6",
                },
                {
                    "driver_number": 44,
                    "full_name": "Lewis Hamilton",
                    "name_acronym": "HAM",
                    "team_name": "Mercedes",
                    "team_colour": "27F4D2",
                },
            ],
        )
    )
    respx.get(f"{BASE_URL}/stints").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "driver_number": 1,
                    "stint_number": 1,
                    "compound": "MEDIUM",
                    "lap_start": 1,
                    "lap_end": None,
                    "tyre_age_at_start": 0,
                },
                {
                    "driver_number": 44,
                    "stint_number": 1,
                    "compound": "SOFT",
                    "lap_start": 1,
                    "lap_end": None,
                    "tyre_age_at_start": 0,
                },
            ],
        )
    )
    respx.get(f"{BASE_URL}/laps").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"driver_number": 1, "lap_number": 10},
                {"driver_number": 44, "lap_number": 10},
            ],
        )
    )
    respx.get(f"{BASE_URL}/pit").mock(
        return_value=httpx.Response(
            200, json=[{"driver_number": 44, "pit_duration": 2.5, "lap_number": 5}]
        )
    )

    rows = await _service().get_leaderboard()

    assert [r["driver_number"] for r in rows] == [1, 44]  # ordenado por posición
    verstappen, hamilton = rows

    assert verstappen["position"] == 1
    assert verstappen["acronym"] == "VER"
    assert verstappen["gap_to_leader"] == "—"  # líder: sin gap
    assert verstappen["tyre_laps"] == 9  # tyre_age_at_start=0 + (lap 10 - lap_start 1)
    assert verstappen["pit_count"] == 0

    assert hamilton["position"] == 2
    assert hamilton["gap_to_leader"] == "+1.234"
    assert hamilton["compound"] == "SOFT"
    assert hamilton["pit_count"] == 1


# ─── format_gmt3 / format_day_gmt3 ───────────────────────────────────────


def test_format_gmt3_convierte_a_gmt_menos_3():
    # 2026-07-05 13:00 UTC = 10:00 GMT-3; el 5 de julio de 2026 es domingo.
    assert format_gmt3("2026-07-05T13:00:00+00:00") == "dom 05/07 10:00"


def test_format_gmt3_tolera_none_e_invalidos():
    assert format_gmt3(None) is None
    assert format_gmt3("no es una fecha") is None


def test_format_day_gmt3_devuelve_dia_con_anio():
    # 2026-01-01 01:00 UTC todavía es 31/12/2025 en GMT-3.
    assert format_day_gmt3("2026-01-01T01:00:00+00:00") == "31/12/2025"
    assert format_day_gmt3(None) is None


# ─── RaceCatalog ─────────────────────────────────────────────────────────


def _race_json(key: int, start: datetime, name: str = "Race") -> dict:
    return {
        "session_key": key,
        "session_name": name,
        "session_type": "Race" if name in ("Race", "Sprint") else name,
        "circuit_short_name": f"Circuito {key}",
        "country_name": "País",
        "date_start": start.isoformat(),
        "date_end": (start + timedelta(hours=2)).isoformat(),
        "year": start.year,
    }


def _catalog() -> RaceCatalog:
    return RaceCatalog(_client())


@respx.mock
async def test_recent_races_filtra_solo_carreras_ya_corridas_y_ordena_desc():
    now = datetime.now(UTC)
    respx.get(f"{BASE_URL}/sessions", params={"year": now.year}).mock(
        return_value=httpx.Response(
            200,
            json=[
                _race_json(1, now - timedelta(days=30)),
                _race_json(2, now - timedelta(days=2), name="Qualifying"),  # no es carrera
                _race_json(3, now - timedelta(days=2), name="Sprint"),  # sprint: fuera
                _race_json(4, now - timedelta(days=1)),
                _race_json(5, now + timedelta(days=10)),  # futura: fuera
            ],
        )
    )
    respx.get(f"{BASE_URL}/sessions", params={"year": now.year - 1}).mock(
        return_value=httpx.Response(200, json=[])
    )

    races = await _catalog().recent_races(limit=11)

    assert [r.session_key for r in races] == [4, 1]  # más reciente primero


@respx.mock
async def test_recent_races_completa_con_el_anio_anterior_y_respeta_el_limite():
    now = datetime.now(UTC)
    respx.get(f"{BASE_URL}/sessions", params={"year": now.year}).mock(
        return_value=httpx.Response(
            200,
            json=[_race_json(100 + i, now - timedelta(days=7 * (i + 1))) for i in range(2)],
        )
    )
    respx.get(f"{BASE_URL}/sessions", params={"year": now.year - 1}).mock(
        return_value=httpx.Response(
            200,
            json=[
                _race_json(200 + i, now - timedelta(days=100 + 7 * (i + 1))) for i in range(15)
            ],
        )
    )

    races = await _catalog().recent_races(limit=11)

    assert len(races) == 11
    # Primero las del año en curso, después las más recientes del anterior.
    assert [r.session_key for r in races[:2]] == [100, 101]
    assert races[2].session_key == 200


@respx.mock
async def test_recent_races_no_consulta_el_anio_anterior_si_no_hace_falta():
    now = datetime.now(UTC)
    respx.get(f"{BASE_URL}/sessions", params={"year": now.year}).mock(
        return_value=httpx.Response(
            200,
            json=[_race_json(100 + i, now - timedelta(days=7 * (i + 1))) for i in range(12)],
        )
    )
    previous_year = respx.get(f"{BASE_URL}/sessions", params={"year": now.year - 1}).mock(
        return_value=httpx.Response(200, json=[])
    )

    races = await _catalog().recent_races(limit=11)

    assert len(races) == 11
    assert previous_year.call_count == 0


# ─── Retry ante 429 de OpenF1 ────────────────────────────────────────────


@respx.mock
async def test_cliente_reintenta_ante_429_y_termina_ok():
    route = respx.get(f"{BASE_URL}/drivers")
    route.side_effect = [
        httpx.Response(429, headers={"Retry-After": "0"}),
        httpx.Response(200, json=[{"driver_number": 1, "name_acronym": "VER"}]),
    ]

    drivers = await _client().get_drivers(SESSION_KEY)

    assert route.call_count == 2
    assert drivers[0].name_acronym == "VER"


@respx.mock
async def test_cliente_agota_reintentos_ante_429_persistente():
    route = respx.get(f"{BASE_URL}/drivers").mock(
        return_value=httpx.Response(429, headers={"Retry-After": "0"})
    )

    with pytest.raises(OpenF1Error):
        await _client().get_drivers(SESSION_KEY)

    assert route.call_count == 4  # intento original + 3 reintentos
