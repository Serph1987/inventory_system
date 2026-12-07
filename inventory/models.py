from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


def validate_not_future_date(value):
    """Перевіряє, щоб дата введення в експлуатацію не була в майбутньому."""
    if value and value > timezone.localdate():
        raise ValidationError('Дата введення в експлуатацію не може бути в майбутньому.')


class UserManager(DjangoUserManager):
    """Менеджер користувачів із автоматичним призначенням ролі admin для суперкористувача."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', User.Role.ADMIN)
        return super().create_superuser(username, email=email, password=password, **extra_fields)


class User(AbstractUser):
    """Кастомна модель користувача з підтримкою трьох ролей доступу."""

    class Role(models.TextChoices):
        ADMIN = 'admin', 'Адміністратор'
        MVO = 'mvo', 'Матеріально відповідальна особа'
        AUDITOR = 'auditor', 'Керівник / Аудитор'

    full_name = models.CharField('ПІБ', max_length=150, blank=True)
    role = models.CharField(
        'Роль',
        max_length=20,
        choices=Role.choices,
        default=Role.MVO,
    )

    objects = UserManager()

    REQUIRED_FIELDS = ['email', 'full_name']

    class Meta:
        verbose_name = 'Користувач'
        verbose_name_plural = 'Користувачі'
        ordering = ['username']

    def __str__(self) -> str:
        if self.full_name:
            return f'{self.full_name} ({self.get_role_display()})'
        return f'{self.username} ({self.get_role_display()})'

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_mvo_role(self) -> bool:
        return self.role == self.Role.MVO

    @property
    def is_auditor_role(self) -> bool:
        return self.role == self.Role.AUDITOR


class AssetType(models.Model):
    """Довідник типів обладнання та матеріальних цінностей."""

    name = models.CharField(
        'Назва типу',
        max_length=120,
        unique=True,
        error_messages={'unique': 'Тип обладнання з такою назвою вже існує.'},
    )
    code = models.CharField(
        'Код типу',
        max_length=30,
        unique=True,
        error_messages={'unique': 'Тип обладнання з таким кодом вже існує.'},
    )

    class Meta:
        verbose_name = 'Тип обладнання'
        verbose_name_plural = 'Типи обладнання'
        ordering = ['name']

    def __str__(self) -> str:
        return f'{self.name} ({self.code})'


class Location(models.Model):
    """Довідник приміщень / кабінетів та підрозділів установи."""

    room = models.CharField('Кабінет / Приміщення', max_length=50)
    department = models.CharField('Підрозділ', max_length=150)
    floor = models.SmallIntegerField('Поверх', default=1)

    class Meta:
        verbose_name = 'Приміщення'
        verbose_name_plural = 'Приміщення'
        ordering = ['department', 'room']
        constraints = [
            models.UniqueConstraint(
                fields=['room', 'department'],
                name='unique_location_room_department',
                violation_error_message='Такий кабінет у вказаному підрозділі вже існує.',
            ),
        ]

    def __str__(self) -> str:
        return f'Каб. {self.room} — {self.department} ({self.floor}-й поверх)'


class Asset(models.Model):
    """Облікова картка матеріальної цінності / одиниці оргтехніки."""

    class Status(models.TextChoices):
        IN_USE = 'in_use', 'В експлуатації'
        IN_REPAIR = 'in_repair', 'У ремонті'
        WRITTEN_OFF = 'written_off', 'Списано'

    inv_no = models.CharField(
        'Інвентарний номер',
        max_length=50,
        unique=True,
        error_messages={'unique': 'Інвентарний номер вже існує'},
    )
    serial_no = models.CharField('Серійний номер', max_length=100, blank=True)
    name = models.CharField('Назва матеріальної цінності', max_length=200)
    asset_type = models.ForeignKey(
        AssetType,
        on_delete=models.PROTECT,
        related_name='assets',
        verbose_name='Тип обладнання',
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name='assets',
        verbose_name='Приміщення / Кабінет',
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='assets',
        verbose_name='Матеріально відповідальна особа',
    )
    status = models.CharField(
        'Статус',
        max_length=20,
        choices=Status.choices,
        default=Status.IN_USE,
    )
    price = models.DecimalField(
        'Первісна вартість (грн)',
        max_digits=12,
        decimal_places=2,
        validators=[
            MinValueValidator(
                Decimal('0.00'),
                message='Вартість не може бути від’ємною.',
            )
        ],
    )
    commissioned_at = models.DateField(
        'Дата введення в експлуатацію',
        default=timezone.localdate,
        validators=[validate_not_future_date],
    )
    note = models.TextField('Примітка', blank=True)

    class Meta:
        verbose_name = 'Матеріальна цінність'
        verbose_name_plural = 'Матеріальні цінності'
        ordering = ['inv_no']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name='asset_price_gte_zero',
            ),
        ]

    def __str__(self) -> str:
        return f'[{self.inv_no}] {self.name}'


class TransferHistory(models.Model):
    """Історія переміщень матеріальних цінностей між приміщеннями."""

    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name='transfers',
        verbose_name='Матеріальна цінність',
    )
    from_location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name='transfers_out',
        verbose_name='З приміщення',
    )
    to_location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name='transfers_in',
        verbose_name='До приміщення',
    )
    moved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='performed_transfers',
        verbose_name='Ким переміщено',
    )
    moved_at = models.DateTimeField('Дата і час переміщення', auto_now_add=True)
    note = models.TextField('Примітка', blank=True)

    class Meta:
        verbose_name = 'Запис переміщення'
        verbose_name_plural = 'Історія переміщень'
        ordering = ['-moved_at', '-id']
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(from_location=models.F('to_location')),
                name='transfer_different_locations',
                violation_error_message='Неможливо перемістити об’єкт у той самий кабінет.',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.asset.inv_no}: {self.from_location.room} → {self.to_location.room}'

    def clean(self):
        super().clean()
        errors = {}
        if (
            self.from_location_id
            and self.to_location_id
            and self.from_location_id == self.to_location_id
        ):
            errors['to_location'] = 'Неможливо перемістити об’єкт у той самий кабінет.'
        if self.asset_id and self.asset.status == Asset.Status.WRITTEN_OFF:
            errors['asset'] = 'Неможливо перемістити списану матеріальну цінність.'
        if errors:
            raise ValidationError(errors)
