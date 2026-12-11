# KNX Buddy

Aplicación web self-hosted para diseñar instalaciones domóticas KNX: planos, mapeo de pulsadores multitecla, escenas, cuadro eléctrico DIN y exportación de direcciones de grupo a ETS6.

Ver `PLAN.md` para el plan de implementación.

## Stack

Django 5.2 LTS · Django Ninja (`/api/v1/`, docs en `/api/v1/docs`) · Tailwind v4 con `django-tailwind-cli` (binario standalone, **sin Node**) · HTMX 2 + Alpine.js 3 + Konva.js vendorizados en `static/vendor/` · SQLite en desarrollo, PostgreSQL en producción.

## Desarrollo local

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python manage.py migrate
python manage.py seed_knx_catalog          # genéricos + GVS Smart (idempotente; --reset para recargar)
python manage.py createsuperuser
python manage.py tailwind runserver        # runserver + Tailwind en modo watch
```

Abre <http://localhost:8000>. La primera vez `tailwind` descarga el binario de Tailwind (unos 100 MB, queda en `.django_tailwind_cli/`).

Con Docker y SQLite: `docker compose -f docker-compose.dev.yml up --build`.

### Editor de plano

Proyectos → *Nuevo proyecto* → *Nueva planta* (sube el plano PNG/JPG/SVG) → añade estancias → *Abrir editor*.
Arrastra luces, persianas y pulsadores desde la paleta; rueda para zoom, arrastrar el fondo para moverte.
Al seleccionar un pulsador aparecen sus teclas: cada una tiene pulsación corta y larga con una o varias cargas
(o una escena). Pasar el ratón por una tecla resalta en el plano las cargas que controla.

El JS es ES modules sin bundler (`static/js/core/` estado y API, `static/js/floor-editor/` Konva y panel Alpine).

### Tests y lint

```bash
pytest
ruff check . && ruff format --check .
```

## Producción (self-hosting)

```bash
cp .env.example .env      # cambia DJANGO_SECRET_KEY, POSTGRES_PASSWORD y el superusuario
docker compose up -d --build
```

El contenedor `web` aplica migraciones, carga el catálogo y crea el superusuario de `.env` si no existe; después arranca gunicorn en el puerto 8000 (`WEB_PORT` para cambiarlo). Los planos subidos se guardan en el volumen `media` y la base de datos en `pgdata`. Si pones un proxy con https delante, añade el dominio a `DJANGO_CSRF_TRUSTED_ORIGINS` y deja `DJANGO_SECURE_COOKIES=1`.

## Estructura

| Ruta | Contenido |
|---|---|
| `config/` | Settings `base`/`dev`/`prod`, URLs y `api.py` (NinjaAPI raíz). |
| `apps/projects/` | `Project`, `Floor`, `Room`. |
| `apps/catalog/` | `Manufacturer`, `CatalogDevice`, CRUD web y `seed_knx_catalog`. |
| `apps/design/` | `PlacedDevice`, `SwitchButton`, `ButtonAction`, `Scene`, `SceneTarget` y servicios `placement` / `mapping` (`resolve_press`). |
| `apps/panel/` | `Panel`, `DinRail`, `PanelModule`, `ChannelAssignment`. |
| `apps/knx/` | `GroupRange`, `GroupAddress`. |
| `apps/reports/`, `apps/simulator/` | Vacías por ahora (informes en M6, simulador en la Fase 2). |
| `assets/css/source.css` | Entrada de Tailwind (fuera de `static/` para que `collectstatic` no la recoja). |
| `tests/` | pytest + factory-boy. |
