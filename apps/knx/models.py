"""Direcciones de grupo KNX (3 niveles) y nombres de los grupos principal/intermedio.

Las genera `apps.knx.services.ga_generator` (M6) a partir de cargas, escenas y acciones centrales.
"""

from django.core.validators import MaxValueValidator, RegexValidator
from django.db import models

from apps.common.models import TimeStamped
from apps.design.models import ButtonAction, PlacedDevice, Scene
from apps.projects.models import Project

dpt_validator = RegexValidator(r"^\d{1,3}\.\d{3}$", "Formato DPT esperado: 1.001, 5.001…")


class GroupRange(TimeStamped):
    """Nombre de un grupo principal (middle = null) o intermedio, necesario para el CSV de ETS."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="group_ranges", verbose_name="proyecto")
    main = models.PositiveSmallIntegerField("principal", validators=[MaxValueValidator(31)])
    middle = models.PositiveSmallIntegerField("intermedio", null=True, blank=True, validators=[MaxValueValidator(7)])
    name = models.CharField("nombre", max_length=80)

    class Meta:
        ordering = ["project", "main", "middle"]
        verbose_name = "rango de grupos"
        verbose_name_plural = "rangos de grupos"
        constraints = [
            models.UniqueConstraint(
                fields=["project", "main", "middle"], nulls_distinct=False, name="grouprange_unique_level"
            ),
        ]

    def __str__(self) -> str:
        level = f"{self.main}/-" if self.middle is None else f"{self.main}/{self.middle}"
        return f"{level} {self.name}"


class GAFunction(models.TextChoices):
    SWITCH = "SWITCH", "Conmutar"
    SWITCH_STATUS = "SWITCH_STATUS", "Estado conmutación"
    DIM_STEP = "DIM_STEP", "Regulación relativa"
    DIM_VALUE = "DIM_VALUE", "Valor de regulación"
    DIM_STATUS = "DIM_STATUS", "Estado de regulación"
    BLIND_MOVE = "BLIND_MOVE", "Subir/bajar"
    BLIND_STOP = "BLIND_STOP", "Parar/paso"
    BLIND_POSITION = "BLIND_POSITION", "Posición"
    BLIND_POSITION_STATUS = "BLIND_POSITION_STATUS", "Estado posición"
    SCENE = "SCENE", "Escena"
    CENTRAL = "CENTRAL", "Central"


class GroupAddress(TimeStamped):
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="group_addresses", verbose_name="proyecto"
    )
    main = models.PositiveSmallIntegerField("principal", validators=[MaxValueValidator(31)])
    middle = models.PositiveSmallIntegerField("intermedio", validators=[MaxValueValidator(7)])
    sub = models.PositiveSmallIntegerField("subgrupo", validators=[MaxValueValidator(255)])
    name = models.CharField("nombre", max_length=120)
    dpt = models.CharField("DPT", max_length=10, validators=[dpt_validator])
    function = models.CharField("función", max_length=24, choices=GAFunction.choices)
    # Origen de la GA (uno de los tres, o ninguno si se creó a mano).
    placed_device = models.ForeignKey(
        PlacedDevice,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="group_addresses",
        verbose_name="carga",
    )
    scene = models.ForeignKey(
        Scene, on_delete=models.CASCADE, null=True, blank=True, related_name="group_addresses", verbose_name="escena"
    )
    button_action = models.ForeignKey(
        ButtonAction,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="group_addresses",
        verbose_name="acción central",
    )
    listeners = models.ManyToManyField(
        PlacedDevice, blank=True, related_name="listened_gas", verbose_name="cargas que escuchan"
    )
    description = models.CharField("descripción", max_length=255, blank=True)
    locked = models.BooleanField("bloqueada", default=False, help_text="Editada a mano: el generador no la toca.")

    class Meta:
        ordering = ["project", "main", "middle", "sub"]
        verbose_name = "dirección de grupo"
        verbose_name_plural = "direcciones de grupo"
        constraints = [
            models.UniqueConstraint(fields=["project", "main", "middle", "sub"], name="ga_unique_address"),
            models.UniqueConstraint(
                fields=["project", "function", "placed_device", "scene", "button_action"],
                nulls_distinct=False,
                name="ga_unique_source",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.address} {self.name}"

    @property
    def address(self) -> str:
        return f"{self.main}/{self.middle}/{self.sub}"
