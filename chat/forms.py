from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from moderation.models import UserReport


class ChatMessageForm(forms.Form):
    body = forms.CharField(
        label='Pesan',
        max_length=2000,
        widget=forms.Textarea(
            attrs={
                'rows': 3,
                'maxlength': 2000,
                'placeholder': 'Tulis pesan yang jelas dan sopan...',
            }
        ),
    )

    def clean_body(self):
        body = self.cleaned_data['body'].strip()
        if not body:
            raise ValidationError('Pesan tidak boleh kosong.')
        return body


class ReportUserForm(forms.Form):
    reason = forms.ChoiceField(label='Alasan', choices=UserReport.Reason.choices)
    note = forms.CharField(
        label='Keterangan',
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'maxlength': 1000}),
    )
