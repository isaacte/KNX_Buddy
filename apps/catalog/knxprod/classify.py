"""Heurísticas para convertir un producto KNX en los campos de ``CatalogDevice``.

Hardware.xml no dice si un producto es un actuador de persianas o un pulsador de 6 teclas: eso hay
que deducirlo del texto del producto y de la sección del catálogo, que vienen en el idioma del
fabricante (es/en/de/fr/it). Lo que no se puede deducir con seguridad se marca para revisión y lo
que no encaja en los tipos de la app (sensores, termostatos, pasarelas…) se descarta.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from apps.catalog.models import DeviceSubtype, DeviceType

from .parser import KnxProduct

DIN_MODULE_MM = 18.0
MAX_BUTTONS = 8
MAX_CHANNELS = 64


@dataclass
class Classification:
    device_type: str
    subtype: str
    din_modules: int = 0
    channels_count: int = 0
    buttons_count: int = 0
    blind_channel_span: int = 1
    review: list[str] = field(default_factory=list)


def _rx(*words: str) -> re.Pattern:
    return re.compile("|".join(words), re.IGNORECASE)


# Orden de evaluación: lo más específico primero.
_EXCLUDE_STRICT = _rx(
    r"binary input",
    r"bin[äa]r ?eingang",
    r"entrada[s]? binari",
    r"ingress[oi] binari",
    r"entr[ée]es? binaires?",
    r"universal (?:interface|schnittstelle)",
    r"tasterschnittstelle",
    r"push.?button interface",
    r"usb",
    r"line coupler",
    r"linienkoppler",
    r"acoplador",
    r"repeater",
)
_EXCLUDE = _rx(
    r"thermostat",
    r"termostato",
    r"raumtemperatur",
    r"room (?:temperature )?controller",
    r"\bsensor\b",
    r"presence",
    r"pr[äa]senz",
    r"bewegungsmelder",
    r"motion detector",
    r"detector de (?:presencia|movimiento)",
    r"weather station",
    r"wetterstation",
    r"logic",
    r"gateway",
    r"dali",
    r"display",
    r"touch ?panel",
    r"visuali[sz]",
    r"heating actuator",
    r"heizungsaktor",
    r"valve",
    r"stellantrieb",
    r"fan coil",
    r"\bmeter\b",
    r"z[äa]hler",
    r"contador",
    r"audio",
    r"smoke",
    r"rauchmelder",
)
_POWER_SUPPLY = _rx(
    r"power supply", r"spannungsversorgung", r"netzteil", r"fuente de alimentaci", r"alimentatore", r"alimentation"
)
_IP_ROUTER = _rx(r"ip.?router", r"router ip", r"knxnet/ip router")
_IP_INTERFACE = _rx(r"ip.?interface", r"ip.?schnittstelle", r"interfa[sz]e? ip", r"interfaz ip", r"interface ip")
_PUSHBUTTON = _rx(
    r"push.?button",
    r"taster",
    r"tastsensor",
    r"pulsador",
    r"pulsante",
    r"bouton.?poussoir",
    r"keypad",
    r"wall switch",
    r"glass switch",
    r"switch (?:panel|sensor)",
    r"interruptor",
)
_SHUTTER = _rx(
    r"shutter",
    r"blind",
    r"jalousie",
    r"rolll?aden",
    r"persiana",
    r"tapparell",
    r"\bstores?\b",
    r"volet",
    r"curtain",
    r"cortina",
)
_DIMMING = _rx(r"dimm", r"regulador", r"regulaci[óo]n", r"variateur", r"dimmer")
_MULTIFUNCTION = _rx(
    r"multi.?function",
    r"multifunci",
    r"universal actuator",
    r"universalaktor",
    r"combi",
    r"kombi",
    r"switch/shutter",
    r"schalt.?/.?jalousie",
    r"switch.{0,10}blind",
)
_SWITCHING = _rx(
    r"switch(?:ing)? actuator",
    r"schaltaktor",
    r"actuador (?:de )?conmutaci",
    r"attuatore",
    r"actionneur",
    r"relay",
    r"rel[ée]",
    r"actuador",
    r"aktor",
    r"actuator",
    r"output",
)
_ACTUATOR_WORD = _rx(r"actuator", r"aktor", r"actuador", r"attuatore", r"actionneur")
_ACTUATOR_HINT = _rx(
    r"dimming controller",
    r"actuator",
    r"aktor",
    r"actuador",
    r"attuatore",
    r"actionneur",
    r"output",
    r"ausg[äa]ng",
    r"salidas?",
    r"relay",
    r"rel[ée]",
)

# "8-fold", "8fach", "8-fach", "8 ch", "8 canales", "8 salidas", "8 teclas", "8-gang", "8x", "8 Kanal"…
_COUNT = re.compile(
    r"(?<![\d.])(?<!\d,)(\d{1,2}(?:/\d{1,2})*)\s*[-‑ ]?\s*(?:fold|fach|f\b|x\b|ch\b|channels?|kan[äa]le?|canal(?:es)?|"
    r"salidas?|outputs?|teclas?|gang|g\b|tasten|keys?|buttons?|canali|voies|wippen?|rockers?)",
    re.IGNORECASE,
)


def _count(text: str) -> int | None:
    # "4/8/12-Fold" describe variantes o salidas/persianas ("24/12-Fold"): se toma el mayor.
    values = [max(int(v) for v in m.group(1).split("/")) for m in _COUNT.finditer(text)]
    values = [v for v in values if v > 0]
    return values[0] if values else None


def _variant_note(text: str) -> list[str]:
    if any("/" in m.group(1) for m in _COUNT.finditer(text)):
        return ["El nombre agrupa varias variantes (p. ej. 4/8/12); comprueba canales o teclas."]
    return []


def _din_modules(product: KnxProduct, review: list[str]) -> int:
    if product.width_mm:
        return max(1, round(product.width_mm / DIN_MODULE_MM))
    review.append("Ancho DIN no indicado en el .knxprod; se ha estimado.")
    return 4


def classify(product: KnxProduct) -> Classification | None:
    """Devuelve la clasificación o ``None`` si el producto no encaja en los tipos de la app."""
    text = product.search_text
    primary = " | ".join([product.text, *product.catalog_names])  # sin las secciones, más fiable
    review: list[str] = []

    # --- Sistema ---------------------------------------------------------------------------
    if product.is_power_supply or _POWER_SUPPLY.search(primary):
        if not product.is_rail_mounted and not product.width_mm:
            return None
        return Classification(
            DeviceType.SYSTEM, DeviceSubtype.POWER_SUPPLY, _din_modules(product, review), review=review
        )
    if _IP_ROUTER.search(primary) and product.is_rail_mounted:
        return Classification(DeviceType.SYSTEM, DeviceSubtype.IP_ROUTER, _din_modules(product, review), review=review)
    if _IP_INTERFACE.search(primary) and product.is_rail_mounted:
        return Classification(
            DeviceType.SYSTEM, DeviceSubtype.IP_INTERFACE, _din_modules(product, review), review=review
        )
    if product.is_coupler or _EXCLUDE_STRICT.search(primary):
        return None

    # --- Pulsadores (empotrados, no van en carril) ------------------------------------------
    if not product.is_rail_mounted and _PUSHBUTTON.search(text) and not _ACTUATOR_WORD.search(primary):
        buttons = _count(primary) or _count(text)
        review += _variant_note(primary)
        if buttons is None:
            review.append("Número de teclas no indicado; se ha supuesto 4.")
            buttons = 4
        if buttons > MAX_BUTTONS:
            review.append(f"El producto indica {buttons} teclas; la app admite hasta {MAX_BUTTONS}.")
            buttons = MAX_BUTTONS
        return Classification(DeviceType.INPUT_SWITCH, DeviceSubtype.PUSHBUTTON, buttons_count=buttons, review=review)

    # --- Actuadores de carril -----------------------------------------------------------------
    if _EXCLUDE.search(primary):
        return None
    if not product.is_rail_mounted or not _ACTUATOR_HINT.search(text):
        return None
    if _MULTIFUNCTION.search(primary):
        subtype, span = DeviceSubtype.MULTIFUNCTION, 2
    elif _SHUTTER.search(primary):
        subtype, span = DeviceSubtype.SHUTTER, 1
    elif _DIMMING.search(primary):
        subtype, span = DeviceSubtype.DIMMING, 1
    elif _SWITCHING.search(primary):
        subtype, span = DeviceSubtype.SWITCHING, 1
    elif _SHUTTER.search(text):
        subtype, span = DeviceSubtype.SHUTTER, 1
    elif _DIMMING.search(text):
        subtype, span = DeviceSubtype.DIMMING, 1
    else:
        subtype, span = DeviceSubtype.SWITCHING, 1
        review.append("Tipo de actuador no claro; se ha supuesto conmutación.")
    channels = _count(primary) or _count(text)
    review += _variant_note(primary)
    if channels is None:
        review.append("Número de canales no indicado; se ha supuesto 1.")
        channels = 1
    channels = min(channels, MAX_CHANNELS)
    return Classification(
        DeviceType.ACTUATOR,
        subtype,
        din_modules=_din_modules(product, review),
        channels_count=channels,
        blind_channel_span=span,
        review=review,
    )
