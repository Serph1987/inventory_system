import codecs
import csv
import io
import re
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, QuerySet, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import Asset, Location, TransferHistory, User


_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def sanitize_spreadsheet_cell(value) -> str:
    """Захищає текстові комірки CSV/XLSX від виконання формул у табличних процесорах (CWE-1236)."""
    text = '' if value is None else str(value)
    if text and text.lstrip().startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def perform_asset_transfer(
    *,
    asset: Asset,
    to_location: Location,
    moved_by: User,
    note: str = '',
) -> TransferHistory:
    """Атомарно оформлює переміщення матеріальної цінності в нове приміщення."""
    with transaction.atomic():
        locked_asset = (
            Asset.objects.select_for_update()
            .select_related('location')
            .get(pk=asset.pk)
        )
        transfer = TransferHistory(
            asset=locked_asset,
            from_location=locked_asset.location,
            to_location=to_location,
            moved_by=moved_by,
            note=note.strip(),
        )
        transfer.full_clean()
        transfer.save()

        locked_asset.location = to_location
        locked_asset.save(update_fields=['location'])
        asset.location = to_location
        return transfer


def filter_assets_queryset(queryset: QuerySet, params) -> QuerySet:
    """
    Застосовує пошук (inv_no, name, serial_no) та багатокритеріальну фільтрацію
    (location, asset_type, status, owner) до QuerySet карток майна.
    """
    q = (params.get('q') or '').strip()
    if q:
        pattern = re.escape(q)
        queryset = queryset.filter(
            Q(inv_no__iregex=pattern)
            | Q(name__iregex=pattern)
            | Q(serial_no__iregex=pattern)
        )

    location_id = (params.get('location') or '').strip()
    if location_id.isdigit():
        queryset = queryset.filter(location_id=int(location_id))

    asset_type_id = (params.get('asset_type') or '').strip()
    if asset_type_id.isdigit():
        queryset = queryset.filter(asset_type_id=int(asset_type_id))

    status = (params.get('status') or '').strip()
    if status in Asset.Status.values:
        queryset = queryset.filter(status=status)

    owner_id = (params.get('owner') or '').strip()
    if owner_id.isdigit():
        queryset = queryset.filter(owner_id=int(owner_id))

    return queryset


REPORT_GROUPINGS = {
    'location': 'Приміщення / Підрозділ',
    'asset_type': 'Тип обладнання',
    'status': 'Статус',
}


def build_inventory_report(queryset: QuerySet, group_by: str = 'location') -> dict:
    """Формує аналітичну інвентаризаційну відомість у розрізі кабінетів, типів або статусів."""
    if group_by not in REPORT_GROUPINGS:
        group_by = 'location'

    # Скидаємо стандартне сортування моделі перед GROUP BY
    base_qs = queryset.order_by()
    rows = []

    if group_by == 'location':
        agg = (
            base_qs.values(
                'location__id',
                'location__room',
                'location__department',
                'location__floor',
            )
            .annotate(
                count=Count('id'),
                total_price=Coalesce(Sum('price'), Decimal('0.00')),
            )
            .order_by('location__department', 'location__room')
        )
        for item in agg:
            label = (
                f"Каб. {item['location__room']} — {item['location__department']} "
                f"({item['location__floor']}-й поверх)"
            )
            rows.append(
                {
                    'label': label,
                    'room': item['location__room'],
                    'department': item['location__department'],
                    'count': item['count'],
                    'total_price': item['total_price'],
                }
            )
    elif group_by == 'asset_type':
        agg = (
            base_qs.values('asset_type__id', 'asset_type__name', 'asset_type__code')
            .annotate(
                count=Count('id'),
                total_price=Coalesce(Sum('price'), Decimal('0.00')),
            )
            .order_by('asset_type__name')
        )
        for item in agg:
            rows.append(
                {
                    'label': f"{item['asset_type__name']} ({item['asset_type__code']})",
                    'count': item['count'],
                    'total_price': item['total_price'],
                }
            )
    else:
        status_labels = dict(Asset.Status.choices)
        agg = (
            base_qs.values('status')
            .annotate(
                count=Count('id'),
                total_price=Coalesce(Sum('price'), Decimal('0.00')),
            )
            .order_by('status')
        )
        for item in agg:
            rows.append(
                {
                    'label': status_labels.get(item['status'], item['status']),
                    'count': item['count'],
                    'total_price': item['total_price'],
                }
            )

    totals = base_qs.aggregate(
        total_count=Count('id'),
        total_price=Coalesce(Sum('price'), Decimal('0.00')),
    )

    return {
        'group_by': group_by,
        'group_label': REPORT_GROUPINGS[group_by],
        'rows': rows,
        'summary': {
            'total_count': totals['total_count'] or 0,
            'total_price': totals['total_price'] or Decimal('0.00'),
        },
    }


