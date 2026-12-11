from django.contrib import admin

from .models import CatalogDevice, Manufacturer


@admin.register(Manufacturer)
class ManufacturerAdmin(admin.ModelAdmin):
    list_display = ["name", "website"]
    search_fields = ["name"]


@admin.register(CatalogDevice)
class CatalogDeviceAdmin(admin.ModelAdmin):
    list_display = [
        "reference",
        "name",
        "manufacturer",
        "device_type",
        "subtype",
        "din_modules",
        "channels_count",
        "buttons_count",
        "is_seed",
    ]
    list_filter = ["manufacturer", "device_type", "subtype", "is_seed"]
    search_fields = ["reference", "name", "description"]
