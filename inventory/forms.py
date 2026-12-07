from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserCreationForm,
)
from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from django.utils import timezone

from .models import Asset, AssetType, Location, User


class BootstrapFormMixin:
    """Додає класи Bootstrap 5, українські повідомлення про помилки та підсвічування is-invalid."""

    def _apply_bootstrap_classes(self):
        for field in self.fields.values():
            field.error_messages['required'] = (
                'Це поле є обов’язковим для заповнення.'
            )
            field.error_messages.setdefault('invalid', 'Введіть коректне значення.')

            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css_class = 'form-check-input'
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css_class = 'form-select'
            else:
                css_class = 'form-control'

            existing = widget.attrs.get('class', '')
            classes = [c for c in existing.split() if c != css_class]
            classes.append(css_class)
            widget.attrs['class'] = ' '.join(classes)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def full_clean(self):
        super().full_clean()
        if self.is_bound:
            for name in self.errors:
                if name in self.fields:
                    widget = self.fields[name].widget
                    existing = widget.attrs.get('class', '')
                    if 'is-invalid' not in existing.split():
                        widget.attrs['class'] = f'{existing} is-invalid'.strip()


class UserLoginForm(BootstrapFormMixin, AuthenticationForm):
    """Форма входу без розкриття, яке саме поле введено невірно (TC-02)."""

    username = forms.CharField(
        label='Логін користувача',
        widget=forms.TextInput(
            attrs={'autofocus': True, 'placeholder': 'Введіть логін'}
        ),
    )
    password = forms.CharField(
        label='Пароль',
        strip=False,
        widget=forms.PasswordInput(
            attrs={'autocomplete': 'current-password', 'placeholder': 'Введіть пароль'}
        ),
    )

    error_messages = {
        'invalid_login': 'Невірний логін або пароль. Перевірте правильність введених даних.',
        'inactive': 'Цей обліковий запис заблоковано. Зверніться до адміністратора системи.',
    }


class UserPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    """Форма зміни власного пароля користувачем."""

    old_password = forms.CharField(
        label='Поточний пароль',
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}),
    )
    new_password1 = forms.CharField(
        label='Новий пароль',
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )
    new_password2 = forms.CharField(
        label='Підтвердження нового пароля',
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )


class UserCreateForm(BootstrapFormMixin, UserCreationForm):
    """Форма створення облікового запису адміністратором."""

    full_name = forms.CharField(
        label='ПІБ (повністю)',
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={'placeholder': 'Іваненко Іван Іванович'}),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'full_name', 'email', 'role', 'is_active')
        labels = {
            'username': 'Логін',
            'email': 'Електронна пошта',
            'role': 'Роль у системі',
            'is_active': 'Активний обліковий запис',
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = user.role == User.Role.ADMIN
        if commit:
            user.save()
        return user


class UserUpdateForm(BootstrapFormMixin, forms.ModelForm):
    """Форма редагування та блокування користувача адміністратором."""

    full_name = forms.CharField(
        label='ПІБ (повністю)',
        max_length=150,
        required=True,
    )
    new_password = forms.CharField(
        label='Новий пароль (необов’язково)',
        required=False,
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'autocomplete': 'new-password',
                'placeholder': 'Залиште порожнім, щоб не змінювати пароль',
            }
        ),
        help_text='Заповніть лише у разі необхідності скидання пароля користувачу.',
    )

    class Meta:
        model = User
        fields = ('username', 'full_name', 'email', 'role', 'is_active')
        labels = {
            'username': 'Логін',
            'email': 'Електронна пошта',
            'role': 'Роль у системі',
            'is_active': 'Активний обліковий запис',
        }

    def clean_new_password(self):
        password = self.cleaned_data.get('new_password')
        if password:
            validate_password(password, self.instance)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        if user.role == User.Role.ADMIN:
            user.is_staff = True
        else:
            user.is_staff = False
            user.is_superuser = False
        new_password = self.cleaned_data.get('new_password')
        if new_password:
            user.set_password(new_password)
        if commit:
            user.save()
        return user


class AssetTypeForm(BootstrapFormMixin, forms.ModelForm):
    """Форма довідника типів обладнання (AssetType)."""

    class Meta:
        model = AssetType
        fields = ('code', 'name')
        widgets = {
            'code': forms.TextInput(attrs={'placeholder': 'Наприклад: PC, PRN, MON'}),
            'name': forms.TextInput(
                attrs={'placeholder': 'Наприклад: Персональний комп’ютер'}
            ),
        }

    def clean_code(self):
        return self.cleaned_data['code'].strip().upper()

    def clean_name(self):
        return self.cleaned_data['name'].strip()


