from django.core.management.base import BaseCommand, CommandError

from apps.catalog.knxorg import MIN_DELAY_S, Client, KnxOrgError, find_manufacturers, iter_devices
from apps.catalog.knxprod.importer import KNXORG_SOURCE, import_products


class Command(BaseCommand):
    help = (
        "Importa al catálogo los dispositivos de un fabricante desde el listado público de knx.org/devices. "
        "Solo para uso personal: va despacio (≥1 s entre peticiones), respeta robots.txt y exige fabricante. "
        "Los datos son pobres (sin ancho, canales ni teclas): si tienes el .knxprod, usa import_knxprod."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--manufacturer",
            "-m",
            action="append",
            required=True,
            help="Fabricante tal y como aparece en knx.org (p. ej. GVS, «MDT technologies»). Repetible.",
        )
        parser.add_argument("--as", dest="as_name", help="Guardar con este nombre de fabricante (p. ej. «GVS Smart»).")
        parser.add_argument(
            "--delay", type=float, default=MIN_DELAY_S, help=f"Segundos entre peticiones (mín. {MIN_DELAY_S})."
        )
        parser.add_argument("--limit", type=int, help="Máximo de fichas por fabricante (para probar).")
        parser.add_argument("--overwrite", action="store_true", help="Sobrescribe modelos de otro origen.")
        parser.add_argument("--dry-run", action="store_true", help="Descarga y clasifica sin guardar.")
        parser.add_argument("--list", action="store_true", dest="show_list", help="Lista cada producto.")

    def handle(
        self,
        *args,
        manufacturer,
        as_name=None,
        delay=MIN_DELAY_S,
        limit=None,
        overwrite=False,
        dry_run=False,
        show_list=False,
        **options,
    ):
        client = Client(delay=delay)
        for query in manufacturer:
            try:
                matches = find_manufacturers(client, query)
            except KnxOrgError as exc:
                raise CommandError(str(exc)) from exc
            if len(matches) != 1:
                names = ", ".join(sorted(matches.values())) or "ninguno"
                raise CommandError(f"«{query}» coincide con {len(matches)} fabricantes en knx.org: {names}.")
            mid, mname = next(iter(matches.items()))
            self.stdout.write(f"{mname}: descargando fichas de knx.org (≥{client.delay:g} s por petición)…")

            products = []
            try:
                for device in iter_devices(client, mid, limit=limit):
                    if device.manufacturer.lower() != mname.lower():
                        continue  # tarjetas destacadas de otros fabricantes que aparecen en el listado
                    products.append(device.to_product())
                    if options.get("verbosity", 1) > 1:
                        self.stdout.write(f"  {device.order_number} · {device.name}")
            except KnxOrgError as exc:
                raise CommandError(str(exc)) from exc
            except OSError as exc:
                self.stderr.write(self.style.ERROR(f"Error de red tras {len(products)} fichas: {exc}"))

            report = import_products(
                products,
                manufacturer_name=as_name or mname,
                overwrite=overwrite,
                source_name="knx.org",
                dry_run=dry_run,
                source=KNXORG_SOURCE,
            )
            prefix = "[simulación] " if dry_run else ""
            self.stdout.write(self.style.SUCCESS(f"{prefix}{mname} ({len(products)} fichas): {report.summary()}"))
            if show_list:
                for title, items in report.sections:
                    for item in items:
                        self.stdout.write(f"  {title}: {item}")
