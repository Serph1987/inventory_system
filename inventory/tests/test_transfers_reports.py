import codecs
import csv
import io
import time
from decimal import Decimal

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from inventory.models import Asset, AssetType, Location, TransferHistory, User


@pytest.fixture
def sample_env(db):
    admin = User.objects.create_user(
        username='admin_tr',
        password='StrongPassword123!',
        full_name='Коваленко Олена Сергіївна',
        role=User.Role.ADMIN,
    )
    mvo_1 = User.objects.create_user(
        username='mvo_1',
        password='StrongPassword123!',
        full_name='Іваненко Іван Іванович',
        role=User.Role.MVO,
    )
    mvo_2 = User.objects.create_user(
        username='mvo_2',
        password='StrongPassword123!',
        full_name='Бондаренко Марія Петрівна',
        role=User.Role.MVO,
    )
    auditor = User.objects.create_user(
        username='auditor_tr',
        password='StrongPassword123!',
        full_name='Шевченко Тарас Григорович',
        role=User.Role.AUDITOR,
    )

    type_pc = AssetType.objects.create(name='Ноутбук / ПК', code='PC')
    type_prn = AssetType.objects.create(name='Принтер / БФП', code='PRN')

    room_101 = Location.objects.create(room='101', department='ІТ-відділ', floor=1)
    room_202 = Location.objects.create(room='202', department='Бухгалтерія', floor=2)
    room_303 = Location.objects.create(room='303', department='Канцелярія', floor=3)

    a1 = Asset.objects.create(
        inv_no='INV-001',
        serial_no='SN-THINK-01',
        name='Ноутбук Lenovo ThinkPad',
        asset_type=type_pc,
        location=room_101,
        owner=mvo_1,
        status=Asset.Status.IN_USE,
        price=Decimal('35000.00'),
    )
    a2 = Asset.objects.create(
        inv_no='INV-002',
        serial_no='SN-LASER-99',
        name='Принтер HP LaserJet Pro',
        asset_type=type_prn,
        location=room_101,
        owner=mvo_1,
        status=Asset.Status.IN_REPAIR,
        price=Decimal('12500.50'),
    )
    a3 = Asset.objects.create(
        inv_no='INV-003',
        serial_no='SN-DELL-77',
        name='Моноблок Dell OptiPlex',
        asset_type=type_pc,
        location=room_202,
        owner=mvo_2,
        status=Asset.Status.IN_USE,
        price=Decimal('28000.00'),
    )

    return {
        'admin': admin,
        'mvo_1': mvo_1,
        'mvo_2': mvo_2,
        'auditor': auditor,
        'type_pc': type_pc,
        'type_prn': type_prn,
        'room_101': room_101,
        'room_202': room_202,
        'room_303': room_303,
        'a1': a1,
        'a2': a2,
        'a3': a3,
    }


