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

## Esquema de direcciones (supuesto, configurable más adelante)

- `0/-/-` **General**
  - `0/0/x` Centrales: una GA por acción de tecla con varias cargas (p. ej. "Apagar todo").
    Se deduplica por (función, conjunto de cargas): dos teclas que apagan lo mismo comparten GA.
    Luces → DPT 1.001, regulación → 3.007, persianas → 1.008. En ETS hay que añadir esa GA
    como dirección adicional al objeto de conmutación/movimiento de cada canal enlazado
    (lo indica la columna Descripción y el informe).
  - `0/1/1` Escenas: una única GA DPT 17.001; cada escena recibe un número 1..64
    (respeta el número si viene fijado).
- `N/-/-` **una planta por grupo principal** (N = 1.. en orden de planta)
  - `N/0/x` Iluminación: Conmutar + Estado (1.001) de cada luz.
  - `N/1/x` Regulación: Regular (3.007), Valor (5.001), Estado valor (5.001) de cada regulable.
  - `N/2/x` Persianas: Subir/Bajar (1.008), Paro/Lamas (1.007), Posición y Estado posición (5.001).
  - Las subs se numeran desde 1, ordenadas por estancia y código, y el nombre lleva la
    estancia delante ("Salón - Luz techo - Conmutar"). La estancia no es un nivel porque
    el grupo intermedio solo admite 0..7.

Una acción sobre una sola carga reutiliza la GA de esa carga (no crea dirección nueva).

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
