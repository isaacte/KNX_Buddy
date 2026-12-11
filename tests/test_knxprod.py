"""Importador de .knxprod: se construye un .knxprod sintético con la estructura real de ETS."""

import io
import zipfile

import pytest
from django.core.management import call_command

from apps.catalog.knxprod.classify import classify
from apps.catalog.knxprod.importer import import_products
from apps.catalog.knxprod.parser import KnxprodError, KnxProduct, parse_knxprod
from apps.catalog.models import CatalogDevice, DeviceSubtype, DeviceType

NS = "http://knx.org/xml/project/23"
MID = "M-00C8"

MASTER = f"""<?xml version="1.0" encoding="utf-8"?>
<KNX xmlns="{NS}"><MasterData><Manufacturers>
  <Manufacturer Id="{MID}" Name="Fabricante Demo" KnxManufacturerId="200" DefaultLanguage="de-DE" />
</Manufacturers></MasterData></KNX>"""

# (Id, Text, OrderNumber, IsRailMounted, WidthInMillimeter, extra Hardware attrs)
PRODUCTS = [
    ("SA16", "Switch actuator 16-fold, 16A", "SA-1616.01", "true", "144", ""),
    ("JA8", "Shutter actuator 8-fold", "JAL-0810.01", "true", "72", ""),
    ("DIM4", "Dimming actuator 4-fold 250W", "AKD-0424.01", "true", "", ""),
    ("PB6", "Push button 6-fold", "BE-TA5506.01", "false", "", ""),
    ("PS", "Power supply 640mA", "STV-0640.01", "true", "72", 'IsPowerSupply="true"'),
    ("BE", "Binary input 8-fold", "BE-08000.02", "true", "72", ""),
    ("SEN", "Presence detector", "SCN-P360.01", "false", "", ""),
]

HARDWARE = f"""<?xml version="1.0" encoding="utf-8"?>
<KNX xmlns="{NS}"><ManufacturerData><Manufacturer RefId="{MID}"><Hardware>
{
    "".join(
        f'<Hardware Id="{MID}_H-{pid}" Name="{pid}" SerialNumber="{pid}" VersionNumber="1" BusCurrent="10" '
        f'HasIndividualAddress="true" HasApplicationProgram="true" {extra}><Products>'
        f'<Product Id="{MID}_H-{pid}_P-{pid}" Text="{text}" OrderNumber="{order}" IsRailMounted="{rail}" '
        + (f'WidthInMillimeter="{width}" ' if width else "")
        + 'DefaultLanguage="de-DE" /></Products></Hardware>'
        for pid, text, order, rail, width, extra in PRODUCTS
    )
}
</Hardware>
<Languages><Language Identifier="es-ES"><TranslationUnit RefId="{MID}_H-PB6">
  <TranslationElement RefId="{MID}_H-PB6_P-PB6"><Translation AttributeName="Text" Text="Pulsador 6 teclas" />
  </TranslationElement></TranslationUnit></Language></Languages>
</Manufacturer></ManufacturerData></KNX>"""

CATALOG = f"""<?xml version="1.0" encoding="utf-8"?>
<KNX xmlns="{NS}"><ManufacturerData><Manufacturer RefId="{MID}"><Catalog>
  <CatalogSection Id="{MID}_CS-1" Name="Actuators" Number="1">
    <CatalogSection Id="{MID}_CS-1-1" Name="Switch actuators" Number="1.1">
      <CatalogItem Id="{MID}_CI-SA16" Name="AKS-1616.03" Number="1" ProductRefId="{MID}_H-SA16_P-SA16"
                   Hardware2ProgramRefId="x" DefaultLanguage="de-DE" />
    </CatalogSection>
  </CatalogSection>
</Catalog></Manufacturer></ManufacturerData></KNX>"""


def make_knxprod(hardware: str = HARDWARE) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("knx_master.xml", MASTER)
        zf.writestr(f"{MID}.signature", "firma")
        zf.writestr(f"{MID}/Hardware.xml", hardware)
        zf.writestr(f"{MID}/Catalog.xml", CATALOG)
    return buf.getvalue()


def by_order(products):
    return {p.order_number: p for p in products}


