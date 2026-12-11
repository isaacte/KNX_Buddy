# KNX Buddy · Plan de la Fase 1

Aplicación web **self-hosted** para diseñar instalaciones KNX: planos con dispositivos, mapeo de pulsadores multitecla y escenas, cuadro eléctrico DIN y exportación de direcciones de grupo a ETS6. La Fase 2 (simulador interactivo sobre el plano) solo se diseña aquí; su base queda preparada en el código de la Fase 1.

Los puntos marcados con **⚠ Supuesto** son decisiones tomadas sin confirmación. Están reunidos también en la sección 9 para revisarlos de una vez.

---

## 1. Stack y versiones

| Capa | Elección | Notas |
|---|---|---|
| Lenguaje | Python 3.12 | |
| Framework | Django 5.2 LTS | LTS hasta abril de 2028. |
| API JSON | Django Ninja 1.x | Esquemas Pydantic, OpenAPI automático en `/api/v1/docs`. |
| BD | SQLite (dev) / PostgreSQL 16 (prod) | Selección por `DATABASE_URL` (`dj-database-url`). |
| CSS | Tailwind CSS v4 vía `django-tailwind-cli` | Usa el binario standalone: **sin Node** ni en dev ni en Docker. |
| Interactividad | HTMX 2 + Alpine.js 3 | HTMX para CRUD y paneles parciales; Alpine para estado local de UI. |
| Canvas 2D | Konva.js 9 | Zoom, pan, drag & drop, capas, halos. |
| JS | Módulos ES nativos + `importmap` | **Sin bundler.** Librerías vendorizadas en `static/vendor/` (sin CDN, apto para redes sin internet). |
| Servidor | Gunicorn + WhiteNoise | Media (planos subidos) servida por Django en dev y por un volumen en prod. |
| Tests | pytest + pytest-django + factory-boy | |
| Calidad | ruff (lint + format) | |

---

## 2. Estructura de carpetas

```
KNX_Buddy/
├── PLAN.md
├── README.md
├── pyproject.toml              # dependencias, ruff, pytest
├── manage.py
├── Dockerfile
├── docker-compose.yml          # web + postgres + volumen media
├── .env.example
├── config/                     # proyecto Django
│   ├── settings/
│   │   ├── base.py
│   │   ├── dev.py
│   │   └── prod.py
│   ├── urls.py
│   ├── api.py                  # NinjaAPI raíz: monta los routers de cada app
│   └── wsgi.py / asgi.py
├── apps/
│   ├── projects/               # Project, Floor, Room
│   ├── catalog/                # Manufacturer, CatalogDevice + seed_knx_catalog
│   │   └── management/commands/seed_knx_catalog.py
│   ├── design/                 # PlacedDevice, SwitchButton, ButtonAction, Scene, SceneTarget
│   │   └── services/
│   │       ├── placement.py    # alta de dispositivos, códigos cortos, creación de teclas
│   │       └── mapping.py      # resolve_press() -> list[Command]  (núcleo compartido con Fase 2)
│   ├── panel/                  # Panel, DinRail, PanelModule, ChannelAssignment
│   │   └── services/
│   │       ├── layout.py       # validación de huecos/anchos en carril
│   │       └── assignment.py   # canales libres, cargas sin asignar
│   ├── knx/                    # GroupRange, GroupAddress, DPTs
│   │   ├── dpt.py              # catálogo de DPT usados y su notación ETS
│   │   └── services/
│   │       ├── ga_generator.py # generación idempotente de direcciones de grupo
│   │       └── ets_export.py   # CSV ETS6
│   ├── reports/                # informe imprimible (mapeo de teclas, bornes del cuadro)
│   └── simulator/              # FASE 2: solo esqueleto (router vacío + README)
├── templates/
│   ├── base.html
│   ├── components/             # parciales HTMX reutilizables
│   ├── projects/ catalog/ design/ panel/ knx/ reports/
├── static/
│   ├── css/source.css          # entrada de Tailwind
│   ├── vendor/                 # konva.min.js, htmx.min.js, alpine.min.js
│   └── js/
│       ├── core/
│       │   ├── api.js          # fetch wrapper + CSRF
│       │   ├── store.js        # estado del canvas (observable, sin dependencias)
│       │   └── bus.js          # eventos (EventTarget)
│       ├── floor-editor/
│       │   ├── stage.js        # Stage Konva, zoom/pan, ajuste a pantalla
│       │   ├── layers/         # background.js, devices.js, highlight.js, labels.js
│       │   ├── tools.js        # paleta de dispositivos, drag & drop
│       │   └── mapping-panel.js# componente Alpine del panel lateral de teclas
│       └── din-editor/
│           ├── stage.js
│           └── rails.js
└── tests/
    ├── conftest.py
    ├── factories.py
    ├── test_mapping.py
    ├── test_panel_layout.py
    ├── test_ga_generator.py
    ├── test_ets_export.py
    └── fixtures/ets_expected.csv
```

