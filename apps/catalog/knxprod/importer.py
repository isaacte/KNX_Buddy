"""Guarda en ``CatalogDevice`` los productos leídos de un .knxprod.

Idempotente por fabricante + referencia (OrderNumber). Un modelo que ya existía y no venía de un
.knxprod (creado a mano o por el seed) no se toca salvo con ``overwrite=True``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.catalog.models import CatalogDevice, Manufacturer

from .classify import classify
from .parser import KnxProduct

SOURCE = "knxprod"
KNXORG_SOURCE = "knxorg"
# Qué importaciones pueden actualizar un modelo según su origen: el .knxprod trae mejores datos que
# el listado de knx.org, así que puede sustituirlo, pero no al revés.
UPDATABLE = {SOURCE: {SOURCE, KNXORG_SOURCE}, KNXORG_SOURCE: {KNXORG_SOURCE}}


@dataclass
class ImportReport:
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    needs_review: list[str] = field(default_factory=list)
    skipped_existing: list[str] = field(default_factory=list)
    unclassified: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)

    @property
    def imported(self) -> int:
        return len(self.created) + len(self.updated)

    @property
    def sections(self) -> list[tuple[str, list[str]]]:
        return [
            ("Para revisar", self.needs_review),
            ("Creados", self.created),
            ("Actualizados", self.updated),
            ("Sin tipo compatible (no importados)", self.unclassified),
            ("Ya existían con otro origen (no tocados)", self.skipped_existing),
            ("Con errores", self.invalid),
        ]

    def summary(self) -> str:
        return (
            f"{len(self.created)} creados, {len(self.updated)} actualizados "
            f"({len(self.needs_review)} para revisar), {len(self.unclassified)} sin tipo compatible, "
            f"{len(self.skipped_existing)} ya existían con otro origen, {len(self.invalid)} con errores."
        )


def _label(p: KnxProduct) -> str:
    return f"{p.order_number or p.product_id} · {p.text}"


@transaction.atomic
def import_products(
    products: list[KnxProduct],
    *,
    manufacturer_name: str | None = None,
    overwrite: bool = False,
    source_name: str = "",
    dry_run: bool = False,
    source: str = SOURCE,
) -> ImportReport:
    """Crea o actualiza los modelos de catálogo. ``manufacturer_name`` fuerza el fabricante
    (útil para que «GVS» del .knxprod caiga en el «GVS Smart» del seed)."""
    report = ImportReport()
    manufacturers: dict[str, Manufacturer] = {}
    seen: set[tuple[str, str]] = set()

    for product in products:
        label = _label(product)
        reference = (product.order_number or product.product_id)[:60]
        name = manufacturer_name or product.manufacturer_name
        if (name, reference) in seen:
            continue  # el mismo producto con varios programas de aplicación
        seen.add((name, reference))

        result = classify(product)
        if result is None:
            report.unclassified.append(label)
            continue
        result.review += product.review_hints

        if name not in manufacturers:
            manufacturers[name] = Manufacturer.objects.get_or_create(name=name[:80])[0]
        manufacturer = manufacturers[name]

        device = CatalogDevice.objects.filter(manufacturer=manufacturer, reference=reference).first()
        is_new = device is None
        if device is None:
            device = CatalogDevice(manufacturer=manufacturer, reference=reference)
        elif device.extra.get("source") not in UPDATABLE[source] and not overwrite:
            report.skipped_existing.append(label)  # creado a mano, por el seed o con mejores datos
            continue

        device.name = (product.text or product.hardware_name or reference)[:120]
        device.description = " › ".join(product.catalog_sections)
        device.device_type = result.device_type
        device.subtype = result.subtype
        device.din_modules = result.din_modules
        device.channels_count = result.channels_count
        device.buttons_count = result.buttons_count
        device.blind_channel_span = result.blind_channel_span
        device.extra = {
            **(device.extra or {}),
            "source": source,
            "source_file": source_name,
            "knx_manufacturer_id": product.manufacturer_id,
            "knx_product_id": product.product_id,
            "url": product.source_url,
            "hardware_name": product.hardware_name,
            "width_mm": product.width_mm,
            "bus_current_ma": product.bus_current_ma,
            "needs_review": bool(result.review),
            "review_note": " ".join(result.review),
        }
        try:
            device.full_clean()
        except ValidationError as exc:
            report.invalid.append(f"{label}: {'; '.join(exc.messages)}")
            continue
        if not dry_run:
            device.save()
        (report.created if is_new else report.updated).append(label)
        if result.review:
            report.needs_review.append(label)

    if dry_run:
        transaction.set_rollback(True)
    return report
