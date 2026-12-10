from __future__ import annotations

from django.db import models


class TaskCategory(models.Model):
    class RiskLevel(models.TextChoices):
        LOW = 'low', 'Rendah'
        MEDIUM = 'medium', 'Sedang'
        HIGH = 'high', 'Tinggi'

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    description = models.TextField(blank=True)
    risk_level = models.CharField(
        max_length=20, choices=RiskLevel.choices, default=RiskLevel.LOW
    )
    min_verification_level = models.PositiveSmallIntegerField(default=1)
    max_value = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Batas nilai khusus kategori ini; kosongkan untuk mengikuti level akun.',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Kategori task'
        verbose_name_plural = 'Kategori task'

    def __str__(self) -> str:
        return self.name


class Area(models.Model):
    name = models.CharField(max_length=100)
    city = models.CharField(max_length=80)
    province = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['province', 'city', 'name']
        verbose_name = 'Area publik'
        verbose_name_plural = 'Area publik'
        constraints = [
            models.UniqueConstraint(
                fields=['name', 'city', 'province'], name='uniq_area'
            )
        ]

    def __str__(self) -> str:
        return f'{self.name}, {self.city}'


class ProhibitedKeyword(models.Model):
    class Kind(models.TextChoices):
        ILLEGAL = 'illegal', 'Barang/jasa ilegal'
        PAYMENT = 'payment', 'Transaksi di luar platform'
        CONTACT = 'contact', 'Ajakan pindah kontak'
        CREDENTIAL = 'credential', 'Permintaan OTP/password'

    class Severity(models.TextChoices):
        LOW = 'low', 'Rendah'
        MEDIUM = 'medium', 'Sedang'
        HIGH = 'high', 'Tinggi'

    pattern = models.CharField(max_length=200)
    is_regex = models.BooleanField(default=False)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    severity = models.CharField(
        max_length=20, choices=Severity.choices, default=Severity.MEDIUM
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['kind', 'pattern']
        verbose_name = 'Kata kunci terlarang'
        verbose_name_plural = 'Kata kunci terlarang'
        constraints = [
            models.UniqueConstraint(
                fields=['pattern', 'kind'], name='uniq_keyword_kind'
            )
        ]

    def __str__(self) -> str:
        return f'{self.pattern} ({self.get_kind_display()})'
