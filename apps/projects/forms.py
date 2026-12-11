from django import forms

from apps.catalog.forms import INPUT

from .models import Floor, Project, Room
from .services import read_image_size


class StyledForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput | forms.ClearableFileInput):
                field.widget.attrs.setdefault("class", INPUT)


class ProjectForm(StyledForm):
    class Meta:
        model = Project
        fields = ["name", "description", "ga_scheme"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}


class FloorForm(StyledForm):
    class Meta:
        model = Floor
        fields = ["name", "code", "order", "plan_image", "scale_px_per_m"]

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        if project is not None:
            self.instance.project = project
        self.fields["plan_image"].widget.attrs["accept"] = ".png,.jpg,.jpeg,.svg"
        self.fields["plan_image"].help_text = "PNG, JPG o SVG. Será el fondo bloqueado del editor."

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        # `project` no es campo del formulario, así que Django no valida esta unicidad por nosotros.
        clash = Floor.objects.filter(project_id=self.instance.project_id, code=code).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("Ya hay una planta con este código en el proyecto.")
        return code

    def clean_plan_image(self):
        image = self.cleaned_data.get("plan_image")
        # Solo se mide un fichero recién subido (los ya guardados conservan su tamaño).
        if image and hasattr(image, "content_type"):
            size = read_image_size(image)
            if size is None:
                raise forms.ValidationError("No se puede leer la imagen del plano.")
            self._image_size = size
        return image

    def save(self, commit=True):
        floor = super().save(commit=False)
        if size := getattr(self, "_image_size", None):
            floor.image_width, floor.image_height = size
        elif not floor.plan_image:
            floor.image_width = floor.image_height = None
        if commit:
            floor.save()
        return floor


class RoomForm(StyledForm):
    class Meta:
        model = Room
        fields = ["name", "code", "order"]

    def __init__(self, *args, floor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if floor is not None:
            self.instance.floor = floor
        self.fields["name"].widget.attrs["placeholder"] = "Nombre, p. ej. Salón"
        self.fields["code"].widget.attrs["placeholder"] = "SAL"
        self.fields["order"].required = False

    def clean_order(self):
        return self.cleaned_data.get("order") or 0

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        clash = Room.objects.filter(floor_id=self.instance.floor_id, code=code).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("Ya hay una estancia con este código en la planta.")
        return code
