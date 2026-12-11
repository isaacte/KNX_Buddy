from django.shortcuts import get_object_or_404, redirect, render

from apps.projects.models import Project

from .models import Panel
from .services.layout import create_panel


def project_panel(request, project_pk):
    """Entrada desde el proyecto: abre el primer cuadro o crea "Cuadro general" con 2 carriles de 18U."""
    project = get_object_or_404(Project, pk=project_pk)
    panel = project.panels.order_by("id").first() or create_panel(project)
    return redirect("panel:editor", pk=panel.pk)


def panel_editor(request, pk):
    panel = get_object_or_404(Panel.objects.select_related("project"), pk=pk)
    return render(request, "panel/panel_editor.html", {"panel": panel, "project": panel.project})
