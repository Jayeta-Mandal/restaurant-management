from django import forms
from restaurant.models import Category, MenuItem, Table


class BootstrapModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs['class'] = 'form-check-input'
            elif isinstance(widget, forms.Select):
                widget.attrs['class'] = 'form-select'
            else:
                widget.attrs['class'] = 'form-control'


class CategoryForm(BootstrapModelForm):
    class Meta:
        model = Category
        fields = ['name']


class MenuItemForm(BootstrapModelForm):
    class Meta:
        model = MenuItem
        fields = ['category', 'name', 'price', 'is_available']


class TableForm(BootstrapModelForm):
    class Meta:
        model = Table
        fields = ['number', 'capacity']