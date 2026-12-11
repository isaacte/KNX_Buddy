from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import ProtectedError

from apps.catalog.models import CatalogDevice, Manufacturer
from apps.catalog.seed_data import DEVICES, MANUFACTURERS


class Command(BaseCommand):
    help = "Carga o actualiza el catálogo KNX inicial (genéricos y GVS Smart). Idempotente por fabricante + referencia."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Borra antes los modelos del seed que no estén en uso en ningún proyecto.",
        )

    @transaction.atomic
    def handle(self, *args, reset=False, **options):
        if reset:
            removed = 0
            for device in CatalogDevice.objects.filter(is_seed=True):
                try:
                    device.delete()
                    removed += 1
                except ProtectedError:
                    pass
            self.stdout.write(f"--reset: {removed} modelos del seed borrados.")

        manufacturers = {}
        for data in MANUFACTURERS:
            obj, _ = Manufacturer.objects.update_or_create(name=data["name"], defaults=data)
            manufacturers[obj.name] = obj

        created = updated = 0
        for raw in DEVICES:
            data = dict(raw)
            manufacturer = manufacturers[data.pop("manufacturer")]
            reference = data.pop("reference")
            device = CatalogDevice.objects.filter(manufacturer=manufacturer, reference=reference).first()
            if device is None:
                device = CatalogDevice(manufacturer=manufacturer, reference=reference)
                created += 1
            else:
                updated += 1
            for field, value in data.items():
                setattr(device, field, value)
            device.is_seed = True
            device.full_clean()
            device.save()

        self.stdout.write(self.style.SUCCESS(f"Catálogo KNX: {created} creados, {updated} actualizados."))
