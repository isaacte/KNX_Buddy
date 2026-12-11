from django.contrib import admin

from .models import GroupAddress, GroupRange


@admin.register(GroupRange)
class GroupRangeAdmin(admin.ModelAdmin):
    list_display = ["__str__", "project"]
    list_filter = ["project"]


@admin.register(GroupAddress)
class GroupAddressAdmin(admin.ModelAdmin):
    list_display = ["address", "name", "dpt", "function", "project", "locked"]
    list_filter = ["project", "function", "dpt", "locked"]
    search_fields = ["name"]
    filter_horizontal = ["listeners"]
