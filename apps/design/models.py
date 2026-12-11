"""Dispositivos colocados en el plano, teclas de pulsadores, acciones y escenas.

Las altas y la validación que depende de relaciones M2M viven en `apps.design.services`
(`placement.place_device`, `mapping.set_action`); los modelos solo validan lo local.
"""

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.catalog.models import LOAD_TYPES, PLACEABLE_TYPES, CatalogDevice, DeviceType
from apps.common.models import TimeStamped
from apps.projects.models import Floor, Project, Room


class PlacedDeviceQuerySet(models.QuerySet):
    def loads(self):
        return self.filter(catalog_device__device_type__in=LOAD_TYPES)

    def lights(self):
        return self.filter(catalog_device__device_type=DeviceType.LOAD_LIGHT)

    def blinds(self):
        return self.filter(catalog_device__device_type=DeviceType.LOAD_BLIND)

    def switches(self):
        return self.filter(catalog_device__device_type=DeviceType.INPUT_SWITCH)


class PlacedDevice(TimeStamped):
    """Luz, persiana o pulsador colocado en el plano de una planta."""

    # Desnormalizado para consultar todo el proyecto ("Apagar todo") y exigir códigos únicos.
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="placed_devices", verbose_name="proyecto"
    )
    floor = models.ForeignKey(Floor, on_delete=models.CASCADE, related_name="devices", verbose_name="planta")
    room = models.ForeignKey(
        Room, on_delete=models.SET_NULL, null=True, blank=True, related_name="devices", verbose_name="estancia"
    )
    catalog_device = models.ForeignKey(
        CatalogDevice, on_delete=models.PROTECT, related_name="placements", verbose_name="modelo"
    )
    code = models.CharField("código", max_length=24, help_text="Código corto, p. ej. L-SAL-01, P-HAB1-6T.")
    label = models.CharField("etiqueta", max_length=80, blank=True)
    x = models.FloatField(help_text="Píxeles de la imagen original del plano.")
    y = models.FloatField(help_text="Píxeles de la imagen original del plano.")
    rotation = models.FloatField(default=0)

    objects = PlacedDeviceQuerySet.as_manager()

    class Meta:
        ordering = ["floor", "code"]
        verbose_name = "dispositivo en plano"
        verbose_name_plural = "dispositivos en plano"
        constraints = [
            models.UniqueConstraint(fields=["project", "code"], name="placed_unique_code_per_project"),
        ]
        indexes = [models.Index(fields=["floor"])]

    def __str__(self) -> str:
        return self.code

    @property
    def device_type(self) -> str:
        return self.catalog_device.device_type

    @property
    def subtype(self) -> str:
        return self.catalog_device.subtype

    @property
    def is_load(self) -> bool:
        return self.catalog_device.is_load

    @property
    def is_light(self) -> bool:
        return self.device_type == DeviceType.LOAD_LIGHT

    @property
    def is_blind(self) -> bool:
        return self.device_type == DeviceType.LOAD_BLIND

    @property
    def is_switch(self) -> bool:
        return self.catalog_device.is_switch

    @property
    def is_dimmable(self) -> bool:
        return self.catalog_device.is_dimmable

    def clean(self):
        errors = {}
        if self.catalog_device_id and self.catalog_device.device_type not in PLACEABLE_TYPES:
            errors["catalog_device"] = "En el plano solo se colocan luces, persianas y pulsadores."
        if self.floor_id and self.project_id and self.floor.project_id != self.project_id:
            errors["floor"] = "La planta pertenece a otro proyecto."
        if self.room_id and self.floor_id and self.room.floor_id != self.floor_id:
            errors["room"] = "La estancia no pertenece a esta planta."
        if errors:
            raise ValidationError(errors)


class SwitchButton(TimeStamped):
    placed_device = models.ForeignKey(
        PlacedDevice, on_delete=models.CASCADE, related_name="buttons", verbose_name="pulsador"
    )
    index = models.PositiveSmallIntegerField("tecla", validators=[MinValueValidator(1)])
    label = models.CharField("etiqueta", max_length=40, blank=True)

    class Meta:
        ordering = ["placed_device", "index"]
        verbose_name = "tecla"
        verbose_name_plural = "teclas"
        constraints = [
            models.UniqueConstraint(fields=["placed_device", "index"], name="button_unique_index_per_switch"),
        ]

    def __str__(self) -> str:
        return f"{self.placed_device.code} · T{self.index}"


class PressType(models.TextChoices):
    SHORT = "SHORT", "Pulsación corta"
    LONG = "LONG", "Pulsación larga"


