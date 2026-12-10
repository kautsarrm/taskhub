from __future__ import annotations

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.crypto import hash_value
from core.ratelimit import client_ip, hit

from .forms import EmailAuthenticationForm, PhoneOTPForm, ProfileForm, RegisterForm
from .models import OTPCode, UserProfile, VerificationLevel
from .services import (
    active_task_count,
    get_verification_level,
    issue_email_verification,
    issue_otp,
    recalculate_verification_level,
    verify_email_token,
    verify_otp,
)

logger = logging.getLogger(__name__)


class RateLimitedLoginView(LoginView):
    template_name = 'registration/login.html'
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        email = (request.POST.get('username') or '').strip().lower() or 'anonymous'
        ip_key = f'login:ip:{client_ip(request)}'
        email_key = f'login:email:{email}'
        ip_ok = hit(ip_key, settings.LOGIN_RATE_LIMIT)
        email_ok = hit(email_key, settings.LOGIN_RATE_LIMIT)
        if not (ip_ok and email_ok):
            form = self.get_form()
            form.add_error(
                None,
                'Terlalu banyak percobaan masuk. Coba lagi beberapa menit lagi.',
            )
            return self.form_invalid(form)
        return super().post(request, *args, **kwargs)


class TaskHubLogoutView(LogoutView):
    next_page = 'accounts:login'


def register(request):
    if request.user.is_authenticated:
        return redirect('tasks:list')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            try:
                user = form.save()
            except IntegrityError:
                form.add_error(None, 'Email atau nomor HP sudah terdaftar.')
            else:
                login(request, user)
                issue_email_verification(user)
                try:
                    issue_otp(
                        user,
                        OTPCode.Purpose.PHONE_VERIFY,
                        ip_hash=hash_value(client_ip(request), 'ip'),
                    )
                except Exception:  # noqa: BLE001
                    logger.exception('Gagal membuat OTP untuk %s', user.email)
                messages.success(
                    request,
                    'Akun dibuat. Cek email untuk verifikasi dan masukkan OTP '
                    'yang dikirim ke nomor HP kamu.',
                )
                return redirect('accounts:verify_phone')
    else:
        form = RegisterForm()

    return render(request, 'registration/register.html', {'form': form})


def verify_email(request):
    token = request.GET.get('token', '')
    if not token:
        messages.error(request, 'Token verifikasi tidak ditemukan.')
        return redirect('accounts:login' if not request.user.is_authenticated else 'accounts:profile')

    try:
        user = verify_email_token(token)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect('accounts:login' if not request.user.is_authenticated else 'accounts:profile')

    messages.success(request, 'Email berhasil diverifikasi.')
    if request.user.is_authenticated:
        return redirect('accounts:profile')
    return redirect('accounts:login')


@login_required
def verify_phone(request):
    if request.user.phone_verified:
        messages.info(request, 'Nomor HP kamu sudah terverifikasi.')
        return redirect('accounts:profile')

    if request.method == 'POST':
        form = PhoneOTPForm(request.POST)
        if form.is_valid():
            ok, message = verify_otp(
                request.user,
                OTPCode.Purpose.PHONE_VERIFY,
                form.cleaned_data['code'],
            )
            if ok:
                messages.success(request, message)
                return redirect('accounts:profile')
            form.add_error('code', message)
    else:
        form = PhoneOTPForm()

    return render(
        request,
        'accounts/verify_phone.html',
        {'form': form, 'masked_phone': request.user.masked_phone},
    )


@login_required
@require_POST
def resend_email(request):
    if request.user.email_verified:
        messages.info(request, 'Email kamu sudah terverifikasi.')
        return redirect('accounts:profile')
    if not hit(f'email:verify:{request.user.pk}', '3/3600'):
        messages.error(request, 'Terlalu banyak permintaan email. Coba lagi nanti.')
        return redirect('accounts:profile')
    issue_email_verification(request.user)
    messages.success(
        request,
        'Email verifikasi dikirim ulang. Di mode development, tautan muncul di console server.',
    )
    return redirect('accounts:profile')


@login_required
@require_POST
def resend_otp(request):
    user = request.user
    if user.phone_verified:
        messages.info(request, 'Nomor HP sudah terverifikasi.')
        return redirect('accounts:profile')

    # Batasi 1 kiriman per 60 detik dan kuota per jam.
    cooldown_key = f'otp:cooldown:{user.pk}'
    if not hit(cooldown_key, f'1/{settings.OTP_RESEND_SECONDS}'):
        messages.error(request, 'Tunggu sebentar sebelum meminta kode baru.')
        return redirect('accounts:verify_phone')
    if not hit(f'otp:hour:{user.pk}', settings.OTP_RATE_LIMIT):
        messages.error(request, 'Terlalu banyak permintaan OTP. Coba lagi nanti.')
        return redirect('accounts:verify_phone')

    try:
        issue_otp(
            user,
            OTPCode.Purpose.PHONE_VERIFY,
            ip_hash=hash_value(client_ip(request), 'ip'),
        )
    except Exception:  # noqa: BLE001
        logger.exception('Gagal mengirim ulang OTP untuk %s', user.email)
        messages.error(request, 'Gagal mengirim OTP. Coba lagi.')
    else:
        messages.success(
            request,
            'Kode OTP baru sudah dibuat. Di mode development, kode muncul di console server.',
        )
    return redirect('accounts:verify_phone')


@login_required
def profile(request):
    recalculate_verification_level(request.user)
    level = get_verification_level(request.user)
    return render(
        request,
        'accounts/profile.html',
        {
            'level': level,
            'active_tasks': active_task_count(request.user),
            'verifications': request.user.verifications.all()[:10],
            'levels': VerificationLevel.objects.all(),
        },
    )


@login_required
def edit_profile(request):
    profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=profile_obj)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profil diperbarui.')
            return redirect('accounts:profile')
    else:
        form = ProfileForm(instance=profile_obj)
    return render(request, 'accounts/edit_profile.html', {'form': form})