Regla de capas: **las vistas y la API solo llaman a `services/`**; la lógica de dominio no conoce HTTP ni Konva. Así el simulador de la Fase 2 reutiliza los mismos servicios.

---

## 3. Modelos

Convenciones: todas las tablas tienen `created_at`/`updated_at` (mixin `TimeStamped`). Las FK hacia el catálogo usan `on_delete=PROTECT` para no romper proyectos al borrar un modelo. Lo que pertenece a un proyecto cuelga de `Project` en cascada.

### 3.1 `apps.projects`

```python
class Project(TimeStamped):
    name = CharField(max_length=120)
    description = TextField(blank=True)
    ga_scheme = CharField(choices=GAScheme, default=GAScheme.FUNCTION_FLOOR)  # ver §6
    owner = ForeignKey(User, null=True, on_delete=SET_NULL)

class Floor(TimeStamped):
    project = ForeignKey(Project, related_name="floors", on_delete=CASCADE)
    name = CharField(max_length=80)                     # "Planta baja"
    code = CharField(max_length=8)                      # "PB" (se usa en GAs y códigos)
    order = PositiveSmallIntegerField(default=0)        # orden y número de planta en GAs
    plan_image = FileField(upload_to="plans/", blank=True,
                           validators=[FileExtensionValidator(["png", "jpg", "jpeg", "svg"])])
    image_width = PositiveIntegerField(null=True)       # px naturales (calculados al subir)
    image_height = PositiveIntegerField(null=True)
    scale_px_per_m = FloatField(null=True, blank=True)  # escala real; opcional
    class Meta:
        ordering = ["order"]
        constraints = [UniqueConstraint(fields=["project", "code"])]

class Room(TimeStamped):
    floor = ForeignKey(Floor, related_name="rooms", on_delete=CASCADE)
    name = CharField(max_length=80)                     # "Salón"
    code = CharField(max_length=8)                      # "SAL"
    order = PositiveSmallIntegerField(default=0)
    polygon = JSONField(null=True, blank=True)          # [[x,y],...] opcional, para dibujar la estancia
    class Meta:
        constraints = [UniqueConstraint(fields=["floor", "code"])]
```

⚠ **Supuesto:** las coordenadas se guardan en **píxeles de la imagen original** del plano. Konva aplica zoom/pan como transformación del Stage, así que las posiciones no dependen del tamaño de pantalla. Para SVG sin tamaño intrínseco se toma el `viewBox`.

### 3.2 `apps.catalog`

```python
class Manufacturer(TimeStamped):
    name = CharField(max_length=80, unique=True)        # "Genérico", "GVS Smart", "MDT", "ABB"
    website = URLField(blank=True)

class DeviceType(TextChoices):
    LOAD_LIGHT   = "LOAD_LIGHT"
    LOAD_BLIND   = "LOAD_BLIND"
    INPUT_SWITCH = "INPUT_SWITCH"
    ACTUATOR     = "ACTUATOR"
    PROTECTION   = "PROTECTION"
    SYSTEM       = "SYSTEM"

class DeviceSubtype(TextChoices):
    # LOAD_LIGHT
    ONOFF = "ONOFF"; DIMMABLE = "DIMMABLE"
    # LOAD_BLIND
    BLIND = "BLIND"
    # INPUT_SWITCH
    PUSHBUTTON = "PUSHBUTTON"
    # ACTUATOR
    SWITCHING = "SWITCHING"; DIMMING = "DIMMING"; SHUTTER = "SHUTTER"; MULTIFUNCTION = "MULTIFUNCTION"
    # PROTECTION
    MCB = "MCB"; RCD = "RCD"; RCBO = "RCBO"; SPD = "SPD"
    # SYSTEM
    POWER_SUPPLY = "POWER_SUPPLY"; IP_INTERFACE = "IP_INTERFACE"; IP_ROUTER = "IP_ROUTER"

class CatalogDevice(TimeStamped):
    manufacturer = ForeignKey(Manufacturer, on_delete=PROTECT, related_name="devices")
    reference = CharField(max_length=60)                # referencia del fabricante
    name = CharField(max_length=120)
    description = TextField(blank=True)
    device_type = CharField(choices=DeviceType)
    subtype = CharField(choices=DeviceSubtype)
    din_modules = PositiveSmallIntegerField(default=0)  # ancho en U; 0 = no va en carril
    channels_count = PositiveSmallIntegerField(default=0)  # salidas de actuador
    blind_channel_span = PositiveSmallIntegerField(default=1)  # salidas que ocupa una persiana (2 en multifunción)
    buttons_count = PositiveSmallIntegerField(default=0)   # teclas de pulsador (2/4/6/8)
    rated_current_a = DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    poles = PositiveSmallIntegerField(null=True, blank=True)  # protecciones: 1P, 1P+N, 2P, 4P
    datasheet_url = URLField(blank=True)
    is_seed = BooleanField(default=False)               # creado por seed_knx_catalog
    extra = JSONField(default=dict, blank=True)         # atributos específicos sin migración
    class Meta:
        constraints = [UniqueConstraint(fields=["manufacturer", "reference"])]
```

