from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.forms import PasswordChangeForm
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


ROLE_CHOICES = [('waiter', 'Staff'), ('manager', 'Manager')]


class StaffCreateForm(BootstrapModelForm):
    password = forms.CharField(widget=forms.PasswordInput)
    role = forms.ChoiceField(choices=ROLE_CHOICES)

    class Meta:
        model = User
        fields = ['username', 'first_name']
        labels = {'first_name': 'Name'}

    def clean_password(self):
        password = self.cleaned_data['password']
        validate_password(password)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        user.is_staff = self.cleaned_data['role'] == 'manager'
        if commit:
            user.save()
        return user


class StaffEditForm(BootstrapModelForm):
    role = forms.ChoiceField(choices=ROLE_CHOICES)
    new_password = forms.CharField(
        required=False, widget=forms.PasswordInput,
        label='New password (leave blank to keep the current one)')

    class Meta:
        model = User
        fields = ['first_name', 'is_active']
        labels = {'first_name': 'Name', 'is_active': 'Active (can log in)'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].initial = (
            'manager' if self.instance.is_staff else 'waiter')

    def clean_new_password(self):
        password = self.cleaned_data['new_password']
        if password:
            validate_password(password)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = self.cleaned_data['role'] == 'manager'
        if self.cleaned_data['new_password']:
            user.set_password(self.cleaned_data['new_password'])
        if commit:
            user.save()
        return user


class ReportFilterForm(forms.Form):
    start = forms.DateField(label='From', widget=forms.DateInput(
        format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}))
    end = forms.DateField(label='To', widget=forms.DateInput(
        format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}))

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get('start'), cleaned.get('end')
        if start and end:
            if end < start:
                raise forms.ValidationError(
                    'The end date must not be before the start date.')
            if (end - start).days > 366:
                raise forms.ValidationError(
                    'Please choose a range of at most one year.')
        return cleaned


class StyledPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'