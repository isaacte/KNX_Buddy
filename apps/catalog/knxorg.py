"""Lectura del listado público de dispositivos certificados de knx.org (https://www.knx.org/devices).

Solo para uso personal y a ritmo lento: KNX Association no publica condiciones de reutilización de
este listado. Se respeta robots.txt, se hace como mucho una petición por segundo y siempre se filtra
por fabricante. Cada ficha da nombre, referencia, programa de aplicación, montaje en carril y una
descripción libre; no da canales, teclas ni ancho, que se deducen como en el importador de .knxprod.
"""

from __future__ import annotations

import html
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .knxprod.parser import KnxProduct

BASE_URL = "https://www.knx.org"
USER_AGENT = "KNX-Buddy-catalog-importer/0.1 (personal, rate-limited)"
MIN_DELAY_S = 1.0
PAGE_SIZE = 100
MAX_PAGES = 100
TIMEOUT_S = 30

_TAG = re.compile(r"<[^>]+>")
_MANUFACTURER_OPTION = re.compile(
    r'name="field_device_manufacturer_target_id\[(\d+)\]"[^>]*>\s*<label[^>]*>(.*?)</label>', re.S
)
_CARD = re.compile(r'<article class="node-device-card[^"]*">\s*<a[^>]*href="(/devices/[^"#?]+)"', re.S)
_RESULTS = re.compile(r"([\d.,]+)\s+Results")
_H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
_ROW = re.compile(r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>", re.S)
_RTE = re.compile(r'<div class="rte-field">(.*?)</div>', re.S)
_LOGO_TITLE = re.compile(r'<img class="hero-header__device-logo"[^>]*title="([^"]*)"')

# Ancho en la descripción: "4 modules", "4TE", "4 MU", "4 SU", "4 módulos"… o "72x90x64 mm".
_MODULES = re.compile(r"(\d{1,2})\s*(?:modules?|m[óo]dulos?|TE|MU|SU|DIN units?)\b", re.I)
_DIMENSIONS = re.compile(r"(\d{2,3}(?:[.,]\d+)?)\s*(?:mm)?\s*[x×*]\s*\d{2,3}(?:[.,]\d+)?\s*(?:mm)?\s*[x×*]\s*\d", re.I)


class KnxOrgError(RuntimeError):
    pass


def _text(fragment: str) -> str:
    return " ".join(html.unescape(_TAG.sub(" ", fragment)).split())


@dataclass
class KnxOrgDevice:
    url: str
    name: str
    order_number: str
    manufacturer: str
    application_program: str = ""
    is_rail_mounted: bool = False
    description: str = ""

    def width_mm(self) -> float | None:
        m = _MODULES.search(self.description)
        if m:
            return int(m.group(1)) * 18.0
        m = _DIMENSIONS.search(self.description)
        if m:
            return float(m.group(1).replace(",", "."))
        return None

    def to_product(self) -> KnxProduct:
        width = self.width_mm()
        hints = ["Datos de knx.org: ancho deducido de la descripción."] if width and self.is_rail_mounted else []
        return KnxProduct(
            manufacturer_id="",
            manufacturer_name=self.manufacturer,
            product_id="knx.org/" + self.url.rstrip("/").rsplit("/", 1)[-1],
            order_number=self.order_number,
            text=self.name,
            is_rail_mounted=self.is_rail_mounted,
            width_mm=width,
            catalog_names=[self.application_program] if self.application_program else [],
            catalog_sections=[self.description[:300]] if self.description else [],
            source_url=self.url,
            review_hints=hints,
        )


# --------------------------------------------------------------------------- parseo de HTML


def parse_manufacturers(page: str) -> dict[str, str]:
    """{id del filtro: nombre del fabricante} a partir de la página /devices."""
    return {mid: _text(label) for mid, label in _MANUFACTURER_OPTION.findall(page)}


def parse_listing(page: str) -> tuple[list[str], int | None]:
    """Rutas de las fichas de una página del listado y el total de resultados."""
    seen: list[str] = []
    for href in _CARD.findall(page):
        if href not in seen:
            seen.append(href)
    m = _RESULTS.search(page)
    total = int(re.sub(r"[.,]", "", m.group(1))) if m else None
    return seen, total


def parse_device(page: str, url: str) -> KnxOrgDevice:
    rows = {_text(k).lower(): v for k, v in _ROW.findall(page)}
    h1 = _H1.search(page)
    name = _text(rows.get("catalog item name", "")) or (_text(h1.group(1)) if h1 else "")
    logo = _LOGO_TITLE.search(page)
    manufacturer = html.unescape(logo.group(1)) if logo else _text(rows.get("manufacturer website", ""))
    rte = _RTE.search(page)
    return KnxOrgDevice(
        url=url,
        name=name,
        order_number=_text(rows.get("order number", "")),
        manufacturer=manufacturer.strip(),
        application_program=_text(rows.get("application program name", "")),
        is_rail_mounted=_text(rows.get("rail mounted", "")).lower() in {"yes", "true", "sí", "si"},
        description=_text(rte.group(1)) if rte else "",
    )


# --------------------------------------------------------------------------- descarga


class Client:
    """Cliente HTTP lento: respeta robots.txt y espera ``delay`` segundos entre peticiones."""

    def __init__(self, delay: float = MIN_DELAY_S, base_url: str = BASE_URL, fetch: Callable[[str], str] | None = None):
        self.delay = max(delay, MIN_DELAY_S)
        self.base_url = base_url.rstrip("/")
        self._fetch = fetch or self._http_get
        self._last = 0.0
        self._robots: urllib.robotparser.RobotFileParser | None = None

    def _http_get(self, url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:  # noqa: S310 (URL fija de knx.org)
            return resp.read().decode("utf-8", "replace")

    def _allowed(self, url: str) -> bool:
        if self._robots is None:
            self._robots = urllib.robotparser.RobotFileParser()
            try:
                self._robots.parse(self._fetch(f"{self.base_url}/robots.txt").splitlines())
            except Exception as exc:
                raise KnxOrgError(f"No se pudo leer robots.txt: {exc}") from exc
        return self._robots.can_fetch(USER_AGENT, url)

    def get(self, path: str) -> str:
        url = urllib.parse.urljoin(self.base_url + "/", path.lstrip("/"))
        if not self._allowed(url):
            raise KnxOrgError(f"robots.txt no permite {url}")
        wait = self._last + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return self._fetch(url)
        finally:
            self._last = time.monotonic()


def find_manufacturers(client: Client, query: str) -> dict[str, str]:
    options = parse_manufacturers(client.get("/devices"))
    if not options:
        raise KnxOrgError("No se ha encontrado el filtro de fabricantes en knx.org/devices (¿ha cambiado la web?).")
    q = query.strip().lower()
    exact = {k: v for k, v in options.items() if v.lower() == q}
    return exact or {k: v for k, v in options.items() if q in v.lower()}


def iter_devices(client: Client, manufacturer_id: str, limit: int | None = None) -> Iterator[KnxOrgDevice]:
    """Recorre el listado filtrado por fabricante y descarga cada ficha."""
    hrefs: list[str] = []
    for page in range(MAX_PAGES):
        query = urllib.parse.urlencode(
            {
                "items_per_page": PAGE_SIZE,
                f"field_device_manufacturer_target_id[{manufacturer_id}]": manufacturer_id,
                "page": page,
            }
        )
        found, total = parse_listing(client.get(f"/devices?{query}"))
        new = [h for h in found if h not in hrefs]
        hrefs += new
        if not new or (total is not None and len(hrefs) >= total) or (limit and len(hrefs) >= limit):
            break
    for href in hrefs[:limit] if limit else hrefs:
        yield parse_device(client.get(href), BASE_URL + href)
