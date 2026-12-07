from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from inventory.models import Asset, AssetType, Location, TransferHistory, User


@pytest.fixture
def users(db):
    admin = User.objects.create_user(
        username='admin_user',
        password='StrongPassword123!',
        full_name='Коваленко Олена Сергіївна',
        role=User.Role.ADMIN,
    )
    mvo = User.objects.create_user(
        username='mvo_user',
        password='StrongPassword123!',
        full_name='Іваненко Іван Іванович',
        role=User.Role.MVO,
    )
    auditor = User.objects.create_user(
        username='auditor_user',
        password='StrongPassword123!',
        full_name='Шевченко Тарас Григорович',
        role=User.Role.AUDITOR,
    )
    return {'admin': admin, 'mvo': mvo, 'auditor': auditor}


@pytest.fixture
def directories(db):
    pc_type = AssetType.objects.create(name='Персональний комп’ютер', code='PC')
    room_101 = Location.objects.create(room='101', department='ІТ-відділ', floor=1)
    room_202 = Location.objects.create(room='202', department='Бухгалтерія', floor=2)
    return {'pc_type': pc_type, 'room_101': room_101, 'room_202': room_202}


@pytest.mark.django_db
class TestAuthAndRoles:
    def test_tc01_mvo_successful_login_and_logout(self, client, users):
        """TC-01: Успішний вхід МВО на /login/ -> редирект на реєстр, відображення ПІБ і ролі."""
        response = client.post(
            reverse('login'),
            {'username': 'mvo_user', 'password': 'StrongPassword123!'},
            follow=True,
        )
        assert response.redirect_chain[-1][0] == reverse('asset_list')
        content = response.content.decode('utf-8')
        assert 'Іваненко Іван Іванович' in content
        assert 'Матеріально відповідальна особа' in content

        logout_resp = client.post(reverse('logout'), follow=True)
        assert logout_resp.redirect_chain[-1][0] == reverse('login')

    def test_tc02_login_with_invalid_password(self, client, users):
        """TC-02: Вхід із невірним паролем -> відмова без розкриття, яке поле хибне."""
        response = client.post(
            reverse('login'),
            {'username': 'mvo_user', 'password': 'WrongPassword!'},
        )
        assert response.status_code == 200
        content = response.content.decode('utf-8')
        assert 'Невірний логін або пароль' in content
        assert '_auth_user_id' not in client.session

    def test_tc03_auditor_forbidden_write_urls_and_hidden_buttons(
        self, client, users, directories
    ):
        """TC-03: Керівник бачить реєстр без кнопок створення, а прямі запити повертають 403."""
        asset = Asset.objects.create(
            inv_no='INV-100',
            name='Ноутбук Dell',
            asset_type=directories['pc_type'],
            location=directories['room_101'],
            owner=users['mvo'],
            price=Decimal('25000.00'),
        )
        client.force_login(users['auditor'])

        list_resp = client.get(reverse('asset_list'))
        assert list_resp.status_code == 200
        list_html = list_resp.content.decode('utf-8')
        assert reverse('asset_create') not in list_html
        assert reverse('asset_update', args=[asset.pk]) not in list_html

        for url in [
            reverse('asset_create'),
            reverse('asset_update', args=[asset.pk]),
            reverse('asset_write_off', args=[asset.pk]),
        ]:
            resp = client.get(url)
            assert resp.status_code == 403

    def test_tc04_mvo_forbidden_admin_sections(self, client, users):
        """TC-04: МВО відкриває керування користувачами / кабінетами / типами -> 403 Forbidden."""
        client.force_login(users['mvo'])
        for url in [
            reverse('user_list'),
            reverse('user_create'),
            reverse('location_list'),
            reverse('location_create'),
            reverse('assettype_list'),
            reverse('assettype_create'),
        ]:
            resp = client.get(url)
            assert resp.status_code == 403

    def test_admin_user_management_and_blocking(self, client, users):
        """FR-2: Адміністратор створює та блокує обліковий запис."""
        client.force_login(users['admin'])
        create_resp = client.post(
            reverse('user_create'),
            {
                'username': 'new_mvo',
                'full_name': 'Мельник Андрій Васильович',
                'email': 'melnyk@example.com',
                'role': User.Role.MVO,
                'is_active': 'on',
                'password1': 'ValidPass2026!',
                'password2': 'ValidPass2026!',
            },
            follow=True,
        )
        assert create_resp.status_code == 200
        new_user = User.objects.get(username='new_mvo')
        assert new_user.full_name == 'Мельник Андрій Васильович'
        assert new_user.is_active is True

        client.post(reverse('user_toggle_active', args=[new_user.pk]))
        new_user.refresh_from_db()
        assert new_user.is_active is False


