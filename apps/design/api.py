"""API JSON del editor de plano (PLAN.md §4). El canvas solo habla con estos endpoints.

Las vistas son finas: validan la forma de la petición con Ninja y delegan en `services/`.
Los errores de dominio (`ValidationError`) se devuelven como 422 desde `config/api.py`.
"""

from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from ninja import Field, Router, Schema

from apps.catalog.models import PLACEABLE_TYPES, CatalogDevice
from apps.projects.models import Floor, Project, Room

from .models import ButtonAction, PlacedDevice, PressType, Scene, SwitchButton
from .services.mapping import affected_device_ids, clear_action, set_action
from .services.placement import next_code, place_device, sync_buttons
from .services.scenes import TargetSpec, save_scene

router = Router(tags=["diseño"])


# ---------------------------------------------------------------------------
# Esquemas de salida (estado normalizado que consume static/js/core/store.js)
# ---------------------------------------------------------------------------


class FloorOut(Schema):
    id: int
    project_id: int
    name: str
    code: str
    image_url: str | None
    image_width: int | None
    image_height: int | None
    scale_px_per_m: float | None


class RoomOut(Schema):
    id: int
    floor_id: int
    name: str
    code: str
    polygon: list | None


class DeviceOut(Schema):
    id: int
    floor_id: int
    room_id: int | None
    catalog_device_id: int
    code: str
    label: str
    x: float
    y: float
    rotation: float
    device_type: str
    subtype: str
    model_name: str
    buttons_count: int


class ButtonOut(Schema):
    id: int
    device_id: int
    index: int
    label: str


class ActionOut(Schema):
    id: int
    button_id: int
    press_type: str
    action_type: str
    target_ids: list[int]
    scene_id: int | None


class SceneTargetOut(Schema):
    device_id: int
    command: str
    value: int | None


class SceneOut(Schema):
    id: int
    name: str
    number: int
    targets: list[SceneTargetOut]


class CatalogItemOut(Schema):
    id: int
    manufacturer: str
    reference: str
    name: str
    device_type: str
    subtype: str
    buttons_count: int


class CanvasOut(Schema):
    floor: FloorOut
    rooms: list[RoomOut]
    devices: list[DeviceOut] = Field(description="Todo el proyecto; el canvas dibuja los de esta planta.")
    buttons: list[ButtonOut]
    actions: list[ActionOut]
    scenes: list[SceneOut]
    catalog: list[CatalogItemOut]


def floor_out(floor: Floor) -> dict:
    return {
        "id": floor.id,
        "project_id": floor.project_id,
        "name": floor.name,
        "code": floor.code,
        "image_url": floor.plan_image.url if floor.plan_image else None,
        "image_width": floor.image_width,
        "image_height": floor.image_height,
        "scale_px_per_m": floor.scale_px_per_m,
    }


def device_out(d: PlacedDevice) -> dict:
    cd = d.catalog_device
    return {
        "id": d.id,
        "floor_id": d.floor_id,
        "room_id": d.room_id,
        "catalog_device_id": cd.id,
        "code": d.code,
        "label": d.label,
        "x": d.x,
        "y": d.y,
        "rotation": d.rotation,
        "device_type": cd.device_type,
        "subtype": cd.subtype,
        "model_name": f"{cd.manufacturer.name} {cd.reference}",
        "buttons_count": cd.buttons_count,
    }


def button_out(b: SwitchButton) -> dict:
    return {"id": b.id, "device_id": b.placed_device_id, "index": b.index, "label": b.label}


def action_out(a: ButtonAction) -> dict:
    return {
        "id": a.id,
        "button_id": a.button_id,
        "press_type": a.press_type,
        "action_type": a.action_type,
        "target_ids": sorted(t.id for t in a.targets.all()),
        "scene_id": a.scene_id,
    }


def scene_out(s: Scene) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "number": s.number,
        "targets": [{"device_id": t.placed_device_id, "command": t.command, "value": t.value} for t in s.targets.all()],
    }


def _devices(project_id: int):
    return PlacedDevice.objects.filter(project_id=project_id).select_related("catalog_device__manufacturer")


def _actions(project_id: int):
    return ButtonAction.objects.filter(button__placed_device__project_id=project_id).prefetch_related("targets")


