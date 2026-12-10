from django.contrib import admin

from .models import Area, ProhibitedKeyword, TaskCategory


@admin.register(TaskCategory)
class TaskCategoryAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'risk_level',
        'min_verification_level',
        'max_value',
        'is_active',
    )
    list_filter = ('risk_level', 'is_active', 'min_verification_level')
    search_fields = ('name', 'description')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Area)
class AreaAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'province', 'is_active')
    list_filter = ('province', 'is_active')
    search_fields = ('name', 'city', 'province')


@admin.register(ProhibitedKeyword)
class ProhibitedKeywordAdmin(admin.ModelAdmin):
    list_display = ('pattern', 'kind', 'severity', 'is_regex', 'is_active')
    list_filter = ('kind', 'severity', 'is_regex', 'is_active')
    search_fields = ('pattern',)
