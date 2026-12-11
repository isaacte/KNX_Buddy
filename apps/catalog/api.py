from ninja import ModelSchema, Router

from .models import CatalogDevice

router = Router(tags=["catálogo"])


class CatalogDeviceOut(ModelSchema):
    manufacturer: str

    class Meta:
        model = CatalogDevice
        fields = [
            "id",
            "reference",
            "name",
            "device_type",
            "subtype",
            "din_modules",
            "channels_count",
            "blind_channel_span",
            "buttons_count",
        ]

    @staticmethod
    def resolve_manufacturer(obj):
        return obj.manufacturer.name


@router.get("/devices", response=list[CatalogDeviceOut])
def list_devices(request, device_type: str | None = None):
    qs = CatalogDevice.objects.select_related("manufacturer")
    if device_type:
        qs = qs.filter(device_type=device_type)
    return qs