def _style_worksheet(ws, currency_col_idx: int):
    """Застосовує охайне форматування таблиці Excel для звітності."""
    header_fill = PatternFill(start_color='1B365D', end_color='1B365D', fill_type='solid')
    header_font = Font(bold=True, color='FFFFFF')
    total_fill = PatternFill(start_color='E9ECEF', end_color='E9ECEF', fill_type='solid')
    total_font = Font(bold=True)
    thin_side = Side(style='thin', color='D0D7DE')
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    max_row = ws.max_row
    max_col = ws.max_column

    for col_idx in range(1, max_col + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')

    for row_idx in range(1, max_row + 1):
        for col_idx in range(1, max_col + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.border = border
            if row_idx > 1 and col_idx == currency_col_idx:
                cell.number_format = '#,##0.00'
                cell.alignment = Alignment(horizontal='right')

    if max_row >= 2:
        for col_idx in range(1, max_col + 1):
            cell = ws.cell(row=max_row, column=col_idx)
            cell.fill = total_fill
            cell.font = total_font

    for col_idx in range(1, max_col + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max(
            len(str(ws.cell(row=r, column=col_idx).value or ''))
            for r in range(1, max_row + 1)
        )
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 48)


def export_assets_csv(queryset: QuerySet) -> HttpResponse:
    """Експортує відфільтрований реєстр майна у CSV (UTF-8 з BOM для Excel)."""
    stamp = timezone.localdate().strftime('%Y%m%d')
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="assets_registry_{stamp}.csv"'
    response.write(codecs.BOM_UTF8)

    writer = csv.writer(response)
    writer.writerow(
        [
            'Інвентарний №',
            'Назва',
            'Серійний №',
            'Тип обладнання',
            'Приміщення',
            'Підрозділ',
            'МВО',
            'Статус',
            'Первісна вартість (грн)',
            'Дата введення',
            'Примітка',
        ]
    )

    total_count = 0
    total_price = Decimal('0.00')
    for asset in queryset.select_related('asset_type', 'location', 'owner'):
        total_count += 1
        total_price += asset.price
        writer.writerow(
            [
                sanitize_spreadsheet_cell(asset.inv_no),
                sanitize_spreadsheet_cell(asset.name),
                sanitize_spreadsheet_cell(asset.serial_no),
                sanitize_spreadsheet_cell(asset.asset_type.name),
                sanitize_spreadsheet_cell(asset.location.room),
                sanitize_spreadsheet_cell(asset.location.department),
                sanitize_spreadsheet_cell(
                    asset.owner.full_name or asset.owner.username
                ),
                asset.get_status_display(),
                f'{asset.price:.2f}',
                asset.commissioned_at.strftime('%d.%m.%Y'),
                sanitize_spreadsheet_cell(asset.note),
            ]
        )

    writer.writerow(
        [
            'РАЗОМ',
            f'Усього одиниць: {total_count}',
            '',
            '',
            '',
            '',
            '',
            '',
            f'{total_price:.2f}',
            '',
            '',
        ]
    )
    return response


def export_assets_xlsx(queryset: QuerySet) -> HttpResponse:
    """Експортує відфільтрований реєстр майна у формат XLSX через openpyxl."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Реєстр майна'

    ws.append(
        [
            'Інвентарний №',
            'Назва',
            'Серійний №',
            'Тип обладнання',
            'Приміщення',
            'Підрозділ',
            'МВО',
            'Статус',
            'Первісна вартість (грн)',
            'Дата введення',
            'Примітка',
        ]
    )

    total_count = 0
    total_price = Decimal('0.00')
    for asset in queryset.select_related('asset_type', 'location', 'owner'):
        total_count += 1
        total_price += asset.price
        ws.append(
            [
                sanitize_spreadsheet_cell(asset.inv_no),
                sanitize_spreadsheet_cell(asset.name),
                sanitize_spreadsheet_cell(asset.serial_no),
                sanitize_spreadsheet_cell(asset.asset_type.name),
                sanitize_spreadsheet_cell(asset.location.room),
                sanitize_spreadsheet_cell(asset.location.department),
                sanitize_spreadsheet_cell(
                    asset.owner.full_name or asset.owner.username
                ),
                asset.get_status_display(),
                float(asset.price),
                asset.commissioned_at.strftime('%d.%m.%Y'),
                sanitize_spreadsheet_cell(asset.note),
            ]
        )

    ws.append(
        [
            'РАЗОМ',
            f'Усього одиниць: {total_count}',
            '',
            '',
            '',
            '',
            '',
            '',
            float(total_price),
            '',
            '',
        ]
    )
    _style_worksheet(ws, currency_col_idx=9)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    stamp = timezone.localdate().strftime('%Y%m%d')
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="assets_registry_{stamp}.xlsx"'
    return response


def export_report_csv(report_data: dict) -> HttpResponse:
    """Експортує аналітичну інвентаризаційну відомість у CSV (UTF-8 з BOM)."""
    stamp = timezone.localdate().strftime('%Y%m%d')
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="inventory_report_{stamp}.csv"'
    response.write(codecs.BOM_UTF8)

    writer = csv.writer(response)
    writer.writerow(
        [
            report_data['group_label'],
            'Кількість одиниць',
            'Сумарна вартість (грн)',
        ]
    )
    for row in report_data['rows']:
        writer.writerow(
            [
                sanitize_spreadsheet_cell(row['label']),
                row['count'],
                f"{row['total_price']:.2f}",
            ]
        )

    writer.writerow(
        [
            'РАЗОМ',
            report_data['summary']['total_count'],
            f"{report_data['summary']['total_price']:.2f}",
        ]
    )
    return response


def export_report_xlsx(report_data: dict) -> HttpResponse:
    """Експортує аналітичну інвентаризаційну відомість у формат XLSX."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Інвентаризаційна відомість'

    ws.append(
        [
            report_data['group_label'],
            'Кількість одиниць',
            'Сумарна вартість (грн)',
        ]
    )
    for row in report_data['rows']:
        ws.append(
            [
                sanitize_spreadsheet_cell(row['label']),
                row['count'],
                float(row['total_price']),
            ]
        )

    ws.append(
        [
            'РАЗОМ',
            report_data['summary']['total_count'],
            float(report_data['summary']['total_price']),
        ]
    )
    _style_worksheet(ws, currency_col_idx=3)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    stamp = timezone.localdate().strftime('%Y%m%d')
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="inventory_report_{stamp}.xlsx"'
    return response
