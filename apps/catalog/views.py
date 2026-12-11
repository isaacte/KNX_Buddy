from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import CatalogDeviceForm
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
    context = {
        "devices": qs,
        "device_types": DeviceType.choices,
        "manufacturers": Manufacturer.objects.all(),
        "filters": {"q": q, "type": device_type, "manufacturer": manufacturer},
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
