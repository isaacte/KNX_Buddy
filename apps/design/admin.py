from django.contrib import admin

from .models import ButtonAction, PlacedDevice, Scene, SceneTarget, SwitchButton


@admin.register(PlacedDevice)
class PlacedDeviceAdmin(admin.ModelAdmin):
    list_display = ["code", "label", "catalog_device", "floor", "room", "x", "y"]
    list_filter = ["project", "floor", "catalog_device__device_type"]
    search_fields = ["code", "label"]
    autocomplete_fields = ["catalog_device"]


class SceneTargetInline(admin.TabularInline):
    model = SceneTarget
    extra = 0


@admin.register(Scene)
class SceneAdmin(admin.ModelAdmin):
    list_display = ["number", "name", "project"]
    list_filter = ["project"]
    inlines = [SceneTargetInline]


class ButtonActionInline(admin.StackedInline):
    model = ButtonAction
    extra = 0
    filter_horizontal = ["targets"]


@admin.register(SwitchButton)
class SwitchButtonAdmin(admin.ModelAdmin):
    list_display = ["__str__", "label"]
    list_filter = ["placed_device__project"]
    inlines = [ButtonActionInline]


@admin.register(ButtonAction)
class ButtonActionAdmin(admin.ModelAdmin):
    list_display = ["button", "press_type", "action_type", "scene"]
    list_filter = ["press_type", "action_type"]
    filter_horizontal = ["targets"]