Validación en `clean()`: `INPUT_SWITCH` exige `buttons_count ∈ {1..8}`; `ACTUATOR` exige `channels_count > 0` y `din_modules > 0`; `PROTECTION`/`SYSTEM` exigen `din_modules > 0`; los subtipos deben corresponder a su tipo.

**Seed `seed_knx_catalog`** (idempotente por `manufacturer + reference`, con `--reset` opcional):

- **Genérico:** luz on/off, luz regulable, persiana; pulsadores de 2/4/6/8 teclas; actuador de conmutación 4/8/16 canales; actuador de persianas 4/8 canales; dimmer 4 canales; magnetotérmico 1P+N 10 A/16 A; diferencial 2P 40 A 30 mA; protector de sobretensiones; fuente KNX 640 mA; interfaz IP.
- **GVS Smart:** actuadores de conmutación ARSA (4/8/12 canales, 16 A), actuador multifunción AMMA-16/10.S (16 canales, conmutación o persianas), pulsadores de la gama GVS.

⚠ **Supuesto:** las referencias GVS se cargan con los datos publicados por distribuidores (p. ej. knxwarehouse) y quedan marcadas en `extra.needs_review = true` hasta comprobar en la hoja técnica el ancho DIN y las referencias exactas de los pulsadores.

### 3.3 `apps.design`

```python
class PlacedDevice(TimeStamped):
    project = ForeignKey(Project, related_name="placed_devices", on_delete=CASCADE)  # desnormalizado para consultas
    floor = ForeignKey(Floor, related_name="devices", on_delete=CASCADE)
    room = ForeignKey(Room, null=True, blank=True, related_name="devices", on_delete=SET_NULL)
    catalog_device = ForeignKey(CatalogDevice, on_delete=PROTECT)
    code = CharField(max_length=24)                     # "L-SAL-01", "P-HAB1-6T"
    label = CharField(max_length=80, blank=True)        # "Lámpara techo"
    x = FloatField(); y = FloatField()                  # px de la imagen del plano
    rotation = FloatField(default=0)
    class Meta:
        constraints = [UniqueConstraint(fields=["project", "code"])]
        indexes = [Index(fields=["floor"])]
```

Solo se colocan en el plano dispositivos `LOAD_*` e `INPUT_SWITCH` (validado en el servicio). `project` debe coincidir con `floor.project` (validado en `clean()`).

Códigos cortos generados por `placement.next_code()`:

| Tipo | Prefijo | Ejemplo |
|---|---|---|
| Luz on/off | `L` | `L-SAL-01` |
| Luz regulable | `D` | `D-SAL-01` |
| Persiana | `B` | `B-HAB1-02` |
| Pulsador | `P` + teclas | `P-HAB1-6T` (y `-2`, `-3` si hay más de uno) |

⚠ **Supuesto:** `D` y `B` son prefijos nuevos, propuestos por mí. El código es editable.

```python
class SwitchButton(TimeStamped):
    placed_device = ForeignKey(PlacedDevice, related_name="buttons", on_delete=CASCADE)
    index = PositiveSmallIntegerField()                 # 1..N
    label = CharField(max_length=40, blank=True)        # "Luz techo", "Todo OFF"
    class Meta:
        ordering = ["index"]
        constraints = [UniqueConstraint(fields=["placed_device", "index"])]
```

Las N teclas se crean en `placement.place_device()` (no con señales) a partir de `catalog_device.buttons_count`. Disposición visual por defecto: 2 columnas, teclas impares a la izquierda.

