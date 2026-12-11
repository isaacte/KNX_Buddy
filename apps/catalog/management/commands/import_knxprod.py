from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.knxprod.importer import import_products
from apps.catalog.knxprod.parser import KnxprodError, parse_knxprod


class Command(BaseCommand):
    help = (
        "Importa al catálogo los productos de ficheros .knxprod (o .knxproj, o ZIP con .knxprod) descargados "
        "de la web del fabricante. Idempotente por fabricante + referencia."
    )

    def add_arguments(self, parser):
        parser.add_argument("paths", nargs="+", help="Ficheros .knxprod/.knxproj/.zip o carpetas que los contengan.")
        parser.add_argument("--manufacturer", help="Nombre de fabricante a usar (p. ej. «GVS Smart»).")
        parser.add_argument(
            "--overwrite", action="store_true", help="Sobrescribe modelos existentes creados a mano o por el seed."
        )
        parser.add_argument("--dry-run", action="store_true", help="Muestra lo que haría sin guardar nada.")
        parser.add_argument("--list", action="store_true", dest="show_list", help="Lista cada producto.")

    def handle(self, *args, paths, manufacturer=None, overwrite=False, dry_run=False, show_list=False, **options):
        files: list[Path] = []
        for raw in paths:
            path = Path(raw)
            if path.is_dir():
                files += sorted(p for p in path.rglob("*") if p.suffix.lower() in {".knxprod", ".knxproj", ".zip"})
            elif path.is_file():
                files.append(path)
            else:
                raise CommandError(f"No existe: {path}")
        if not files:
            raise CommandError("No se ha encontrado ningún .knxprod/.knxproj/.zip.")

        for path in files:
            try:
                products = parse_knxprod(str(path))
            except KnxprodError as exc:
                self.stderr.write(self.style.ERROR(f"{path.name}: {exc}"))
                continue
            report = import_products(
                products, manufacturer_name=manufacturer, overwrite=overwrite, source_name=path.name, dry_run=dry_run
            )
            prefix = "[simulación] " if dry_run else ""
            self.stdout.write(self.style.SUCCESS(f"{prefix}{path.name}: {report.summary()}"))
            if show_list:
                for title, items in report.sections:
                    for item in items:
                        self.stdout.write(f"  {title}: {item}")
