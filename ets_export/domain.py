"""Plain data structures used by the ETS export.

The exporter never touches Django models directly. An adapter (see
``adapters.py`` once the core models exist) turns ``Project`` /
``PlacedDevice`` / ``ButtonAction`` / ... instances into these dataclasses,
which keeps the group address logic pure, fast to test and reusable by the
Phase 2 simulator (it needs the same "load -> GA" lookup).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class LoadKind(StrEnum):
    LIGHT_SWITCH = "LIGHT_SWITCH"  # On/Off light
    LIGHT_DIMMER = "LIGHT_DIMMER"  # Dimmable light
    BLIND = "BLIND"  # Roller shutter / blind


class PressType(StrEnum):
    SHORT = "SHORT"
    LONG = "LONG"


class ActionType(StrEnum):
    TOGGLE = "TOGGLE"
    ON = "ON"
    OFF = "OFF"
    DIM_UP = "DIM_UP"
    DIM_DOWN = "DIM_DOWN"
    BLIND_UP = "BLIND_UP"
    BLIND_DOWN = "BLIND_DOWN"
    SCENE = "SCENE"


class Function(StrEnum):
    """One communication object family per load. Each becomes one GA."""

    SWITCH = "SWITCH"
    SWITCH_STATUS = "SWITCH_STATUS"
    DIM_RELATIVE = "DIM_RELATIVE"
    DIM_VALUE = "DIM_VALUE"
    DIM_VALUE_STATUS = "DIM_VALUE_STATUS"
    BLIND_MOVE = "BLIND_MOVE"
    BLIND_STOP = "BLIND_STOP"
    BLIND_POSITION = "BLIND_POSITION"
    BLIND_POSITION_STATUS = "BLIND_POSITION_STATUS"
    CENTRAL_SWITCH = "CENTRAL_SWITCH"
    CENTRAL_DIM = "CENTRAL_DIM"
    CENTRAL_BLIND_MOVE = "CENTRAL_BLIND_MOVE"
    SCENE = "SCENE"


@dataclass(frozen=True)
class FloorIn:
    id: int
    name: str
    order: int = 0


@dataclass(frozen=True)
class RoomIn:
    id: int
    name: str
    floor_id: int


@dataclass(frozen=True)
class LoadIn:
    id: int
    code: str  # e.g. "L-SAL-01"
    name: str  # e.g. "Luz techo"
    kind: LoadKind
    floor_id: int
    room_id: int | None = None


@dataclass(frozen=True)
class SceneIn:
    id: int
    name: str
    number: int | None = None  # KNX scene number 1..64; auto-assigned if None


@dataclass(frozen=True)
class ButtonActionIn:
    id: int
    switch_code: str  # PlacedDevice.code of the push button, e.g. "P-SAL-6T"
    button_index: int  # 1..N
    press_type: PressType
    action_type: ActionType
    load_ids: tuple[int, ...] = ()
    scene_id: int | None = None


@dataclass(frozen=True)
class TerminalIn:
    """A load wired to an actuator channel and its breaker (ChannelAssignment)."""

    load_id: int
    actuator: str  # e.g. "GVS 16ch (A2)"
    channel: str  # e.g. "C"
    breaker: str = ""  # e.g. "Q3 MCB 10A"
    panel: str = ""
    rail: int | None = None
    position: int | None = None  # first DIN module of the actuator


@dataclass
class ProjectIn:
    name: str
    floors: list[FloorIn] = field(default_factory=list)
    rooms: list[RoomIn] = field(default_factory=list)
    loads: list[LoadIn] = field(default_factory=list)
    scenes: list[SceneIn] = field(default_factory=list)
    actions: list[ButtonActionIn] = field(default_factory=list)
    terminals: list[TerminalIn] = field(default_factory=list)
