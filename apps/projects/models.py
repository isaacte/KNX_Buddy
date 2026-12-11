"""Proyecto, plantas (con plano de fondo) y estancias."""

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

from apps.common.models import TimeStamped


class GAScheme(models.TextChoices):
    FUNCTION_FLOOR = "FUNCTION_FLOOR", "Función → planta → correlativo"
    FLOOR_FUNCTION = "FLOOR_FUNCTION", "Planta → función → correlativo"


class Project(TimeStamped):
    name = models.CharField("nombre", max_length=120)
    description = models.TextField("descripción", blank=True)
    ga_scheme = models.CharField(
        "esquema de direcciones de grupo", max_length=20, choices=GAScheme.choices, default=GAScheme.FUNCTION_FLOOR
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="knx_projects",
        verbose_name="propietario",
    )

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "proyecto"
        verbose_name_plural = "proyectos"

    def __str__(self) -> str:
        return self.name


class Floor(TimeStamped):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="floors", verbose_name="proyecto")
    name = models.CharField("nombre", max_length=80)
    code = models.CharField("código", max_length=8, help_text="Abreviatura para códigos y GAs, p. ej. PB, P1.")
    order = models.PositiveSmallIntegerField("orden", default=0, help_text="Orden y número de planta en las GAs.")
    # FileField (no ImageField) para admitir SVG además de PNG/JPG.
    plan_image = models.FileField(
        "plano",
        upload_to="plans/",
        blank=True,
        validators=[FileExtensionValidator(["png", "jpg", "jpeg", "svg"])],
    )
    image_width = models.PositiveIntegerField("ancho de la imagen (px)", null=True, blank=True)
    image_height = models.PositiveIntegerField("alto de la imagen (px)", null=True, blank=True)
    scale_px_per_m = models.FloatField("escala (px por metro)", null=True, blank=True)

    class Meta:
        ordering = ["project", "order"]
        verbose_name = "planta"
        verbose_name_plural = "plantas"
        constraints = [
            models.UniqueConstraint(fields=["project", "code"], name="floor_unique_code_per_project"),
        ]

    def __str__(self) -> str:
        return f"{self.project} · {self.name}"


class Room(TimeStamped):
    floor = models.ForeignKey(Floor, on_delete=models.CASCADE, related_name="rooms", verbose_name="planta")
    name = models.CharField("nombre", max_length=80)
    code = models.CharField("código", max_length=8, help_text="Abreviatura, p. ej. SAL, COC, HAB1.")
    order = models.PositiveSmallIntegerField("orden", default=0)
    polygon = models.JSONField(
        "polígono", null=True, blank=True, help_text="Lista [[x, y], …] en píxeles del plano (opcional)."
    )

    class Meta:
        ordering = ["floor", "order", "name"]
        verbose_name = "estancia"
        verbose_name_plural = "estancias"
        constraints = [
            models.UniqueConstraint(fields=["floor", "code"], name="room_unique_code_per_floor"),
        ]

    def __str__(self) -> str:
        return f"{self.floor.name} · {self.name}"