```python
class PressType(TextChoices):
    SHORT = "SHORT"; LONG = "LONG"

class ActionType(TextChoices):
    TOGGLE = "TOGGLE"; ON = "ON"; OFF = "OFF"
    DIM_UP = "DIM_UP"; DIM_DOWN = "DIM_DOWN"
    BLIND_UP = "BLIND_UP"; BLIND_DOWN = "BLIND_DOWN"
    SCENE = "SCENE"

class ButtonAction(TimeStamped):
    button = ForeignKey(SwitchButton, related_name="actions", on_delete=CASCADE)
    press_type = CharField(choices=PressType)
    action_type = CharField(choices=ActionType)
    targets = ManyToManyField(PlacedDevice, blank=True, related_name="controlled_by")
    scene = ForeignKey("Scene", null=True, blank=True, on_delete=CASCADE)
    class Meta:
        constraints = [
            UniqueConstraint(fields=["button", "press_type"]),   # 1 acción por tipo de pulsación
            CheckConstraint(  # SCENE <-> scene not null
                condition=Q(action_type="SCENE", scene__isnull=False) | (~Q(action_type="SCENE") & Q(scene__isnull=True)),
                name="buttonaction_scene_consistency"),
        ]

class Scene(TimeStamped):
    project = ForeignKey(Project, related_name="scenes", on_delete=CASCADE)
    name = CharField(max_length=60)                     # "Noche", "Apagar todo"
    number = PositiveSmallIntegerField()                # 1..64 (DPT 17.001/18.001)
    class Meta:
        constraints = [UniqueConstraint(fields=["project", "number"]),
                       UniqueConstraint(fields=["project", "name"])]

class SceneCommand(TextChoices):
    ON = "ON"; OFF = "OFF"; DIM_VALUE = "DIM_VALUE"; BLIND_POSITION = "BLIND_POSITION"

class SceneTarget(TimeStamped):
    scene = ForeignKey(Scene, related_name="targets", on_delete=CASCADE)
    placed_device = ForeignKey(PlacedDevice, on_delete=CASCADE)
    command = CharField(choices=SceneCommand)
    value = PositiveSmallIntegerField(null=True, blank=True)  # % para DIM_VALUE / BLIND_POSITION (0=abierta)
    class Meta:
        constraints = [UniqueConstraint(fields=["scene", "placed_device"])]
```

Reglas de validación (en `services/mapping.py`, porque el M2M no se valida en `clean()`):

- `SCENE` → `targets` vacío y `scene` obligatoria.
- Resto → al menos 1 target. Todos los targets son cargas (`LOAD_*`) del mismo proyecto.
- `DIM_UP`/`DIM_DOWN` → solo luces `DIMMABLE`. `BLIND_UP`/`BLIND_DOWN` → solo `LOAD_BLIND`. `TOGGLE`/`ON`/`OFF` → luces (ON/OFF también admite persianas: ON = bajar, OFF = subir, ⚠ **Supuesto** discutible, se puede prohibir).
- `SceneTarget.value` obligatorio y 0..100 en `DIM_VALUE`/`BLIND_POSITION`.

**"Apagar todo"** se modela sin casos especiales: una `ButtonAction(action_type=OFF)` con N targets. Si se prefiere reutilizarlo desde varios pulsadores, se crea una `Scene` "Apagar todo" con N `SceneTarget(OFF)`. Ambos caminos se testean.

**Núcleo compartido con la Fase 2** (`design/services/mapping.py`):

```python
@dataclass(frozen=True)
class Command:
    target_id: int          # PlacedDevice
    function: str           # SWITCH | DIM_STEP | DIM_VALUE | BLIND_MOVE | BLIND_POSITION | SCENE
    value: int | bool | None

def resolve_press(button: SwitchButton, press: PressType, state: Mapping | None = None) -> list[Command]:
    """Traduce una pulsación a comandos sobre cargas. Puro: no toca la BD salvo lectura.
    `state` solo es necesario para TOGGLE (lee el estado actual); en diseño puede ir vacío."""
```

El editor la usa para el resaltado (qué cargas afecta una tecla) y el simulador la usará para ejecutar pulsaciones.

### 3.4 `apps.panel`

```python
class Panel(TimeStamped):
    project = ForeignKey(Project, related_name="panels", on_delete=CASCADE)
    name = CharField(max_length=60)                     # "Cuadro general"
    code = CharField(max_length=8)                      # "CG"

class DinRail(TimeStamped):
    panel = ForeignKey(Panel, related_name="rails", on_delete=CASCADE)
    order = PositiveSmallIntegerField()                 # fila 1..n de arriba abajo
    capacity_modules = PositiveSmallIntegerField(default=18)  # 12 / 18 / 24 U
    class Meta:
        ordering = ["order"]
        constraints = [UniqueConstraint(fields=["panel", "order"])]

class PanelModule(TimeStamped):
    rail = ForeignKey(DinRail, related_name="modules", on_delete=CASCADE)
    catalog_device = ForeignKey(CatalogDevice, on_delete=PROTECT)
    position = PositiveSmallIntegerField()              # módulo inicial, 0-based
    code = CharField(max_length=16)                     # "Q1", "ID1", "KA1"
    label = CharField(max_length=80, blank=True)
    upstream = ForeignKey("self", null=True, blank=True, on_delete=SET_NULL)  # p. ej. MCB aguas abajo de un RCD
    class Meta:
        ordering = ["position"]

class ChannelAssignment(TimeStamped):
    load = OneToOneField(PlacedDevice, related_name="channel_assignment", on_delete=CASCADE)
    actuator = ForeignKey(PanelModule, related_name="channel_assignments", on_delete=CASCADE)
    channel = PositiveSmallIntegerField()               # 1..channels_count (se muestra A, B, C…)
    protection = ForeignKey(PanelModule, null=True, blank=True, related_name="protected_loads", on_delete=SET_NULL)
    class Meta:
        constraints = [UniqueConstraint(fields=["actuator", "channel"])]
```