class LocationForm(BootstrapFormMixin, forms.ModelForm):
    """Форма довідника приміщень і підрозділів (Location)."""

    class Meta:
        model = Location
        fields = ('room', 'department', 'floor')
        widgets = {
            'room': forms.TextInput(attrs={'placeholder': 'Наприклад: 101 або Склад-1'}),
            'department': forms.TextInput(
                attrs={'placeholder': 'Наприклад: ІТ-відділ або Бухгалтерія'}
            ),
            'floor': forms.NumberInput(attrs={'min': -5, 'max': 100}),
        }

    def clean_room(self):
        return self.cleaned_data['room'].strip()

    def clean_department(self):
        return self.cleaned_data['department'].strip()


class AssetForm(BootstrapFormMixin, forms.ModelForm):
    """Форма створення та редагування картки матеріальної цінності (Asset)."""

    class Meta:
        model = Asset
        fields = (
            'inv_no',
            'name',
            'serial_no',
            'asset_type',
            'location',
            'owner',
            'status',
            'price',
            'commissioned_at',
            'note',
        )
        widgets = {
            'inv_no': forms.TextInput(attrs={'placeholder': 'Наприклад: INV-2026-0001'}),
            'name': forms.TextInput(
                attrs={'placeholder': 'Наприклад: Ноутбук Lenovo ThinkPad E16'}
            ),
            'serial_no': forms.TextInput(
                attrs={'placeholder': 'Серійний номер виробника (за наявності)'}
            ),
            'price': forms.NumberInput(attrs={'min': '0', 'step': '0.01'}),
            'commissioned_at': forms.DateInput(
                format='%Y-%m-%d',
                attrs={'type': 'date'},
            ),
            'note': forms.Textarea(
                attrs={'rows': 3, 'placeholder': 'Додаткові характеристики або примітки'}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['commissioned_at'].widget.attrs['max'] = (
            timezone.localdate().isoformat()
        )
        owner_filter = Q(is_active=True)
        if self.instance and self.instance.pk and self.instance.owner_id:
            owner_filter |= Q(pk=self.instance.owner_id)
        self.fields['owner'].queryset = User.objects.filter(owner_filter).order_by(
            'full_name', 'username'
        )
        if self.instance and self.instance.pk:
            self.fields['location'].disabled = True
            self.fields['location'].help_text = (
                'Зміна кабінету виконується через «Оформити переміщення» для збереження історії.'
            )

    def clean_inv_no(self):
        return self.cleaned_data['inv_no'].strip()

    def clean_name(self):
        return self.cleaned_data['name'].strip()

    def clean_serial_no(self):
        return self.cleaned_data.get('serial_no', '').strip()


class TransferForm(BootstrapFormMixin, forms.Form):
    """Форма оформлення переміщення матеріальної цінності між приміщеннями (TC-14, TC-15)."""

    to_location = forms.ModelChoiceField(
        label='Нове приміщення (куди перемістити)',
        queryset=Location.objects.none(),
        empty_label='— Оберіть приміщення призначення —',
    )
    note = forms.CharField(
        label='Підстава / примітка переміщення',
        required=False,
        widget=forms.Textarea(
            attrs={
                'rows': 3,
                'placeholder': 'Наприклад: Службова записка № 18 або акт передачі',
            }
        ),
    )

    def __init__(self, *args, asset: Asset, **kwargs):
        self.asset = asset
        super().__init__(*args, **kwargs)
        self.fields['to_location'].queryset = Location.objects.order_by(
            'department', 'room'
        )

    def clean(self):
        cleaned_data = super().clean()
        if self.asset.status == Asset.Status.WRITTEN_OFF:
            raise forms.ValidationError(
                'Неможливо перемістити списану матеріальну цінність.'
            )

        to_location = cleaned_data.get('to_location')
        if to_location and to_location.pk == self.asset.location_id:
            self.add_error(
                'to_location',
                'Неможливо перемістити об’єкт у той самий кабінет.',
            )
        return cleaned_data


class AssetFilterForm(forms.Form):
    """Форма пошуку та багатокритеріальної фільтрації реєстру майна (TC-17, TC-18)."""

    q = forms.CharField(
        label='Пошук',
        required=False,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control form-control-sm',
                'placeholder': 'Інв. №, назва або серійний №...',
            }
        ),
    )
    location = forms.ModelChoiceField(
        label='Приміщення',
        queryset=Location.objects.none(),
        required=False,
        empty_label='Усі приміщення',
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
    )
    asset_type = forms.ModelChoiceField(
        label='Тип обладнання',
        queryset=AssetType.objects.none(),
        required=False,
        empty_label='Усі типи обладнання',
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
    )
    status = forms.ChoiceField(
        label='Статус',
        choices=[('', 'Усі статуси'), *Asset.Status.choices],
        required=False,
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
    )
    owner = forms.ModelChoiceField(
        label='Відповідальна особа (МВО)',
        queryset=User.objects.none(),
        required=False,
        empty_label='Усі відповідальні особи',
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['location'].queryset = Location.objects.order_by(
            'department', 'room'
        )
        self.fields['asset_type'].queryset = AssetType.objects.order_by('name')
        self.fields['owner'].queryset = User.objects.order_by(
            'full_name', 'username'
        )
