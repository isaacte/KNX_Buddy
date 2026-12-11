import pytest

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
