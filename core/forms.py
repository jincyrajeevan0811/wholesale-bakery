from django import forms


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, attrs=None, format="%Y-%m-%d"):
        super().__init__(attrs=attrs, format=format)


class StyledFormMixin:
    """Adds consistent CSS classes to every widget so templates stay clean."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css = "input select"
            elif isinstance(widget, forms.FileInput):
                css = "input file"
            elif isinstance(widget, forms.Textarea):
                css = "input textarea"
                widget.attrs.setdefault("rows", 3)
            else:
                css = "input"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()
            if isinstance(widget, forms.NumberInput):
                widget.attrs.setdefault("inputmode", "decimal")


class StyledForm(StyledFormMixin, forms.Form):
    pass


class StyledModelForm(StyledFormMixin, forms.ModelForm):
    pass
