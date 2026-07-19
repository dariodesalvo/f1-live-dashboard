import httpx
import respx
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def test_healthz():
    with TestClient(app) as client:
        r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_headers_de_seguridad_presentes():
    with TestClient(app) as client:
        r = client.get("/healthz")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "max-age" in r.headers["strict-transport-security"]


def test_index_renderiza_dashboard():
    """El shell es estático: no le pega a OpenF1, el contenido carga vía HTMX."""
    with TestClient(app) as client:
        r = client.get("/")
    assert r.status_code == 200
    assert "F1 Dashboard" in r.text
    assert 'hx-get="/partials/dashboard"' in r.text


@respx.mock
def test_ping_openf1_ok():
    session = {"session_key": 9839, "session_name": "Race", "location": "Yas Island"}
    route = respx.get(f"{settings.openf1_base_url}/sessions").mock(
        return_value=httpx.Response(200, json=[session])
    )
    with TestClient(app) as client:
        r = client.get("/api/ping-openf1")
    assert route.called
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["results_count"] == 1
    assert body["first_result"] == session


@respx.mock
def test_ping_openf1_responde_502_si_openf1_falla():
    respx.get(f"{settings.openf1_base_url}/sessions").mock(
        side_effect=httpx.ConnectError("connection refused")
    )
    with TestClient(app) as client:
        r = client.get("/api/ping-openf1")
    assert r.status_code == 502
