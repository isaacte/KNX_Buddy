"""Mapeo de teclas: validación de acciones y traducción de pulsaciones a comandos.

`resolve_press` es el núcleo compartido con la Fase 2: el editor lo usa para saber qué cargas
resaltar y el simulador lo usará para ejecutar pulsaciones. No conoce HTTP ni Konva.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction

from ..models import ActionType, ButtonAction, PlacedDevice, PressType, Scene, SceneCommand, SwitchButton


class Function:
    """Función KNX de un comando (coincide con las GAs que generará `apps.knx`)."""

    SWITCH = "SWITCH"  # value: bool (None = conmutar sin estado conocido)
    DIM_STEP = "DIM_STEP"  # value: +1 subir / -1 bajar
    DIM_VALUE = "DIM_VALUE"  # value: 0..100
    BLIND_MOVE = "BLIND_MOVE"  # value: False = subir, True = bajar (DPT 1.008)
    BLIND_POSITION = "BLIND_POSITION"  # value: 0..100 (0 = abierta)


@dataclass(frozen=True)
class Command:
    target_id: int
    function: str
    value: int | bool | None
    scene_id: int | None = None  # informativo: el comando viene de esta escena


LIGHT_ONLY_ACTIONS = frozenset({ActionType.TOGGLE, ActionType.DIM_UP, ActionType.DIM_DOWN})
DIM_ACTIONS = frozenset({ActionType.DIM_UP, ActionType.DIM_DOWN})
BLIND_ACTIONS = frozenset({ActionType.BLIND_UP, ActionType.BLIND_DOWN})
# ON/OFF valen para luces y persianas (ON = bajar, OFF = subir). Ver PLAN.md §9, supuesto 7.


def validate_action(
    button: SwitchButton,
    action_type: str,
    targets: Iterable[PlacedDevice] = (),
    scene: Scene | None = None,
) -> list[PlacedDevice]:
    """Valida una acción y devuelve la lista de cargas. Lanza ValidationError con mensajes en castellano."""
    targets = list(targets)
    project_id = button.placed_device.project_id

    if action_type not in ActionType.values:
        raise ValidationError({"action_type": "Tipo de acción desconocido."})

    if action_type == ActionType.SCENE:
        if scene is None:
            raise ValidationError({"scene": "Una acción de escena necesita una escena."})
        if targets:
            raise ValidationError({"targets": "Una acción de escena no lleva cargas directas."})
        if scene.project_id != project_id:
            raise ValidationError({"scene": "La escena pertenece a otro proyecto."})
        return []

    if scene is not None:
        raise ValidationError({"scene": "Solo las acciones de escena llevan escena."})
    if not targets:
        raise ValidationError({"targets": "Selecciona al menos una carga."})

    errors: list[str] = []
    for target in targets:
        if target.project_id != project_id:
            errors.append(f"{target.code}: pertenece a otro proyecto.")
        elif not target.is_load:
            errors.append(f"{target.code}: no es una carga (luz o persiana).")
        elif action_type in BLIND_ACTIONS and not target.is_blind:
            errors.append(f"{target.code}: subir/bajar solo aplica a persianas.")
        elif action_type in LIGHT_ONLY_ACTIONS and not target.is_light:
            errors.append(f"{target.code}: la acción solo aplica a luces.")
        elif action_type in DIM_ACTIONS and not target.is_dimmable:
            errors.append(f"{target.code}: la luz no es regulable.")
    if errors:
        raise ValidationError({"targets": errors})
    return targets


@transaction.atomic
def set_action(
    button: SwitchButton,
    press_type: str,
    action_type: str,
    targets: Iterable[PlacedDevice] = (),
    scene: Scene | None = None,
) -> ButtonAction:
    """Crea o reemplaza la acción de `button` para `press_type`.

    "Apagar todo" no es un caso especial: `set_action(tecla, SHORT, OFF, proyecto.placed_devices.lights())`.
    """
    if press_type not in PressType.values:
        raise ValidationError({"press_type": "Tipo de pulsación desconocido."})
    targets = validate_action(button, action_type, targets, scene)
    action, _ = ButtonAction.objects.update_or_create(
        button=button,
        press_type=press_type,
        defaults={"action_type": action_type, "scene": scene},
    )
    action.targets.set(targets)
    return action


def clear_action(button: SwitchButton, press_type: str) -> None:
    ButtonAction.objects.filter(button=button, press_type=press_type).delete()


def _scene_commands(scene: Scene) -> list[Command]:
    commands = []
    for t in scene.targets.select_related("placed_device__catalog_device").order_by("placed_device__code"):
        device = t.placed_device
        if t.command in (SceneCommand.ON, SceneCommand.OFF):
            on = t.command == SceneCommand.ON
            function = Function.BLIND_MOVE if device.is_blind else Function.SWITCH
            commands.append(Command(device.id, function, on, scene.id))
        elif t.command == SceneCommand.DIM_VALUE:
            commands.append(Command(device.id, Function.DIM_VALUE, t.value, scene.id))
        else:
            commands.append(Command(device.id, Function.BLIND_POSITION, t.value, scene.id))
    return commands


def resolve_action(action: ButtonAction, state: Mapping[int, Mapping] | None = None) -> list[Command]:
    """Comandos (ordenados por código de carga) que produce una acción.

    `state` = {target_id: {"on": bool, ...}} solo se usa en TOGGLE: el grupo se conmuta en bloque
    según el estado de la primera carga (como un objeto KNX con una sola GA). Sin estado, value=None.
    """
    if action.action_type == ActionType.SCENE:
        return _scene_commands(action.scene)

    targets = list(action.targets.select_related("catalog_device").order_by("code"))
    kind = action.action_type

    if kind == ActionType.TOGGLE:
        value = None
        if state is not None and targets:
            value = not bool(state.get(targets[0].id, {}).get("on", False))
        return [Command(t.id, Function.SWITCH, value) for t in targets]
    if kind in (ActionType.ON, ActionType.OFF):
        on = kind == ActionType.ON
        return [Command(t.id, Function.BLIND_MOVE if t.is_blind else Function.SWITCH, on) for t in targets]
    if kind in DIM_ACTIONS:
        step = 1 if kind == ActionType.DIM_UP else -1
        return [Command(t.id, Function.DIM_STEP, step) for t in targets]
    if kind in BLIND_ACTIONS:
        down = kind == ActionType.BLIND_DOWN
        return [Command(t.id, Function.BLIND_MOVE, down) for t in targets]
    raise ValueError(f"Acción no soportada: {kind}")


def resolve_press(button: SwitchButton, press: str, state: Mapping[int, Mapping] | None = None) -> list[Command]:
    """Traduce una pulsación (SHORT/LONG) de una tecla en comandos. Lista vacía si no hay acción."""
    action = button.actions.filter(press_type=press).select_related("scene").first()
    return resolve_action(action, state) if action else []


def affected_device_ids(button: SwitchButton, press: str | None = None) -> list[int]:
    """Ids de las cargas que afecta una tecla (directas o vía escena), para el resaltado en el plano."""
    presses = [press] if press else PressType.values
    ids: list[int] = []
    for p in presses:
        for cmd in resolve_press(button, p):
            if cmd.target_id not in ids:
                ids.append(cmd.target_id)
    return ids
