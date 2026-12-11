"""API del diseñador de cuadro DIN (M5)."""

from apps.panel.models import ChannelAssignment
from apps.panel.services import assignment as svc
from apps.panel.services import layout

J = "application/json"


def test_project_panel_page_creates_default_panel(client, floor):
    response = client.get(f"/proyectos/{floor.project_id}/cuadro/")
    panel = floor.project.panels.get()
    assert response.status_code == 302
    assert response.url == f"/cuadros/{panel.id}/"
    assert client.get(response.url).status_code == 200
    client.get(f"/proyectos/{floor.project_id}/cuadro/")
    assert floor.project.panels.count() == 1


def test_layout_returns_full_state(client, rail, din_catalog, lights, switch):
    actuator = layout.place_module(rail, din_catalog["multi8"])
    mcb = layout.place_module(rail, din_catalog["mcb"])
    svc.assign(lights[0], actuator, protection=mcb)

    data = client.get(f"/api/v1/panels/{rail.panel_id}/layout").json()

    assert [r["capacity_modules"] for r in data["rails"]] == [18, 18]
    assert {m["code"]: (m["position"], m["width"]) for m in data["modules"]} == {"KA1": (0, 4), "Q1": (4, 2)}
    assert data["assignments"] == [
        {
            "load_id": lights[0].id,
            "actuator_id": actuator.id,
            "channel": 1,
            "channel_label": "A",
            "span": 1,
            "protection_id": mcb.id,
        }
    ]
    assert switch.id not in {d["id"] for d in data["loads"]}  # los pulsadores no son cargas
    assert data["unassigned_ids"] == [light.id for light in lights[1:]]
    assert {c["reference"] for c in data["catalog"]} == {c.reference for c in din_catalog.values()}


def test_place_module_validates_gaps(client, rail, din_catalog):
    url = f"/api/v1/rails/{rail.id}/modules"
    first = client.post(url, {"catalog_device_id": din_catalog["sw16"].id}, content_type=J)
    assert first.status_code == 201
    assert (first.json()["position"], first.json()["code"]) == (0, "KA1")

    overlap = client.post(url, {"catalog_device_id": din_catalog["mcb"].id, "position": 7}, content_type=J)
    assert overlap.status_code == 422
    assert overlap.json()["field"] == "position"

    overflow = client.post(url, {"catalog_device_id": din_catalog["sw8"].id, "position": 16}, content_type=J)
    assert overflow.status_code == 422
    assert "No cabe" in overflow.json()["message"]


def test_move_module_between_rails(client, panel, din_catalog):
    rail1, rail2 = panel.rails.all()
    module = layout.place_module(rail1, din_catalog["sw8"])
    response = client.patch(f"/api/v1/modules/{module.id}", {"rail_id": rail2.id, "position": 3}, content_type=J)
    assert response.status_code == 200
    assert (response.json()["rail_id"], response.json()["position"]) == (rail2.id, 3)

    layout.place_module(rail1, din_catalog["sw16"])
    clash = client.patch(f"/api/v1/modules/{module.id}", {"rail_id": rail1.id, "position": 6}, content_type=J)
    assert clash.status_code == 422


def test_rails_add_resize_delete(client, panel, din_catalog):
    created = client.post(f"/api/v1/panels/{panel.id}/rails", {"capacity_modules": 24}, content_type=J).json()
    assert (created["order"], created["capacity_modules"]) == (3, 24)
    layout.place_module(panel.rails.get(order=3), din_catalog["sw16"], position=14)
    shrink = client.patch(f"/api/v1/rails/{created['id']}", {"capacity_modules": 18}, content_type=J)
    assert shrink.status_code == 422
    assert client.delete(f"/api/v1/rails/{created['id']}").status_code == 204
    assert panel.rails.count() == 2


def test_assignment_endpoints_drive_pending_list(client, floor, rail, din_catalog, lights):
    actuator = layout.place_module(rail, din_catalog["sw8"])
    mcb = layout.place_module(rail, din_catalog["mcb"])
    pending_url = f"/api/v1/projects/{floor.project_id}/unassigned-loads"
    assert len(client.get(pending_url).json()) == 5

    put = client.put(
        f"/api/v1/loads/{lights[0].id}/assignment",
        {"actuator_id": actuator.id, "protection_id": mcb.id},
        content_type=J,
    )
    assert put.status_code == 200
    assert (put.json()["channel"], put.json()["protection_id"]) == (1, mcb.id)
    assert [d["code"] for d in client.get(pending_url).json()] == [light.code for light in lights[1:]]

    clash = client.put(
        f"/api/v1/loads/{lights[1].id}/assignment", {"actuator_id": actuator.id, "channel": 1}, content_type=J
    )
    assert clash.status_code == 422
    assert clash.json()["field"] == "channel"

    free = client.get(f"/api/v1/modules/{actuator.id}/free-channels").json()
    assert free["channels"] == [2, 3, 4, 5, 6, 7, 8]

    no_prot = client.put(f"/api/v1/loads/{lights[0].id}/protection", {"protection_id": None}, content_type=J)
    assert no_prot.json()["protection_id"] is None

    assert client.delete(f"/api/v1/loads/{lights[0].id}/assignment").status_code == 204
    assert not ChannelAssignment.objects.exists()
    assert len(client.get(pending_url).json()) == 5


def test_free_channels_for_blind_on_multifunction(client, rail, din_catalog, floor, room, catalog):
    from .factories import place

    multi = layout.place_module(rail, din_catalog["multi8"])
    blind = place(floor, catalog["blind"], room)
    data = client.get(f"/api/v1/modules/{multi.id}/free-channels?load_id={blind.id}").json()
    assert (data["span"], data["channels"]) == (2, [1, 3, 5, 7])


def test_upstream_protection(client, rail, din_catalog):
    rcd = layout.place_module(rail, din_catalog["rcd"])
    mcb = layout.place_module(rail, din_catalog["mcb"])
    ok = client.patch(f"/api/v1/modules/{mcb.id}", {"upstream_id": rcd.id}, content_type=J)
    assert ok.json()["upstream_id"] == rcd.id
    cycle = client.patch(f"/api/v1/modules/{rcd.id}", {"upstream_id": mcb.id}, content_type=J)
    assert cycle.status_code == 422
    cleared = client.patch(f"/api/v1/modules/{mcb.id}", {"upstream_id": None}, content_type=J)
    assert cleared.json()["upstream_id"] is None
