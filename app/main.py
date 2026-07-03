from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import settings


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


app = FastAPI(title="F1 Live Dashboard", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Dashboard principal."""
    return templates.TemplateResponse(
        request,
        "base.html",
        {
            "session_key": settings.session_key_param,
            "dev_mode": settings.use_dev_session,
        },
    )


@app.get("/healthz")
async def healthz():
    """Healthcheck para Docker/uptime monitors."""
    return {"status": "ok"}


@app.get("/api/ping-openf1")
async def ping_openf1(request: Request):
    """Smoke test: consulta OpenF1 con el session_key configurado y devuelve metadata."""
    client: httpx.AsyncClient = request.app.state.http_client
    try:
        r = await client.get("/sessions", params={"session_key": settings.session_key_param})
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"OpenF1 error: {e}") from e

    data = r.json()
    return {
        "ok": True,
        "session_key_used": settings.session_key_param,
        "results_count": len(data),
        "first_result": data[0] if data else None,
    }
