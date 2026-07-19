# Deploy a un VPS

Guía rápida para desplegar la aplicación F1 Live Dashboard en un VPS genérico.

## Requisitos previos

- **Docker**: v20.10 o superior
- **Docker Compose plugin**: incluido en instalaciones recientes de Docker
- **Git**: para clonar el repositorio
- **SSH**: acceso al VPS por SSH
- **Python**: no es necesario en el VPS (Docker lo incluye)

## Pasos de deployment

### 1. Conectar al VPS

```bash
ssh usuario@ip-del-vps
```

### 2. Clonar el repositorio

```bash
git clone <repositorio-url>
cd f1-live-dashboard
```

### 3. Configurar las variables de entorno

Copia el archivo de ejemplo y edítalo según necesites:

```bash
cp .env.example .env
```

Edita `.env` con un editor (p.ej., `nano .env`) si querés cambiar algún parámetro (TTL del cache, level de log, etc.); los defaults funcionan tal cual.

```bash
# Ejemplo mínimo
OPENF1_BASE_URL=https://api.openf1.org/v1
CACHE_TTL=21600
HOST=0.0.0.0
PORT=8000
LOG_LEVEL=info
```

### 4. Construir e iniciar la aplicación

```bash
docker compose up -d --build
```

Este comando:
- Construye la imagen Docker localmente
- Inicia el contenedor en segundo plano
- Establece reinicio automático si el contenedor falla

### 5. Verificar que está funcionando

```bash
curl http://localhost:8000/healthz
```

Deberías ver:
```json
{"status": "ok"}
```

También puedes verificar los logs:

```bash
docker compose logs -f
```

Presiona `Ctrl+C` para salir de los logs.

## Operaciones comunes

### Ver logs en tiempo real

```bash
docker compose logs -f web
```

### Detener la aplicación

```bash
docker compose down
```

### Actualizar a la última versión

```bash
git pull
docker compose up -d --build
```

### Reiniciar la aplicación

```bash
docker compose restart web
```

### Ver estado de los contenedores

```bash
docker compose ps
```

## Acceso desde internet

Por defecto, la aplicación escucha en el puerto 8000. Para hacerla accesible desde internet de forma segura:

### Opción 1: Reverse proxy con Caddy (recomendado)

Caddy maneja automáticamente certificados HTTPS:

```bash
# Instalar Caddy si no está disponible
# https://caddyserver.com/docs/install
```

Crea un archivo `Caddyfile` en el directorio del proyecto:

```
tu-dominio.com {
    reverse_proxy localhost:8000
}
```

Inicia Caddy:

```bash
caddy run
```

### Opción 2: Reverse proxy con nginx

Nginx requiere configuración manual de certificados (p.ej., con Let's Encrypt). Consulta la documentación de nginx para los detalles.

### Opción 3: Cambiar el puerto en Docker Compose

Modifica `compose.yaml` para exponer en puerto 80 o 443 (requiere privilegios de root o un proxy):

```yaml
ports:
  - "80:8000"
```

Luego reconstruye:

```bash
docker compose up -d --build
```

## Solución de problemas

- **El contenedor no inicia**: Revisa `docker compose logs web`
- **Falla la conexión a OpenF1**: Verifica que `OPENF1_BASE_URL` sea correcto y que el VPS tenga acceso a internet
- **Puerto ocupado**: Si el 8000 está en uso, cambia el mapeo en `compose.yaml`

## Notas de seguridad

- Asegúrate de que `.env` nunca se commitea a git (está en `.gitignore`)
- Ejecuta la aplicación con un usuario no-root (esto ya está configurado en el Dockerfile)
- Usa un reverse proxy con HTTPS en producción (no expongas el puerto 8000 directamente a internet)
