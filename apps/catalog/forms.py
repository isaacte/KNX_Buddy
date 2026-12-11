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
