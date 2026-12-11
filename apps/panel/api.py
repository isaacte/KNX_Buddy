"""API JSON del diseñador de cuadro DIN (PLAN.md §4). Vistas finas: la lógica está en `services/`.

No usar `from __future__ import annotations` aquí: Ninja necesita los tipos reales para los cuerpos PATCH.
"""

from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from ninja import Router, Schema

from apps.catalog.models import DIN_TYPES, CatalogDevice
from apps.design.models import PlacedDevice
from apps.projects.models import Project

from .models import ChannelAssignment, DinRail, Panel, PanelModule
from .services import assignment as assign_svc
from .services import layout

router = Router(tags=["cuadro"])


# ---------------------------------------------------------------------------
# Esquemas de salida
# ---------------------------------------------------------------------------


class PanelOut(Schema):
    id: int
    project_id: int
    name: str
    code: str


class RailOut(Schema):
    id: int
    panel_id: int
    order: int
    capacity_modules: int


class ModuleOut(Schema):
    id: int
    rail_id: int
    panel_id: int
    catalog_device_id: int
    position: int
    width: int
    code: str
    label: str
    upstream_id: int | None
    device_type: str
    subtype: str
    model_name: str
    reference: str
    channels_count: int
    blind_channel_span: int
    rated_current_a: float | None
    poles: int | None


class AssignmentOut(Schema):
    load_id: int
    actuator_id: int
    channel: int
    channel_label: str
    span: int
    protection_id: int | None


class LoadOut(Schema):
    id: int
    code: str
    label: str
    subtype: str
    device_type: str
    floor_id: int
    floor_code: str
    room_name: str | None


class DinCatalogOut(Schema):
    id: int
    manufacturer: str
    reference: str
    name: str
    device_type: str
    subtype: str
    din_modules: int
    channels_count: int
    blind_channel_span: int
    rated_current_a: float | None


class LayoutOut(Schema):
    panel: PanelOut
    panels: list[PanelOut]
    rails: list[RailOut]
    modules: list[ModuleOut]
    assignments: list[AssignmentOut]
    loads: list[LoadOut]
    unassigned_ids: list[int]
    catalog: list[DinCatalogOut]


def panel_out(p: Panel) -> dict:
    return {"id": p.id, "project_id": p.project_id, "name": p.name, "code": p.code}


def rail_out(r: DinRail) -> dict:
    return {"id": r.id, "panel_id": r.panel_id, "order": r.order, "capacity_modules": r.capacity_modules}


def _float(value):
    return float(value) if value is not None else None


def module_out(m: PanelModule) -> dict:
    cd = m.catalog_device
    return {
        "id": m.id,
        "rail_id": m.rail_id,
        "panel_id": m.rail.panel_id,
        "catalog_device_id": cd.id,
        "position": m.position,
        "width": cd.din_modules,
        "code": m.code,
        "label": m.label,
        "upstream_id": m.upstream_id,
        "device_type": cd.device_type,
        "subtype": cd.subtype,
        "model_name": cd.name,
        "reference": f"{cd.manufacturer.name} {cd.reference}",
        "channels_count": cd.channels_count,
        "blind_channel_span": cd.blind_channel_span,
        "rated_current_a": _float(cd.rated_current_a),
        "poles": cd.poles,
    }


def assignment_out(a: ChannelAssignment) -> dict:
    return {
        "load_id": a.load_id,
        "actuator_id": a.actuator_id,
        "channel": a.channel,
        "channel_label": a.channel_label,
        "span": assign_svc.span_for(a.load, a.actuator),
        "protection_id": a.protection_id,
    }


def load_out(d: PlacedDevice) -> dict:
    return {
        "id": d.id,
        "code": d.code,
        "label": d.label,
        "subtype": d.catalog_device.subtype,
        "device_type": d.catalog_device.device_type,
        "floor_id": d.floor_id,
        "floor_code": d.floor.code,
        "room_name": d.room.name if d.room else None,
    }


def _modules(**filters):
    return PanelModule.objects.filter(**filters).select_related("catalog_device__manufacturer", "rail")


def _module(module_id: int) -> PanelModule:
    return get_object_or_404(_modules(), pk=module_id)


def _assignments(project_id: int):
    return ChannelAssignment.objects.filter(load__project_id=project_id).select_related(
        "load__catalog_device", "actuator__catalog_device"
    )


