"""
Tests para `GET /partials/dashboard`: un solo request del browser trae
selector + todos los paneles, respeta el `session_key` elegido, cae a la
última carrera ante keys inválidas, maneja errores de OpenF1 sin 500 y
el cache evita repetir consultas a OpenF1.
"""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app import cache
from app.config import settings
from app.main import app

BASE_URL = settings.openf1_base_url

NOW = datetime.now(UTC)
LATEST_KEY = 9839
PREVIOUS_KEY = 9700


@pytest.fixture(autouse=True)
def _clear_cache():
    """Cada test arranca con el cache vacío para no pisarse con otros tests."""
    cache.clear()
    yield
    cache.clear()


def _race_json(key: int, circuit: str, days_ago: int) -> dict:
    start = NOW - timedelta(days=days_ago)
    return {
        "session_key": key,
        "session_name": "Race",
        "session_type": "Race",
        "circuit_short_name": circuit,
        "country_name": "UAE",
        "date_start": start.isoformat(),
        "date_end": (start + timedelta(hours=2)).isoformat(),
        "year": start.year,
    }


def _mock_all_endpoints() -> dict[str, respx.Route]:
    """Registra respuestas OK para todos los endpoints de OpenF1 usados por la app."""
    routes = {}
    routes["calendar"] = respx.get(f"{BASE_URL}/sessions", params={"year": NOW.year}).mock(
        return_value=httpx.Response(
            200,
            json=[
                _race_json(PREVIOUS_KEY, "Interlagos", 14),
                _race_json(LATEST_KEY, "Yas Marina", 7),
            ],
        )
    )
    routes["calendar_prev"] = respx.get(
        f"{BASE_URL}/sessions", params={"year": NOW.year - 1}
    ).mock(return_value=httpx.Response(200, json=[]))
    routes["drivers"] = respx.get(f"{BASE_URL}/drivers").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "driver_number": 1,
                    "full_name": "Max Verstappen",
                    "name_acronym": "VER",
                    "team_name": "Red Bull",
                    "team_colour": "3671C6",
                }
            ],
        )
    )
    routes["position"] = respx.get(f"{BASE_URL}/position").mock(
        return_value=httpx.Response(
            200, json=[{"date": "2025-12-07T13:30:00Z", "driver_number": 1, "position": 1}]
        )
    )
    routes["intervals"] = respx.get(f"{BASE_URL}/intervals").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "date": "2025-12-07T13:30:00Z",
                    "driver_number": 1,
                    "gap_to_leader": None,
                    "interval": None,
                }
            ],
        )
    )
    routes["stints"] = respx.get(f"{BASE_URL}/stints").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "driver_number": 1,
                    "stint_number": 1,
                    "compound": "SOFT",
                    "lap_start": 1,
                    "lap_end": None,
                    "tyre_age_at_start": 0,
                }
            ],
        )
    )
    routes["laps"] = respx.get(f"{BASE_URL}/laps").mock(
        return_value=httpx.Response(200, json=[{"driver_number": 1, "lap_number": 5}])
    )
    routes["pit"] = respx.get(f"{BASE_URL}/pit").mock(return_value=httpx.Response(200, json=[]))
    routes["race_control"] = respx.get(f"{BASE_URL}/race_control").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "date": "2025-12-07T13:10:00Z",
                    "category": "Flag",
                    "flag": "GREEN",
                    "message": "Green flag",
                }
            ],
        )
    )
    routes["weather"] = respx.get(f"{BASE_URL}/weather").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "date": "2025-12-07T13:30:00Z",
                    "air_temperature": 28.5,
                    "track_temperature": 35.0,
                    "humidity": 40.0,
                    "rainfall": 0,
                    "wind_speed": 3.2,
                }
            ],
        )
    )
    routes["team_radio"] = respx.get(f"{BASE_URL}/team_radio").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "date": "2025-12-07T13:20:00Z",
                    "driver_number": 1,
                    "recording_url": "https://example.com/radio.mp3",
                }
            ],
        )
    )
    return routes


@respx.mock
def test_dashboard_muestra_la_ultima_carrera_por_defecto():
    routes = _mock_all_endpoints()
    with TestClient(app) as client:
        r = client.get("/partials/dashboard")
    assert r.status_code == 200
    # Selector con las dos carreras, la más reciente seleccionada.
    assert "Yas Marina" in r.text
    assert "Interlagos" in r.text
    assert f'value="{LATEST_KEY}" selected' in r.text
    # Todos los paneles en la misma respuesta.
    assert "VER" in r.text
    assert "SOFT" in r.text
    assert "Green flag" in r.text
    assert "28.5" in r.text
    assert "radio.mp3" in r.text
    # Los datos se pidieron para la última carrera.
    assert routes["position"].calls[0].request.url.params["session_key"] == str(LATEST_KEY)


@respx.mock
def test_dashboard_respeta_el_session_key_del_selector():
    routes = _mock_all_endpoints()
    with TestClient(app) as client:
        r = client.get(f"/partials/dashboard?session_key={PREVIOUS_KEY}")
    assert r.status_code == 200
    assert f'value="{PREVIOUS_KEY}" selected' in r.text
    assert routes["position"].calls[0].request.url.params["session_key"] == str(PREVIOUS_KEY)


@respx.mock
def test_dashboard_con_session_key_desconocido_cae_a_la_ultima_carrera():
    routes = _mock_all_endpoints()
    with TestClient(app) as client:
        r = client.get("/partials/dashboard?session_key=12345")
    assert r.status_code == 200
    assert f'value="{LATEST_KEY}" selected' in r.text
    assert routes["position"].calls[0].request.url.params["session_key"] == str(LATEST_KEY)


@respx.mock
def test_dashboard_error_de_calendario_no_rompe():
    """Si no se puede ni listar las carreras, el partial devuelve 200 con mensaje (no 500)."""
    respx.get(f"{BASE_URL}/sessions").mock(side_effect=httpx.ConnectError("connection refused"))
    with TestClient(app) as client:
        r = client.get("/partials/dashboard")
    assert r.status_code == 200
    assert "No se pudo obtener" in r.text


@respx.mock
def test_dashboard_error_de_datos_mantiene_el_selector():
    """Si falla un endpoint de datos, se muestra el error pero el selector sigue usable."""
    routes = _mock_all_endpoints()
    routes["position"].mock(side_effect=httpx.ConnectError("connection refused"))
    with TestClient(app) as client:
        r = client.get("/partials/dashboard")
    assert r.status_code == 200
    assert "No se pudo obtener" in r.text
    assert "Yas Marina" in r.text  # el selector sigue ahí


@respx.mock
def test_cache_evita_pegarle_dos_veces_seguidas_a_openf1():
    routes = _mock_all_endpoints()

    with TestClient(app) as client:
        r1 = client.get("/partials/dashboard")
        r2 = client.get("/partials/dashboard")

    assert r1.status_code == 200
    assert r2.status_code == 200
    # Datos históricos: la segunda carga sale entera del cache.
    assert routes["calendar"].call_count == 1
    assert routes["drivers"].call_count == 1
    assert routes["position"].call_count == 1
