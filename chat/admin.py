from django.contrib import admin

from .models import ChatAccessLog, ChatMessage, ChatParticipant, ChatThread


class ChatParticipantInline(admin.TabularInline):
    model = ChatParticipant
    extra = 0
    readonly_fields = ('joined_at', 'last_read_at')


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    extra = 0
    fields = ('sender', 'body_preview', 'is_flagged', 'is_hidden', 'created_at')
    readonly_fields = fields
    can_delete = False

    @admin.display(description='Isi pesan')
    def body_preview(self, obj):
        # Staf sudah diberi akses lewat halaman ini; akses tetap tercatat
        # melalui ChatAccessLog saat membuka detail thread di aplikasi.
        text = obj.body
        return text[:120] + ('...' if len(text) > 120 else '')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ChatThread)
class ChatThreadAdmin(admin.ModelAdmin):
    list_display = ('id', 'task', 'initiator', 'owner', 'is_closed', 'updated_at')
    list_filter = ('is_closed',)
    search_fields = ('task__title', 'initiator__email', 'owner__email')
    readonly_fields = ('created_at', 'updated_at')
    inlines = [ChatParticipantInline, ChatMessageInline]


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ('id', 'thread', 'sender', 'is_flagged', 'is_hidden', 'created_at')
    list_filter = ('is_flagged', 'is_hidden')
    search_fields = ('thread__task__title', 'sender__email')
    readonly_fields = ('created_at',)
    actions = ('hide_messages', 'unhide_messages')

    @admin.action(description='Sembunyikan pesan terpilih')
    def hide_messages(self, request, queryset):
        queryset.update(is_hidden=True)

    @admin.action(description='Tampilkan pesan terpilih')
    def unhide_messages(self, request, queryset):
        queryset.update(is_hidden=False)


@admin.register(ChatAccessLog)
class ChatAccessLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'thread', 'actor', 'reason')
    search_fields = ('thread__task__title', 'actor__email', 'reason')
    readonly_fields = ('thread', 'actor', 'reason', 'created_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