# ---------------------------------------------------------------------------
# Cuadros
# ---------------------------------------------------------------------------


@router.get("/panels/{panel_id}/layout", response=LayoutOut)
def panel_layout(request, panel_id: int):
    """Estado completo del cuadro (carriles, módulos, asignaciones y cargas del proyecto) en una petición."""
    panel = get_object_or_404(Panel, pk=panel_id)
    pid = panel.project_id
    loads = (
        PlacedDevice.objects.filter(project_id=pid)
        .loads()
        .select_related("catalog_device", "floor", "room")
        .order_by("floor__order", "code")
    )
    assignments = list(_assignments(pid))
    assigned = {a.load_id for a in assignments}
    catalog = CatalogDevice.objects.filter(device_type__in=DIN_TYPES, din_modules__gt=0).select_related("manufacturer")
    return {
        "panel": panel_out(panel),
        "panels": [panel_out(p) for p in Panel.objects.filter(project_id=pid)],
        "rails": [rail_out(r) for r in panel.rails.all()],
        # Módulos de todos los cuadros del proyecto: una carga puede ir a un actuador de otro cuadro.
        "modules": [module_out(m) for m in _modules(rail__panel__project_id=pid)],
        "assignments": [assignment_out(a) for a in assignments],
        "loads": [load_out(d) for d in loads],
        "unassigned_ids": [d.id for d in loads if d.id not in assigned],
        "catalog": [
            {
                "id": c.id,
                "manufacturer": c.manufacturer.name,
                "reference": c.reference,
                "name": c.name,
                "device_type": c.device_type,
                "subtype": c.subtype,
                "din_modules": c.din_modules,
                "channels_count": c.channels_count,
                "blind_channel_span": c.blind_channel_span,
                "rated_current_a": _float(c.rated_current_a),
            }
            for c in catalog
        ],
    }


class PanelIn(Schema):
    name: str = "Cuadro"
    code: str | None = None
    rails: int = 2
    capacity_modules: int = layout.DEFAULT_CAPACITY


@router.post("/projects/{project_id}/panels", response={201: PanelOut})
def create_panel(request, project_id: int, payload: PanelIn):
    project = get_object_or_404(Project, pk=project_id)
    panel = layout.create_panel(project, payload.name, payload.code, payload.rails, payload.capacity_modules)
    return 201, panel_out(panel)


class PanelPatch(Schema):
    name: str | None = None
    code: str | None = None


@router.patch("/panels/{panel_id}", response=PanelOut)
def update_panel(request, panel_id: int, payload: PanelPatch):
    panel = get_object_or_404(Panel, pk=panel_id)
    if payload.name is not None:
        panel.name = payload.name.strip()
    if payload.code is not None:
        panel.code = payload.code.strip()
    panel.full_clean()
    panel.save()
    return panel_out(panel)


@router.delete("/panels/{panel_id}", response={204: None})
def delete_panel(request, panel_id: int):
    get_object_or_404(Panel, pk=panel_id).delete()
    return 204, None


# ---------------------------------------------------------------------------
# Carriles
# ---------------------------------------------------------------------------


class RailIn(Schema):
    capacity_modules: int = layout.DEFAULT_CAPACITY


@router.post("/panels/{panel_id}/rails", response={201: RailOut})
def create_rail(request, panel_id: int, payload: RailIn):
    panel = get_object_or_404(Panel, pk=panel_id)
    return 201, rail_out(layout.add_rail(panel, payload.capacity_modules))


@router.patch("/rails/{rail_id}", response=RailOut)
def update_rail(request, rail_id: int, payload: RailIn):
    rail = get_object_or_404(DinRail, pk=rail_id)
    return rail_out(layout.resize_rail(rail, payload.capacity_modules))


@router.delete("/rails/{rail_id}", response={204: None})
def delete_rail(request, rail_id: int):
    layout.delete_rail(get_object_or_404(DinRail, pk=rail_id))
    return 204, None


# ---------------------------------------------------------------------------
# Módulos
# ---------------------------------------------------------------------------


class ModuleIn(Schema):
    catalog_device_id: int
    position: int | None = None  # None = primer hueco libre del carril
    code: str | None = None
    label: str = ""