def _scenes(project_id: int):
    return Scene.objects.filter(project_id=project_id).prefetch_related("targets")


# ---------------------------------------------------------------------------
# Plano completo
# ---------------------------------------------------------------------------


@router.get("/floors/{floor_id}/canvas", response=CanvasOut)
def floor_canvas(request, floor_id: int):
    """Estado completo para abrir el editor en una sola petición."""
    floor = get_object_or_404(Floor, pk=floor_id)
    pid = floor.project_id
    catalog = CatalogDevice.objects.filter(device_type__in=PLACEABLE_TYPES).select_related("manufacturer")
    return {
        "floor": floor_out(floor),
        "rooms": [
            {"id": r.id, "floor_id": r.floor_id, "name": r.name, "code": r.code, "polygon": r.polygon}
            for r in Room.objects.filter(floor__project_id=pid)
        ],
        "devices": [device_out(d) for d in _devices(pid)],
        "buttons": [button_out(b) for b in SwitchButton.objects.filter(placed_device__project_id=pid)],
        "actions": [action_out(a) for a in _actions(pid)],
        "scenes": [scene_out(s) for s in _scenes(pid)],
        "catalog": [
            {
                "id": c.id,
                "manufacturer": c.manufacturer.name,
                "reference": c.reference,
                "name": c.name,
                "device_type": c.device_type,
                "subtype": c.subtype,
                "buttons_count": c.buttons_count,
            }
            for c in catalog
        ],
    }


# ---------------------------------------------------------------------------
# Dispositivos en el plano
# ---------------------------------------------------------------------------


class DeviceIn(Schema):
    catalog_device_id: int
    x: float
    y: float
    room_id: int | None = None
    code: str | None = None
    label: str = ""


class DevicePatch(Schema):
    x: float | None = None
    y: float | None = None
    rotation: float | None = None
    code: str | None = None
    label: str | None = None
    room_id: int | None = None  # se distingue "no enviado" de null con `exclude_unset`
    regenerate_code: bool = False


class PlacedOut(Schema):
    device: DeviceOut
    buttons: list[ButtonOut]


def _room_for(floor: Floor, room_id: int | None) -> Room | None:
    if room_id is None:
        return None
    room = Room.objects.filter(pk=room_id).first()
    if room is None or room.floor_id != floor.id:
        raise ValidationError({"room_id": "La estancia no pertenece a esta planta."})
    return room


@router.post("/floors/{floor_id}/devices", response={201: PlacedOut})
def create_device(request, floor_id: int, payload: DeviceIn):
    floor = get_object_or_404(Floor, pk=floor_id)
    catalog_device = get_object_or_404(CatalogDevice, pk=payload.catalog_device_id)
    device = place_device(
        floor,
        catalog_device,
        x=payload.x,
        y=payload.y,
        room=_room_for(floor, payload.room_id),
        code=(payload.code or "").strip() or None,
        label=payload.label,
    )
    device = _devices(floor.project_id).get(pk=device.pk)
    return 201, {"device": device_out(device), "buttons": [button_out(b) for b in device.buttons.all()]}


@router.patch("/devices/{device_id}", response=DeviceOut)
def update_device(request, device_id: int, payload: DevicePatch):
    device = get_object_or_404(PlacedDevice.objects.select_related("catalog_device__manufacturer"), pk=device_id)
    data = payload.dict(exclude_unset=True)
    for field in ("x", "y", "rotation", "label"):
        if data.get(field) is not None:
            setattr(device, field, data[field])
    if "room_id" in data:
        device.room = _room_for(device.floor, data["room_id"])
    if data.get("code"):
        device.code = data["code"].strip()
    elif payload.regenerate_code:
        device.code = next_code(device.floor, device.catalog_device, device.room, exclude_id=device.pk)
    device.full_clean()
    device.save()
    return device_out(device)


@router.delete("/devices/{device_id}", response={204: None})
def delete_device(request, device_id: int):
    get_object_or_404(PlacedDevice, pk=device_id).delete()
    return 204, None


class DeviceButtonsOut(Schema):
    buttons: list[ButtonOut]
    actions: list[ActionOut]


