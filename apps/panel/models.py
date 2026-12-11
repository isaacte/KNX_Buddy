"""Cuadro eléctrico: carriles DIN, módulos colocados y asignación de cargas a canales."""

import string

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.catalog.models import DIN_TYPES, CatalogDevice, DeviceType
from apps.common.models import TimeStamped
from apps.design.models import PlacedDevice
from apps.projects.models import Project


class Panel(TimeStamped):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="panels", verbose_name="proyecto")
    name = models.CharField("nombre", max_length=60, default="Cuadro general")
    code = models.CharField("código", max_length=8, default="CG")

    class Meta:
        ordering = ["project", "name"]
        verbose_name = "cuadro"
        constraints = [models.UniqueConstraint(fields=["project", "code"], name="panel_unique_code_per_project")]
        verbose_name_plural = "cuadros"

    def __str__(self) -> str:
        return f"{self.project} · {self.name}"


class DinRail(TimeStamped):
    panel = models.ForeignKey(Panel, on_delete=models.CASCADE, related_name="rails", verbose_name="cuadro")
    order = models.PositiveSmallIntegerField("fila", default=1)
    capacity_modules = models.PositiveSmallIntegerField(
        "capacidad (U)", default=18, validators=[MinValueValidator(1)], help_text="Típico 12, 18 o 24 U."
    )

    class Meta:
        ordering = ["panel", "order"]
        verbose_name = "carril DIN"
        verbose_name_plural = "carriles DIN"
        constraints = [models.UniqueConstraint(fields=["panel", "order"], name="rail_unique_order_per_panel")]

    def __str__(self) -> str:
        return f"{self.panel.name} · fila {self.order} ({self.capacity_modules}U)"

    @property
    def used_modules(self) -> int:
        return sum(m.catalog_device.din_modules for m in self.modules.select_related("catalog_device"))

    @property
    def free_modules(self) -> int:
        return self.capacity_modules - self.used_modules


class PanelModule(TimeStamped):
    """Protección, actuador o equipo de sistema en un carril. `position` = primer módulo ocupado (0-based).

    `clean()` comprueba ancho y solapes; la compatibilidad carga/actuador y los canales libres
    irán en `apps.panel.services` (M5).
    """

    rail = models.ForeignKey(DinRail, on_delete=models.CASCADE, related_name="modules", verbose_name="carril")
    catalog_device = models.ForeignKey(
        CatalogDevice, on_delete=models.PROTECT, related_name="panel_modules", verbose_name="modelo"
    )
    position = models.PositiveSmallIntegerField("posición (U)")
    code = models.CharField("código", max_length=16, help_text="Ej. Q1, ID1, KA1.")
    label = models.CharField("etiqueta", max_length=80, blank=True)
    upstream = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="downstream",
        verbose_name="aguas arriba",
        help_text="Protección de la que cuelga (p. ej. un magnetotérmico bajo un diferencial).",
    )

    class Meta:
        ordering = ["rail", "position"]
        verbose_name = "módulo de cuadro"
        verbose_name_plural = "módulos de cuadro"

    def __str__(self) -> str:
        return self.code or f"{self.catalog_device.reference} @ {self.rail}"

    @property
    def width(self) -> int:
        return self.catalog_device.din_modules

    @property
    def end(self) -> int:
        return self.position + self.width

    @property
    def is_actuator(self) -> bool:
        return self.catalog_device.device_type == DeviceType.ACTUATOR

    @property
    def is_protection(self) -> bool:
        return self.catalog_device.device_type == DeviceType.PROTECTION

    def clean(self):
        device = self.catalog_device
        if device.device_type not in DIN_TYPES:
            raise ValidationError({"catalog_device": "Este modelo no va en carril DIN."})
        if self.end > self.rail.capacity_modules:
            raise ValidationError({"position": f"No cabe: el carril tiene {self.rail.capacity_modules}U."})
        others = self.rail.modules.exclude(pk=self.pk).select_related("catalog_device")
        for other in others:
            if self.position < other.end and other.position < self.end:
                raise ValidationError({"position": f"Se solapa con {other}."})


def channel_label(channel: int) -> str:
    """1 -> A, 2 -> B … (nomenclatura habitual en actuadores, p. ej. GVS 16ch canal C)."""
    letters = string.ascii_uppercase
    return letters[channel - 1] if 1 <= channel <= len(letters) else str(channel)


class ChannelAssignment(TimeStamped):
    load = models.OneToOneField(
        PlacedDevice, on_delete=models.CASCADE, related_name="channel_assignment", verbose_name="carga"
    )
    actuator = models.ForeignKey(
        PanelModule, on_delete=models.CASCADE, related_name="channel_assignments", verbose_name="actuador"
    )
    channel = models.PositiveSmallIntegerField("canal", validators=[MinValueValidator(1)])
    protection = models.ForeignKey(
        PanelModule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="protected_loads",
        verbose_name="protección",
    )

    class Meta:
        ordering = ["actuator", "channel"]
        verbose_name = "asignación de canal"
        verbose_name_plural = "asignaciones de canal"
        constraints = [
            models.UniqueConstraint(fields=["actuator", "channel"], name="assignment_unique_actuator_channel"),
        ]

    def __str__(self) -> str:
        return f"{self.load.code} → {self.actuator} canal {self.channel_label}"

    @property
    def channel_label(self) -> str:
        return channel_label(self.channel)

    def clean(self):
        errors = {}
        if not self.load.is_load:
            errors["load"] = "Solo se asignan cargas (luces o persianas)."
        if not self.actuator.is_actuator:
            errors["actuator"] = "El módulo no es un actuador."
        elif self.channel > self.actuator.catalog_device.channels_count:
            errors["channel"] = f"El actuador tiene {self.actuator.catalog_device.channels_count} canales."
        elif self.actuator.rail.panel.project_id != self.load.project_id:
            errors["actuator"] = "El actuador está en un cuadro de otro proyecto."
        if self.protection_id and not self.protection.is_protection:
            errors["protection"] = "El módulo no es una protección."
        if errors:
            raise ValidationError(errors)
