"""Context builder for the printable report (key mapping + panel terminals).

Pure Python: returns plain dicts/lists that ``templates/ets_export/report.html``
renders. Views only need ``render(request, "ets_export/report.html", ctx)``.
"""

from __future__ import annotations

from .domain import Function, LoadKind, ProjectIn
from .generator import ACTION_LABELS, PRESS_LABELS, GroupAddressPlan

MAIN_FUNCTION = {
    LoadKind.LIGHT_SWITCH: Function.SWITCH,
    LoadKind.LIGHT_DIMMER: Function.SWITCH,
    LoadKind.BLIND: Function.BLIND_MOVE,
}


def build_report_context(project: ProjectIn, plan: GroupAddressPlan) -> dict:
    loads = {l.id: l for l in project.loads}
    rooms = {r.id: r for r in project.rooms}
    floors = {f.id: f for f in project.floors}
    scenes = {s.id: s for s in project.scenes}

    def room_name(load_id: int) -> str:
        load = loads.get(load_id)
        if load is None or load.room_id is None:
            return ""
        room = rooms.get(load.room_id)
        return room.name if room else ""

    # Key mapping: grouped by push button, ordered by key then short/long.
    switches: dict[str, list[dict]] = {}
    for action in sorted(
        project.actions,
        key=lambda a: (a.switch_code, a.button_index, a.press_type != "SHORT"),
    ):
        b = plan.binding(action.id)
        if action.scene_id is not None and action.scene_id in scenes:
            targets = f"Escena {plan.scene_numbers[action.scene_id]}: {scenes[action.scene_id].name}"
        else:
            targets = ", ".join(loads[i].code for i in (b.load_ids if b else ()) if i in loads)
        switches.setdefault(action.switch_code, []).append(
            {
                "button": action.button_index,
                "press": PRESS_LABELS[action.press_type],
                "action": ACTION_LABELS[action.action_type],
                "targets": targets,
                "address": b.group_address.address if b and b.group_address else "—",
                "value": b.value if b else "",
                "central": bool(b and b.is_central),
            }
        )

    # Panel terminals: ordered by panel, rail, position, channel.
    terminals = []
    assigned = set()
    for t in sorted(
        project.terminals,
        key=lambda t: (t.panel, t.rail or 0, t.position or 0, t.actuator, t.channel),
    ):
        load = loads.get(t.load_id)
        if load is None:
            continue
        assigned.add(load.id)
        ga = plan.for_load(load.id, MAIN_FUNCTION[load.kind])
        terminals.append(
            {
                "panel": t.panel,
                "rail": t.rail,
                "position": t.position,
                "actuator": t.actuator,
                "channel": t.channel,
                "breaker": t.breaker,
                "load_code": load.code,
                "load_name": load.name,
                "room": room_name(load.id),
                "floor": floors[load.floor_id].name if load.floor_id in floors else "",
                "address": ga.address if ga else "—",
            }
        )
    unassigned = [
        {"code": l.code, "name": l.name, "room": room_name(l.id)}
        for l in sorted(project.loads, key=lambda l: l.code)
        if l.id not in assigned
    ]

    group_addresses = [
        {
            "address": ga.address,
            "main": plan.main_names.get(ga.main, ""),
            "middle": plan.middle_names.get((ga.main, ga.middle), ""),
            "name": ga.name,
            "dpt": ga.dpt,
            "description": ga.description,
            "linked_loads": ", ".join(loads[i].code for i in ga.load_ids if i in loads),
        }
        for ga in plan.addresses
    ]

    return {
        "project_name": project.name,
        "switches": [{"code": c, "rows": rows} for c, rows in switches.items()],
        "terminals": terminals,
        "unassigned": unassigned,
        "group_addresses": group_addresses,
        "warnings": plan.warnings,
    }