Validaciones (`panel/services`):

- `layout.can_place(rail, device, position)`: `position + din_modules ≤ capacity_modules` y sin solapes con otros módulos del carril. Solo `ACTUATOR`, `PROTECTION` y `SYSTEM` entran en carril.
- `assignment.assign(load, actuator, channel, protection)`: el actuador es `ACTUATOR`, compatible con la carga (persiana → `SHUTTER`/`MULTIFUNCTION`; regulable → `DIMMING`; on/off → `SWITCHING`/`MULTIFUNCTION`), el canal está libre y, si la persiana ocupa `blind_channel_span = 2`, los canales `channel` y `channel+1` están libres (el segundo se reserva por cálculo, no con una fila extra). `protection` debe ser `PROTECTION`.
- `assignment.unassigned_loads(project)` y `assignment.free_channels(actuator)` alimentan el panel "Cargas pendientes".

Decisiones tomadas al implementar M5:

- Persiana en actuador de 2 salidas: pares fijos A+B, C+D…; el canal inicial debe ser impar.
- La protección de una carga solo puede ser `MCB` o `RCBO`; diferenciales y sobretensiones cuelgan como `upstream` de otras protecciones (se impiden ciclos).
- Códigos automáticos por cuadro: `Q` magnetotérmico, `ID` diferencial, `F` sobretensiones, `KA` actuador, `U` fuente/interfaz.
- Al entrar en el cuadro de un proyecto sin cuadros se crea "Cuadro general" (`CG`) con 2 carriles de 18U.
- `static/js/din-editor/layout.js` replica en el cliente las reglas de huecos y canales para el rechazo visual; el servidor vuelve a validar.

### 3.5 `apps.knx`

```python
class GroupRange(TimeStamped):
    project = ForeignKey(Project, related_name="group_ranges", on_delete=CASCADE)
    main = PositiveSmallIntegerField()                  # 0..31
    middle = PositiveSmallIntegerField(null=True)       # 0..7; null = grupo principal
    name = CharField(max_length=80)
    class Meta:
        constraints = [UniqueConstraint(fields=["project", "main", "middle"], nulls_distinct=False)]

class GAFunction(TextChoices):
    SWITCH = "SWITCH"; SWITCH_STATUS = "SWITCH_STATUS"
    DIM_STEP = "DIM_STEP"; DIM_VALUE = "DIM_VALUE"; DIM_STATUS = "DIM_STATUS"
    BLIND_MOVE = "BLIND_MOVE"; BLIND_STOP = "BLIND_STOP"
    BLIND_POSITION = "BLIND_POSITION"; BLIND_POSITION_STATUS = "BLIND_POSITION_STATUS"
    SCENE = "SCENE"; CENTRAL = "CENTRAL"

class GroupAddress(TimeStamped):
    project = ForeignKey(Project, related_name="group_addresses", on_delete=CASCADE)
    main = PositiveSmallIntegerField()                  # 0..31
    middle = PositiveSmallIntegerField()                # 0..7
    sub = PositiveSmallIntegerField()                   # 0..255
    name = CharField(max_length=120)                    # "L-SAL-01 Conmutar"
    dpt = CharField(max_length=10)                      # "1.001", "5.001"…
    function = CharField(choices=GAFunction)
    placed_device = ForeignKey(PlacedDevice, null=True, blank=True, on_delete=CASCADE)
    scene = ForeignKey(Scene, null=True, blank=True, on_delete=CASCADE)
    button_action = ForeignKey(ButtonAction, null=True, blank=True, on_delete=CASCADE)  # centrales
    listeners = ManyToManyField(PlacedDevice, blank=True, related_name="listened_gas")  # cargas que escuchan una central
    description = CharField(max_length=255, blank=True)
    locked = BooleanField(default=False)                # editado a mano: el generador no lo toca
    class Meta:
        constraints = [
            UniqueConstraint(fields=["project", "main", "middle", "sub"]),
            UniqueConstraint(fields=["project", "function", "placed_device", "scene", "button_action"],
                             nulls_distinct=False, name="ga_unique_source"),
        ]
```