@router.post("/rails/{rail_id}/modules", response={201: ModuleOut})
def create_module(request, rail_id: int, payload: ModuleIn):
    rail = get_object_or_404(DinRail.objects.select_related("panel"), pk=rail_id)
    device = get_object_or_404(CatalogDevice, pk=payload.catalog_device_id)
    module = layout.place_module(rail, device, payload.position, payload.code, payload.label)
    return 201, module_out(_module(module.pk))


class ModulePatch(Schema):
    rail_id: int | None = None
    position: int | None = None
    code: str | None = None
    label: str | None = None
    upstream_id: int | None = None  # se distingue "no enviado" de null con `exclude_unset`


@router.patch("/modules/{module_id}", response=ModuleOut)
def update_module(request, module_id: int, payload: ModulePatch):
    module = _module(module_id)
    data = payload.dict(exclude_unset=True)
    if data.get("rail_id") is not None or data.get("position") is not None:
        rail = module.rail
        if data.get("rail_id") is not None and data["rail_id"] != module.rail_id:
            rail = get_object_or_404(DinRail, pk=data["rail_id"])
        position = data["position"] if data.get("position") is not None else module.position
        layout.move_module(module, rail, position)
    if data.get("code") is not None:
        layout.rename_module(module, data["code"])
    if data.get("label") is not None:
        module.label = data["label"].strip()
    if "upstream_id" in data:
        upstream = _module(data["upstream_id"]) if data["upstream_id"] is not None else None
        layout.set_upstream(module, upstream)
    module.full_clean()
    module.save()
    return module_out(_module(module.pk))


@router.delete("/modules/{module_id}", response={204: None})
def delete_module(request, module_id: int):
    get_object_or_404(PanelModule, pk=module_id).delete()
    return 204, None


class FreeChannelsOut(Schema):
    module_id: int
    span: int
    channels: list[int]


@router.get("/modules/{module_id}/free-channels", response=FreeChannelsOut)
def module_free_channels(request, module_id: int, load_id: int | None = None):
    """Canales iniciales libres del actuador; con `load_id` tiene en cuenta la persiana de 2 salidas."""
    module = _module(module_id)
    if not module.is_actuator:
        raise ValidationError({"module_id": f"{module.code} no es un actuador."})
    span, exclude = 1, None
    if load_id is not None:
        load = get_object_or_404(PlacedDevice.objects.select_related("catalog_device"), pk=load_id)
        span, exclude = assign_svc.span_for(load, module), load.pk
    return {"module_id": module.id, "span": span, "channels": assign_svc.free_channels(module, span, exclude)}


# ---------------------------------------------------------------------------
# Asignación de cargas
# ---------------------------------------------------------------------------


@router.get("/projects/{project_id}/unassigned-loads", response=list[LoadOut])
def unassigned_loads(request, project_id: int):
    project = get_object_or_404(Project, pk=project_id)
    return [load_out(d) for d in assign_svc.unassigned_loads(project)]


class AssignmentIn(Schema):
    actuator_id: int
    channel: int | None = None  # None = primer canal libre
    protection_id: int | None = None


def _load(load_id: int) -> PlacedDevice:
    return get_object_or_404(PlacedDevice.objects.select_related("catalog_device"), pk=load_id)


@router.put("/loads/{load_id}/assignment", response=AssignmentOut)
def put_assignment(request, load_id: int, payload: AssignmentIn):
    load = _load(load_id)
    actuator = _module(payload.actuator_id)
    protection = _module(payload.protection_id) if payload.protection_id is not None else None
    assignment = assign_svc.assign(load, actuator, payload.channel, protection)
    return assignment_out(assignment)


class ProtectionIn(Schema):
    protection_id: int | None


@router.put("/loads/{load_id}/protection", response=AssignmentOut)
def put_protection(request, load_id: int, payload: ProtectionIn):
    load = _load(load_id)
    assignment = ChannelAssignment.objects.filter(load=load).select_related("actuator__catalog_device").first()
    if assignment is None:
        raise ValidationError({"load_id": f"Asigna primero {load.code} a un canal de actuador."})
    protection = _module(payload.protection_id) if payload.protection_id is not None else None
    return assignment_out(assign_svc.set_protection(assignment, protection))


@router.delete("/loads/{load_id}/assignment", response={204: None})
def delete_assignment(request, load_id: int):
    assign_svc.unassign(_load(load_id))
    return 204, None
