# F1 Dashboard

Dashboard de carreras de F1 — server-rendered con FastAPI + HTMX, datos vía [OpenF1](https://openf1.org).

Muestra por defecto la **última carrera corrida** y un selector para ver cualquiera de las **10 anteriores**: posiciones finales, dirección de carrera, clima y team radio.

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

## Endpoints

| Endpoint | Para qué |
|----------|----------|
| `GET /` | Shell estático del dashboard (el contenido carga vía HTMX) |
| `GET /partials/dashboard?session_key=N` | Dashboard completo de una carrera: selector + posiciones + race control + clima + team radio, en un solo request. Sin `session_key`, la última carrera |
| `GET /healthz` | Healthcheck |
| `GET /api/ping-openf1` | Smoke test contra OpenF1 |

## Features

- **Última carrera por defecto**: al cargar, se muestra el último GP ya corrido, resuelto desde el calendario de OpenF1.
- **Selector de carreras**: la última + las 10 anteriores (sólo Grandes Premios; toma del año en curso y completa con el anterior si hace falta). Cambiar la selección recarga el dashboard con un único request.
- **Tabla compacta**: posiciones finales con gap/interval, goma final (compuesto + vueltas) y cantidad de pits; el color de escudería va como swatch al lado del piloto (tooltip con el nombre del equipo).

## Requests a OpenF1 (rate limiting)

OpenF1 limita los requests sin cuenta, así que la app está diseñada para pegarle lo mínimo posible:

- **Un solo request del browser por interacción**: no hay polling; el dashboard entero (selector + todos los paneles) se renderiza en un único `GET /partials/dashboard`, al cargar la página o al cambiar el selector.
- **Concurrencia limitada**: un semáforo global permite como máximo 3 requests simultáneos contra OpenF1 (cargar una carrera implica ~9 endpoints).
- **Retry ante 429**: si OpenF1 devuelve `429 Too Many Requests`, se reintenta hasta 3 veces con backoff exponencial (respetando `Retry-After`).
- **Cache agresivo**: los datos son de carreras terminadas (inmutables), así que se cachean en memoria por 6 horas (`CACHE_TTL`). Volver a una carrera ya vista no toca la API.

## Testing

```bash
uv run pytest
```

## Roadmap

- [x] **Fase 0**: Setup, scaffolding, smoke test
- [x] **Fase 1**: Cliente OpenF1 + modelos Pydantic
- [x] **Fase 2**: Cache layer + RaceStateService
- [x] **Fase 3**: Endpoints + templates con HTMX
- [x] **Fase 4**: Estados de sesión (idle/live/finished)
- [x] **Fase 5**: Dockerfile + deploy a VPS (ver [docs/deploy.md](docs/deploy.md))
- [x] **Fase 6**: Polish (clima, team radio, modo oscuro toggle)
- [x] **Fase 7**: De "live" a histórico — última carrera por defecto + selector de las 10 anteriores, sin polling, con throttling y retry ante 429
