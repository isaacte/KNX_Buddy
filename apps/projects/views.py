from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import CatalogDevice

from .forms import FloorForm, ProjectForm, RoomForm
from .models import Floor, Project, Room


def home(request):
    return render(
        request,
        "projects/home.html",
        {
            "projects": Project.objects.all()[:50],
            "catalog_count": CatalogDevice.objects.count(),
        },
    )


def project_form(request, pk=None):
    project = get_object_or_404(Project, pk=pk) if pk else None
    form = ProjectForm(request.POST or None, instance=project)
    if request.method == "POST" and form.is_valid():
        project = form.save()
        messages.success(request, f"Guardado {project.name}.")
        return redirect("projects:detail", pk=project.pk)
    return render(request, "projects/project_form.html", {"form": form, "project": project})


def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)
    floors = list(project.floors.annotate(device_count=Count("devices")).prefetch_related("rooms"))
    for floor in floors:
        floor.room_form = RoomForm(floor=floor)
    return render(request, "projects/project_detail.html", {"project": project, "floors": floors})


def floor_form(request, pk=None, project_pk=None):
    floor = get_object_or_404(Floor.objects.select_related("project"), pk=pk) if pk else None
    project = floor.project if floor else get_object_or_404(Project, pk=project_pk)
    form = FloorForm(request.POST or None, request.FILES or None, instance=floor, project=project)
    if request.method == "POST" and form.is_valid():
        floor = form.save()
        messages.success(request, f"Guardada la planta {floor.name}.")
        return redirect("projects:detail", pk=project.pk)
    return render(request, "projects/floor_form.html", {"form": form, "floor": floor, "project": project})


def _rooms_partial(request, floor, form=None):
    return render(
        request,
        "projects/_rooms.html",
        {"floor": floor, "rooms": floor.rooms.all(), "room_form": form or RoomForm(floor=floor)},
    )


@require_POST
def room_create(request, floor_pk):
    floor = get_object_or_404(Floor, pk=floor_pk)
    form = RoomForm(request.POST, floor=floor)
    if form.is_valid():
        form.save()
        form = None
    return _rooms_partial(request, floor, form)


@require_POST
def room_delete(request, pk):
    room = get_object_or_404(Room.objects.select_related("floor"), pk=pk)
    floor = room.floor
    room.delete()
    return _rooms_partial(request, floor)


def floor_editor(request, pk):
    floor = get_object_or_404(Floor.objects.select_related("project"), pk=pk)
    return render(
        request,
        "design/floor_editor.html",
        {"floor": floor, "project": floor.project, "floors": floor.project.floors.all()},
    )
