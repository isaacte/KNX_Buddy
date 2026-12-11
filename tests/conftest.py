import pytest

from apps.catalog.models import DeviceSubtype, DeviceType
from apps.panel.services import layout

from .factories import CatalogDeviceFactory, FloorFactory, RoomFactory, place


@pytest.fixture
def floor(db):
    return FloorFactory(code="PB")


@pytest.fixture
def room(floor):
    return RoomFactory(floor=floor, code="SAL", name="Salón")


@pytest.fixture
def catalog(db):
    """Modelos de catálogo mínimos: luz on/off, regulable, persiana y pulsador de 6 teclas."""
    return {
        "light": CatalogDeviceFactory(reference="LUZ"),
        "dimmer": CatalogDeviceFactory(reference="DIM", dimmable=True),
        "blind": CatalogDeviceFactory(reference="PERS", blind=True),
        "switch6": CatalogDeviceFactory(reference="P6", switch=True, buttons_count=6),
    }


@pytest.fixture
def switch(floor, room, catalog):
    return place(floor, catalog["switch6"], room)


@pytest.fixture
def lights(floor, room, catalog):
    """Cinco luces on/off en el salón: L-SAL-01 … L-SAL-05."""
    return [place(floor, catalog["light"], room) for _ in range(5)]


def din(subtype, device_type, width, **kwargs):
    return CatalogDeviceFactory(device_type=device_type, subtype=subtype, din_modules=width, **kwargs)


@pytest.fixture
def din_catalog(db):
    return {
        "mcb": din(DeviceSubtype.MCB, DeviceType.PROTECTION, 2, rated_current_a=10),
        "rcd": din(DeviceSubtype.RCD, DeviceType.PROTECTION, 2),
        "sw8": din(DeviceSubtype.SWITCHING, DeviceType.ACTUATOR, 4, channels_count=8),
        "sw16": din(DeviceSubtype.SWITCHING, DeviceType.ACTUATOR, 8, channels_count=16),
        "dim4": din(DeviceSubtype.DIMMING, DeviceType.ACTUATOR, 4, channels_count=4),
        "shutter4": din(DeviceSubtype.SHUTTER, DeviceType.ACTUATOR, 4, channels_count=4),
        "multi8": din(DeviceSubtype.MULTIFUNCTION, DeviceType.ACTUATOR, 4, channels_count=8, blind_channel_span=2),
        "psu": din(DeviceSubtype.POWER_SUPPLY, DeviceType.SYSTEM, 4),
    }


@pytest.fixture
def panel(floor):
    return layout.create_panel(floor.project, rails=2, capacity=18)


@pytest.fixture
def rail(panel):
    return panel.rails.get(order=1)
