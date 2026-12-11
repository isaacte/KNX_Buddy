import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.design.models import ActionType, ButtonAction, PressType, SceneCommand
from apps.design.services.mapping import Command, Function, affected_device_ids, resolve_press, set_action

from .factories import FloorFactory, SceneFactory, place, scene_target

SHORT, LONG = PressType.SHORT, PressType.LONG


def button(switch, index=1):
    return switch.buttons.get(index=index)


# --- "Apagar todo" ---------------------------------------------------------------------------------


def test_apagar_todo_one_key_turns_off_n_lights(switch, lights):
    key = button(switch, 6)
    set_action(key, SHORT, ActionType.OFF, lights)

    commands = resolve_press(key, SHORT)

    assert len(commands) == 5
    assert commands == [Command(light.id, Function.SWITCH, False) for light in lights]


def test_apagar_todo_with_all_project_lights_queryset(switch, lights, floor, catalog):
    """Se puede pasar directamente todas las luces del proyecto, incluidas regulables."""
    dimmer = place(floor, catalog["dimmer"])
    key = button(switch, 6)
    set_action(key, SHORT, ActionType.OFF, switch.project.placed_devices.lights())

    affected = affected_device_ids(key)

    assert set(affected) == {light.id for light in lights} | {dimmer.id}


def test_apagar_todo_as_scene_is_equivalent(switch, lights):
    scene = SceneFactory(project=switch.project, name="Apagar todo", number=1)
    for light in lights:
        scene_target(scene, light, SceneCommand.OFF)
    key = button(switch, 6)
    set_action(key, LONG, ActionType.SCENE, scene=scene)

    commands = resolve_press(key, LONG)

    assert [(c.target_id, c.function, c.value) for c in commands] == [
        (light.id, Function.SWITCH, False) for light in lights
    ]
    assert all(c.scene_id == scene.id for c in commands)


def test_apagar_todo_scene_reusable_from_several_switches(switch, lights, floor, room, catalog):
    scene = SceneFactory(project=switch.project, name="Apagar todo", number=1)
    for light in lights:
        scene_target(scene, light, SceneCommand.OFF)
    other_switch = place(floor, catalog["switch6"], room)
    set_action(button(switch, 1), SHORT, ActionType.SCENE, scene=scene)
    set_action(button(other_switch, 1), SHORT, ActionType.SCENE, scene=scene)

    assert resolve_press(button(switch, 1), SHORT) == resolve_press(button(other_switch, 1), SHORT)


# --- Corta / larga y otras acciones ----------------------------------------------------------------


def test_short_and_long_press_are_independent(switch, floor, room, catalog):
    dimmer = place(floor, catalog["dimmer"], room)
    key = button(switch, 1)
    set_action(key, SHORT, ActionType.TOGGLE, [dimmer])
    set_action(key, LONG, ActionType.DIM_UP, [dimmer])

    assert resolve_press(key, SHORT) == [Command(dimmer.id, Function.SWITCH, None)]
    assert resolve_press(key, LONG) == [Command(dimmer.id, Function.DIM_STEP, 1)]


def test_toggle_uses_state_of_first_target(switch, lights):
    key = button(switch, 1)
    set_action(key, SHORT, ActionType.TOGGLE, lights[:2])

    on_state = {lights[0].id: {"on": True}, lights[1].id: {"on": False}}
    off_state = {lights[0].id: {"on": False}}

    assert {c.value for c in resolve_press(key, SHORT, on_state)} == {False}
    assert {c.value for c in resolve_press(key, SHORT, off_state)} == {True}


def test_blind_actions(switch, floor, room, catalog):
    blind = place(floor, catalog["blind"], room)
    key = button(switch, 2)
    set_action(key, SHORT, ActionType.BLIND_UP, [blind])
    set_action(key, LONG, ActionType.BLIND_DOWN, [blind])

    assert resolve_press(key, SHORT) == [Command(blind.id, Function.BLIND_MOVE, False)]
    assert resolve_press(key, LONG) == [Command(blind.id, Function.BLIND_MOVE, True)]


def test_scene_with_dim_value_and_blind_position(switch, floor, room, catalog):
    dimmer = place(floor, catalog["dimmer"], room)
    blind = place(floor, catalog["blind"], room)
    scene = SceneFactory(project=switch.project, name="Noche", number=2)
    scene_target(scene, dimmer, SceneCommand.DIM_VALUE, 20)
    scene_target(scene, blind, SceneCommand.BLIND_POSITION, 100)
    set_action(button(switch, 3), SHORT, ActionType.SCENE, scene=scene)

    commands = resolve_press(button(switch, 3), SHORT)

    assert {(c.target_id, c.function, c.value) for c in commands} == {
        (dimmer.id, Function.DIM_VALUE, 20),
        (blind.id, Function.BLIND_POSITION, 100),
    }
    assert set(affected_device_ids(button(switch, 3))) == {dimmer.id, blind.id}


def test_press_without_action_returns_nothing(switch):
    assert resolve_press(button(switch, 4), SHORT) == []


def test_set_action_replaces_previous_action(switch, lights):
    key = button(switch, 1)
    set_action(key, SHORT, ActionType.ON, lights)
    set_action(key, SHORT, ActionType.OFF, lights[:1])

    assert ButtonAction.objects.filter(button=key).count() == 1
    assert resolve_press(key, SHORT) == [Command(lights[0].id, Function.SWITCH, False)]


# --- Validaciones ----------------------------------------------------------------------------------


def test_dim_rejects_onoff_lights(switch, lights):
    with pytest.raises(ValidationError, match="no es regulable"):
        set_action(button(switch, 1), LONG, ActionType.DIM_UP, lights[:1])


def test_blind_action_rejects_lights(switch, lights):
    with pytest.raises(ValidationError, match="solo aplica a persianas"):
        set_action(button(switch, 1), SHORT, ActionType.BLIND_DOWN, lights[:1])


def test_scene_action_requires_scene(switch):
    with pytest.raises(ValidationError, match="necesita una escena"):
        set_action(button(switch, 1), SHORT, ActionType.SCENE)


def test_non_scene_action_requires_targets(switch):
    with pytest.raises(ValidationError, match="al menos una carga"):
        set_action(button(switch, 1), SHORT, ActionType.OFF, [])


def test_switch_cannot_be_a_target(switch, floor, room, catalog):
    other_switch = place(floor, catalog["switch6"], room)
    with pytest.raises(ValidationError, match="no es una carga"):
        set_action(button(switch, 1), SHORT, ActionType.OFF, [other_switch])


def test_targets_must_belong_to_same_project(switch, catalog):
    foreign_light = place(FloorFactory(), catalog["light"])
    with pytest.raises(ValidationError, match="otro proyecto"):
        set_action(button(switch, 1), SHORT, ActionType.OFF, [foreign_light])


def test_one_action_per_button_and_press_type_in_db(switch, lights):
    set_action(button(switch, 1), SHORT, ActionType.ON, lights)
    with pytest.raises(IntegrityError), transaction.atomic():
        ButtonAction.objects.create(button=button(switch, 1), press_type=SHORT, action_type=ActionType.OFF)


def test_scene_target_dim_value_requires_dimmable(switch, lights):
    scene = SceneFactory(project=switch.project)
    with pytest.raises(ValidationError):
        scene_target(scene, lights[0], SceneCommand.DIM_VALUE, 50)
