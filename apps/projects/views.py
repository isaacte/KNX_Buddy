from django.shortcuts import render

from apps.catalog.models import CatalogDevice

from .models import Project


def home(request):
    return render(
        request,
        "projects/home.html",
        {
            "projects": Project.objects.all()[:50],
            "catalog_count": CatalogDevice.objects.count(),
        },
    )
