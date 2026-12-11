from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.device_list, name="list"),
    path("nuevo/", views.device_form, name="create"),
    path("importar/", views.knxprod_import, name="import"),
    path("<int:pk>/editar/", views.device_form, name="edit"),
]