class ActionType(models.TextChoices):
    TOGGLE = "TOGGLE", "Conmutar"
    ON = "ON", "Encender"
    OFF = "OFF", "Apagar"
    DIM_UP = "DIM_UP", "Regular +"
    DIM_DOWN = "DIM_DOWN", "Regular −"
    BLIND_UP = "BLIND_UP", "Subir persiana"
    BLIND_DOWN = "BLIND_DOWN", "Bajar persiana"
    SCENE = "SCENE", "Escena"


class Scene(TimeStamped):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="scenes", verbose_name="proyecto")
    name = models.CharField("nombre", max_length=60)
    # Número de escena tal como lo ve el usuario (1..64); en el bus DPT 17.001 viaja como 0..63.
    number = models.PositiveSmallIntegerField("número", validators=[MinValueValidator(1), MaxValueValidator(64)])

    class Meta:
        ordering = ["project", "number"]
        verbose_name = "escena"
        verbose_name_plural = "escenas"
        constraints = [
            models.UniqueConstraint(fields=["project", "number"], name="scene_unique_number_per_project"),
            models.UniqueConstraint(fields=["project", "name"], name="scene_unique_name_per_project"),
        ]

    def __str__(self) -> str:
        return f"{self.number}: {self.name}"


class ButtonAction(TimeStamped):
    """Qué hace una tecla con una pulsación (corta o larga). Una acción por tecla y tipo de pulsación."""

    button = models.ForeignKey(SwitchButton, on_delete=models.CASCADE, related_name="actions", verbose_name="tecla")
    press_type = models.CharField("pulsación", max_length=5, choices=PressType.choices)
    action_type = models.CharField("acción", max_length=10, choices=ActionType.choices)
    targets = models.ManyToManyField(PlacedDevice, blank=True, related_name="controlled_by", verbose_name="cargas")
    scene = models.ForeignKey(
        Scene, on_delete=models.CASCADE, null=True, blank=True, related_name="button_actions", verbose_name="escena"
    )

    class Meta:
        ordering = ["button", "press_type"]
        verbose_name = "acción de tecla"
        verbose_name_plural = "acciones de tecla"
        constraints = [
            models.UniqueConstraint(fields=["button", "press_type"], name="buttonaction_unique_press"),
            models.CheckConstraint(
                condition=(
                    models.Q(action_type="SCENE", scene__isnull=False)
                    | (~models.Q(action_type="SCENE") & models.Q(scene__isnull=True))
                ),
                name="buttonaction_scene_consistency",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.button} [{self.get_press_type_display()}] {self.get_action_type_display()}"


class SceneCommand(models.TextChoices):
    ON = "ON", "Encender / bajar"
    OFF = "OFF", "Apagar / subir"
    DIM_VALUE = "DIM_VALUE", "Regulación %"
    BLIND_POSITION = "BLIND_POSITION", "Posición persiana %"


SCENE_COMMANDS_WITH_VALUE = frozenset({SceneCommand.DIM_VALUE, SceneCommand.BLIND_POSITION})


class SceneTarget(TimeStamped):
    scene = models.ForeignKey(Scene, on_delete=models.CASCADE, related_name="targets", verbose_name="escena")
    placed_device = models.ForeignKey(
        PlacedDevice, on_delete=models.CASCADE, related_name="scene_targets", verbose_name="carga"
    )
    command = models.CharField("orden", max_length=20, choices=SceneCommand.choices)
    value = models.PositiveSmallIntegerField(
        "valor %",
        null=True,
        blank=True,
        validators=[MaxValueValidator(100)],
        help_text="Brillo (DIM_VALUE) o posición de persiana (BLIND_POSITION, 0 = abierta).",
    )

    class Meta:
        ordering = ["scene", "placed_device__code"]
        verbose_name = "carga de escena"
        verbose_name_plural = "cargas de escena"
        constraints = [
            models.UniqueConstraint(fields=["scene", "placed_device"], name="scenetarget_unique_device"),
        ]

    def __str__(self) -> str:
        suffix = f" {self.value}%" if self.value is not None else ""
        return f"{self.scene.name}: {self.placed_device.code} → {self.command}{suffix}"

    def clean(self):
        errors = {}
        device = self.placed_device
        if device.project_id != self.scene.project_id:
            errors["placed_device"] = "La carga pertenece a otro proyecto."
        elif not device.is_load:
            errors["placed_device"] = "Solo luces y persianas forman parte de una escena."
        elif self.command == SceneCommand.DIM_VALUE and not device.is_dimmable:
            errors["command"] = "Esta luz no es regulable."
        elif self.command == SceneCommand.BLIND_POSITION and not device.is_blind:
            errors["command"] = "La posición solo aplica a persianas."
        if self.command in SCENE_COMMANDS_WITH_VALUE:
            if self.value is None:
                errors["value"] = "Indica un valor entre 0 y 100."
        elif self.value is not None:
            errors["value"] = "Esta orden no lleva valor."
        if errors:
            raise ValidationError(errors)
