"""Alta de dispositivos en el plano: códigos cortos y creación de teclas."""

from __future__ import annotations

import re

from django.db import transaction

from apps.catalog.models import CatalogDevice, DeviceSubtype
from apps.projects.models import Floor, Room

from ..models import PlacedDevice, SwitchButton

CODE_PREFIX = {
    DeviceSubtype.ONOFF: "L",
    DeviceSubtype.DIMMABLE: "D",
    DeviceSubtype.BLIND: "B",
    DeviceSubtype.PUSHBUTTON: "P",
}


def next_code(
    floor: Floor, catalog_device: CatalogDevice, room: Room | None = None, exclude_id: int | None = None
) -> str:
    """Siguiente código libre en el proyecto.

    Cargas: `L-SAL-01`, `D-SAL-02`, `B-HAB1-01` (correlativo por prefijo y estancia).
    Pulsadores: `P-HAB1-6T`, y `P-HAB1-6T-2`, `-3`… si ya existe.
    `exclude_id` ignora el código de ese dispositivo (para recalcularlo al cambiarlo de estancia).
    """
    prefix = CODE_PREFIX.get(catalog_device.subtype, "X")
    area = room.code if room else floor.code
    others = PlacedDevice.objects.filter(project_id=floor.project_id).exclude(pk=exclude_id)
    taken = set(others.values_list("code", flat=True))

    if catalog_device.is_switch:
        base = f"{prefix}-{area}-{catalog_device.buttons_count}T"
        if base not in taken:
            return base
        n = 2
        while f"{base}-{n}" in taken:
            n += 1
        return f"{base}-{n}"

    pattern = re.compile(rf"^{re.escape(prefix)}-{re.escape(area)}-(\d+)$")
    used = [int(m.group(1)) for code in taken if (m := pattern.match(code))]
    return f"{prefix}-{area}-{(max(used) + 1 if used else 1):02d}"


@transaction.atomic
def place_device(
    floor: Floor,
    catalog_device: CatalogDevice,
    x: float,
    y: float,
    room: Room | None = None,
    code: str | None = None,
    label: str = "",
) -> PlacedDevice:
    """Coloca un dispositivo en el plano. Si es un pulsador crea sus N teclas."""
    device = PlacedDevice(
        project_id=floor.project_id,
        floor=floor,
        room=room,
        catalog_device=catalog_device,
        code=code or next_code(floor, catalog_device, room),
        label=label,
        x=x,
        y=y,
    )
    device.full_clean()
    device.save()
    if device.is_switch:
        sync_buttons(device)
    return device


def sync_buttons(device: PlacedDevice) -> None:
    """Crea las teclas que falten según `buttons_count` del modelo (no borra las sobrantes)."""
    existing = set(device.buttons.values_list("index", flat=True))
    SwitchButton.objects.bulk_create(
        [
            SwitchButton(placed_device=device, index=i)
            for i in range(1, device.catalog_device.buttons_count + 1)
            if i not in existing
        ]
    )