`GroupRange` no estaba en la lista inicial: lo añado porque el CSV de ETS necesita los nombres de los grupos principal e intermedio.

---

## 4. API JSON (Django Ninja, `/api/v1/`)

El canvas consume solo esta API; las páginas CRUD sencillas (proyectos, catálogo, plantas, estancias) usan vistas Django + HTMX.

| Método | Ruta | Uso |
|---|---|---|
| GET | `/floors/{id}/canvas` | Estado completo del plano: imagen, estancias, dispositivos, teclas y acciones. Una sola petición al abrir el editor. |
| POST | `/floors/{id}/devices` | Colocar dispositivo (`catalog_device_id`, `x`, `y`, `room_id?`). |
| PATCH | `/devices/{id}` | Mover, renombrar, cambiar estancia. |
| DELETE | `/devices/{id}` | |
| GET | `/devices/{id}/buttons` | Teclas y acciones de un pulsador. |
| PUT | `/buttons/{id}/actions/{press_type}` | Crear/reemplazar la acción corta o larga. |
| DELETE | `/buttons/{id}/actions/{press_type}` | |
| GET | `/buttons/{id}/affected` | Ids de cargas afectadas (resuelve escenas). Para el resaltado. |
| CRUD | `/projects/{id}/scenes`, `/scenes/{id}/targets` | |
| GET | `/panels/{id}/layout` | Carriles, módulos, asignaciones. |
| POST/PATCH/DELETE | `/rails/{id}/modules`, `/modules/{id}` | Colocar/mover módulos en carril (valida huecos). |
| GET | `/projects/{id}/unassigned-loads` | |
| PUT/DELETE | `/loads/{id}/assignment` | Asignar canal + protección. |
| POST/PATCH/DELETE | `/projects/{id}/panels`, `/panels/{id}`, `/panels/{id}/rails`, `/rails/{id}` | Cuadros y carriles (12/18/24U; no se reduce por debajo de lo ocupado). |
| GET | `/modules/{id}/free-channels?load_id=` | Canales libres (tiene en cuenta persianas de 2 salidas). |
| PUT | `/loads/{id}/protection` | Cambiar solo el magnetotérmico de una carga asignada. |
| POST | `/projects/{id}/group-addresses/generate` | Regenera GAs (idempotente). |
| GET | `/projects/{id}/export/ets.csv` | Descarga CSV ETS6. |
| — | `/sim/...` | **Reservado Fase 2** (router montado pero vacío). |

Los errores de validación de dominio se devuelven como `422` con `{code, message, field?}` para que el canvas los muestre sin recargar.

---

## 5. Frontend del editor

**Estado desacoplado del dibujo.** `static/js/core/store.js` guarda un estado normalizado:

```js
{
  mode: "design",              // "design" | "simulate" (Fase 2)
  floor: {...},
  rooms: {id: {...}},
  devices: {id: {...}},        // incluye catalog type/subtype, x, y, code
  buttons: {id: {...}},
  actions: {id: {...}},
  scenes: {id: {...}},
  selection: {deviceId, buttonId, pressType},
  highlight: [deviceId, ...],
  runtime: {}                  // vacío en Fase 1; la Fase 2 guarda aquí on/off, %, posición
}
```

Las capas Konva se suscriben al store y se redibujan desde él; nunca guardan estado propio. Las acciones del usuario pasan por `api.js` → respuesta → `store.apply(patch)`.

Capas del plano (de abajo arriba):

1. `background`: imagen del plano, `listening(false)`, bloqueada.
2. `rooms`: polígonos opcionales de estancias.
3. `devices`: iconos por tipo (luz, regulable, persiana, pulsador) arrastrables en modo diseño. Al soltar → `PATCH /devices/{id}`.
4. `labels`: códigos cortos, siempre legibles (escala inversa al zoom).
5. `highlight`: halos y líneas discontinuas temporales desde el pulsador a cada carga afectada.

Interacciones: rueda = zoom centrado en el cursor; arrastrar el fondo = pan; botón "Ajustar"; paleta lateral filtrada por tipo para arrastrar desde el catálogo.

**Panel de mapeo** (componente Alpine): al seleccionar un pulsador se dibujan sus N teclas en 2 columnas. Cada tecla tiene dos filas (Corta / Larga) con selector de acción y selector múltiple de cargas o de escena. Al pasar el ratón por una tecla o abrirla → `store.highlight = affected(...)` (cálculo local con los datos del store, con `/buttons/{id}/affected` como referencia en tests).

