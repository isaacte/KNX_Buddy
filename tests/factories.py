import factory

from apps.catalog.models import CatalogDevice, DeviceSubtype, DeviceType, Manufacturer
from apps.design.models import Scene, SceneTarget
from apps.design.services.placement import place_device
from apps.projects.models import Floor, Project, Room


class ManufacturerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Manufacturer
        django_get_or_create = ["name"]

    name = "Genérico"


class CatalogDeviceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CatalogDevice

    manufacturer = factory.SubFactory(ManufacturerFactory)
    reference = factory.Sequence(lambda n: f"REF-{n}")
    name = factory.LazyAttribute(lambda o: o.reference)
    device_type = DeviceType.LOAD_LIGHT
    subtype = DeviceSubtype.ONOFF

    class Params:
        dimmable = factory.Trait(subtype=DeviceSubtype.DIMMABLE)
        blind = factory.Trait(device_type=DeviceType.LOAD_BLIND, subtype=DeviceSubtype.BLIND)
        switch = factory.Trait(device_type=DeviceType.INPUT_SWITCH, subtype=DeviceSubtype.PUSHBUTTON, buttons_count=6)


class ProjectFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Project

    name = factory.Sequence(lambda n: f"Proyecto {n}")


class FloorFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Floor

    project = factory.SubFactory(ProjectFactory)
    name = "Planta baja"
    code = factory.Sequence(lambda n: f"P{n}")


class RoomFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Room

    floor = factory.SubFactory(FloorFactory)
    name = "Salón"
    code = factory.Sequence(lambda n: f"R{n}")


class SceneFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Scene

    project = factory.SubFactory(ProjectFactory)
    name = factory.Sequence(lambda n: f"Escena {n}")
    number = factory.Sequence(lambda n: (n % 64) + 1)


def scene_target(scene, device, command, value=None):
    target = SceneTarget(scene=scene, placed_device=device, command=command, value=value)
    target.full_clean()
    target.save()
    return target


def place(floor, catalog_device, room=None, **kwargs):
    return place_device(floor, catalog_device, x=kwargs.pop("x", 10), y=kwargs.pop("y", 10), room=room, **kwargs)
