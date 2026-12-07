from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db.models import ProtectedError
from django.utils import timezone

from inventory.models import Asset, AssetType, Location, TransferHistory, User


@pytest.mark.django_db
class TestInventoryModels:
    def setup_method(self):
        self.user_mvo = User.objects.create_user(
            username='mvo_user',
            password='StrongPassword123!',
            full_name='Іваненко Іван Іванович',
            role=User.Role.MVO,
        )
        self.asset_type = AssetType.objects.create(name='Персональний комп’ютер', code='PC')
        self.loc_101 = Location.objects.create(room='101', department='ІТ-відділ', floor=1)
        self.loc_202 = Location.objects.create(room='202', department='Бухгалтерія', floor=2)

    def test_user_roles_and_superuser_default(self):
        admin_user = User.objects.create_superuser(
            username='root_admin',
            email='admin@example.com',
            password='StrongPassword123!',
            full_name='Петренко Петро Петрович',
        )
        assert admin_user.role == User.Role.ADMIN
        assert admin_user.is_admin_role is True
        assert self.user_mvo.is_mvo_role is True

    def test_location_unique_room_department(self):
        duplicate = Location(room='101', department='ІТ-відділ', floor=1)
        with pytest.raises(ValidationError):
            duplicate.full_clean()

    def test_protect_on_delete_location_and_type(self):
        """TC-07: Видалення Location або AssetType із закріпленим об’єктом блокується PROTECT."""
        Asset.objects.create(
            inv_no='INV-0001',
            serial_no='SN-001',
            name='Системний блок Dell OptiPlex',
            asset_type=self.asset_type,
            location=self.loc_101,
            owner=self.user_mvo,
            price=Decimal('24500.00'),
        )
        with pytest.raises(ProtectedError):
            self.loc_101.delete()
        with pytest.raises(ProtectedError):
            self.asset_type.delete()
        with pytest.raises(ProtectedError):
            self.user_mvo.delete()

    def test_duplicate_inv_no_validation_message(self):
        """TC-11: Дублікат inv_no повертає повідомлення «Інвентарний номер вже існує»."""
        Asset.objects.create(
            inv_no='INV-0002',
            name='Монітор LG 24"',
            asset_type=self.asset_type,
            location=self.loc_101,
            owner=self.user_mvo,
            price=Decimal('6200.00'),
        )
        dup_asset = Asset(
            inv_no='INV-0002',
            name='Монітор Samsung',
            asset_type=self.asset_type,
            location=self.loc_101,
            owner=self.user_mvo,
            price=Decimal('7000.00'),
        )
        with pytest.raises(ValidationError) as exc_info:
            dup_asset.full_clean()
        assert 'Інвентарний номер вже існує' in exc_info.value.message_dict['inv_no']

    def test_negative_price_and_future_date_rejected(self):
        """TC-12: Від’ємна вартість або майбутня дата введення відхиляються."""
        future_date = timezone.localdate() + timedelta(days=1)
        invalid_asset = Asset(
            inv_no='INV-0003',
            name='Принтер HP LaserJet',
            asset_type=self.asset_type,
            location=self.loc_101,
            owner=self.user_mvo,
            price=Decimal('-500.00'),
            commissioned_at=future_date,
        )
        with pytest.raises(ValidationError) as exc_info:
            invalid_asset.full_clean()
        assert 'price' in exc_info.value.message_dict
        assert 'commissioned_at' in exc_info.value.message_dict

    def test_transfer_validation_and_ordering(self):
        """TC-15, TC-16: Заборона переміщення в той самий кабінет / списаного об’єкта та сортування -moved_at."""
        asset = Asset.objects.create(
            inv_no='INV-0004',
            name='Ноутбук Lenovo ThinkPad',
            asset_type=self.asset_type,
            location=self.loc_101,
            owner=self.user_mvo,
            price=Decimal('38000.00'),
        )

        same_room_transfer = TransferHistory(
            asset=asset,
            from_location=self.loc_101,
            to_location=self.loc_101,
            moved_by=self.user_mvo,
        )
        with pytest.raises(ValidationError) as exc_same:
            same_room_transfer.full_clean()
        assert 'to_location' in exc_same.value.message_dict

        t1 = TransferHistory.objects.create(
            asset=asset,
            from_location=self.loc_101,
            to_location=self.loc_202,
            moved_by=self.user_mvo,
            note='Перше переміщення',
        )
        t2 = TransferHistory.objects.create(
            asset=asset,
            from_location=self.loc_202,
            to_location=self.loc_101,
            moved_by=self.user_mvo,
            note='Повернення',
        )
        assert list(asset.transfers.all()) == [t2, t1]

        asset.status = Asset.Status.WRITTEN_OFF
        asset.save()
        written_off_transfer = TransferHistory(
            asset=asset,
            from_location=self.loc_101,
            to_location=self.loc_202,
            moved_by=self.user_mvo,
        )
        with pytest.raises(ValidationError) as exc_wo:
            written_off_transfer.full_clean()
        assert 'asset' in exc_wo.value.message_dict

    def test_seed_demo_command_is_idempotent(self):
        call_command('seed_demo', '--password', 'TestDemoPass123!')
        call_command('seed_demo', '--password', 'TestDemoPass123!')
        assert User.objects.filter(
            username__in=['admin_demo', 'mvo_demo', 'auditor_demo']
        ).count() == 3
        assert Asset.objects.filter(inv_no='INV-2026-0001').exists()
