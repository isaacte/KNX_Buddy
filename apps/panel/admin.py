from django.contrib import admin

from .models import ChannelAssignment, DinRail, Panel, PanelModule


class DinRailInline(admin.TabularInline):
    model = DinRail
    extra = 0


@admin.register(Panel)
class PanelAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "project"]
    inlines = [DinRailInline]


class PanelModuleInline(admin.TabularInline):
    model = PanelModule
    extra = 0


@admin.register(DinRail)
class DinRailAdmin(admin.ModelAdmin):
    list_display = ["__str__", "capacity_modules"]
    inlines = [PanelModuleInline]


@admin.register(PanelModule)
class PanelModuleAdmin(admin.ModelAdmin):
    list_display = ["__str__", "catalog_device", "rail", "position"]


@admin.register(ChannelAssignment)
class ChannelAssignmentAdmin(admin.ModelAdmin):
    list_display = ["load", "actuator", "channel", "protection"]
