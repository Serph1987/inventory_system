import csv
import io
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from inventory.models import Asset, AssetType, Location, TransferHistory, User


@pytest.mark.django_db
class TestCodeReviewFixes:
    def setup_method(self):
        self.admin = User.objects.create_superuser(
            username='cr_admin',
            email='cr_admin@example.com',
            password='StrongPassword123!',
            full_name='Адміністратор Системи',
        )
        self.second_admin = User.objects.create_superuser(
            username='cr_admin_2',
            email='cr_admin2@example.com',
            password='StrongPassword123!',
            full_name='Другий Адмін',
        )
        self.mvo = User.objects.create_user(
            username='cr_mvo',
            password='StrongPassword123!',
            full_name='МВО Тест',
            role=User.Role.MVO,
        )
        self.pc_type = AssetType.objects.create(name='Комп’ютер', code='CR_PC')
        self.room_1 = Location.objects.create(room='10', department='Відділ А', floor=1)
        self.room_2 = Location.objects.create(room='20', department='Відділ Б', floor=2)
        self.asset = Asset.objects.create(
            inv_no='CR-INV-01',
            name='Системний блок',
            asset_type=self.pc_type,
            location=self.room_1,
            owner=self.mvo,
            price=Decimal('20000.00'),
        )

    def test_asset_edit_locks_location_against_audit_bypass(self, client):
        """Редагування картки не дозволяє змінити кабінет в обхід TransferHistory."""
        client.force_login(self.mvo)
        resp = client.post(
            reverse('asset_update', args=[self.asset.pk]),
            {
                'inv_no': self.asset.inv_no,
                'serial_no': 'SN-UPDATED',
                'name': self.asset.name,
                'asset_type': self.pc_type.pk,
                'location': self.room_2.pk,  # спроба підмінити кабінет у POST
                'owner': self.mvo.pk,
                'status': Asset.Status.IN_USE,
                'price': '20000.00',
                'commissioned_at': timezone.localdate().isoformat(),
                'note': '',
            },
            follow=True,
        )
        assert resp.status_code == 200
        self.asset.refresh_from_db()
        assert self.asset.location == self.room_1
        assert self.asset.serial_no == 'SN-UPDATED'

    def test_spreadsheet_formula_injection_sanitized_in_csv_and_xlsx(self, client):
        """Небезпечні префікси (=, +, -, @) екрануються апострофом при експорті CSV та XLSX."""
        self.asset.note = '=CMD|\' /C calc\'!A0'
        self.asset.serial_no = '+44001122'
        self.asset.save(update_fields=['note', 'serial_no'])

        client.force_login(self.mvo)

        csv_resp = client.get(reverse('asset_export'), {'format': 'csv'})
        rows = list(csv.reader(io.StringIO(csv_resp.content.decode('utf-8-sig'))))
        assert rows[1][2].startswith("'+")
        assert rows[1][10].startswith("'=")

        xlsx_resp = client.get(reverse('asset_export'), {'format': 'xlsx'})
        wb = load_workbook(io.BytesIO(xlsx_resp.content))
        ws = wb.active
        assert str(ws.cell(row=2, column=3).value).startswith("'+")
        assert str(ws.cell(row=2, column=11).value).startswith("'=")

    def test_demoting_superuser_clears_admin_privileges_and_blocks_self_demote(
        self, client
    ):
        """Зміна ролі іншого суперкористувача на auditor знімає is_superuser/is_staff, а самозняття заборонено."""
        client.force_login(self.admin)

        # Спроба зняти роль admin із самого себе блокується навіть для is_superuser
        self_resp = client.post(
            reverse('user_update', args=[self.admin.pk]),
            {
                'username': self.admin.username,
                'full_name': self.admin.full_name,
                'email': self.admin.email,
                'role': User.Role.AUDITOR,
                'is_active': 'on',
            },
        )
        assert self_resp.status_code == 200
        self.admin.refresh_from_db()
        assert self.admin.role == User.Role.ADMIN

        # Пониження іншого адміна до auditor знімає is_superuser та is_staff
        demote_resp = client.post(
            reverse('user_update', args=[self.second_admin.pk]),
            {
                'username': self.second_admin.username,
                'full_name': self.second_admin.full_name,
                'email': self.second_admin.email,
                'role': User.Role.AUDITOR,
                'is_active': 'on',
            },
            follow=True,
        )
        assert demote_resp.status_code == 200
        self.second_admin.refresh_from_db()
        assert self.second_admin.role == User.Role.AUDITOR
        assert self.second_admin.is_superuser is False
        assert self.second_admin.is_staff is False
        assert self.second_admin.is_admin_role is False

        client.force_login(self.second_admin)
        assert client.get(reverse('user_list')).status_code == 403

    def test_transfer_list_renders_pagination_controls(self, client):
        """Журнал переміщень відображає елементи пагінації при > 50 записах."""
        transfers = [
            TransferHistory(
                asset=self.asset,
                from_location=self.room_1,
                to_location=self.room_2,
                moved_by=self.mvo,
                note=f'Запис № {i}',
            )
            for i in range(55)
        ]
        TransferHistory.objects.bulk_create(transfers)

        client.force_login(self.mvo)
        resp = client.get(reverse('transfer_list'))
        assert resp.status_code == 200
        html = resp.content.decode('utf-8')
        assert 'Сторінка 1 з 2' in html
        assert 'page=2' in html
