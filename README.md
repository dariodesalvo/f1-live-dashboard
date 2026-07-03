# F1 Live Dashboard

Dashboard live de F1 — server-rendered con FastAPI + HTMX, datos vía [OpenF1](https://openf1.org).

Proyecto personal para Boot.dev. MVP, no producto final.

## Stack

- **Backend**: FastAPI + httpx async + Jinja2
- **Cache**: cachetools (TTLCache en memoria)
- **Frontend**: HTMX + Pico CSS (cero build step)
- **Tests**: pytest + respx
- **Gestor**: uv

## Setup

```bash
# Instalar deps (incluye dev)
uv sync

# Configurar env vars
cp .env.example .env

# Levantar dev server con autoreload
uv run uvicorn app.main:app --reload
```

Abrir http://localhost:8000

## Endpoints (Fase 0)

| Endpoint | Para qué |
|----------|----------|
| `GET /` | Dashboard (placeholder por ahora) |
| `GET /healthz` | Healthcheck |
| `GET /api/ping-openf1` | Smoke test contra OpenF1 |

## Modo dev vs live

Por defecto, `USE_DEV_SESSION=true` en `.env` hace que el dashboard use una carrera histórica (Abu Dhabi 2025) como si fuera live. Esto permite desarrollar cualquier día sin esperar a un GP real.

Para usar la sesión activa de F1:
```bash
# en .env
USE_DEV_SESSION=false
```

## Testing

```bash
uv run pytest
```

## Roadmap

- [x] **Fase 0**: Setup, scaffolding, smoke test
- [ ] **Fase 1**: Cliente OpenF1 + modelos Pydantic
- [ ] **Fase 2**: Cache layer + RaceStateService
- [ ] **Fase 3**: Endpoints + templates con HTMX polling
- [ ] **Fase 4**: Estados de sesión (idle/live/finished)
- [ ] **Fase 5**: Dockerfile + deploy a Hetzner
- [ ] **Fase 6**: Polish (clima, team radio, modo oscuro toggle)
