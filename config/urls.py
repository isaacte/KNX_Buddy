from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from .api import api

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", api.urls),
    path("catalogo/", include("apps.catalog.urls")),
    path("", include("apps.panel.urls")),
    path("", include("apps.projects.urls")),
]

# Planos subidos. Detrás de un proxy (nginx/caddy) se puede poner DJANGO_SERVE_MEDIA=0 y servir el volumen.
if settings.SERVE_MEDIA:
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]
