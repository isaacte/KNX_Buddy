"""Automatic 3-level group address generator.

Two layouts (ASSUMPTION, documented in ets_export/README.md and PLAN.md §6):

``GAScheme.FUNCTION_FLOOR`` (default, as in PLAN.md)
    main 0 Iluminación, 1 Regulación, 2 Persianas, 3 Escenas, 4 Centrales;
    middle = floor (0..7 in floor order; scenes/centrals use middle 0 "General").
``GAScheme.FLOOR_FUNCTION``
    main 0 General (0/0 Centrales, 0/1 Escenas), main N = floor (1..);
    middle 0 Iluminación, 1 Regulación, 2 Persianas.

Lights (incl. dimmers) get switch + status under Iluminación; dimmers add
relative dim / value / value status under Regulación; blinds get move,
stop/slats, position and position status. Multi-load button actions get one
central GA each (deduplicated by function + load set). All scenes share one
GA (DPT 17.001) and get a scene number. Subs are numbered from 1, ordered by
room name then load code; the room is part of the GA name.

KNX limits in 3-level notation: main 0..31, middle 0..7, sub 0..255.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from enum import StrEnum

from .domain import (
    ActionType,
    ButtonActionIn,
    Function,
    LoadIn,
    LoadKind,
    PressType,
    ProjectIn,
)

MAX_MAIN = 31
MAX_MIDDLE = 7
MAX_SUB = 255

class GAScheme(StrEnum):
    FUNCTION_FLOOR = "FUNCTION_FLOOR"
    FLOOR_FUNCTION = "FLOOR_FUNCTION"


# Function groups. Per-floor groups double as the index in both layouts.
MIDDLE_LIGHTING = 0
MIDDLE_DIMMING = 1
MIDDLE_BLINDS = 2
GROUP_SCENES = "SCENES"
GROUP_CENTRALS = "CENTRALS"

GROUP_NAMES = {
    MIDDLE_LIGHTING: "Iluminación",
    MIDDLE_DIMMING: "Regulación",
    MIDDLE_BLINDS: "Persianas",
    GROUP_SCENES: "Escenas",
    GROUP_CENTRALS: "Centrales",
}
GENERAL_NAME = "General"

# Where project-wide groups live in each scheme: group -> (main, middle)
_GLOBAL_SLOTS = {
    GAScheme.FUNCTION_FLOOR: {GROUP_SCENES: (3, 0), GROUP_CENTRALS: (4, 0)},
    GAScheme.FLOOR_FUNCTION: {GROUP_CENTRALS: (0, 0), GROUP_SCENES: (0, 1)},
}

# function -> (middle group, DPT, label)
LOAD_FUNCTIONS: dict[LoadKind, list[tuple[Function, int, str, str]]] = {
    LoadKind.LIGHT_SWITCH: [
        (Function.SWITCH, MIDDLE_LIGHTING, "1.001", "Conmutar"),
        (Function.SWITCH_STATUS, MIDDLE_LIGHTING, "1.001", "Estado"),
    ],
    LoadKind.LIGHT_DIMMER: [
        (Function.SWITCH, MIDDLE_LIGHTING, "1.001", "Conmutar"),
        (Function.SWITCH_STATUS, MIDDLE_LIGHTING, "1.001", "Estado"),
        (Function.DIM_RELATIVE, MIDDLE_DIMMING, "3.007", "Regular"),
        (Function.DIM_VALUE, MIDDLE_DIMMING, "5.001", "Valor"),
        (Function.DIM_VALUE_STATUS, MIDDLE_DIMMING, "5.001", "Estado valor"),
    ],
    LoadKind.BLIND: [
        (Function.BLIND_MOVE, MIDDLE_BLINDS, "1.008", "Subir/Bajar"),
        (Function.BLIND_STOP, MIDDLE_BLINDS, "1.007", "Paro/Lamas"),
        (Function.BLIND_POSITION, MIDDLE_BLINDS, "5.001", "Posición"),
        (Function.BLIND_POSITION_STATUS, MIDDLE_BLINDS, "5.001", "Estado posición"),
    ],
}

SWITCH_ACTIONS = {ActionType.TOGGLE, ActionType.ON, ActionType.OFF}
DIM_ACTIONS = {ActionType.DIM_UP, ActionType.DIM_DOWN}
BLIND_ACTIONS = {ActionType.BLIND_UP, ActionType.BLIND_DOWN}
LIGHT_KINDS = {LoadKind.LIGHT_SWITCH, LoadKind.LIGHT_DIMMER}

ACTION_LABELS = {
    ActionType.TOGGLE: "Conmutar",
    ActionType.ON: "Encender",
    ActionType.OFF: "Apagar",
    ActionType.DIM_UP: "Subir brillo",
    ActionType.DIM_DOWN: "Bajar brillo",
    ActionType.BLIND_UP: "Subir",
    ActionType.BLIND_DOWN: "Bajar",
    ActionType.SCENE: "Escena",
}
PRESS_LABELS = {PressType.SHORT: "corta", PressType.LONG: "larga"}

# Value each action sends on the bus (used by the report and the Phase 2 simulator).
ACTION_VALUES = {
    ActionType.TOGGLE: "toggle",
    ActionType.ON: "1",
    ActionType.OFF: "0",
    ActionType.DIM_UP: "+100%",
    ActionType.DIM_DOWN: "-100%",
    ActionType.BLIND_UP: "0 (subir)",
    ActionType.BLIND_DOWN: "1 (bajar)",
}


class GroupAddressError(ValueError):
    """Raised when the project does not fit in the 3-level address space."""


@dataclass
class GroupAddress:
    main: int
    middle: int
    sub: int
    name: str
    dpt: str  # "1.001" style
    function: Function
    description: str = ""
    load_ids: tuple[int, ...] = ()
    action_ids: list[int] = field(default_factory=list)

    @property
    def address(self) -> str:
        return f"{self.main}/{self.middle}/{self.sub}"

    @property
    def sort_key(self) -> tuple[int, int, int]:
        return (self.main, self.middle, self.sub)


@dataclass
class ActionBinding:
    """What a button action sends: GA + value (or scene number)."""

    action: ButtonActionIn
    group_address: GroupAddress | None
    value: str
    load_ids: tuple[int, ...]
    is_central: bool = False


@dataclass
class GroupAddressPlan:
    main_names: dict[int, str]
    middle_names: dict[tuple[int, int], str]
    addresses: list[GroupAddress]
    load_gas: dict[tuple[int, Function], GroupAddress]
    bindings: dict[int, ActionBinding]
    scene_numbers: dict[int, int]
    warnings: list[str]

    def for_load(self, load_id: int, function: Function) -> GroupAddress | None:
        return self.load_gas.get((load_id, function))

    def binding(self, action_id: int) -> ActionBinding | None:
        return self.bindings.get(action_id)


class _SubCounter:
    def __init__(self) -> None:
        self._next: dict[tuple[int, int], int] = defaultdict(lambda: 1)

    def take(self, main: int, middle: int, label: str) -> int:
        sub = self._next[(main, middle)]
        if sub > MAX_SUB:
            raise GroupAddressError(
                f"Más de {MAX_SUB} direcciones en {main}/{middle} ({label})."
            )
        self._next[(main, middle)] = sub + 1
        return sub


def _action_function(action: ButtonActionIn) -> Function | None:
    if action.action_type in SWITCH_ACTIONS:
        return Function.SWITCH
    if action.action_type in DIM_ACTIONS:
        return Function.DIM_RELATIVE
    if action.action_type in BLIND_ACTIONS:
        return Function.BLIND_MOVE
    return None


_CENTRAL_FOR = {
    Function.SWITCH: (Function.CENTRAL_SWITCH, "1.001"),
    Function.DIM_RELATIVE: (Function.CENTRAL_DIM, "3.007"),
    Function.BLIND_MOVE: (Function.CENTRAL_BLIND_MOVE, "1.008"),
}

_COMPATIBLE_KINDS = {
    Function.SWITCH: LIGHT_KINDS,
    Function.DIM_RELATIVE: {LoadKind.LIGHT_DIMMER},
    Function.BLIND_MOVE: {LoadKind.BLIND},
}


def _action_ref(a: ButtonActionIn) -> str:
    return f"{a.switch_code} T{a.button_index} {PRESS_LABELS[a.press_type]}"


def generate_group_addresses(
    project: ProjectIn, scheme: GAScheme = GAScheme.FUNCTION_FLOOR
) -> GroupAddressPlan:
    scheme = GAScheme(scheme)
    floors = sorted(project.floors, key=lambda f: (f.order, f.id))
    floor_index = {f.id: i for i, f in enumerate(floors)}
    rooms = {r.id: r for r in project.rooms}
    loads = {l.id: l for l in project.loads}

    main_names: dict[int, str] = {}
    middle_names: dict[tuple[int, int], str] = {}
    global_slots = _GLOBAL_SLOTS[scheme]
    if scheme == GAScheme.FUNCTION_FLOOR:
        if len(floors) > MAX_MIDDLE + 1:
            raise GroupAddressError(
                f"El esquema función/planta admite {MAX_MIDDLE + 1} plantas; usa planta/función."
            )

        def slot(floor_id: int, group: int) -> tuple[int, int]:
            return group, floor_index[floor_id]

        for group in (MIDDLE_LIGHTING, MIDDLE_DIMMING, MIDDLE_BLINDS):
            main_names[group] = GROUP_NAMES[group]
            for f in floors:
                middle_names[(group, floor_index[f.id])] = f.name
        for group, (main, middle) in global_slots.items():
            main_names[main] = GROUP_NAMES[group]
            middle_names[(main, middle)] = GENERAL_NAME
    else:
        if len(floors) > MAX_MAIN:
            raise GroupAddressError(f"Máximo {MAX_MAIN} plantas en direcciones de 3 niveles.")

        def slot(floor_id: int, group: int) -> tuple[int, int]:
            return floor_index[floor_id] + 1, group

        main_names[0] = GENERAL_NAME
        for group, (main, middle) in global_slots.items():
            middle_names[(main, middle)] = GROUP_NAMES[group]
        for f in floors:
            main_names[floor_index[f.id] + 1] = f.name
            for group in (MIDDLE_LIGHTING, MIDDLE_DIMMING, MIDDLE_BLINDS):
                middle_names[(floor_index[f.id] + 1, group)] = GROUP_NAMES[group]
    scene_main, scene_middle = global_slots[GROUP_SCENES]
    central_main, central_middle = global_slots[GROUP_CENTRALS]

    counter = _SubCounter()
    addresses: list[GroupAddress] = []
    load_gas: dict[tuple[int, Function], GroupAddress] = {}
    warnings: list[str] = []

    # 1. Per-load addresses, grouped by floor, ordered by room then code.
    def load_key(l: LoadIn) -> tuple:
        room = rooms.get(l.room_id) if l.room_id is not None else None
        return (room.name.lower() if room else "~", l.code)

    for load in sorted(project.loads, key=load_key):
        if load.floor_id not in floor_index:
            raise GroupAddressError(f"La carga {load.code} apunta a una planta inexistente.")
        room = rooms.get(load.room_id) if load.room_id is not None else None
        prefix = f"{room.name} - " if room else ""
        for function, group, dpt, label in LOAD_FUNCTIONS[load.kind]:
            main, middle = slot(load.floor_id, group)
            ga = GroupAddress(
                main=main,
                middle=middle,
                sub=counter.take(main, middle, load.code),
                name=f"{prefix}{load.name} - {label}",
                dpt=dpt,
                function=function,
                description=load.code,
                load_ids=(load.id,),
            )
            addresses.append(ga)
            load_gas[(load.id, function)] = ga

    # 2. Scenes: one shared GA (DPT 17.001), one scene number per scene.
    scene_numbers: dict[int, int] = {}
    used = {s.number for s in project.scenes if s.number is not None}
    next_free = 1
    for scene in sorted(project.scenes, key=lambda s: s.id):
        if scene.number is not None:
            if not 1 <= scene.number <= 64:
                raise GroupAddressError(f"Escena '{scene.name}': número fuera de 1..64.")
            scene_numbers[scene.id] = scene.number
            continue
        while next_free in used:
            next_free += 1
        if next_free > 64:
            raise GroupAddressError("KNX admite como máximo 64 escenas por dirección.")
        scene_numbers[scene.id] = next_free
        used.add(next_free)
    scene_ga: GroupAddress | None = None
    if project.scenes:
        scene_ga = GroupAddress(
            main=scene_main,
            middle=scene_middle,
            sub=counter.take(scene_main, scene_middle, "escenas"),
            name="Escenas - Activar",
            dpt="17.001",
            function=Function.SCENE,
            description=", ".join(
                f"{scene_numbers[s.id]}={s.name}"
                for s in sorted(project.scenes, key=lambda s: scene_numbers[s.id])
            ),
        )
        addresses.append(scene_ga)

    # 3. Button actions -> bindings. Multi-load actions get a central GA,
    #    deduplicated by (function, set of loads) so two buttons doing
    #    "Apagar todo" share one address.
    bindings: dict[int, ActionBinding] = {}
    centrals: dict[tuple[Function, frozenset[int]], GroupAddress] = {}
    for action in sorted(project.actions, key=lambda a: a.id):
        ref = _action_ref(action)
        if action.action_type == ActionType.SCENE:
            if action.scene_id not in scene_numbers or scene_ga is None:
                warnings.append(f"{ref}: escena no definida.")
                bindings[action.id] = ActionBinding(action, None, "", ())
                continue
            scene_ga.action_ids.append(action.id)
            bindings[action.id] = ActionBinding(
                action, scene_ga, str(scene_numbers[action.scene_id]), ()
            )
            continue

        function = _action_function(action)
        assert function is not None
        missing = [i for i in action.load_ids if i not in loads]
        if missing:
            warnings.append(f"{ref}: cargas inexistentes {missing}.")
        valid_kinds = _COMPATIBLE_KINDS[function]
        target_ids = tuple(
            sorted(i for i in action.load_ids if i in loads and loads[i].kind in valid_kinds)
        )
        skipped = [
            loads[i].code for i in action.load_ids if i in loads and i not in target_ids
        ]
        if skipped:
            warnings.append(
                f"{ref}: {ACTION_LABELS[action.action_type]} no aplica a {', '.join(skipped)}."
            )
        value = ACTION_VALUES[action.action_type]
        if not target_ids:
            warnings.append(f"{ref}: sin cargas compatibles.")
            bindings[action.id] = ActionBinding(action, None, value, ())
            continue
        if len(target_ids) == 1:
            ga = load_gas[(target_ids[0], function)]
            ga.action_ids.append(action.id)
            bindings[action.id] = ActionBinding(action, ga, value, target_ids)
            continue

        if action.action_type == ActionType.TOGGLE:
            warnings.append(
                f"{ref}: conmutar varias cargas con una central depende del estado "
                "del pulsador; considera ON/OFF."
            )
        key = (function, frozenset(target_ids))
        ga = centrals.get(key)
        if ga is None:
            central_function, dpt = _CENTRAL_FOR[function]
            ga = GroupAddress(
                main=central_main,
                middle=central_middle,
                sub=counter.take(central_main, central_middle, ref),
                name=f"Central {ACTION_LABELS[action.action_type]} ({len(target_ids)} cargas) - {ref}",
                dpt=dpt,
                function=central_function,
                description=", ".join(loads[i].code for i in target_ids),
                load_ids=target_ids,
            )
            centrals[key] = ga
            addresses.append(ga)
        ga.action_ids.append(action.id)
        bindings[action.id] = ActionBinding(action, ga, value, target_ids, is_central=True)

    addresses.sort(key=lambda g: g.sort_key)
    return GroupAddressPlan(
        main_names=main_names,
        middle_names=middle_names,
        addresses=addresses,
        load_gas=load_gas,
        bindings=bindings,
        scene_numbers=scene_numbers,
        warnings=warnings,
    )
