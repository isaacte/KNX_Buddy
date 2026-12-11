import pytest
from django.core.management import call_command

from apps.catalog.models import CatalogDevice, DeviceType


@pytest.mark.django_db
def test_seed_is_idempotent():
    call_command("seed_knx_catalog")
    first = CatalogDevice.objects.count()
    call_command("seed_knx_catalog")
    assert CatalogDevice.objects.count() == first > 0


@pytest.mark.django_db
def test_seed_contains_generic_switches_and_gvs_actuators():
    call_command("seed_knx_catalog")
    generic_buttons = set(
        CatalogDevice.objects.filter(manufacturer__name="Genérico", device_type=DeviceType.INPUT_SWITCH).values_list(
            "buttons_count", flat=True
        )
    )
    assert {2, 4, 6, 8} <= generic_buttons
    gvs_channels = set(
        CatalogDevice.objects.filter(manufacturer__name="GVS Smart", device_type=DeviceType.ACTUATOR).values_list(
            "channels_count", flat=True
        )
    )
    assert {8, 16} <= gvs_channels


@pytest.mark.django_db
def test_catalog_crud_create_from_web(client):
    call_command("seed_knx_catalog")
    manufacturer_id = CatalogDevice.objects.first().manufacturer_id
    response = client.post(
        "/catalogo/nuevo/",
        {
            "manufacturer": manufacturer_id,
            "reference": "NUEVO-1",
            "name": "Pulsador 4T",
            "device_type": "INPUT_SWITCH",
            "subtype": "PUSHBUTTON",
            "din_modules": 0,
            "channels_count": 0,
            "blind_channel_span": 1,
            "buttons_count": 4,
        },
    )
    assert response.status_code == 302
    assert CatalogDevice.objects.filter(reference="NUEVO-1", buttons_count=4).exists()


@pytest.mark.django_db
def test_catalog_rejects_inconsistent_device(client):
    call_command("seed_knx_catalog")
    manufacturer_id = CatalogDevice.objects.first().manufacturer_id
    response = client.post(
        "/catalogo/nuevo/",
        {
            "manufacturer": manufacturer_id,
            "reference": "MAL",
            "name": "Actuador sin canales",
            "device_type": "ACTUATOR",
            "subtype": "SWITCHING",
            "din_modules": 4,
            "channels_count": 0,
            "blind_channel_span": 1,
            "buttons_count": 0,
        },
    )
    assert response.status_code == 200
    assert not CatalogDevice.objects.filter(reference="MAL").exists()
