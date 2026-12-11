"""API del editor de plano (M3/M4): canvas, dispositivos, acciones de teclas y escenas."""

import pytest

from apps.design.models import ActionType, ButtonAction, PlacedDevice, PressType
from apps.design.services.mapping import set_action

from .factories import RoomFactory, SceneFactory, place, scene_target


def put_action(client, button, press, **body):
    return client.put(f"/api/v1/buttons/{button.id}/actions/{press}", body, content_type="application/json")


def test_canvas_returns_full_floor_state(client, switch, lights):
    key = switch.buttons.get(index=1)
    set_action(key, PressType.SHORT, ActionType.TOGGLE, lights[:2])

    data = client.get(f"/api/v1/floors/{switch.floor_id}/canvas").json()

    assert data["floor"]["id"] == switch.floor_id
    assert {d["code"] for d in data["devices"]} == {switch.code} | {light.code for light in lights}
    assert len([b for b in data["buttons"] if b["device_id"] == switch.id]) == 6
    assert data["actions"] == [
        {
            "id": key.actions.get().id,
            "button_id": key.id,
            "press_type": "SHORT",
            "action_type": "TOGGLE",
            "target_ids": sorted(light.id for light in lights[:2]),
            "scene_id": None,
        }
    ]
    assert {c["reference"] for c in data["catalog"]} == {"LUZ", "DIM", "PERS", "P6"}


