import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.openf1 import OpenF1Client, OpenF1Error
from app.race_state import RaceCatalog, RaceStateService, format_day_gmt3, format_gmt3

RACE_SELECTOR_SIZE = 11  # la última carrera + las 10 anteriores


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Cliente HTTP compartido por toda la app, para reutilizar el connection pool."""
    app.state.http_client = httpx.AsyncClient(
        base_url=settings.openf1_base_url,
        timeout=httpx.Timeout(10.0, connect=5.0),
        headers={"User-Agent": "f1-live-dashboard/0.1 (boot.dev personal project)"},
    )
    yield
    await app.state.http_client.aclose()


app = FastAPI(title="F1 Dashboard", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """
    Headers de defensa en profundidad (OWASP A05). No reemplazan los que
    debería agregar el proxy inverso en producción (HSTS real requiere TLS
    terminado ahí), pero no está de más tenerlos también acá.
    """
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return response


def get_openf1_client(request: Request) -> OpenF1Client:
    """Cliente OpenF1 por request, reusando el httpx.AsyncClient compartido."""
    return OpenF1Client(request.app.state.http_client)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Shell estático del dashboard. El contenido se carga vía HTMX (un solo request)."""
    return templates.TemplateResponse(request, "base.html", {})


@app.get("/partials/dashboard", response_class=HTMLResponse)
async def partial_dashboard(request: Request, session_key: int | None = None):
    """
    Dashboard completo de una carrera: selector + posiciones + dirección de
    carrera + clima + team radio, en un solo request. Sin `session_key` (o con
    uno que no esté en el selector) muestra la última carrera corrida.
    """
    client = get_openf1_client(request)

    try:
        races = await RaceCatalog(client).recent_races(limit=RACE_SELECTOR_SIZE)
    except OpenF1Error as e:
        return templates.TemplateResponse(
            request, "partials/dashboard.html", {"races": [], "error": str(e)}
        )

    race_options = [
        {
            "session_key": race.session_key,
            "label": f"{race.circuit_short_name}, {race.country_name}"
            f" — {format_day_gmt3(race.date_start) or '¿?'}",
        }
        for race in races
    ]
    selected = next((r for r in races if r.session_key == session_key), None)
    if selected is None:
        selected = races[0] if races else None

    context: dict = {
        "races": race_options,
        "selected_key": selected.session_key if selected else None,
        "session": selected,
        "start_gmt3": format_gmt3(selected.date_start) if selected else None,
        "error": None,
        "rows": [],
        "messages": [],
        "weather": None,
        "radios": [],
    }

    if selected is not None:
        service = RaceStateService(client, selected.session_key)
        try:
            rows, messages, weather, radios = await asyncio.gather(
                service.get_leaderboard(),
                service.get_race_control(limit=10),
                service.get_weather(),
                service.get_team_radio(limit=5),
            )
            context.update(
                {"rows": rows, "messages": messages, "weather": weather, "radios": radios}
            )
        except OpenF1Error as e:
            context["error"] = str(e)

    return templates.TemplateResponse(request, "partials/dashboard.html", context)


@app.get("/healthz")
async def healthz():
    """Healthcheck para Docker/uptime monitors."""
    return {"status": "ok"}


@app.get("/api/ping-openf1")
async def ping_openf1(request: Request):
    """Smoke test: consulta OpenF1 con session_key=latest y devuelve metadata."""
    client: httpx.AsyncClient = request.app.state.http_client
    try:
        r = await client.get("/sessions", params={"session_key": "latest"})
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"OpenF1 error: {e}") from e

    data = r.json()
    return {
        "ok": True,
        "session_key_used": "latest",
        "results_count": len(data),
        "first_result": data[0] if data else None,
    }
