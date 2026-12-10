"""Seed data minimum untuk menjalankan TaskHub Fase 1.

Jalankan: python manage.py seed_phase1
Perintah ini idempoten, aman dijalankan berulang.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from accounts.models import VerificationLevel
from catalog.models import Area, ProhibitedKeyword, TaskCategory


LEVELS = [
    {
        'level': 0,
        'name': 'Belum terverifikasi',
        'max_task_value': 0,
        'max_active_tasks': 0,
        'can_withdraw': False,
        'daily_withdraw_limit': 0,
        'requires_kyc': False,
        'description': 'Hanya dapat melihat daftar task publik.',
    },
    {
        'level': 1,
        'name': 'Dasar',
        'max_task_value': 100_000,
        'max_active_tasks': 3,
        'can_withdraw': False,
        'daily_withdraw_limit': 0,
        'requires_kyc': False,
        'description': 'Email dan nomor HP terverifikasi. Belum dapat menarik dana.',
    },
    {
        'level': 2,
        'name': 'Teridentifikasi',
        'max_task_value': 2_000_000,
        'max_active_tasks': 10,
        'can_withdraw': True,
        'daily_withdraw_limit': 1_000_000,
        'requires_kyc': True,
        'description': 'KTP dan selfie lolos review manual admin.',
    },
    {
        'level': 3,
        'name': 'Terverifikasi lanjut',
        'max_task_value': 10_000_000,
        'max_active_tasks': 25,
        'can_withdraw': True,
        'daily_withdraw_limit': 5_000_000,
        'requires_kyc': True,
        'description': 'Review manual tambahan untuk nilai dan frekuensi tinggi.',
    },
]

CATEGORIES = [
    {
        'name': 'Antar & Logistik',
        'slug': 'antar-logistik',
        'risk_level': 'medium',
        'min_verification_level': 1,
        'description': 'Pengantaran barang, ambil paket, antre, dan mobilitas ringan.',
    },
    {
        'name': 'Bersih-bersih & Rumah',
        'slug': 'bersih-bersih-rumah',
        'risk_level': 'low',
        'min_verification_level': 1,
        'description': 'Bantuan kebersihan, cuci, rapikan rumah, dan tugas domestik.',
    },
    {
        'name': 'Desain & Digital',
        'slug': 'desain-digital',
        'risk_level': 'low',
        'min_verification_level': 1,
        'description': 'Desain grafis, edit video, administrasi media sosial, dan data entry.',
    },
    {
        'name': 'Tutor & Edukasi',
        'slug': 'tutor-edukasi',
        'risk_level': 'low',
        'min_verification_level': 1,
        'description': 'Les privat, bantuan belajar, dan penerjemahan.',
    },
    {
        'name': 'Teknis & Perbaikan',
        'slug': 'teknis-perbaikan',
        'risk_level': 'medium',
        'min_verification_level': 1,
        'description': 'Perbaikan kecil, instalasi, dan bantuan teknis di lokasi.',
    },
    {
        'name': 'Event & Kreatif',
        'slug': 'event-kreatif',
        'risk_level': 'medium',
        'min_verification_level': 2,
        'description': 'Bantuan acara, fotografi, dan produksi kreatif.',
    },
    {
        'name': 'Administrasi & Data',
        'slug': 'administrasi-data',
        'risk_level': 'medium',
        'min_verification_level': 2,
        'description': 'Pengolahan data yang mungkin memuat informasi pribadi.',
    },
    {
        'name': 'Perawatan & Pendampingan',
        'slug': 'perawatan-pendampingan',
        'risk_level': 'high',
        'min_verification_level': 2,
        'description': 'Pendampingan lansia/anak atau perawatan dasar non-medis.',
    },
]

AREAS = [
    ('Kebayoran Baru', 'Jakarta Selatan', 'DKI Jakarta'),
    ('Tebet', 'Jakarta Selatan', 'DKI Jakarta'),
    ('Cilandak', 'Jakarta Selatan', 'DKI Jakarta'),
    ('Menteng', 'Jakarta Pusat', 'DKI Jakarta'),
    ('Tanah Abang', 'Jakarta Pusat', 'DKI Jakarta'),
    ('Coblong', 'Bandung', 'Jawa Barat'),
    ('Sukajadi', 'Bandung', 'Jawa Barat'),
    ('Gubeng', 'Surabaya', 'Jawa Timur'),
    ('Wonokromo', 'Surabaya', 'Jawa Timur'),
    ('Depok', 'Yogyakarta', 'DI Yogyakarta'),
    ('Gondokusuman', 'Yogyakarta', 'DI Yogyakarta'),
]

KEYWORDS = [
    ('narkoba', 'illegal', 'high', False),
    ('ganja', 'illegal', 'high', False),
    ('sabu', 'illegal', 'high', False),
    ('senjata api', 'illegal', 'high', False),
    ('obat terlarang', 'illegal', 'high', False),
    ('judi online', 'illegal', 'high', False),
    ('pinjol ilegal', 'illegal', 'high', False),
    ('hack akun', 'illegal', 'high', False),
    ('carding', 'illegal', 'high', False),
    ('uang palsu', 'illegal', 'high', False),
    ('pornografi anak', 'illegal', 'high', False),
    ('transfer langsung', 'payment', 'medium', False),
    ('bayar di luar platform', 'payment', 'high', False),
    ('dp di luar', 'payment', 'medium', False),
    ('nomor rekening', 'payment', 'medium', False),
    ('whatsapp', 'contact', 'medium', False),
    ('wa.me', 'contact', 'medium', False),
    ('telegram', 'contact', 'medium', False),
    ('chat pribadi', 'contact', 'medium', False),
    ('kirim otp', 'credential', 'high', False),
    ('kode otp', 'credential', 'high', False),
    ('pin atm', 'credential', 'high', False),
]


class Command(BaseCommand):
    help = 'Isi level verifikasi, kategori, area, dan kata kunci terlarang.'

    def handle(self, *args, **options):
        for item in LEVELS:
            VerificationLevel.objects.update_or_create(
                level=item['level'], defaults=item
            )
        self.stdout.write(f'Level verifikasi: {len(LEVELS)}')

        for item in CATEGORIES:
            TaskCategory.objects.update_or_create(
                slug=item['slug'],
                defaults={**item, 'is_active': True},
            )
        self.stdout.write(f'Kategori: {len(CATEGORIES)}')

        for name, city, province in AREAS:
            Area.objects.update_or_create(
                name=name,
                city=city,
                province=province,
                defaults={'is_active': True},
            )
        self.stdout.write(f'Area: {len(AREAS)}')

        for pattern, kind, severity, is_regex in KEYWORDS:
            ProhibitedKeyword.objects.update_or_create(
                pattern=pattern,
                kind=kind,
                defaults={'severity': severity, 'is_regex': is_regex, 'is_active': True},
            )
        self.stdout.write(f'Kata kunci: {len(KEYWORDS)}')

        self.stdout.write(self.style.SUCCESS('Seed Fase 1 selesai.'))