def test_place_switch_creates_its_buttons(client, floor, room, catalog):
    response = client.post(
        f"/api/v1/floors/{floor.id}/devices",
        {"catalog_device_id": catalog["switch6"].id, "x": 120.5, "y": 80, "room_id": room.id},
        content_type="application/json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["device"]["code"] == "P-SAL-6T"
    assert [b["index"] for b in body["buttons"]] == [1, 2, 3, 4, 5, 6]


def test_place_rejects_room_of_another_floor(client, floor, catalog):
    other_room = RoomFactory()  # otra planta
    response = client.post(
        f"/api/v1/floors/{floor.id}/devices",
        {"catalog_device_id": catalog["light"].id, "x": 1, "y": 1, "room_id": other_room.id},
        content_type="application/json",
    )

    assert response.status_code == 422
    assert response.json()["field"] == "room_id"


def test_move_and_rename_device(client, lights):
    light = lights[0]
    response = client.patch(
        f"/api/v1/devices/{light.id}", {"x": 300, "y": 200, "label": "Techo"}, content_type="application/json"
    )

    assert response.status_code == 200
    light.refresh_from_db()
    assert (light.x, light.y, light.label) == (300, 200, "Techo")


def test_duplicate_code_is_a_422_with_message(client, lights):
    response = client.patch(
        f"/api/v1/devices/{lights[0].id}", {"code": lights[1].code}, content_type="application/json"
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert response.json()["message"]


def test_change_room_and_regenerate_code(client, floor, catalog):
    light = place(floor, catalog["light"])  # sin estancia → código de planta
    kitchen = RoomFactory(floor=floor, code="COC")
    assert light.code == "L-PB-01"

    response = client.patch(
        f"/api/v1/devices/{light.id}",
        {"room_id": kitchen.id, "regenerate_code": True},
        content_type="application/json",
    )

    assert response.json()["code"] == "L-COC-01"
    assert response.json()["room_id"] == kitchen.id
    # room_id: null quita la estancia
    response = client.patch(f"/api/v1/devices/{light.id}", {"room_id": None}, content_type="application/json")
    assert response.json()["room_id"] is None


def test_delete_device_removes_it_from_actions(client, switch, lights):
    key = switch.buttons.get(index=1)
    set_action(key, PressType.SHORT, ActionType.OFF, lights)

    assert client.delete(f"/api/v1/devices/{lights[0].id}").status_code == 204

    assert not PlacedDevice.objects.filter(pk=lights[0].id).exists()
    assert key.actions.get().targets.count() == 4


def test_put_action_all_off_with_many_loads(client, switch, lights):
    """ "Apagar todo" desde el panel: una tecla, OFF, todas las luces."""
    key = switch.buttons.get(index=6)

    response = put_action(client, key, "SHORT", action_type="OFF", target_ids=[light.id for light in lights])

    assert response.status_code == 200
    assert response.json()["target_ids"] == sorted(light.id for light in lights)
    affected = client.get(f"/api/v1/buttons/{key.id}/affected").json()["device_ids"]
    assert sorted(affected) == sorted(light.id for light in lights)


def test_put_action_replaces_previous(client, switch, lights):
    key = switch.buttons.get(index=1)
    put_action(client, key, "LONG", action_type="ON", target_ids=[lights[0].id])
    put_action(client, key, "LONG", action_type="OFF", target_ids=[lights[1].id, lights[2].id])

    action = ButtonAction.objects.get(button=key, press_type="LONG")
    assert action.action_type == "OFF"
    assert set(action.targets.values_list("id", flat=True)) == {lights[1].id, lights[2].id}


def test_put_action_validation_errors_are_422(client, switch, lights):
    key = switch.buttons.get(index=1)

    dim_on_onoff = put_action(client, key, "SHORT", action_type="DIM_UP", target_ids=[lights[0].id])
    no_targets = put_action(client, key, "SHORT", action_type="OFF", target_ids=[])
    scene_missing = put_action(client, key, "SHORT", action_type="SCENE")

    assert dim_on_onoff.status_code == 422
    assert "regulable" in dim_on_onoff.json()["message"]
    assert no_targets.status_code == 422
    assert scene_missing.status_code == 422
    assert not key.actions.exists()


def test_delete_action(client, switch, lights):
    key = switch.buttons.get(index=2)
    set_action(key, PressType.SHORT, ActionType.ON, lights[:1])

    assert client.delete(f"/api/v1/buttons/{key.id}/actions/SHORT").status_code == 204
    assert not key.actions.exists()


def test_scene_action_highlights_scene_loads(client, switch, lights):
    scene = SceneFactory(project=switch.project, name="Noche")
    for light in lights[:3]:
        scene_target(scene, light, "OFF")
    key = switch.buttons.get(index=3)

    response = put_action(client, key, "LONG", action_type="SCENE", scene_id=scene.id)

    assert response.status_code == 200
    affected = client.get(f"/api/v1/buttons/{key.id}/affected?press_type=LONG").json()["device_ids"]
    assert affected == [light.id for light in lights[:3]]


def test_button_label(client, switch):
    key = switch.buttons.get(index=1)
    response = client.patch(f"/api/v1/buttons/{key.id}", {"label": "Techo"}, content_type="application/json")
    assert response.json()["label"] == "Techo"


@pytest.mark.django_db
def test_scene_crud(client, floor, catalog):
    project = floor.project
    dimmer = place(floor, catalog["dimmer"])
    blind = place(floor, catalog["blind"])
    url = f"/api/v1/projects/{project.id}/scenes"
    body = {
        "name": "Cine",
        "targets": [
            {"device_id": dimmer.id, "command": "DIM_VALUE", "value": 20},
            {"device_id": blind.id, "command": "BLIND_POSITION", "value": 100},
        ],
    }

    created = client.post(url, body, content_type="application/json")
    assert created.status_code == 201
    scene = created.json()
    assert scene["number"] == 1
    assert len(scene["targets"]) == 2

    body["targets"] = [{"device_id": blind.id, "command": "OFF"}]
    updated = client.put(f"/api/v1/scenes/{scene['id']}", body, content_type="application/json").json()
    assert updated["targets"] == [{"device_id": blind.id, "command": "OFF", "value": None}]

    assert client.delete(f"/api/v1/scenes/{scene['id']}").status_code == 204
    assert client.get(url).json() == []


@pytest.mark.django_db
def test_scene_rejects_invalid_targets(client, floor, catalog):
    light = place(floor, catalog["light"])
    response = client.post(
        f"/api/v1/projects/{floor.project_id}/scenes",
        {"name": "Mal", "targets": [{"device_id": light.id, "command": "DIM_VALUE", "value": 50}]},
        content_type="application/json",
    )

    assert response.status_code == 422
    assert light.code in response.json()["message"]
    assert not floor.project.scenes.exists()  # la transacción se deshace entera
