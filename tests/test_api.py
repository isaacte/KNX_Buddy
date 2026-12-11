import pytest

from apps.design.models import ActionType, PressType
from apps.design.services.mapping import set_action


@pytest.mark.django_db
def test_health_and_docs(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get("/api/v1/docs").status_code == 200


def test_button_affected_endpoint(client, switch, lights):
    key = switch.buttons.get(index=6)
    set_action(key, PressType.SHORT, ActionType.OFF, lights)

    data = client.get(f"/api/v1/buttons/{key.id}/affected").json()

    assert data == {"button_id": key.id, "device_ids": [light.id for light in lights]}


@pytest.mark.django_db
def test_pages_render(client):
    assert client.get("/").status_code == 200
    assert client.get("/catalogo/").status_code == 200
    assert client.get("/catalogo/", HTTP_HX_REQUEST="true").status_code == 200