@router.get("/devices/{device_id}/buttons", response=DeviceButtonsOut)
def device_buttons(request, device_id: int):
    device = get_object_or_404(PlacedDevice, pk=device_id)
    if device.is_switch:
        sync_buttons(device)
    actions = ButtonAction.objects.filter(button__placed_device=device).prefetch_related("targets")
    return {"buttons": [button_out(b) for b in device.buttons.all()], "actions": [action_out(a) for a in actions]}


# ---------------------------------------------------------------------------
# Teclas y acciones
# ---------------------------------------------------------------------------


class ButtonPatch(Schema):
    label: str


@router.patch("/buttons/{button_id}", response=ButtonOut)
def update_button(request, button_id: int, payload: ButtonPatch):
    button = get_object_or_404(SwitchButton, pk=button_id)
    button.label = payload.label.strip()
    button.full_clean()
    button.save()
    return button_out(button)


class ActionIn(Schema):
    action_type: str
    target_ids: list[int] = []
    scene_id: int | None = None


@router.put("/buttons/{button_id}/actions/{press_type}", response=ActionOut)
def put_action(request, button_id: int, press_type: PressType, payload: ActionIn):
    """Crea o reemplaza la acción corta o larga. "Apagar todo" = OFF con todas las luces en `target_ids`."""
    button = get_object_or_404(SwitchButton.objects.select_related("placed_device"), pk=button_id)
    targets = list(PlacedDevice.objects.filter(pk__in=payload.target_ids).select_related("catalog_device"))
    missing = set(payload.target_ids) - {t.id for t in targets}
    if missing:
        raise ValidationError({"target_ids": f"Cargas inexistentes: {sorted(missing)}."})
    scene = None
    if payload.scene_id is not None:
        scene = Scene.objects.filter(pk=payload.scene_id).first()
        if scene is None:
            raise ValidationError({"scene_id": "La escena no existe."})
    action = set_action(button, press_type, payload.action_type, targets, scene)
    return action_out(action)


@router.delete("/buttons/{button_id}/actions/{press_type}", response={204: None})
def delete_action(request, button_id: int, press_type: PressType):
    clear_action(get_object_or_404(SwitchButton, pk=button_id), press_type)
    return 204, None


class AffectedOut(Schema):
    button_id: int
    device_ids: list[int]


@router.get("/buttons/{button_id}/affected", response=AffectedOut)
def button_affected(request, button_id: int, press_type: PressType | None = None):
    """Cargas que afecta una tecla (resuelve escenas). Para el resaltado en el plano."""
    button = get_object_or_404(SwitchButton, pk=button_id)
    return {"button_id": button.id, "device_ids": affected_device_ids(button, press_type)}


# ---------------------------------------------------------------------------
# Escenas
# ---------------------------------------------------------------------------


class SceneTargetIn(Schema):
    device_id: int
    command: str
    value: int | None = None


class SceneIn(Schema):
    name: str
    number: int | None = None
    targets: list[SceneTargetIn] = []


def _specs(payload: SceneIn) -> list[TargetSpec]:
    return [TargetSpec(t.device_id, t.command, t.value) for t in payload.targets]


@router.get("/projects/{project_id}/scenes", response=list[SceneOut])
def list_scenes(request, project_id: int):
    return [scene_out(s) for s in _scenes(project_id)]


@router.post("/projects/{project_id}/scenes", response={201: SceneOut})
def create_scene(request, project_id: int, payload: SceneIn):
    project = get_object_or_404(Project, pk=project_id)
    scene = save_scene(project, payload.name, _specs(payload), payload.number)
    return 201, scene_out(_scenes(project_id).get(pk=scene.pk))


@router.put("/scenes/{scene_id}", response=SceneOut)
def update_scene(request, scene_id: int, payload: SceneIn):
    scene = get_object_or_404(Scene.objects.select_related("project"), pk=scene_id)
    save_scene(scene.project, payload.name, _specs(payload), payload.number, scene=scene)
    return scene_out(_scenes(scene.project_id).get(pk=scene.pk))


@router.delete("/scenes/{scene_id}", response={204: None})
def delete_scene(request, scene_id: int):
    get_object_or_404(Scene, pk=scene_id).delete()
    return 204, None
