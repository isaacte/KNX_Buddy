from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("proyectos/<int:project_pk>/cuadro/", views.project_panel, name="project_panel"),
    path("cuadros/<int:pk>/", views.panel_editor, name="editor"),
]
