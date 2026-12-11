from django import forms

from .models import CatalogDevice

INPUT = (
    "w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-500 "
    "focus:outline-none focus:ring-1 focus:ring-sky-500"
)


class CatalogDeviceForm(forms.ModelForm):
    class Meta:
        model = CatalogDevice
        fields = [
            "manufacturer",
            "reference",
            "name",
            "description",
            "device_type",
            "subtype",
            "din_modules",
            "channels_count",
            "blind_channel_span",
            "buttons_count",
            "rated_current_a",
            "poles",
            "datasheet_url",
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", INPUT)


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": ".knxprod,.knxproj,.zip"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, list | tuple):
            return [single(d, initial) for d in data]
        return [single(data, initial)]


class KnxprodImportForm(forms.Form):
    files = MultipleFileField(
        label="Ficheros .knxprod",
        help_text="Descárgalos de la web del fabricante. También vale un .knxproj o un ZIP con varios .knxprod.",
    )
    manufacturer = forms.CharField(
        label="Fabricante (opcional)",
        required=False,
        max_length=80,
        help_text="Déjalo vacío para usar el nombre del fichero. Escribe p. ej. «GVS Smart» para unirlo al del seed.",
    )
    overwrite = forms.BooleanField(
        label="Sobrescribir modelos creados a mano o por el seed", required=False, initial=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput | forms.FileInput):
                field.widget.attrs.setdefault("class", INPUT)
