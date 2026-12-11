"""Asignación de cargas del plano a canales de actuador y a su protección (PLAN.md §3.4, M5).

Reglas:
- Compatibilidad: persiana → actuador SHUTTER o MULTIFUNCTION; luz regulable → DIMMING;
  luz on/off → SWITCHING o MULTIFUNCTION.
- Una persiana en un actuador con `blind_channel_span = 2` ocupa el canal elegido y el siguiente
  (pares fijos A+B, C+D…, por eso el canal inicial debe ser impar). El segundo canal no tiene fila
  propia: se reserva por cálculo.
- La protección de una carga es un magnetotérmico (MCB) o magnetotérmico-diferencial (RCBO) del
  mismo proyecto.
"""

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.catalog.models import DeviceSubtype
from apps.design.models import PlacedDevice

from ..models import ChannelAssignment, PanelModule, channel_label

BLIND_ACTUATORS = {DeviceSubtype.SHUTTER, DeviceSubtype.MULTIFUNCTION}
DIMMER_ACTUATORS = {DeviceSubtype.DIMMING}
SWITCH_ACTUATORS = {DeviceSubtype.SWITCHING, DeviceSubtype.MULTIFUNCTION}
LOAD_PROTECTIONS = {DeviceSubtype.MCB, DeviceSubtype.RCBO}


def compatible_subtypes(load: PlacedDevice) -> set[str]:
    if load.is_blind:
        return BLIND_ACTUATORS
    if load.is_dimmable:
        return DIMMER_ACTUATORS
    return SWITCH_ACTUATORS


def is_compatible(load: PlacedDevice, actuator: PanelModule) -> bool:
    return actuator.is_actuator and actuator.catalog_device.subtype in compatible_subtypes(load)


def span_for(load: PlacedDevice, actuator: PanelModule) -> int:
    """Canales que ocupa la carga en ese actuador."""
    return actuator.catalog_device.blind_channel_span if load.is_blind else 1


@dataclass(frozen=True)
class ChannelUse:
    channel: int
    load_id: int
    primary: bool  # False = segundo canal reservado de una persiana


def channel_map(actuator: PanelModule, exclude_load_id: int | None = None) -> dict[int, ChannelUse]:
    """Canal → uso, incluidos los canales reservados por persianas de 2 salidas."""
    used: dict[int, ChannelUse] = {}
    assignments = actuator.channel_assignments.select_related("load__catalog_device")
    for a in assignments:
        if a.load_id == exclude_load_id:
            continue
        for offset in range(span_for(a.load, actuator)):
            used[a.channel + offset] = ChannelUse(a.channel + offset, a.load_id, offset == 0)
    return used


def free_channels(actuator: PanelModule, span: int = 1, exclude_load_id: int | None = None) -> list[int]:
    """Canales iniciales libres para una carga que ocupa `span` canales."""
    total = actuator.catalog_device.channels_count
    used = channel_map(actuator, exclude_load_id)
    starts = range(1, total + 1, span) if span > 1 else range(1, total + 1)
    return [c for c in starts if c + span - 1 <= total and all(c + i not in used for i in range(span))]


def check_channel(load: PlacedDevice, actuator: PanelModule, channel: int) -> None:
    span = span_for(load, actuator)
    total = actuator.catalog_device.channels_count
    if channel < 1 or channel + span - 1 > total:
        raise ValidationError({"channel": f"{actuator.code} tiene {total} canales."})
    if span > 1 and (channel - 1) % span:
        raise ValidationError(
            {"channel": "Una persiana ocupa un par de salidas: empieza en un canal impar (A, C, E…)."}
        )
    used = channel_map(actuator, exclude_load_id=load.pk)
    for c in range(channel, channel + span):
        if c in used:
            other = PlacedDevice.objects.filter(pk=used[c].load_id).values_list("code", flat=True).first()
            label = channel_label(c)
            raise ValidationError({"channel": f"El canal {label} de {actuator.code} ya lo usa {other}."})


def check_protection(load: PlacedDevice, protection: PanelModule) -> None:
    if not protection.is_protection or protection.catalog_device.subtype not in LOAD_PROTECTIONS:
        raise ValidationError(
            {"protection_id": "La protección de una carga debe ser un magnetotérmico (o MT-diferencial)."}
        )
    if protection.rail.panel.project_id != load.project_id:
        raise ValidationError({"protection_id": "La protección está en un cuadro de otro proyecto."})


@transaction.atomic
def assign(
    load: PlacedDevice,
    actuator: PanelModule,
    channel: int | None = None,
    protection: PanelModule | None = None,
) -> ChannelAssignment:
    """Asigna (o reasigna) la carga a un canal. Sin `channel` usa el primer canal libre compatible."""
    if not load.is_load:
        raise ValidationError({"load": f"{load.code} no es una carga (luz o persiana)."})
    if not actuator.is_actuator:
        raise ValidationError({"actuator_id": f"{actuator.code} no es un actuador."})
    if actuator.rail.panel.project_id != load.project_id:
        raise ValidationError({"actuator_id": "El actuador está en un cuadro de otro proyecto."})
    if not is_compatible(load, actuator):
        actuator_kind = actuator.catalog_device.get_subtype_display().lower()
        kind = "persiana" if load.is_blind else ("luz regulable" if load.is_dimmable else "luz on/off")
        raise ValidationError({"actuator_id": f"{actuator.code} ({actuator_kind}) no sirve para una {kind}."})
    if channel is None:
        free = free_channels(actuator, span_for(load, actuator), exclude_load_id=load.pk)
        if not free:
            raise ValidationError({"channel": f"{actuator.code} no tiene canales libres para {load.code}."})
        channel = free[0]
    check_channel(load, actuator, channel)
    if protection is not None:
        check_protection(load, protection)

    assignment = ChannelAssignment.objects.filter(load=load).first() or ChannelAssignment(load=load)
    assignment.actuator = actuator
    assignment.channel = channel
    assignment.protection = protection
    assignment.full_clean()
    assignment.save()
    return assignment


def set_protection(assignment: ChannelAssignment, protection: PanelModule | None) -> ChannelAssignment:
    if protection is not None:
        check_protection(assignment.load, protection)
    assignment.protection = protection
    assignment.save(update_fields=["protection", "updated_at"])
    return assignment


def unassign(load: PlacedDevice) -> None:
    ChannelAssignment.objects.filter(load=load).delete()


def unassigned_loads(project):
    """Cargas del proyecto sin canal de actuador, en orden de planta y código."""
    return (
        PlacedDevice.objects.filter(project=project)
        .loads()
        .filter(channel_assignment__isnull=True)
        .select_related("catalog_device", "floor", "room")
        .order_by("floor__order", "code")
    )
