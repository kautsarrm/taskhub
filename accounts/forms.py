from __future__ import annotations

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core.crypto import hash_value, normalize_phone

from .models import User, UserProfile


class RegisterForm(forms.Form):
    email = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(attrs={'autocomplete': 'email', 'autofocus': True}),
    )
    phone = forms.CharField(
        label='Nomor HP',
        max_length=20,
        widget=forms.TextInput(
            attrs={'placeholder': '08xxxxxxxxxx', 'autocomplete': 'tel'}
        ),
    )
    display_name = forms.CharField(
        label='Nama tampilan',
        max_length=60,
        widget=forms.TextInput(attrs={'placeholder': 'Nama yang dilihat pengguna lain'}),
    )
    city = forms.CharField(
        label='Kota',
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Contoh: Jakarta Selatan'}),
    )
    password1 = forms.CharField(
        label='Kata sandi',
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )
    password2 = forms.CharField(
        label='Ulangi kata sandi',
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )
    accept_terms = forms.BooleanField(
        label='Saya menyetujui syarat layanan dan kebijakan privasi.',
        error_messages={'required': 'Kamu harus menyetujui syarat layanan.'},
    )

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError('Email ini sudah terdaftar.')
        return email

    def clean_phone(self):
        raw = self.cleaned_data['phone']
        try:
            normalized = normalize_phone(raw)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if User.objects.filter(phone_hash=hash_value(normalized, 'phone')).exists():
            raise ValidationError('Nomor HP ini sudah terdaftar.')
        self.phone_normalized = normalized
        return normalized

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get('password1')
        password2 = cleaned.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Kata sandi tidak sama.')
        if password1:
            candidate = User(email=cleaned.get('email', ''))
            try:
                validate_password(password1, candidate)
            except ValidationError as exc:
                self.add_error('password1', exc)
        return cleaned

    @transaction.atomic
    def save(self) -> User:
        user = User.objects.create_user(
            email=self.cleaned_data['email'],
            password=self.cleaned_data['password1'],
            first_name=self.cleaned_data['display_name'][:150],
        )
        user.set_phone(self.phone_normalized)
        user.save(update_fields=['phone_enc', 'phone_hash', 'phone_last4'])

        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.display_name = self.cleaned_data['display_name']
        profile.city = self.cleaned_data.get('city', '')
        profile.accepted_terms_at = timezone.now()
        profile.save()
        return user


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(
        label='Email',
        widget=forms.EmailInput(
            attrs={'autofocus': True, 'autocomplete': 'email'}
        ),
    )

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.status == User.Status.BANNED:
            raise ValidationError('Akun ini diblokir permanen.', code='banned')
        if user.status == User.Status.SUSPENDED:
            raise ValidationError(
                'Akun ini sedang dibekukan. Hubungi admin.', code='suspended'
            )


class PhoneOTPForm(forms.Form):
    code = forms.CharField(
        label='Kode OTP',
        min_length=6,
        max_length=6,
        widget=forms.TextInput(
            attrs={
                'inputmode': 'numeric',
                'autocomplete': 'one-time-code',
                'placeholder': '6 digit',
                'pattern': '[0-9]{6}',
            }
        ),
    )

    def clean_code(self):
        code = self.cleaned_data['code'].strip()
        if not code.isdigit() or len(code) != 6:
            raise ValidationError('Kode OTP harus 6 digit angka.')
        return code


class ProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ['display_name', 'city', 'bio']
        widgets = {
            'display_name': forms.TextInput(attrs={'maxlength': 60}),
            'city': forms.TextInput(attrs={'maxlength': 80}),
            'bio': forms.Textarea(attrs={'rows': 4, 'maxlength': 500}),
        }
        labels = {
            'display_name': 'Nama tampilan',
            'city': 'Kota',
            'bio': 'Tentang saya',
        }
