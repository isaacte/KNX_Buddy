# ets_export

Generador de direcciones de grupo (3 niveles), exportación CSV para ETS6 e
informe imprimible (mapeo de teclas + bornes del cuadro).

El núcleo es Python puro y no importa modelos de Django:

| Módulo | Qué hace |
|---|---|
| `domain.py` | Dataclasses de entrada (`ProjectIn`, `LoadIn`, `ButtonActionIn`, `SceneIn`, `TerminalIn`...). |
| `generator.py` | `generate_group_addresses(project) -> GroupAddressPlan` (direcciones, enlaces acción → GA + valor, avisos). |
| `csv_export.py` | `export_group_addresses_csv(plan, layout="3/1", separator=",")` y `to_bytes()` (UTF-8 con BOM). |
| `report.py` | `build_report_context(project, plan)` para `templates/ets_export/report.html`. |

Pendiente cuando existan los modelos core: un `adapters.py` que convierta
`Project` → `ProjectIn`, persistir el plan en el modelo `GroupAddress` y las
vistas (`/projects/<id>/export/ets.csv`, `/projects/<id>/report/`). El
`GroupAddressPlan` también sirve al simulador de la Fase 2 (`plan.binding(action_id)`
da GA + valor de cada pulsación, `plan.for_load(load_id, Function.SWITCH)` la GA de cada carga).

## Esquema de direcciones (supuesto, `scheme=` en `generate_group_addresses`)

**`GAScheme.FUNCTION_FLOOR`** (por defecto, igual que PLAN.md §6): principal = función, intermedio = planta.

| Principal | Intermedio | Contenido |
|---|---|---|
| `0` Iluminación | planta (0..7) | Conmutar + Estado (1.001) de cada luz |
| `1` Regulación | planta | Regular (3.007), Valor (5.001), Estado valor (5.001) |
| `2` Persianas | planta | Subir/Bajar (1.008), Paro/Lamas (1.007), Posición y Estado posición (5.001) |
| `3` Escenas | `0` General | una única GA DPT 17.001; cada escena recibe un número 1..64 |
| `4` Centrales | `0` General | una GA por acción de tecla con varias cargas ("Apagar todo") |

**`GAScheme.FLOOR_FUNCTION`**: `0/0` Centrales, `0/1` Escenas, y luego principal = planta (1..) con
intermedio `0` Iluminación, `1` Regulación, `2` Persianas. Admite hasta 31 plantas (el otro, 8).

En ambos:
- Las subs se numeran desde 1, ordenadas por estancia y código, y el nombre lleva la estancia
  delante ("Salón - Luz techo - Conmutar"). La estancia no es un nivel porque el grupo
  intermedio solo admite 0..7.
- Una acción sobre una sola carga reutiliza la GA de esa carga (no crea dirección nueva).
- Las centrales se deduplican por (función, conjunto de cargas): dos teclas que apagan lo mismo
  comparten GA. Luces → 1.001, regulación → 3.007, persianas → 1.008. En ETS esa GA se añade como
  dirección adicional al objeto de cada canal enlazado (columna Descripción e informe).
- Diferencia con PLAN.md: allí se proponía una GA de escenas por planta; aquí hay una sola para
  todo el proyecto, porque las escenas suelen mezclar cargas de varias plantas.

## Supuestos sobre el formato CSV de ETS6 (verificar con una exportación real)

- Formato **3/1** por defecto: cabecera
  `"Main","Middle","Sub","Address","Central","Unfiltered","Description","DatapointType","Security"`,
  con filas de rango `N/-/-` y `N/M/-` antes de sus direcciones. También se ofrece **1/1**
  (`"Group name","Address",...`).
- Todos los campos entre comillas, separador coma (opcional `;` o tabulador), fin de línea CRLF,
  UTF-8 con BOM.
- DPT como `DPST-1-1` (subtipo) o `DPT-9` (sin subtipo). Security `Auto`; Central y Unfiltered vacíos.
- ETS importa los nombres de grupos principales/intermedios desde las filas de rango; si en tu
  versión no lo hace, solo habría que renombrarlos a mano.

## Tests

```
python -m pytest ets_export      # o: python manage.py test ets_export
```