@pytest.mark.django_db
class TestDirectoriesAndAssetCrud:
    def test_tc05_admin_creates_asset_type(self, client, users):
        """TC-05: Адмін створює AssetType -> зберігається в БД і з’являється у формі техніки."""
        client.force_login(users['admin'])
        resp = client.post(
            reverse('assettype_create'),
            {'code': 'prn', 'name': 'Лазерний принтер'},
            follow=True,
        )
        assert resp.status_code == 200
        created = AssetType.objects.get(code='PRN')
        assert created.name == 'Лазерний принтер'

        form_resp = client.get(reverse('asset_create'))
        assert 'Лазерний принтер' in form_resp.content.decode('utf-8')

    def test_tc06_admin_creates_location(self, client, users):
        """TC-06: Адмін створює Location -> зберігається в БД і доступний у формі техніки."""
        client.force_login(users['admin'])
        resp = client.post(
            reverse('location_create'),
            {'room': '305', 'department': 'Юридичний відділ', 'floor': 3},
            follow=True,
        )
        assert resp.status_code == 200
        assert Location.objects.filter(
            room='305', department='Юридичний відділ', floor=3
        ).exists()

        form_resp = client.get(reverse('asset_create'))
        assert 'Юридичний відділ' in form_resp.content.decode('utf-8')

    def test_tc07_admin_deletes_protected_location_shows_warning(
        self, client, users, directories
    ):
        """TC-07: Видалення Location із закріпленим ПК блокується (PROTECT) із попередженням."""
        Asset.objects.create(
            inv_no='INV-700',
            name='ПК робочої станції',
            asset_type=directories['pc_type'],
            location=directories['room_101'],
            owner=users['mvo'],
            price=Decimal('21000.00'),
        )
        client.force_login(users['admin'])

        resp = client.post(
            reverse('location_delete', args=[directories['room_101'].pk]),
            follow=True,
        )
        assert resp.status_code == 200
        assert Location.objects.filter(pk=directories['room_101'].pk).exists()
        assert 'Неможливо видалити приміщення' in resp.content.decode('utf-8')

        # Порожнє приміщення видаляється без помилок
        free_resp = client.post(
            reverse('location_delete', args=[directories['room_202'].pk]),
            follow=True,
        )
        assert free_resp.status_code == 200
        assert not Location.objects.filter(pk=directories['room_202'].pk).exists()

    def test_tc08_mvo_creates_valid_asset(self, client, users, directories):
        """TC-08: МВО створює Asset із валідними даними -> запис додано до БД і реєстру."""
        client.force_login(users['mvo'])
        today_str = timezone.localdate().isoformat()

        create_resp = client.post(
            reverse('asset_create'),
            {
                'inv_no': 'INV-2026-08',
                'serial_no': 'SN-LENOVO-08',
                'name': 'Ноутбук Lenovo ThinkPad',
                'asset_type': directories['pc_type'].pk,
                'location': directories['room_101'].pk,
                'owner': users['mvo'].pk,
                'status': Asset.Status.IN_USE,
                'price': '34500.00',
                'commissioned_at': today_str,
                'note': 'Видано для роботи',
            },
            follow=True,
        )
        assert create_resp.status_code == 200
        assert Asset.objects.filter(inv_no='INV-2026-08').exists()
        assert 'INV-2026-08' in create_resp.content.decode('utf-8')

    def test_tc09_mvo_edits_asset_status_to_in_repair(
        self, client, users, directories
    ):
        """TC-09: МВО редагує Asset (in_use -> in_repair) -> статус оновлено в БД і картці."""
        today_str = timezone.localdate().isoformat()
        asset = Asset.objects.create(
            inv_no='INV-2026-09',
            serial_no='SN-LENOVO-09',
            name='Ноутбук Lenovo Yoga',
            asset_type=directories['pc_type'],
            location=directories['room_101'],
            owner=users['mvo'],
            status=Asset.Status.IN_USE,
            price=Decimal('31000.00'),
        )
        client.force_login(users['mvo'])

        edit_resp = client.post(
            reverse('asset_update', args=[asset.pk]),
            {
                'inv_no': asset.inv_no,
                'serial_no': asset.serial_no,
                'name': asset.name,
                'asset_type': directories['pc_type'].pk,
                'location': directories['room_101'].pk,
                'owner': users['mvo'].pk,
                'status': Asset.Status.IN_REPAIR,
                'price': '31000.00',
                'commissioned_at': today_str,
                'note': 'Передано в сервісний центр',
            },
            follow=True,
        )
        assert edit_resp.status_code == 200
        asset.refresh_from_db()
        assert asset.status == Asset.Status.IN_REPAIR
        assert 'У ремонті' in edit_resp.content.decode('utf-8')

    def test_tc10_mvo_writes_off_asset_preserving_record_and_history(
        self, client, users, directories
    ):
        """TC-10: МВО списує Asset (written_off) -> статус змінено, запис і історія збережені."""
        asset = Asset.objects.create(
            inv_no='INV-2026-10',
            serial_no='SN-HP-10',
            name='Принтер HP LaserJet',
            asset_type=directories['pc_type'],
            location=directories['room_202'],
            owner=users['mvo'],
            status=Asset.Status.IN_USE,
            price=Decimal('14000.00'),
        )
        TransferHistory.objects.create(
            asset=asset,
            from_location=directories['room_101'],
            to_location=directories['room_202'],
            moved_by=users['mvo'],
            note='Переміщено до бухгалтерії',
        )
        client.force_login(users['mvo'])

        wo_resp = client.post(
            reverse('asset_write_off', args=[asset.pk]),
            {'reason': 'Акт списання № 5'},
            follow=True,
        )
        assert wo_resp.status_code == 200
        asset.refresh_from_db()
        assert asset.status == Asset.Status.WRITTEN_OFF
        assert 'Акт списання № 5' in asset.note
        assert asset.transfers.count() == 1

    def test_tc11_duplicate_inv_no_rejected(self, client, users, directories):
        """TC-11: Дублікат inv_no при створенні повертає «Інвентарний номер вже існує»."""
        Asset.objects.create(
            inv_no='INV-DUP-1',
            name='Монітор Dell',
            asset_type=directories['pc_type'],
            location=directories['room_101'],
            owner=users['mvo'],
            price=Decimal('8000.00'),
        )
        client.force_login(users['mvo'])
        resp = client.post(
            reverse('asset_create'),
            {
                'inv_no': 'INV-DUP-1',
                'name': 'Інший монітор',
                'asset_type': directories['pc_type'].pk,
                'location': directories['room_101'].pk,
                'owner': users['mvo'].pk,
                'status': Asset.Status.IN_USE,
                'price': '9000.00',
                'commissioned_at': timezone.localdate().isoformat(),
            },
        )
        assert resp.status_code == 200
        assert 'Інвентарний номер вже існує' in resp.content.decode('utf-8')

    def test_tc12_negative_price_and_future_date_rejected(
        self, client, users, directories
    ):
        """TC-12: Від’ємна price (-500) або майбутня дата відхиляються формою."""
        client.force_login(users['mvo'])
        future = (timezone.localdate() + timedelta(days=3)).isoformat()
        resp = client.post(
            reverse('asset_create'),
            {
                'inv_no': 'INV-BAD-12',
                'name': 'Сканер Canon',
                'asset_type': directories['pc_type'].pk,
                'location': directories['room_101'].pk,
                'owner': users['mvo'].pk,
                'status': Asset.Status.IN_USE,
                'price': '-500.00',
                'commissioned_at': future,
            },
        )
        assert resp.status_code == 200
        html = resp.content.decode('utf-8')
        assert 'Вартість не може бути від’ємною.' in html
        assert 'Дата введення в експлуатацію не може бути в майбутньому.' in html
        assert not Asset.objects.filter(inv_no='INV-BAD-12').exists()

    def test_tc13_empty_required_fields_highlighted(self, client, users):
        """TC-13: Порожні обов’язкові поля підсвічуються is-invalid із українським повідомленням."""
        client.force_login(users['mvo'])
        resp = client.post(reverse('asset_create'), {})
        assert resp.status_code == 200
        html = resp.content.decode('utf-8')
        assert 'is-invalid' in html
        assert 'Це поле є обов’язковим для заповнення.' in html
