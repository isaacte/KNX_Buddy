"""Importador del listado de knx.org con HTML sintético que imita la estructura de la web (dic. 2026)."""

import io

import pytest
from django.core.management import call_command

from apps.catalog import knxorg
from apps.catalog.knxorg import Client, KnxOrgError, find_manufacturers, iter_devices, parse_device
from apps.catalog.knxprod.importer import KNXORG_SOURCE, import_products
from apps.catalog.models import CatalogDevice, DeviceSubtype, DeviceType

ROBOTS = "User-agent: *\nDisallow: /admin/\nDisallow: /search/\n"

DEVICES_PAGE = """<main>
<div class="js-form-item form-item">
  <input type="checkbox" id="edit-m-24" name="field_device_manufacturer_target_id[24]" value="24" class="form-checkbox">
  <label for="edit-m-24" class="option">Demo</label></div>
<div class="js-form-item form-item">
  <input type="checkbox" id="edit-m-25" name="field_device_manufacturer_target_id[25]" value="25" class="form-checkbox">
  <label for="edit-m-25" class="option">Demo Systems &amp; Co</label></div>
<div class="js-form-item form-item">
  <input type="checkbox" id="edit-m-26" name="field_device_manufacturer_target_id[26]" value="26" class="form-checkbox">
  <label for="edit-m-26" class="option">Otra</label></div>
</main>"""


def card(slug, title, maker="Demo"):
    return (
        f'<article class="node-device-card">\n  <a class="node-device-card__wrapper" href="/devices/{slug}">'
        f"<div class='node-device-card__content'><h4>{title}</h4><span>{maker}</span></div></a></article>"
    )


def listing(cards, total):
    return f"<main><p>{total} Results</p>{''.join(cards)}</main>"


def detail(name, order, rail, desc, maker="Demo", app=""):
    return f"""<main><div class="hero-header__header--device">
  <img class="hero-header__device-logo" src="/x.png" title="{maker}" alt="{maker}">
  <h1 class="">{name}</h1><span>{order}</span>
  <div class="rte-field"><p>{desc}</p></div></div>
<table class="project-details-table"><tbody>
  <tr>
      <td>Catalog Item Name</td>
      <td>{name}</td>
  </tr>
  <tr>
      <td>Application Program Name</td>
      <td>{app}</td>
  </tr>
  <tr>
    <td>Order Number</td>
    <td>{order}</td>
  </tr>
  <tr>
    <td>Rail Mounted</td>
    <td>{rail}</td>
  </tr>
</tbody></table></main>"""


SITE = {
    "/robots.txt": ROBOTS,
    "/devices": DEVICES_PAGE,
    "page0": listing(
        [card("sa", "Switch Actuator, 8-Fold"), card("pb", "Push button 6-fold"), card("x", "Ajeno", "Otra")], 4
    ),
    "page1": listing([card("bi", "Binary Input, 4-Fold")], 4),
    "/devices/sa": detail(
        "Switch Actuator, 8-Fold, 16A", "SA-08", "Yes", "8 outputs. Dimensions 72x90x64 mm.", app="Switch 8-fold/1.0"
    ),
    "/devices/pb": detail("Push button 6-fold", "PB-06", "No", "Glass push button."),
    "/devices/x": detail("Ajeno", "X-1", "Yes", "Switch actuator 4-fold", maker="Otra"),
    "/devices/bi": detail("Binary Input, 4-Fold", "BI-04", "Yes", "Binary input."),
}


class FakeSite:
    def __init__(self):
        self.requests: list[str] = []

    def __call__(self, url: str) -> str:
        path = url.removeprefix("https://www.knx.org")
        self.requests.append(path)
        if path.startswith("/devices?"):
            return SITE["page1" if path.endswith("&page=1") else "page0"]
        return SITE[path]


@pytest.fixture
def site(monkeypatch):
    fake = FakeSite()
    monkeypatch.setattr(knxorg.time, "sleep", lambda s: None)
    return fake


def test_parse_device_reads_table_description_and_width():
    d = parse_device(SITE["/devices/sa"], "https://www.knx.org/devices/sa")
    assert (d.name, d.order_number, d.manufacturer, d.is_rail_mounted) == (
        "Switch Actuator, 8-Fold, 16A",
        "SA-08",
        "Demo",
        True,
    )
    assert d.application_program == "Switch 8-fold/1.0"
    assert d.width_mm() == 72
    p = d.to_product()
    assert p.review_hints and p.source_url.endswith("/devices/sa")


def test_find_manufacturers_prefers_exact_match(site):
    client = Client(fetch=site)
    assert find_manufacturers(client, "demo") == {"24": "Demo"}
    assert set(find_manufacturers(client, "dem").values()) == {"Demo", "Demo Systems & Co"}


def test_iter_devices_pages_until_total_and_respects_limit(site):
    client = Client(fetch=site)
    names = [d.name for d in iter_devices(client, "24")]
    assert names == ["Switch Actuator, 8-Fold, 16A", "Push button 6-fold", "Ajeno", "Binary Input, 4-Fold"]
    assert sum(r.startswith("/devices?") for r in site.requests) == 2
    assert len(list(iter_devices(Client(fetch=FakeSite()), "24", limit=1))) == 1


def test_client_enforces_min_delay_and_robots(monkeypatch):
    sleeps = []
    monkeypatch.setattr(knxorg.time, "sleep", sleeps.append)
    client = Client(delay=0, fetch=lambda url: "User-agent: *\nDisallow: /devices\n")
    assert client.delay == knxorg.MIN_DELAY_S
    with pytest.raises(KnxOrgError):
        client.get("/devices")


@pytest.mark.django_db
def test_import_from_knxorg_is_marked_and_not_overwriting_knxprod(site):
    products = [d.to_product() for d in iter_devices(Client(fetch=site), "24") if d.manufacturer == "Demo"]
    report = import_products(products, source=KNXORG_SOURCE, source_name="knx.org")
    assert len(report.created) == 2 and len(report.unclassified) == 1
    sa = CatalogDevice.objects.get(reference="SA-08")
    assert (sa.device_type, sa.subtype, sa.channels_count, sa.din_modules) == (
        DeviceType.ACTUATOR,
        DeviceSubtype.SWITCHING,
        8,
        4,
    )
    assert sa.needs_review and sa.extra["source"] == KNXORG_SOURCE and sa.extra["url"].endswith("/devices/sa")

    # Un .knxprod posterior sí puede mejorar el modelo; knx.org no pisa uno de .knxprod.
    sa.extra["source"] = "knxprod"
    sa.save()
    again = import_products(products, source=KNXORG_SOURCE)
    assert any("SA-08" in s for s in again.skipped_existing)


@pytest.mark.django_db
def test_import_knx_org_command(site, monkeypatch):
    monkeypatch.setattr(knxorg.Client, "_http_get", lambda self, url: site(url))
    out = io.StringIO()
    call_command("import_knx_org", "-m", "Demo", "--as", "Demo Smart", "--list", stdout=out)
    assert "2 creados" in out.getvalue()
    assert set(CatalogDevice.objects.values_list("manufacturer__name", flat=True)) == {"Demo Smart"}
    assert not CatalogDevice.objects.filter(reference="X-1").exists()  # tarjeta de otro fabricante