**Editor DIN:** Stage Konva independiente. Cada carril es una fila de `capacity_modules` celdas de ancho fijo; los módulos son rectángulos de `din_modules` celdas con snap a la cuadrícula y rechazo visual (rojo) si no caben. Panel lateral con "Cargas pendientes" y selector de canal libre por actuador.

---

## 6. Generador de direcciones de grupo y exportación ETS6

### Esquema por defecto (`GAScheme.FUNCTION_FLOOR`)

- **Principal = función**: `0` Iluminación on/off, `1` Iluminación regulación, `2` Persianas, `3` Escenas, `4` Centrales.
- **Intermedio = planta** (`Floor.order`, 0..7).
- **Sub** = correlativo dentro de cada (principal, intermedio), ordenado por estancia y código.

Alternativa seleccionable por proyecto: `FLOOR_FUNCTION` (principal = planta, intermedio = función). En ambos casos la estancia aparece en el nombre de la GA, porque KNX solo permite 8 grupos intermedios y no caben estancias como nivel propio.

⚠ **Supuesto:** el esquema por función es el habitual en instalaciones residenciales; confirma si prefieres planta primero.

### Objetos generados por carga

| Carga | GAs | DPT |
|---|---|---|
| Luz on/off | Conmutar, Estado | 1.001, 1.001 |
| Luz regulable | Conmutar, Estado, Regular (relativo), Valor, Estado valor | 1.001, 1.001, 3.007, 5.001, 5.001 |
| Persiana | Subir/Bajar, Parar/Paso, Posición, Estado posición | 1.008, 1.007, 5.001, 5.001 |
| Escena | Una GA por planta "Escenas PB" | 17.001 |
| Acción central | Una GA por `ButtonAction` con >1 target (ON/OFF/TOGGLE/BLIND_*) | 1.001 / 1.008 |

Las cargas de una central se guardan en `listeners`, lo que permite listar en el informe qué canal de actuador debe escuchar qué GA central.

### Idempotencia

`ga_generator.generate(project)` busca cada GA por su origen (`function`, `placed_device`, `scene`, `button_action`). Si existe conserva su número y solo actualiza nombre/DPT; si no, toma el siguiente `sub` libre. Las GAs `locked` no se tocan. Las GAs cuyo origen ya no existe se borran (salvo `locked`). Todo dentro de `transaction.atomic()`.

### CSV ETS6

Formato "3 niveles" con una fila por grupo principal, por grupo intermedio y por dirección:

```
"Main","Middle","Sub","Address","Central","Unfiltered","Description","DatapointType","Security"
"Iluminación on/off","","","0/-/-","","","","","Auto"
"","Planta baja","","0/0/-","","","","","Auto"
"","","L-SAL-01 Conmutar","0/0/1","","","Salón","DPST-1-1","Auto"
```

- Todos los campos entre comillas, separador coma, UTF-8 con BOM y fin de línea CRLF.
- DPT en notación ETS: `1.001` → `DPST-1-1`; `3.007` → `DPST-3-7`.

⚠ **Supuesto importante:** las cabeceras y el entrecomillado salen de exportaciones ETS5/ETS6 descritas en foros; ETS es estricto con el formato. Antes de cerrar el hito M6 necesito **un CSV exportado de tu ETS6** (aunque sea de un proyecto de prueba) para usarlo como fixture del test.

### Informe imprimible

Vista HTML con CSS `@media print`: tabla de mapeo de teclas (pulsador · tecla · corta/larga · acción · cargas/escena), lista de bornes del cuadro (carril · módulo · canal · carga · protección · GA de conmutación) y tabla de GAs.

---

## 7. Orden de implementación de la Fase 1

Cada hito es un pull request revisable por separado.

| Hito | Contenido | Hecho cuando |
|---|---|---|
| **M0** | Esqueleto: `pyproject.toml`, settings dev/prod, apps vacías, `base.html` con Tailwind + HTMX + Alpine + Konva vendorizados, NinjaAPI montada, ruff, pytest, Dockerfile, `docker-compose.yml` (web + postgres), `.env.example`, README. | `docker compose up` sirve una página y `/api/v1/docs`; `pytest` pasa. |
| **M1** | Modelos de `projects` y `catalog`, admin, `seed_knx_catalog`, CRUD web del catálogo (HTMX). | El seed se ejecuta dos veces sin duplicar; se puede crear un modelo nuevo desde la web. |
| **M2** | Modelos de `design`, servicios `placement` y `mapping` (incluido `resolve_press`), tests de mapeo. | Tests de "Apagar todo", escenas y validaciones en verde. |
| **M3** | Editor de plano: subida de plano, CRUD de plantas/estancias, Stage Konva con zoom/pan, paleta, drag & drop, etiquetas, endpoints `canvas` y `devices`. | Se colocan y mueven dispositivos y persisten al recargar. |
| **M4** | Panel de mapeo de pulsadores + escenas + resaltado en el plano. | Al pasar sobre una tecla se resaltan sus cargas, incluidas las de una escena. |
| **M5** | Cuadro DIN: modelos `panel`, editor de carriles, asignación de canales y protecciones, cargas pendientes. Tests de huecos y canales. | No se puede solapar ni sobrepasar un carril; la lista de pendientes se vacía al asignar. |
| **M6** | `knx`: generador de GAs, pantalla de GAs (editar/bloquear), exportación CSV ETS6, informe imprimible. Tests de generador y CSV (fixture). | El CSV se importa en ETS6 sin errores. |
| **M7** | Pulido: permisos básicos (login), duplicar proyecto, documentación de despliegue, base de Fase 2 (§8). | |

