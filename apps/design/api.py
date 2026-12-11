"""Endpoints del editor de plano. En M3/M4 se añaden `canvas`, `devices` y `actions` (ver PLAN.md §4)."""

from django.shortcuts import get_object_or_404
from ninja import Router, Schema

from .models import PressType, SwitchButton
from .services.mapping import affected_device_ids

router = Router(tags=["diseño"])


class AffectedOut(Schema):
    button_id: int
    device_ids: list[int]


@router.get("/buttons/{button_id}/affected", response=AffectedOut)
def button_affected(request, button_id: int, press_type: PressType | None = None):
    """Cargas que afecta una tecla (resuelve escenas). Para el resaltado en el plano."""
    button = get_object_or_404(SwitchButton, pk=button_id)
    return {"button_id": button.id, "device_ids": affected_device_ids(button, press_type)}
