from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from accounts.services import active_task_count, can_create_task, get_verification_level
from catalog.models import Area, TaskCategory

from .models import Task, TaskReport


class TaskForm(forms.ModelForm):
    private_instructions = forms.CharField(
        label='Instruksi privat',
        required=True,
        widget=forms.Textarea(
            attrs={
                'rows': 4,
                'placeholder': 'Detail yang hanya boleh dilihat pelaksana setelah terikat perjanjian.',
            }
        ),
        help_text='Tidak ditampilkan di listing publik. Disimpan terenkripsi.',
    )
    location_detail = forms.CharField(
        label='Lokasi spesifik',
        required=True,
        widget=forms.Textarea(
            attrs={
                'rows': 3,
                'placeholder': 'Alamat lengkap, patokan, atau nomor unit.',
            }
        ),
        help_text='Hanya dibuka setelah escrow terkunci (Fase 2). Disimpan terenkripsi.',
    )

    class Meta:
        model = Task
        fields = [
            'title',
            'category',
            'area',
            'budget',
            'location_hint',
            'public_description',
        ]
        widgets = {
            'title': forms.TextInput(
                attrs={'placeholder': 'Contoh: Ambil paket di kantor pos'}
            ),
            'public_description': forms.Textarea(
                attrs={
                    'rows': 5,
                    'placeholder': 'Jelaskan pekerjaan, hasil yang diharapkan, dan batas waktu.',
                }
            ),
            'location_hint': forms.TextInput(
                attrs={'placeholder': 'Contoh: dekat Stasiun MRT Blok M'}
            ),
            'budget': forms.NumberInput(attrs={'min': 1, 'step': 1000}),
        }
        labels = {
            'title': 'Judul task',
            'category': 'Kategori',
            'area': 'Area publik',
            'budget': 'Nilai task (Rupiah)',
            'location_hint': 'Petunjuk lokasi publik',
            'public_description': 'Deskripsi publik',
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = TaskCategory.objects.filter(is_active=True)
        self.fields['area'].queryset = Area.objects.filter(is_active=True)
        if self.instance and self.instance.pk:
            self.fields['private_instructions'].initial = self.instance.private_instructions
            self.fields['location_detail'].initial = self.instance.location_detail

    def clean(self):
        cleaned = super().clean()
        if not self.user:
            return cleaned
        category = cleaned.get('category')
        budget = cleaned.get('budget') or 0

        if category and category.min_verification_level > self.user.verification_level:
            self.add_error(
                'category',
                'Kategori ini membutuhkan level verifikasi yang lebih tinggi.',
            )
        if category and category.max_value and budget > category.max_value:
            self.add_error(
                'budget',
                f'Batas nilai untuk kategori ini adalah Rp{category.max_value:,}.'
                .replace(',', '.'),
            )

        level = get_verification_level(self.user)
        if level and budget > level.max_task_value:
            self.add_error(
                'budget',
                f'Batas nilai task level kamu adalah Rp{level.max_task_value:,}.'
                .replace(',', '.'),
            )

        if not self.instance.pk:
            allowed, message = can_create_task(self.user, category, budget)
            if not allowed:
                raise ValidationError(message)
        return cleaned

    def save(self, commit=True):
        task = super().save(commit=False)
        if not task.pk:
            task.creator = self.user
        task.risk_level = task.category.risk_level
        task.set_private_instructions(self.cleaned_data['private_instructions'])
        task.set_location_detail(self.cleaned_data['location_detail'])
        if commit:
            task.save()
        return task


class TaskReportForm(forms.Form):
    reason = forms.ChoiceField(label='Alasan', choices=TaskReport.Reason.choices)
    note = forms.CharField(
        label='Keterangan tambahan',
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'maxlength': 1000}),
    )
