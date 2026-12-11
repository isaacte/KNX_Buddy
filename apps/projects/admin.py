from django.contrib import admin

from .models import Floor, Project, Room


class FloorInline(admin.TabularInline):
    model = Floor
    extra = 0
    fields = ["name", "code", "order", "plan_image", "scale_px_per_m"]


class RoomInline(admin.TabularInline):
    model = Room
    extra = 0
    fields = ["name", "code", "order"]


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "ga_scheme", "updated_at"]
    search_fields = ["name"]
    inlines = [FloorInline]


@admin.register(Floor)
class FloorAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "project", "order"]
    list_filter = ["project"]
    inlines = [RoomInline]


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "floor"]
    list_filter = ["floor__project"]
