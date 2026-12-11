"""Huecos en carriles DIN y colocación de módulos (PLAN.md §3.4, M5).

Un carril tiene `capacity_modules` posiciones (0-based). Un módulo ocupa `[position, position + din_modules)`.
Todo lo que el editor necesita para validar en vivo (solapes, desbordamiento, primer hueco libre) se
calcula aquí; `static/js/din-editor/layout.js` replica las mismas reglas para el rechazo visual.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max

from apps.catalog.models import DIN_TYPES, CatalogDevice, DeviceSubtype, DeviceType

from ..models import DinRail, Panel, PanelModule

RAIL_CAPACITIES = (12, 18, 24)
DEFAULT_CAPACITY = 18

# Prefijos de código habituales en esquemas unifilares: Q magnetotérmico, ID diferencial, F sobretensiones,
# KA actuador KNX, U fuente / interfaz.
CODE_PREFIX = {
    DeviceSubtype.MCB: "Q",
    DeviceSubtype.RCBO: "Q",
    DeviceSubtype.RCD: "ID",
    DeviceSubtype.SPD: "F",
}
TYPE_PREFIX = {DeviceType.ACTUATOR: "KA", DeviceType.SYSTEM: "U", DeviceType.PROTECTION: "Q"}


def segments(rail: DinRail, exclude_id: int | None = None) -> list[tuple[int, int]]:
    """Tramos ocupados `(inicio, fin)` del carril, ordenados."""
    modules = rail.modules.select_related("catalog_device")
    if exclude_id is not None:
        modules = modules.exclude(pk=exclude_id)
    return sorted((m.position, m.position + m.catalog_device.din_modules) for m in modules)


def free_gaps(rail: DinRail, exclude_id: int | None = None) -> list[tuple[int, int]]:
    """Huecos libres `(inicio, ancho)` de izquierda a derecha."""
    gaps, cursor = [], 0
    for start, end in segments(rail, exclude_id):
        if start > cursor:
            gaps.append((cursor, start - cursor))
        cursor = max(cursor, end)
    if cursor < rail.capacity_modules:
        gaps.append((cursor, rail.capacity_modules - cursor))
    return gaps


def first_fit(rail: DinRail, width: int, exclude_id: int | None = None) -> int | None:
    """Primera posición donde cabe un módulo de `width` U, o None si el carril no tiene hueco."""
    return next((start for start, size in free_gaps(rail, exclude_id) if size >= width), None)


def check_device(device: CatalogDevice) -> None:
    if device.device_type not in DIN_TYPES:
        raise ValidationError(
            {"catalog_device_id": f"{device.name} no va en el cuadro (solo actuadores, protecciones y sistema)."}
        )
    if device.din_modules < 1:
        raise ValidationError({"catalog_device_id": f"{device.name} no tiene ancho DIN definido."})


def can_place(rail: DinRail, device: CatalogDevice, position: int, exclude_id: int | None = None) -> None:
    """Lanza `ValidationError` si el módulo no cabe en `position` (desborda o se solapa)."""
    check_device(device)
    width = device.din_modules
    if position < 0 or position + width > rail.capacity_modules:
        raise ValidationError(
            {
                "position": f"No cabe: {width}U desde la posición {position + 1} "
                f"supera los {rail.capacity_modules}U del carril."
            }
        )
    for start, end in segments(rail, exclude_id):
        if position < end and start < position + width:
            raise ValidationError({"position": f"Se solapa con el módulo de las posiciones {start + 1}–{end}."})


def next_module_code(panel: Panel, device: CatalogDevice, exclude_id: int | None = None) -> str:
    prefix = CODE_PREFIX.get(device.subtype) or TYPE_PREFIX.get(device.device_type, "M")
    used = set(PanelModule.objects.filter(rail__panel=panel).exclude(pk=exclude_id).values_list("code", flat=True))
    n = 1
    while f"{prefix}{n}" in used:
        n += 1
    return f"{prefix}{n}"


def _check_code(panel: Panel, code: str, exclude_id: int | None = None) -> None:
    if PanelModule.objects.filter(rail__panel=panel, code=code).exclude(pk=exclude_id).exists():
        raise ValidationError({"code": f"Ya hay un módulo {code} en este cuadro."})


@transaction.atomic
def place_module(
    rail: DinRail,
    device: CatalogDevice,
    position: int | None = None,
    code: str | None = None,
    label: str = "",
) -> PanelModule:
    """Coloca un módulo. Sin `position` usa el primer hueco donde quepa."""
    check_device(device)
    if position is None:
        position = first_fit(rail, device.din_modules)
        if position is None:
            raise ValidationError(
                {"position": f"No hay {device.din_modules}U libres seguidos en la fila {rail.order}."}
            )
    can_place(rail, device, position)
    code = (code or "").strip() or next_module_code(rail.panel, device)
    _check_code(rail.panel, code)
    module = PanelModule(rail=rail, catalog_device=device, position=position, code=code, label=label)
    module.full_clean()
    module.save()
    return module


@transaction.atomic
def move_module(module: PanelModule, rail: DinRail, position: int) -> PanelModule:
    """Mueve un módulo dentro de su carril o a otro carril del mismo cuadro."""
    if rail.panel_id != module.rail.panel_id:
        raise ValidationError({"rail_id": "El carril pertenece a otro cuadro."})
    can_place(rail, module.catalog_device, position, exclude_id=module.pk)
    module.rail = rail
    module.position = position
    module.full_clean()
    module.save()
    return module


def rename_module(module: PanelModule, code: str) -> PanelModule:
    code = code.strip()
    if not code:
        raise ValidationError({"code": "El código no puede estar vacío."})
    _check_code(module.rail.panel, code, exclude_id=module.pk)
    module.code = code
    return module


def set_upstream(module: PanelModule, upstream: PanelModule | None) -> PanelModule:
    """Protección aguas arriba (p. ej. magnetotérmico bajo un diferencial). Evita ciclos."""
    if upstream is not None:
        if upstream.rail.panel_id != module.rail.panel_id:
            raise ValidationError({"upstream_id": "La protección está en otro cuadro."})
        if not upstream.is_protection:
            raise ValidationError({"upstream_id": "Aguas arriba solo puede haber una protección."})
        node = upstream
        while node is not None:
            if node.pk == module.pk:
                raise ValidationError({"upstream_id": "Eso crearía un ciclo de protecciones."})
            node = node.upstream
    module.upstream = upstream
    return module


def resize_rail(rail: DinRail, capacity: int) -> DinRail:
    if capacity < 1:
        raise ValidationError({"capacity_modules": "La capacidad mínima es 1U."})
    used_end = max((end for _, end in segments(rail)), default=0)
    if capacity < used_end:
        raise ValidationError(
            {"capacity_modules": f"Hay módulos hasta la posición {used_end}: no se puede reducir a {capacity}U."}
        )
    rail.capacity_modules = capacity
    rail.full_clean()
    rail.save()
    return rail


def add_rail(panel: Panel, capacity: int = DEFAULT_CAPACITY) -> DinRail:
    order = (panel.rails.aggregate(m=Max("order"))["m"] or 0) + 1
    rail = DinRail(panel=panel, order=order, capacity_modules=capacity)
    rail.full_clean()
    rail.save()
    return rail


@transaction.atomic
def delete_rail(rail: DinRail) -> None:
    """Borra el carril (y sus módulos) y renumera las filas siguientes."""
    panel, order = rail.panel, rail.order
    rail.delete()
    for r in panel.rails.filter(order__gt=order).order_by("order"):
        r.order -= 1
        r.save(update_fields=["order", "updated_at"])


@transaction.atomic
def create_panel(
    project, name: str = "Cuadro general", code: str | None = None, rails: int = 2, capacity: int = DEFAULT_CAPACITY
) -> Panel:
    if code is None:
        used = set(project.panels.values_list("code", flat=True))
        code = "CG" if "CG" not in used else next(f"CS{n}" for n in range(1, 100) if f"CS{n}" not in used)
    if project.panels.filter(code=code).exists():
        raise ValidationError({"code": f"Ya existe un cuadro {code} en el proyecto."})
    panel = Panel(project=project, name=name.strip() or "Cuadro", code=code)
    panel.full_clean()
    panel.save()
    for _ in range(rails):
        add_rail(panel, capacity)
    return panel
