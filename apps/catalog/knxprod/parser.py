"""Lectura de la base de datos de producto KNX contenida en ficheros .knxprod (y .knxproj).

Un .knxprod es un ZIP con esta estructura (la misma que la parte de fabricante de un .knxproj)::

    knx_master.xml          datos maestros KNX (nombres de fabricante, DPT…)
    M-XXXX.signature        firma de KNX Association (ETS la exige; aquí no se valida)
    M-XXXX/Catalog.xml      árbol de secciones del catálogo y CatalogItem
    M-XXXX/Hardware.xml     Hardware → Product (OrderNumber, IsRailMounted, WidthInMillimeter…)
    M-XXXX/M-XXXX_A-….xml   programas de aplicación (no se leen)

Solo se leen ``knx_master.xml``, ``Catalog.xml`` y ``Hardware.xml``. Los ficheros se tratan como
datos no confiables: XML sin entidades (defusedxml) y límite de tamaño descomprimido por miembro.
También se aceptan ZIP que contienen uno o varios .knxprod (algunos fabricantes los distribuyen así).
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import BinaryIO
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring

MAX_MEMBER_BYTES = 64 * 1024 * 1024  # Hardware.xml de fabricantes grandes ronda unos pocos MB.
MAX_NESTED_ARCHIVES = 50
PREFERRED_LANGUAGES = ("es-ES", "en-US", "en-GB", "de-DE")

_MANUFACTURER_DIR = re.compile(r"^(?:.*/)?(M-[0-9A-Fa-f]{4})/(Hardware|Catalog)\.xml$")


class KnxprodError(ValueError):
    """El fichero no es un .knxprod/.knxproj legible."""


@dataclass
class KnxProduct:
    """Un producto (referencia comercial) tal y como lo describe el fabricante en Hardware.xml."""

    manufacturer_id: str
    manufacturer_name: str
    product_id: str
    order_number: str
    text: str
    hardware_name: str = ""
    serial_number: str = ""
    is_rail_mounted: bool = False
    width_mm: float | None = None
    bus_current_ma: float | None = None
    is_power_supply: bool = False
    is_coupler: bool = False
    is_ip_enabled: bool = False
    has_application_program: bool = False
    catalog_sections: list[str] = field(default_factory=list)  # ruta, de la raíz a la hoja
    catalog_names: list[str] = field(default_factory=list)  # nombres de los CatalogItem
    source_url: str = ""  # ficha web de la que procede (knx.org)
    review_hints: list[str] = field(default_factory=list)  # avisos de la fuente (p. ej. ancho deducido)

    @property
    def search_text(self) -> str:
        """Texto sobre el que se aplican las heurísticas de clasificación."""
        return " | ".join([self.text, self.hardware_name, *self.catalog_names, *self.catalog_sections])


# --------------------------------------------------------------------------- utilidades XML


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _iter(root: Element, name: str):
    for el in root.iter():
        if _local(el.tag) == name:
            yield el


def _bool(value: str | None) -> bool:
    return (value or "").strip().lower() in {"true", "1"}


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def _parse_xml(data: bytes) -> Element:
    try:
        return fromstring(data)
    except Exception as exc:  # defusedxml lanza varios tipos según el problema
        raise KnxprodError(f"XML no válido: {exc}") from exc


def _translations(root: Element, attribute: str) -> dict[str, dict[str, str]]:
    """{RefId: {idioma: texto}} para un atributo traducido (``Text``, ``Name``…)."""
    out: dict[str, dict[str, str]] = {}
    for lang in _iter(root, "Language"):
        ident = lang.get("Identifier", "")
        for element in _iter(lang, "TranslationElement"):
            ref = element.get("RefId", "")
            for tr in element:
                if _local(tr.tag) == "Translation" and tr.get("AttributeName") == attribute and tr.get("Text"):
                    out.setdefault(ref, {})[ident] = tr.get("Text", "")
    return out


def _pick(default: str, translated: dict[str, str] | None) -> str:
    if translated:
        for lang in PREFERRED_LANGUAGES:
            if translated.get(lang):
                return translated[lang]
    return default


# --------------------------------------------------------------------------- lectura del ZIP


def _read_member(zf: zipfile.ZipFile, name: str) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > MAX_MEMBER_BYTES:
        raise KnxprodError(f"{name} es demasiado grande ({info.file_size} bytes).")
    with zf.open(info) as fh:
        data = fh.read(MAX_MEMBER_BYTES + 1)
    if len(data) > MAX_MEMBER_BYTES:
        raise KnxprodError(f"{name} es demasiado grande.")
    return data


def _manufacturer_names(zf: zipfile.ZipFile) -> dict[str, str]:
    names = [n for n in zf.namelist() if n.rsplit("/", 1)[-1].lower() == "knx_master.xml"]
    if not names:
        return {}
    root = _parse_xml(_read_member(zf, names[0]))
    return {m.get("Id", ""): m.get("Name", "") for m in _iter(root, "Manufacturer") if m.get("Id")}


def _parse_catalog(data: bytes) -> dict[str, tuple[list[str], list[str]]]:
    """{ProductRefId: (ruta de secciones, nombres de CatalogItem)}."""
    root = _parse_xml(data)
    names = _translations(root, "Name")
    out: dict[str, tuple[list[str], list[str]]] = {}

    def walk(node: Element, path: list[str]):
        for child in node:
            kind = _local(child.tag)
            if kind == "CatalogSection":
                walk(child, [*path, _pick(child.get("Name", ""), names.get(child.get("Id", "")))])
            elif kind == "CatalogItem":
                ref = child.get("ProductRefId", "")
                if not ref:
                    continue
                sections, items = out.setdefault(ref, (path, []))
                item_name = _pick(child.get("Name", ""), names.get(child.get("Id", "")))
                if item_name and item_name not in items:
                    items.append(item_name)
            else:
                walk(child, path)

    walk(root, [])
    return out


def _parse_hardware(data: bytes, manufacturer_id: str, manufacturer_name: str, catalog) -> list[KnxProduct]:
    root = _parse_xml(data)
    texts = _translations(root, "Text")
    products: list[KnxProduct] = []
    for hw in _iter(root, "Hardware"):
        if hw.get("SerialNumber") is None and hw.get("Name") is None:
            continue  # es el contenedor <Hardware> que agrupa los <Hardware>
        for product in _iter(hw, "Product"):
            pid = product.get("Id", "")
            sections, items = catalog.get(pid, ([], []))
            products.append(
                KnxProduct(
                    manufacturer_id=manufacturer_id,
                    manufacturer_name=manufacturer_name,
                    product_id=pid,
                    order_number=(product.get("OrderNumber") or "").strip(),
                    text=_pick(product.get("Text", ""), texts.get(pid)).strip(),
                    hardware_name=(hw.get("Name") or "").strip(),
                    serial_number=hw.get("SerialNumber", ""),
                    is_rail_mounted=_bool(product.get("IsRailMounted")),
                    width_mm=_float(product.get("WidthInMillimeter")),
                    bus_current_ma=_float(hw.get("BusCurrent")),
                    is_power_supply=_bool(hw.get("IsPowerSupply")),
                    is_coupler=_bool(hw.get("IsCoupler")),
                    is_ip_enabled=_bool(hw.get("IsIPEnabled")),
                    has_application_program=_bool(hw.get("HasApplicationProgram")),
                    catalog_sections=list(sections),
                    catalog_names=list(items),
                )
            )
    return products


def _parse_zip(zf: zipfile.ZipFile, depth: int = 0) -> list[KnxProduct]:
    found: dict[str, dict[str, str]] = {}
    nested: list[str] = []
    for name in zf.namelist():
        match = _MANUFACTURER_DIR.match(name)
        if match:
            found.setdefault(match.group(1).upper(), {})[match.group(2)] = name
        elif depth == 0 and name.lower().endswith(".knxprod"):
            nested.append(name)

    products: list[KnxProduct] = []
    if found:
        master = _manufacturer_names(zf)
        for mid, files in sorted(found.items()):
            if "Hardware" not in files:
                continue
            catalog = _parse_catalog(_read_member(zf, files["Catalog"])) if "Catalog" in files else {}
            products += _parse_hardware(_read_member(zf, files["Hardware"]), mid, master.get(mid, mid), catalog)

    if len(nested) > MAX_NESTED_ARCHIVES:
        raise KnxprodError(f"Demasiados .knxprod dentro del ZIP ({len(nested)}).")
    for name in nested:
        try:
            with zipfile.ZipFile(io.BytesIO(_read_member(zf, name))) as inner:
                products += _parse_zip(inner, depth + 1)
        except zipfile.BadZipFile as exc:
            raise KnxprodError(f"{name} no es un .knxprod válido.") from exc
    return products


def parse_knxprod(source: str | BinaryIO) -> list[KnxProduct]:
    """Devuelve los productos de un .knxprod, .knxproj o ZIP con .knxprod dentro."""
    try:
        with zipfile.ZipFile(source) as zf:
            products = _parse_zip(zf)
    except zipfile.BadZipFile as exc:
        raise KnxprodError("El fichero no es un ZIP (.knxprod/.knxproj).") from exc
    if not products:
        raise KnxprodError("No se ha encontrado ningún Hardware.xml de fabricante en el fichero.")
    return products
