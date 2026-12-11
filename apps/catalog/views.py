from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CatalogDeviceForm, KnxprodImportForm
from .knxprod.importer import import_products
from .knxprod.parser import KnxprodError, parse_knxprod
from .models import CatalogDevice, DeviceType, Manufacturer


def device_list(request):
    qs = CatalogDevice.objects.select_related("manufacturer")
    q = request.GET.get("q", "").strip()
    device_type = request.GET.get("type", "")
    manufacturer = request.GET.get("manufacturer", "")
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(name__icontains=q) | Q(description__icontains=q))
    if device_type:
        qs = qs.filter(device_type=device_type)
    if manufacturer:
        qs = qs.filter(manufacturer_id=manufacturer)
    if request.GET.get("review"):
        qs = qs.filter(extra__needs_review=True)
    page = Paginator(qs, 100).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    context = {
        "devices": page.object_list,
        "page": page,
        "querystring": params.urlencode(),
        "device_types": DeviceType.choices,
        "manufacturers": Manufacturer.objects.all(),
        "filters": {"q": q, "type": device_type, "manufacturer": manufacturer, "review": request.GET.get("review", "")},
    }
    # HTMX: al filtrar solo se re-renderiza la tabla.
    template = "catalog/_device_table.html" if request.headers.get("HX-Request") else "catalog/device_list.html"
    return render(request, template, context)


def device_form(request, pk=None):
    device = get_object_or_404(CatalogDevice, pk=pk) if pk else None
    form = CatalogDeviceForm(request.POST or None, instance=device)
    if request.method == "POST" and form.is_valid():
        device = form.save()
        messages.success(request, f"Guardado {device.reference}.")
        return redirect("catalog:list")
    return render(request, "catalog/device_form.html", {"form": form, "device": device})


def knxprod_import(request):
    """Sube uno o varios .knxprod y muestra el resultado de la importación."""
    form = KnxprodImportForm(request.POST or None, request.FILES or None)
    results = []
    if request.method == "POST" and form.is_valid():
        for upload in form.cleaned_data["files"]:
            try:
                products = parse_knxprod(upload)
            except KnxprodError as exc:
                results.append({"file": upload.name, "error": str(exc)})
                continue
            report = import_products(
                products,
                manufacturer_name=form.cleaned_data["manufacturer"] or None,
                overwrite=form.cleaned_data["overwrite"],
                source_name=upload.name,
            )
            results.append({"file": upload.name, "report": report})
    return render(request, "catalog/knxprod_import.html", {"form": form, "results": results})
