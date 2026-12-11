"""Automatic 3-level group address generator.

Layout (ASSUMPTION, documented in ets_export/README.md):

* Main 0  "General"            -> centrals and scenes (project-wide)
    * 0/0/x "Centrales"        one GA per multi-load button action ("Apagar todo")
    * 0/1/x "Escenas"          one shared scene GA (DPT 17.001); each scene gets a number
* Main N  one per floor (N = 1.. in floor order)
    * N/0/x "Iluminación"      switch + switch status of every light (incl. dimmers)
    * N/1/x "Regulación"       relative dim, absolute value, value status of dimmers
    * N/2/x "Persianas"        move, stop/slats, position, position status
  Subs are numbered from 1, ordered by room name then load code, so every
  load's objects are consecutive and the room is visible in the GA name.

KNX limits in 3-level notation: main 0..31, middle 0..7, sub 0..255.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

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

GENERAL_MAIN = 0
MIDDLE_CENTRALS = 0
MIDDLE_SCENES = 1

MIDDLE_LIGHTING = 0
MIDDLE_DIMMING = 1
MIDDLE_BLINDS = 2

MAIN_NAMES = {GENERAL_MAIN: "General"}
GENERAL_MIDDLE_NAMES = {MIDDLE_CENTRALS: "Centrales", MIDDLE_SCENES: "Escenas"}
FLOOR_MIDDLE_NAMES = {
    MIDDLE_LIGHTING: "Iluminación",
    MIDDLE_DIMMING: "Regulación",
    MIDDLE_BLINDS: "Persianas",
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


def generate_group_addresses(project: ProjectIn) -> GroupAddressPlan:
    floors = sorted(project.floors, key=lambda f: (f.order, f.id))
    if len(floors) > MAX_MAIN:
        raise GroupAddressError(f"Máximo {MAX_MAIN} plantas en direcciones de 3 niveles.")
    floor_main = {f.id: i + 1 for i, f in enumerate(floors)}
    rooms = {r.id: r for r in project.rooms}
    loads = {l.id: l for l in project.loads}

    main_names = dict(MAIN_NAMES)
    middle_names: dict[tuple[int, int], str] = {
        (GENERAL_MAIN, m): n for m, n in GENERAL_MIDDLE_NAMES.items()
    }
    for f in floors:
        main_names[floor_main[f.id]] = f.name
        for m, n in FLOOR_MIDDLE_NAMES.items():
            middle_names[(floor_main[f.id], m)] = n

    counter = _SubCounter()
    addresses: list[GroupAddress] = []
    load_gas: dict[tuple[int, Function], GroupAddress] = {}
    warnings: list[str] = []

    # 1. Per-load addresses, grouped by floor, ordered by room then code.
    def load_key(l: LoadIn) -> tuple:
        room = rooms.get(l.room_id) if l.room_id is not None else None
        return (room.name.lower() if room else "~", l.code)

    for load in sorted(project.loads, key=load_key):
        if load.floor_id not in floor_main:
            raise GroupAddressError(f"La carga {load.code} apunta a una planta inexistente.")
        main = floor_main[load.floor_id]
        room = rooms.get(load.room_id) if load.room_id is not None else None
        prefix = f"{room.name} - " if room else ""
        for function, middle, dpt, label in LOAD_FUNCTIONS[load.kind]:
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
            main=GENERAL_MAIN,
            middle=MIDDLE_SCENES,
            sub=counter.take(GENERAL_MAIN, MIDDLE_SCENES, "escenas"),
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
                main=GENERAL_MAIN,
                middle=MIDDLE_CENTRALS,
                sub=counter.take(GENERAL_MAIN, MIDDLE_CENTRALS, ref),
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