### Tests mínimos

- `test_mapping.py`: tecla con `OFF` sobre 5 luces devuelve 5 comandos `SWITCH=False`; escena "Apagar todo" equivalente; `TOGGLE` usa el estado; `DIM_*` rechaza luces on/off; `SCENE` sin escena falla; una tecla no admite dos acciones `SHORT`.
- `test_panel_layout.py`: solape, desbordamiento del carril, persiana con `blind_channel_span = 2`, canal duplicado.
- `test_ga_generator.py`: numeración estable al regenerar, GA central con N listeners, `locked` intacta, límites 0..31 / 0..7 / 0..255 con error claro al agotarse.
- `test_ets_export.py`: comparación byte a byte con `fixtures/ets_expected.csv`, conversión de DPT.

---

## 8. Base para la Fase 2 (simulador) · solo diseño

No se implementa en la Fase 1. Lo que la Fase 1 deja preparado:

1. **`resolve_press()`** ya traduce pulsaciones a `Command`s puros; el simulador no reimplementa reglas.
2. **`store.mode` y `store.runtime`** existen desde el principio; las capas leen `runtime` si está presente (por ejemplo, una luz encendida pinta un halo amarillo) aunque en la Fase 1 siempre esté vacío.
3. **Router `/api/v1/sim/`** montado y vacío, y app `simulator` con un README que describe esto.

### Diseño previsto

- **Motor de estado en el cliente** (`static/js/simulator/engine.js`): mantiene `runtime[deviceId] = {on, level, position, moving}`. Recibe `Command`s y produce cambios de estado y telegramas. Las persianas se animan con una velocidad configurable (por ejemplo 20 s de recorrido completo).
- **Origen de los comandos**: en el cliente, a partir de los datos ya cargados en el store (port de `resolve_press` a JS, con un test que compare ambas implementaciones contra los mismos casos) o en el servidor vía `POST /sim/press {button_id, press_type, state}` → `{commands, telegrams}`. ⚠ **Supuesto:** empezar en servidor para no duplicar lógica y medir latencia; pasar a cliente si se nota.
- **Keypad virtual**: modal Alpine con las N teclas; `pointerdown` inicia un temporizador (umbral 500 ms): si se suelta antes es `SHORT`; si se supera es `LONG` y, para `DIM_*`/`BLIND_*`, se envía "parar" al soltar.
- **Monitor de bus**: consola inferior con `hora | GA | DPT | valor | origen → destino`, usando las `GroupAddress` generadas en M6 (si no existen, se muestra `—`). Filtro por GA y botón de limpiar.
- **Persistencia opcional**: `SimulationSession` en BD solo si se quieren guardar estados de prueba; no es necesario al principio.

---

## 9. Supuestos y preguntas abiertas

1. Django **5.2 LTS** (no 6.0) por pedir "5.x" y por soporte largo.
2. **Sin Node**: Tailwind con binario standalone y JS sin bundler, con librerías vendorizadas.
3. Coordenadas en **píxeles de la imagen** del plano.
4. Prefijos de código `D` (regulable) y `B` (persiana) propuestos por mí.
5. Esquema de GAs **función → planta → correlativo** por defecto, con la alternativa planta → función.
6. Acciones con varias cargas generan una **GA central**; con una sola carga usan la GA de la carga.
7. `ON`/`OFF` sobre persianas permitido (ON = bajar). Se puede prohibir.
8. Formato CSV ETS6 pendiente de validar con **un export real de tu ETS6**.
9. Referencias GVS Smart cargadas desde datos de distribuidor y marcadas para revisar.
10. Autenticación: login simple de Django y proyectos por usuario; sin multiusuario colaborativo en la Fase 1.
11. Se añade el modelo `GroupRange` (nombres de grupos principales e intermedios) y `Manufacturer` como tabla en vez de texto.
