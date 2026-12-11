from django.db import models


class TimeStamped(models.Model):
    """Mixin abstracto: fechas de creación y última modificación."""

    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        abstract = True
