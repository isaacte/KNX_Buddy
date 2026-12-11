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

### Cargar productos reales de fabricantes

ETS obtiene su catálogo de un servicio interno de KNX sin API pública, así que no se descarga de ahí. Hay dos vías:

1. **Ficheros .knxprod (recomendado).** Son la base de datos de producto que cada fabricante publica para ETS. Descárgalos de su web y súbelos en *Catálogo → Importar .knxprod* o con:

   ```bash
   python manage.py import_knxprod ~/Descargas/knxprod/ --dry-run --list   # ver qué entraría
   python manage.py import_knxprod ~/Descargas/GVS.knxprod --manufacturer "GVS Smart"
   ```

   Vale también un `.knxproj` sin contraseña o un ZIP con varios `.knxprod`. Se leen referencia, nombre, montaje en carril y ancho (18 mm = 1U); tipo, canales y teclas se deducen del nombre. Lo estimado queda marcado *revisar*, y lo que no encaja (sensores, termostatos, entradas binarias, pasarelas…) no se importa.

2. **Listado público de knx.org (uso personal).** Para fabricantes de los que no tengas el .knxprod:

   ```bash
   python manage.py import_knx_org -m GVS --as "GVS Smart" --dry-run --list
   ```

  Va a una petición por segundo como mínimo, respeta `robots.txt` y siempre filtra por fabricante. knx.org no da ancho, canales ni teclas, así que casi todo entra para revisar; un .knxprod posterior sustituye esos datos, y nunca al revés. KNX no publica condiciones de reutilización de ese listado: no redistribuyas lo descargado.

Los modelos creados a mano o por el seed no se tocan salvo con `--overwrite`.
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
| `apps/catalog/` | `Manufacturer`, `CatalogDevice`, CRUD web, `seed_knx_catalog` e importadores (`knxprod/`, `knxorg.py`). |
| `apps/design/` | `PlacedDevice`, `SwitchButton`, `ButtonAction`, `Scene`, `SceneTarget` y servicios `placement` / `mapping` (`resolve_press`). |
| `apps/panel/` | `Panel`, `DinRail`, `PanelModule`, `ChannelAssignment`. |
| `apps/knx/` | `GroupRange`, `GroupAddress`. |
| `apps/reports/`, `apps/simulator/` | Vacías por ahora (informes en M6, simulador en la Fase 2). |
| `assets/css/source.css` | Entrada de Tailwind (fuera de `static/` para que `collectstatic` no la recoja). |
| `tests/` | pytest + factory-boy. |
