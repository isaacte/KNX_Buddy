"""Alta y edición de escenas con sus cargas (`SceneTarget`)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.projects.models import Project

from ..models import PlacedDevice, Scene, SceneTarget


@dataclass(frozen=True)
class TargetSpec:
    device_id: int
    command: str
    value: int | None = None


def next_scene_number(project: Project) -> int:
    used = set(project.scenes.values_list("number", flat=True))
    for n in range(1, 65):
        if n not in used:
            return n
    raise ValidationError({"number": "El proyecto ya tiene 64 escenas."})


@transaction.atomic
def save_scene(
    project: Project,
    name: str,
    targets: Iterable[TargetSpec],
    number: int | None = None,
    scene: Scene | None = None,
) -> Scene:
    """Crea o reemplaza una escena y todas sus cargas. Valida cada carga con `SceneTarget.clean`."""
    scene = scene or Scene(project=project)
    scene.name = name.strip()
    scene.number = number or scene.number or next_scene_number(project)
    scene.full_clean()
    scene.save()

    specs = list(targets)
    devices = PlacedDevice.objects.select_related("catalog_device").in_bulk([t.device_id for t in specs])
    scene.targets.all().delete()
    errors: list[str] = []
    seen: set[int] = set()
    for spec in specs:
        device = devices.get(spec.device_id)
        if device is None:
            errors.append(f"Carga {spec.device_id} inexistente.")
            continue
        if spec.device_id in seen:
            errors.append(f"{device.code}: está repetida.")
            continue
        seen.add(spec.device_id)
        target = SceneTarget(scene=scene, placed_device=device, command=spec.command, value=spec.value)
        try:
            target.full_clean()
        except ValidationError as exc:
            errors.extend(f"{device.code}: {msg}" for msgs in exc.message_dict.values() for msg in msgs)
            continue
        target.save()
    if errors:
        raise ValidationError({"targets": errors})
    return scene
