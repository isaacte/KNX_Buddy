"""Catálogo de dispositivos KNX multimarca (incluye modelos genéricos)."""

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.models import TimeStamped


class Manufacturer(TimeStamped):
    name = models.CharField("nombre", max_length=80, unique=True)
    website = models.URLField("web", blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "fabricante"
        verbose_name_plural = "fabricantes"

    def __str__(self) -> str:
        return self.name


class DeviceType(models.TextChoices):
    LOAD_LIGHT = "LOAD_LIGHT", "Carga: luz"
    LOAD_BLIND = "LOAD_BLIND", "Carga: persiana"
    INPUT_SWITCH = "INPUT_SWITCH", "Pulsador"
    ACTUATOR = "ACTUATOR", "Actuador"
    PROTECTION = "PROTECTION", "Protección"
    SYSTEM = "SYSTEM", "Sistema"


class DeviceSubtype(models.TextChoices):
    # LOAD_LIGHT
    ONOFF = "ONOFF", "Luz on/off"
    DIMMABLE = "DIMMABLE", "Luz regulable"
    # LOAD_BLIND
    BLIND = "BLIND", "Persiana / estor"
    # INPUT_SWITCH
    PUSHBUTTON = "PUSHBUTTON", "Pulsador multitecla"
    # ACTUATOR
    SWITCHING = "SWITCHING", "Actuador de conmutación"
    DIMMING = "DIMMING", "Actuador de regulación"
    SHUTTER = "SHUTTER", "Actuador de persianas"
    MULTIFUNCTION = "MULTIFUNCTION", "Actuador multifunción"
    # PROTECTION
    MCB = "MCB", "Magnetotérmico"
    RCD = "RCD", "Diferencial"
    RCBO = "RCBO", "Magnetotérmico-diferencial"
    SPD = "SPD", "Protector de sobretensiones"
    # SYSTEM
    POWER_SUPPLY = "POWER_SUPPLY", "Fuente de alimentación KNX"
    IP_INTERFACE = "IP_INTERFACE", "Interfaz IP"
    IP_ROUTER = "IP_ROUTER", "Router IP"


SUBTYPES_BY_TYPE: dict[str, set[str]] = {
    DeviceType.LOAD_LIGHT: {DeviceSubtype.ONOFF, DeviceSubtype.DIMMABLE},
    DeviceType.LOAD_BLIND: {DeviceSubtype.BLIND},
    DeviceType.INPUT_SWITCH: {DeviceSubtype.PUSHBUTTON},
    DeviceType.ACTUATOR: {
        DeviceSubtype.SWITCHING,
        DeviceSubtype.DIMMING,
        DeviceSubtype.SHUTTER,
        DeviceSubtype.MULTIFUNCTION,
    },
    DeviceType.PROTECTION: {DeviceSubtype.MCB, DeviceSubtype.RCD, DeviceSubtype.RCBO, DeviceSubtype.SPD},
    DeviceType.SYSTEM: {DeviceSubtype.POWER_SUPPLY, DeviceSubtype.IP_INTERFACE, DeviceSubtype.IP_ROUTER},
}

LOAD_TYPES = frozenset({DeviceType.LOAD_LIGHT, DeviceType.LOAD_BLIND})
PLACEABLE_TYPES = LOAD_TYPES | {DeviceType.INPUT_SWITCH}  # van en el plano
DIN_TYPES = frozenset({DeviceType.ACTUATOR, DeviceType.PROTECTION, DeviceType.SYSTEM})  # van en el cuadro


class CatalogDevice(TimeStamped):
    manufacturer = models.ForeignKey(
        Manufacturer, on_delete=models.PROTECT, related_name="devices", verbose_name="fabricante"
    )
    reference = models.CharField("referencia", max_length=60)
    name = models.CharField("nombre", max_length=120)
    description = models.TextField("descripción", blank=True)
    device_type = models.CharField("tipo", max_length=20, choices=DeviceType.choices)
    subtype = models.CharField("subtipo", max_length=20, choices=DeviceSubtype.choices)
    din_modules = models.PositiveSmallIntegerField(
        "ancho DIN (U)", default=0, validators=[MaxValueValidator(36)], help_text="0 = no va en carril DIN."
    )
    channels_count = models.PositiveSmallIntegerField(
        "nº de canales", default=0, validators=[MaxValueValidator(64)], help_text="Salidas de un actuador."
    )
    blind_channel_span = models.PositiveSmallIntegerField(
        "salidas por persiana",
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(2)],
        help_text="Salidas que ocupa una persiana (2 en actuadores multifunción).",
    )
    buttons_count = models.PositiveSmallIntegerField(
        "nº de teclas", default=0, validators=[MaxValueValidator(8)], help_text="Solo pulsadores (1..8)."
    )
    rated_current_a = models.DecimalField(
        "corriente nominal (A)", max_digits=5, decimal_places=1, null=True, blank=True
    )
    poles = models.PositiveSmallIntegerField(
        "polos", null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(4)]
    )
    datasheet_url = models.URLField("hoja técnica", blank=True)
    is_seed = models.BooleanField("del seed", default=False, editable=False)
    extra = models.JSONField("datos extra", default=dict, blank=True)

    class Meta:
        ordering = ["manufacturer__name", "device_type", "reference"]
        verbose_name = "dispositivo de catálogo"
        verbose_name_plural = "dispositivos de catálogo"
        constraints = [
            models.UniqueConstraint(fields=["manufacturer", "reference"], name="catalog_unique_manufacturer_ref"),
        ]

    def __str__(self) -> str:
        return f"{self.manufacturer} {self.reference} · {self.name}"

    @property
    def is_load(self) -> bool:
        return self.device_type in LOAD_TYPES

    @property
    def is_switch(self) -> bool:
        return self.device_type == DeviceType.INPUT_SWITCH

    @property
    def is_dimmable(self) -> bool:
        return self.subtype == DeviceSubtype.DIMMABLE

    @property
    def needs_review(self) -> bool:
        return bool(self.extra.get("needs_review"))

    def clean(self):
        errors: dict[str, str] = {}
        if self.subtype and self.subtype not in SUBTYPES_BY_TYPE.get(self.device_type, set()):
            errors["subtype"] = "El subtipo no corresponde al tipo de dispositivo."
        if self.device_type == DeviceType.INPUT_SWITCH:
            if not 1 <= self.buttons_count <= 8:
                errors["buttons_count"] = "Un pulsador tiene entre 1 y 8 teclas."
        elif self.buttons_count:
            errors["buttons_count"] = "Solo los pulsadores tienen teclas."
        if self.device_type == DeviceType.ACTUATOR and not self.channels_count:
            errors["channels_count"] = "Un actuador necesita al menos un canal."
        if self.device_type in DIN_TYPES and not self.din_modules:
            errors["din_modules"] = "Indica el ancho en módulos DIN."
        if self.device_type in PLACEABLE_TYPES and self.din_modules:
            errors["din_modules"] = "Los dispositivos del plano no ocupan módulos DIN."
        if errors:
            raise ValidationError(errors)
