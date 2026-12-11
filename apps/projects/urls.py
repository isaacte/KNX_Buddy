from django.urls import path

from . import views

app_name = "projects"

urlpatterns = [
    path("", views.home, name="home"),
    path("proyectos/nuevo/", views.project_form, name="project_create"),
    path("proyectos/<int:pk>/", views.project_detail, name="detail"),
    path("proyectos/<int:pk>/editar/", views.project_form, name="project_edit"),
    path("proyectos/<int:project_pk>/plantas/nueva/", views.floor_form, name="floor_create"),
    path("plantas/<int:pk>/editar/", views.floor_form, name="floor_edit"),
    path("plantas/<int:pk>/editor/", views.floor_editor, name="floor_editor"),
    path("plantas/<int:floor_pk>/estancias/", views.room_create, name="room_create"),
    path("estancias/<int:pk>/borrar/", views.room_delete, name="room_delete"),
]
