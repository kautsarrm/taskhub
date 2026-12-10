from __future__ import annotations

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import ReadOnlyPasswordHashField

from audit.services import log_action

from .models import (
    Device,
    OTPCode,
    User,
    UserBlock,
    UserProfile,
    UserVerification,
    VerificationLevel,
)


class AdminUserCreationForm(forms.ModelForm):
    password1 = forms.CharField(label='Kata sandi', widget=forms.PasswordInput)
    password2 = forms.CharField(
        label='Ulangi kata sandi', widget=forms.PasswordInput
    )

    class Meta:
        model = User
        fields = ('email',)

    def clean_password2(self):
        password1 = self.cleaned_data.get('password1')
        password2 = self.cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            raise forms.ValidationError('Kata sandi tidak sama.')
        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
        return user


class AdminUserChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(
        label='Kata sandi',
        help_text='Hash kata sandi tidak dapat dilihat. Gunakan layanan reset.',
    )

    class Meta:
        model = User
        fields = (
            'email',
            'password',
            'first_name',
            'last_name',
            'phone_last4',
            'email_verified',
            'phone_verified',
            'verification_level',
            'reputation_score',
            'role',
            'status',
            'is_active',
            'is_staff',
            'is_superuser',
            'groups',
            'user_permissions',
        )


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    extra = 0
    fk_name = 'user'


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = AdminUserCreationForm
    form = AdminUserChangeForm
    model = User
    inlines = [UserProfileInline]

    list_display = (
        'email',
        'display_name',
        'verification_level',
        'role',
        'status',
        'is_staff',
        'date_joined',
    )
    list_filter = (
        'status',
        'role',
        'verification_level',
        'is_staff',
        'is_superuser',
        'email_verified',
        'phone_verified',
    )
    search_fields = ('email', 'first_name', 'last_name', 'phone_last4')
    ordering = ('-date_joined',)
    readonly_fields = ('last_login', 'date_joined', 'phone_last4')

    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (
            'Identitas',
            {
                'fields': (
                    'first_name',
                    'last_name',
                    'phone_last4',
                    'email_verified',
                    'phone_verified',
                    'verification_level',
                    'reputation_score',
                )
            },
        ),
        (
            'Akses',
            {
                'fields': (
                    'role',
                    'status',
                    'is_active',
                    'is_staff',
                    'is_superuser',
                    'groups',
                    'user_permissions',
                )
            },
        ),
        ('Tanggal', {'fields': ('last_login', 'date_joined')}),
    )

    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': (
                    'email',
                    'password1',
                    'password2',
                    'role',
                    'status',
                    'is_staff',
                    'is_superuser',
                ),
            },
        ),
    )

    actions = ('suspend_accounts', 'activate_accounts')

    def get_inlines(self, request, obj):
        return [] if obj is None else self.inlines

    def save_model(self, request, obj, form, change):
        before = None
        if change:
            old = User.objects.filter(pk=obj.pk).first()
            if old:
                before = {
                    'role': old.role,
                    'status': old.status,
                    'verification_level': old.verification_level,
                }
        super().save_model(request, obj, form, change)
        log_action(
            actor=request.user,
            action='admin.user.update' if change else 'admin.user.create',
            obj=obj,
            before=before,
            after={
                'role': obj.role,
                'status': obj.status,
                'verification_level': obj.verification_level,
            },
            reason='Perubahan dari Django admin',
            request=request,
        )

    @admin.action(description='Bekukan akun terpilih')
    def suspend_accounts(self, request, queryset):
        count = 0
        for user in queryset.exclude(pk=request.user.pk):
            user.status = User.Status.SUSPENDED
            user.save(update_fields=['status'])
            log_action(
                actor=request.user,
                action='admin.user.suspend',
                obj=user,
                reason='Aksi massal dari admin',
                request=request,
            )
            count += 1
        self.message_user(request, f'{count} akun dibekukan.', messages.SUCCESS)

    @admin.action(description='Aktifkan kembali akun terpilih')
    def activate_accounts(self, request, queryset):
        count = queryset.update(status=User.Status.ACTIVE)
        self.message_user(request, f'{count} akun diaktifkan.', messages.SUCCESS)


@admin.register(VerificationLevel)
class VerificationLevelAdmin(admin.ModelAdmin):
    list_display = (
        'level',
        'name',
        'max_task_value',
        'max_active_tasks',
        'can_withdraw',
        'daily_withdraw_limit',
        'requires_kyc',
    )
    ordering = ('level',)


@admin.register(UserVerification)
class UserVerificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'type', 'status', 'provider', 'reviewed_by', 'created_at')
    list_filter = ('type', 'status', 'provider')
    search_fields = ('user__email',)
    readonly_fields = ('doc_key', 'ktp_hash', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'


@admin.register(OTPCode)
class OTPCodeAdmin(admin.ModelAdmin):
    list_display = ('user', 'purpose', 'expires_at', 'attempts', 'consumed_at', 'created_at')
    list_filter = ('purpose',)
    search_fields = ('user__email',)
    readonly_fields = (
        'user',
        'purpose',
        'phone_hash',
        'code_hash',
        'expires_at',
        'attempts',
        'max_attempts',
        'consumed_at',
        'ip_hash',
        'created_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ('user', 'fingerprint_hash', 'ip_hash', 'is_trusted', 'last_seen')
    search_fields = ('user__email',)
    list_filter = ('is_trusted',)
    readonly_fields = ('first_seen', 'last_seen')


@admin.register(UserBlock)
class UserBlockAdmin(admin.ModelAdmin):
    list_display = ('blocker', 'blocked', 'reason', 'created_at')
    search_fields = ('blocker__email', 'blocked__email')