@pytest.mark.django_db
class TestTransfersSearchAndReports:
    def test_tc14_transfer_asset_to_new_location(self, client, sample_env):
        """TC-14: Переміщення Asset у новий кабінет оновлює location і створює запис у TransferHistory."""
        asset = sample_env['a1']

        # Аудитор не має права оформлювати переміщення (403)
        client.force_login(sample_env['auditor'])
        assert client.get(reverse('asset_transfer', args=[asset.pk])).status_code == 403

        # МВО успішно оформлює переміщення
        client.force_login(sample_env['mvo_1'])
        resp = client.post(
            reverse('asset_transfer', args=[asset.pk]),
            {
                'to_location': sample_env['room_202'].pk,
                'note': 'Наказ № 42 про передачу в бухгалтерію',
            },
            follow=True,
        )
        assert resp.status_code == 200
        asset.refresh_from_db()
        assert asset.location == sample_env['room_202']

        history = TransferHistory.objects.get(asset=asset)
        assert history.from_location == sample_env['room_101']
        assert history.to_location == sample_env['room_202']
        assert history.moved_by == sample_env['mvo_1']
        assert 'Наказ № 42' in history.note

    def test_tc15_reject_same_room_or_written_off_transfer(self, client, sample_env):
        """TC-15: Переміщення в той самий кабінет або списаного об’єкта відхиляється без запису в історію."""
        asset = sample_env['a1']
        client.force_login(sample_env['mvo_1'])

        # 1) Той самий кабінет
        same_resp = client.post(
            reverse('asset_transfer', args=[asset.pk]),
            {'to_location': sample_env['room_101'].pk, 'note': 'Помилкове'},
        )
        assert same_resp.status_code == 200
        assert 'Неможливо перемістити об’єкт у той самий кабінет.' in same_resp.content.decode('utf-8')
        assert TransferHistory.objects.count() == 0

        # 2) Списаний об’єкт
        asset.status = Asset.Status.WRITTEN_OFF
        asset.save(update_fields=['status'])

        wo_resp = client.post(
            reverse('asset_transfer', args=[asset.pk]),
            {'to_location': sample_env['room_202'].pk, 'note': 'Спроба після списання'},
        )
        assert wo_resp.status_code == 200
        assert 'Неможливо перемістити списану матеріальну цінність.' in wo_resp.content.decode('utf-8')
        assert TransferHistory.objects.count() == 0
        asset.refresh_from_db()
        assert asset.location == sample_env['room_101']

    def test_tc16_asset_detail_transfers_ordered_newest_first(self, client, sample_env):
        """TC-16: Після 2 переміщень історія у картці виводиться від новіших до старіших (-moved_at)."""
        asset = sample_env['a1']
        client.force_login(sample_env['mvo_1'])

        client.post(
            reverse('asset_transfer', args=[asset.pk]),
            {'to_location': sample_env['room_202'].pk, 'note': 'ЕРТАП-ПЕРШИЙ'},
        )
        client.post(
            reverse('asset_transfer', args=[asset.pk]),
            {'to_location': sample_env['room_303'].pk, 'note': 'ЕТАП-ДРУГИЙ'},
        )

        detail_resp = client.get(reverse('asset_detail', args=[asset.pk]))
        assert detail_resp.status_code == 200
        html = detail_resp.content.decode('utf-8')
        assert html.index('ЕТАП-ДРУГИЙ') < html.index('ЕРТАП-ПЕРШИЙ')

    def test_tc17_search_by_inv_no_serial_and_cyrillic_name(self, client, sample_env):
        """TC-17: Пошук за інвентарним №, серійним № та назвою (регістронезалежно для кирилиці)."""
        client.force_login(sample_env['auditor'])

        # За інвентарним номером
        r_inv = client.get(reverse('asset_list'), {'q': 'INV-002'})
        assert list(r_inv.context['assets']) == [sample_env['a2']]

        # За серійним номером (нижній регістр)
        r_sn = client.get(reverse('asset_list'), {'q': 'sn-dell-77'})
        assert list(r_sn.context['assets']) == [sample_env['a3']]

        # За назвою кирилицею в нижньому регістрі ('ноутбук' -> 'Ноутбук Lenovo ThinkPad')
        r_name = client.get(reverse('asset_list'), {'q': 'ноутбук'})
        assert list(r_name.context['assets']) == [sample_env['a1']]

    def test_tc18_combined_multi_criteria_filter(self, client, sample_env):
        """TC-18: Комбінований фільтр (кабінет + тип + статус + МВО) повертає точний збіг."""
        client.force_login(sample_env['auditor'])
        resp = client.get(
            reverse('asset_list'),
            {
                'location': sample_env['room_101'].pk,
                'asset_type': sample_env['type_pc'].pk,
                'status': Asset.Status.IN_USE,
                'owner': sample_env['mvo_1'].pk,
            },
        )
        assert resp.status_code == 200
        assert list(resp.context['assets']) == [sample_env['a1']]

    def test_tc19_inventory_report_by_locations(self, client, sample_env):
        """TC-19: Інвентаризаційна відомість за кабінетами збігається з даними БД."""
        client.force_login(sample_env['auditor'])
        resp = client.get(reverse('inventory_report'), {'group_by': 'location'})
        assert resp.status_code == 200

        report = resp.context['report']
        by_room = {row['room']: row for row in report['rows']}
        assert by_room['101']['count'] == 2
        assert by_room['101']['total_price'] == Decimal('47500.50')
        assert by_room['202']['count'] == 1
        assert by_room['202']['total_price'] == Decimal('28000.00')

        assert report['summary']['total_count'] == 3
        assert report['summary']['total_price'] == Decimal('75500.50')

    def test_tc20_export_filtered_registry_and_report_xlsx_and_csv(
        self, client, sample_env
    ):
        """TC-20: Експорт відфільтрованого реєстру та відомості у .xlsx і .csv із коректною кирилицею."""
        client.force_login(sample_env['auditor'])

        # 1) Експорт відфільтрованого реєстру (лише каб. 101 -> 2 об’єкти) у CSV з UTF-8 BOM
        csv_resp = client.get(
            reverse('asset_export'),
            {'location': sample_env['room_101'].pk, 'format': 'csv'},
        )
        assert csv_resp.status_code == 200
        assert csv_resp.content.startswith(codecs.BOM_UTF8)

        decoded_csv = csv_resp.content.decode('utf-8-sig')
        rows = list(csv.reader(io.StringIO(decoded_csv)))
        assert rows[0][0] == 'Інвентарний №'
        # 1 заголовок + 2 записи каб. 101 + 1 підсумковий рядок РАЗОМ = 4 рядки
        assert len(rows) == 4
        assert rows[1][0] == 'INV-001'
        assert rows[2][0] == 'INV-002'
        assert rows[3][0] == 'РАЗОМ'
        assert rows[3][8] == '47500.50'

        # 2) Експорт того ж відфільтрованого реєстру у XLSX
        xlsx_resp = client.get(
            reverse('asset_export'),
            {'location': sample_env['room_101'].pk, 'format': 'xlsx'},
        )
        assert xlsx_resp.status_code == 200
        wb = load_workbook(io.BytesIO(xlsx_resp.content))
        ws = wb.active
        assert ws.title == 'Реєстр майна'
        assert ws.max_row == 4
        assert ws.cell(row=2, column=2).value == 'Ноутбук Lenovo ThinkPad'
        assert ws.cell(row=4, column=1).value == 'РАЗОМ'
        assert float(ws.cell(row=4, column=9).value) == pytest.approx(47500.50)

        # 3) Експорт інвентаризаційної відомості у XLSX та CSV
        rep_xlsx = client.get(
            reverse('inventory_report_export'),
            {'group_by': 'location', 'format': 'xlsx'},
        )
        assert rep_xlsx.status_code == 200
        rep_wb = load_workbook(io.BytesIO(rep_xlsx.content))
        rep_ws = rep_wb.active
        assert rep_ws.title == 'Інвентаризаційна відомість'
        assert rep_ws.cell(row=rep_ws.max_row, column=1).value == 'РАЗОМ'
        assert rep_ws.cell(row=rep_ws.max_row, column=2).value == 3

        rep_csv = client.get(
            reverse('inventory_report_export'),
            {'group_by': 'status', 'format': 'csv'},
        )
        assert rep_csv.status_code == 200
        assert rep_csv.content.startswith(codecs.BOM_UTF8)
        assert 'В експлуатації' in rep_csv.content.decode('utf-8-sig')

    def test_nfr3_performance_1000_records_under_2_seconds(self, client, sample_env):
        """НФВ-3: Рендеринг реєстру до 1 000 записів та експорт звіту за час до 2 секунд."""
        bulk_items = [
            Asset(
                inv_no=f'BULK-{i:04d}',
                serial_no=f'SN-BULK-{i:04d}',
                name=f'Робоча станція № {i}',
                asset_type=sample_env['type_pc'],
                location=sample_env['room_101'],
                owner=sample_env['mvo_1'],
                status=Asset.Status.IN_USE,
                price=Decimal('15000.00'),
            )
            for i in range(1, 998)
        ]
        Asset.objects.bulk_create(bulk_items)
        assert Asset.objects.count() == 1000

        client.force_login(sample_env['auditor'])

        t0 = time.perf_counter()
        list_resp = client.get(reverse('asset_list'))
        list_elapsed = time.perf_counter() - t0
        assert list_resp.status_code == 200
        assert list_elapsed < 2.0

        t1 = time.perf_counter()
        export_resp = client.get(reverse('asset_export'), {'format': 'xlsx'})
        export_elapsed = time.perf_counter() - t1
        assert export_resp.status_code == 200
        assert export_elapsed < 2.0
