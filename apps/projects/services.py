"""Utilidades de plantas: tamaño de la imagen del plano (PNG/JPG con Pillow, SVG leyendo su cabecera)."""

from __future__ import annotations

import re
from xml.etree import ElementTree

from PIL import Image, UnidentifiedImageError

# Tamaño por defecto si un SVG no declara width/height ni viewBox.
SVG_FALLBACK = (2000, 1400)
_NUMBER = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(px)?\s*$")


def _svg_size(data: bytes) -> tuple[int, int] | None:
    try:
        # Solo nos interesa el elemento raíz; ElementTree no resuelve entidades externas.
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return None
    if not root.tag.endswith("svg"):
        return None
    width, height = root.get("width", ""), root.get("height", "")
    mw, mh = _NUMBER.match(width), _NUMBER.match(height)
    if mw and mh:
        return round(float(mw.group(1))), round(float(mh.group(1)))
    view_box = root.get("viewBox", "").replace(",", " ").split()
    if len(view_box) == 4:
        try:
            return round(float(view_box[2])), round(float(view_box[3]))
        except ValueError:
            return None
    return SVG_FALLBACK


def read_image_size(file) -> tuple[int, int] | None:
    """(ancho, alto) en píxeles de un fichero de plano, o None si no se puede leer."""
    name = (getattr(file, "name", "") or "").lower()
    file.seek(0)
    try:
        if name.endswith(".svg"):
            return _svg_size(file.read())
        with Image.open(file) as img:
            return img.size
    except (UnidentifiedImageError, OSError):
        return None
    finally:
        file.seek(0)
