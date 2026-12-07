import os
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from inventory.models import Asset, AssetType, Location, TransferHistory, User


class Command(BaseCommand):
    help = 'Створює демонстраційних користувачів 3 ролей, довідники, техніку та історію переміщень.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--password',
            type=str,
            default='',
            help='Пароль для демо-користувачів (за замовчуванням береться з DEMO_USER_PASSWORD у .env).',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        password = options['password'] or os.getenv('DEMO_USER_PASSWORD', '')
        if not password:
            raise CommandError(
                'Не задано пароль демо-ролей. Додайте DEMO_USER_PASSWORD у .env або передайте --password.'
            )

        demo_users_spec = [
            {
                'username': 'admin_demo',
                'full_name': 'Коваленко Олена Сергіївна',
                'email': 'admin@inventory.local',
                'role': User.Role.ADMIN,
                'is_staff': True,
                'is_superuser': True,
            },
            {
                'username': 'mvo_demo',
                'full_name': 'Іваненко Іван Іванович',
                'email': 'mvo@inventory.local',
                'role': User.Role.MVO,
                'is_staff': False,
                'is_superuser': False,
            },
            {
                'username': 'auditor_demo',
                'full_name': 'Шевченко Тарас Григорович',
                'email': 'auditor@inventory.local',
                'role': User.Role.AUDITOR,
                'is_staff': False,
                'is_superuser': False,
            },
        ]

        created_users = {}
        for spec in demo_users_spec:
            user, _ = User.objects.update_or_create(
                username=spec['username'],
                defaults={
                    'full_name': spec['full_name'],
                    'email': spec['email'],
                    'role': spec['role'],
                    'is_staff': spec['is_staff'],
                    'is_superuser': spec['is_superuser'],
                    'is_active': True,
                },
            )
            user.set_password(password)
            user.save()
            created_users[spec['username']] = user

        types_spec = [
            ('PC', 'Персональний комп’ютер'),
            ('LAP', 'Ноутбук'),
            ('MON', 'Монітор'),
            ('PRN', 'Принтер / БФП'),
            ('NET', 'Мережеве обладнання'),
        ]
        types = {}
        for code, name in types_spec:
            obj, _ = AssetType.objects.get_or_create(
                code=code, defaults={'name': name}
            )
            types[code] = obj

        locations_spec = [
            ('101', 'ІТ-відділ', 1),
            ('202', 'Бухгалтерія', 2),
            ('205', 'Відділ кадрів', 2),
            ('301', 'Навчальна лабораторія', 3),
            ('Склад-1', 'Господарський відділ', 1),
        ]
        locations = {}
        for room, dept, floor in locations_spec:
            obj, _ = Location.objects.get_or_create(
                room=room,
                department=dept,
                defaults={'floor': floor},
            )
            locations[room] = obj

        mvo_user = created_users['mvo_demo']
        admin_user = created_users['admin_demo']

        assets_spec = [
            (
                'INV-2026-0001',
                'SN-TP-E16-01',
                'Ноутбук Lenovo ThinkPad E16',
                'LAP',
                '101',
                mvo_user,
                Asset.Status.IN_USE,
                Decimal('38500.00'),
                date(2025, 9, 10),
                'Основне робоче місце інженера',
            ),
            (
                'INV-2026-0002',
                'SN-DELL-7010',
                'Системний блок Dell OptiPlex 7010',
                'PC',
                '202',
                mvo_user,
                Asset.Status.IN_USE,
                Decimal('29400.00'),
                date(2025, 10, 15),
                'Робоча станція головного бухгалтера',
            ),
            (
                'INV-2026-0003',
                'SN-LG-27UL',
                'Монітор LG 27" IPS 4K',
                'MON',
                '101',
                mvo_user,
                Asset.Status.IN_USE,
                Decimal('11200.00'),
                date(2025, 11, 1),
                '',
            ),
            (
                'INV-2026-0004',
                'SN-HP-M428',
                'БФП HP LaserJet Pro M428fdw',
                'PRN',
                '202',
                mvo_user,
                Asset.Status.IN_REPAIR,
                Decimal('18900.00'),
                date(2024, 5, 20),
                'Заміна термоплівки у сервісному центрі',
            ),
            (
                'INV-2026-0005',
                'SN-MT-RB5009',
                'Маршрутизатор MikroTik RB5009UG+S+IN',
                'NET',
                '101',
                admin_user,
                Asset.Status.IN_USE,
                Decimal('9600.00'),
                date(2025, 3, 12),
                'Магістральний маршрутизатор підрозділу',
            ),
            (
                'INV-2026-0006',
                'SN-ASUS-LAB1',
                'ПК навчальний ASUS ExpertCenter',
                'PC',
                '301',
                mvo_user,
                Asset.Status.IN_USE,
                Decimal('24000.00'),
                date(2025, 8, 25),
                'Місце викладача в аудиторії 301',
            ),
            (
                'INV-2026-0007',
                'SN-CANON-3010',
                'Принтер Canon i-SENSYS LBP6030',
                'PRN',
                '205',
                mvo_user,
                Asset.Status.IN_USE,
                Decimal('7400.00'),
                date(2024, 11, 4),
                '',
            ),
            (
                'INV-2026-0008',
                'SN-OLD-PC09',
                'Системний блок HP Compaq 6000',
                'PC',
                'Склад-1',
                mvo_user,
                Asset.Status.WRITTEN_OFF,
                Decimal('8500.00'),
                date(2018, 4, 18),
                '[Списано]: Акт списання основних засобів № 11',
            ),
        ]

        created_assets = {}
        for (
            inv_no,
            serial_no,
            name,
            type_code,
            room,
            owner,
            status,
            price,
            comm_date,
            note,
        ) in assets_spec:
            asset, _ = Asset.objects.get_or_create(
                inv_no=inv_no,
                defaults={
                    'serial_no': serial_no,
                    'name': name,
                    'asset_type': types[type_code],
                    'location': locations[room],
                    'owner': owner,
                    'status': status,
                    'price': price,
                    'commissioned_at': comm_date,
                    'note': note,
                },
            )
            created_assets[inv_no] = asset

        # Демонстраційна історія переміщень
        a1 = created_assets['INV-2026-0001']
        if not a1.transfers.exists():
            TransferHistory.objects.create(
                asset=a1,
                from_location=locations['Склад-1'],
                to_location=locations['101'],
                moved_by=mvo_user,
                note='Первинна видача зі складу в ІТ-відділ',
            )

        a2 = created_assets['INV-2026-0002']
        if not a2.transfers.exists():
            TransferHistory.objects.create(
                asset=a2,
                from_location=locations['101'],
                to_location=locations['202'],
                moved_by=admin_user,
                note='Передача після налаштування ПЗ у бухгалтерію',
            )

        self.stdout.write(
            self.style.SUCCESS(
                'Демонстраційні дані успішно розгорнуто (ролі: admin_demo, mvo_demo, auditor_demo).'
            )
        )