def test_parser_reads_products_master_names_translations_and_sections():
    products = by_order(parse_knxprod(io.BytesIO(make_knxprod())))
    assert len(products) == len(PRODUCTS)
    sa = products["SA-1616.01"]
    assert sa.manufacturer_name == "Fabricante Demo"
    assert sa.is_rail_mounted and sa.width_mm == 144
    assert sa.catalog_sections == ["Actuators", "Switch actuators"]
    assert products["BE-TA5506.01"].text == "Pulsador 6 teclas"  # traducción es-ES preferida
    assert products["STV-0640.01"].is_power_supply


def test_parser_accepts_zip_with_nested_knxprod():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("descarga/Demo.knxprod", make_knxprod())
    assert len(parse_knxprod(io.BytesIO(buf.getvalue()))) == len(PRODUCTS)


def test_parser_rejects_non_zip_and_zip_without_hardware():
    with pytest.raises(KnxprodError):
        parse_knxprod(io.BytesIO(b"no soy un zip"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hola.txt", "x")
    with pytest.raises(KnxprodError):
        parse_knxprod(io.BytesIO(buf.getvalue()))


def test_parser_refuses_xml_entities():
    evil = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><KNX>&a;</KNX>'
    with pytest.raises(KnxprodError):
        parse_knxprod(io.BytesIO(make_knxprod(evil)))


def _p(text, rail=True, width=None, **kw):
    return KnxProduct("M-0001", "X", "P", "REF", text, is_rail_mounted=rail, width_mm=width, **kw)


@pytest.mark.parametrize(
    "product, device_type, subtype, channels, buttons, din",
    [
        (_p("Switch actuator 16-fold, 16A", width=144), "ACTUATOR", "SWITCHING", 16, 0, 8),
        (_p("Schaltaktor 8-fach 16A", width=72), "ACTUATOR", "SWITCHING", 8, 0, 4),
        (_p("Jalousieaktor 4fach 230V", width=72), "ACTUATOR", "SHUTTER", 4, 0, 4),
        (_p("Actuador de persianas 8 canales", width=72), "ACTUATOR", "SHUTTER", 8, 0, 4),
        (_p("Universal dimming actuator 2-fold", width=72), "ACTUATOR", "DIMMING", 2, 0, 4),
        (_p("Switch/shutter actuator 16-fold", width=144), "ACTUATOR", "MULTIFUNCTION", 16, 0, 8),
        (_p("Push button 4-fold", rail=False), "INPUT_SWITCH", "PUSHBUTTON", 0, 4, 0),
        (_p("Tastsensor 3 Plus 2fach", rail=False), "INPUT_SWITCH", "PUSHBUTTON", 0, 2, 0),
        (_p("Pulsador KNX 8 teclas con display", rail=False), "INPUT_SWITCH", "PUSHBUTTON", 0, 8, 0),
        (_p("KNX Push Button Sensor with Display,3-gang,55mm", rail=False), "INPUT_SWITCH", "PUSHBUTTON", 0, 3, 0),
        (_p("Switch/Blind Actuator, 24/12-Fold, 10A", width=216), "ACTUATOR", "MULTIFUNCTION", 24, 0, 12),
        (_p("DMX512 Dimming Actuator, 4-Fold", width=72), "ACTUATOR", "DIMMING", 4, 0, 4),
        (_p("1-10V Dimming Controller, 4-Fold", width=72), "ACTUATOR", "DIMMING", 4, 0, 4),
        (_p("KNX IP Router", width=36), "SYSTEM", "IP_ROUTER", 0, 0, 2),
        (_p("IP Interface secure", width=36), "SYSTEM", "IP_INTERFACE", 0, 0, 2),
        (_p("Spannungsversorgung 640 mA", width=72), "SYSTEM", "POWER_SUPPLY", 0, 0, 4),
    ],
)
def test_classify(product, device_type, subtype, channels, buttons, din):
    c = classify(product)
    assert c is not None
    assert (c.device_type, c.subtype, c.channels_count, c.buttons_count, c.din_modules) == (
        device_type,
        subtype,
        channels,
        buttons,
        din,
    )


@pytest.mark.parametrize(
    "product",
    [
        _p("Binäreingang 8-fach"),
        _p("Presence detector", rail=False),
        _p("KNX USB Interface"),
        _p("Line coupler", is_coupler=True),
        _p("Raumtemperaturregler", rail=False),
        _p("Heating actuator 6-fold"),
    ],
)
def test_classify_skips_unsupported(product):
    assert classify(product) is None


def test_classify_flags_guesses_for_review():
    c = classify(_p("Dimming actuator 4-fold 250W"))  # sin ancho
    assert c.din_modules == 4 and c.review
    c = classify(_p("Push button", rail=False))  # sin número de teclas
    assert c.buttons_count == 4 and c.review
    c = classify(_p("Switch Actuator with current detection,4/8/12-Fold", width=144))  # variantes
    assert c.channels_count == 12 and c.review


@pytest.mark.django_db
def test_import_creates_valid_devices_and_is_idempotent():
    products = parse_knxprod(io.BytesIO(make_knxprod()))
    report = import_products(products, source_name="demo.knxprod")
    assert len(report.created) == 5  # binary input y detector descartados
    assert len(report.unclassified) == 2
    sa = CatalogDevice.objects.get(reference="SA-1616.01")
    assert (sa.manufacturer.name, sa.device_type, sa.channels_count, sa.din_modules) == (
        "Fabricante Demo",
        DeviceType.ACTUATOR,
        16,
        8,
    )
    assert sa.extra["source"] == "knxprod" and not sa.needs_review
    assert CatalogDevice.objects.get(reference="AKD-0424.01").needs_review  # ancho estimado
    pb = CatalogDevice.objects.get(reference="BE-TA5506.01")
    assert (pb.subtype, pb.buttons_count, pb.name) == (DeviceSubtype.PUSHBUTTON, 6, "Pulsador 6 teclas")

    again = import_products(products)
    assert len(again.created) == 0 and len(again.updated) == 5
    assert CatalogDevice.objects.count() == 5


@pytest.mark.django_db
def test_import_does_not_overwrite_seed_or_manual_devices_unless_asked():
    call_command("seed_knx_catalog")
    seed = CatalogDevice.objects.filter(is_seed=True, device_type=DeviceType.ACTUATOR).first()
    product = _p("Switch actuator 4-fold", width=72)
    product.order_number = seed.reference
    product.manufacturer_name = seed.manufacturer.name

    report = import_products([product])
    assert report.skipped_existing and not report.updated
    seed.refresh_from_db()
    assert "source" not in seed.extra

    report = import_products([product], overwrite=True)
    assert report.updated
    seed.refresh_from_db()
    assert seed.channels_count == 4 and seed.extra["source"] == "knxprod"


@pytest.mark.django_db
def test_import_with_manufacturer_override_and_dry_run():
    products = parse_knxprod(io.BytesIO(make_knxprod()))
    report = import_products(products, manufacturer_name="GVS Smart", dry_run=True)
    assert len(report.created) == 5
    assert CatalogDevice.objects.count() == 0
    import_products(products, manufacturer_name="GVS Smart")
    assert set(CatalogDevice.objects.values_list("manufacturer__name", flat=True)) == {"GVS Smart"}


@pytest.mark.django_db
def test_import_command(tmp_path):
    path = tmp_path / "demo.knxprod"
    path.write_bytes(make_knxprod())
    out = io.StringIO()
    call_command("import_knxprod", str(tmp_path), "--list", stdout=out)
    assert "5 creados" in out.getvalue()
    assert CatalogDevice.objects.filter(extra__source_file="demo.knxprod").count() == 5


@pytest.mark.django_db
def test_import_upload_view(client):
    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile("demo.knxprod", make_knxprod(), content_type="application/octet-stream")
    response = client.post("/catalogo/importar/", {"files": [upload], "manufacturer": ""})
    assert response.status_code == 200
    assert "5 creados" in response.content.decode()
    assert CatalogDevice.objects.count() == 5


@pytest.mark.django_db
def test_catalog_list_paginates_and_filters_review(client):
    import_products(parse_knxprod(io.BytesIO(make_knxprod())))
    response = client.get("/catalogo/?review=1")
    body = response.content.decode()
    assert "AKD-0424.01" in body and "SA-1616.01" not in body
