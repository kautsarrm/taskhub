from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import UserBlock
from audit.services import log_action
from core.ratelimit import hit
from moderation.models import UserReport
from moderation.services import report_user

from .forms import ChatMessageForm, ReportUserForm
from .models import ChatAccessLog, ChatThread
from .services import mark_read, post_message, start_thread


def _threads_for(user):
    return (
        ChatThread.objects.filter(Q(initiator=user) | Q(owner=user))
        .select_related('task', 'initiator', 'initiator__profile', 'owner', 'owner__profile')
    )


def _thread_for_user_or_404(user, pk: int) -> ChatThread:
    thread = get_object_or_404(
        ChatThread.objects.select_related(
            'task', 'initiator', 'initiator__profile', 'owner', 'owner__profile'
        ),
        pk=pk,
    )
    if thread.has_member(user):
        return thread
    if user.is_staff:
        return thread
    raise Http404


@login_required
def thread_list(request):
    threads = list(_threads_for(request.user)[:100])
    for thread in threads:
        participant = thread.participants.filter(user=request.user).first()
        unread_qs = thread.messages.exclude(sender=request.user)
        if participant and participant.last_read_at:
            unread_qs = unread_qs.filter(created_at__gt=participant.last_read_at)
        thread.unread = unread_qs.count()
    return render(request, 'chat/thread_list.html', {'threads': threads})


@login_required
def start_thread_view(request, task_id: int):
    from tasks.models import Task

    task = get_object_or_404(
        Task.objects.select_related('creator', 'category', 'area'), pk=task_id
    )
    if request.method != 'POST':
        return redirect('tasks:detail', pk=task.pk)
    try:
        thread = start_thread(task, request.user)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect('tasks:detail', pk=task.pk)
    messages.success(request, 'Ruang negosiasi dibuka. Jaga komunikasi di TaskHub.')
    return redirect('chat:detail', pk=thread.pk)


@login_required
def thread_detail(request, pk: int):
    thread = _thread_for_user_or_404(request.user, pk)
    is_staff_observer = request.user.is_staff and not thread.has_member(request.user)
    if is_staff_observer:
        reason = (request.GET.get('reason') or 'Akses staf untuk moderasi')[:200]
        ChatAccessLog.objects.create(
            thread=thread, actor=request.user, reason=reason
        )
        log_action(
            actor=request.user,
            action='chat.staff_access',
            obj=thread,
            reason=reason,
            request=request,
        )

    if request.method == 'POST' and not is_staff_observer:
        if not hit(f'chat:{request.user.pk}', settings.CHAT_RATE_LIMIT):
            messages.error(request, 'Terlalu banyak pesan. Tunggu sebentar.')
            return redirect('chat:detail', pk=thread.pk)

        form = ChatMessageForm(request.POST)
        if form.is_valid():
            try:
                post_message(thread, request.user, form.cleaned_data['body'])
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
            else:
                return redirect('chat:detail', pk=thread.pk)
    else:
        form = ChatMessageForm()

    mark_read(thread, request.user)
    messages_qs = thread.messages.select_related(
        'sender', 'sender__profile'
    ).order_by('created_at')[:300]
    counterpart = (
        thread.owner if request.user.pk == thread.initiator_id else thread.initiator
    )
    is_blocked = UserBlock.objects.filter(
        blocker=request.user, blocked=counterpart
    ).exists()
    report_form = ReportUserForm()

    return render(
        request,
        'chat/thread_detail.html',
        {
            'thread': thread,
            'chat_messages': messages_qs,
            'form': form,
            'counterpart': counterpart,
            'is_blocked': is_blocked,
            'report_form': report_form,
            'report_reasons': UserReport.Reason.choices,
            'is_staff_observer': is_staff_observer,
        },
    )


@login_required
@require_POST
def report_thread(request, pk: int):
    thread = _thread_for_user_or_404(request.user, pk)
    if not thread.has_member(request.user):
        raise Http404
    form = ReportUserForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Laporan tidak valid.')
        return redirect('chat:detail', pk=thread.pk)

    counterpart = (
        thread.owner if request.user.pk == thread.initiator_id else thread.initiator
    )
    message_id = request.POST.get('message_id')
    message = None
    if message_id and str(message_id).isdigit():
        message = thread.messages.filter(pk=int(message_id)).first()

    try:
        report_user(
            reporter=request.user,
            reported_user=counterpart,
            reason=form.cleaned_data['reason'],
            note=form.cleaned_data['note'],
            task=thread.task,
            thread=thread,
            message=message,
        )
    except ValueError as exc:
        messages.error(request, str(exc))
    else:
        message_hint = ' Pesan terkait sudah dilampirkan.' if message else ''
        messages.success(
            request,
            'Laporan diterima. Admin akan meninjau percakapan ini.' + message_hint,
        )
    return redirect('chat:detail', pk=thread.pk)


@login_required
@require_POST
def block_user(request, pk: int):
    thread = _thread_for_user_or_404(request.user, pk)
    if not thread.has_member(request.user):
        raise Http404
    counterpart = (
        thread.owner if request.user.pk == thread.initiator_id else thread.initiator
    )
    UserBlock.objects.get_or_create(
        blocker=request.user,
        blocked=counterpart,
        defaults={'reason': 'Diblokir dari halaman chat'},
    )
    log_action(
        actor=request.user,
        action='user.block',
        object_type='accounts.user',
        object_id=str(counterpart.pk),
        request=request,
    )
    messages.info(request, 'Pengguna diblokir. Kalian tidak dapat saling mengirim pesan.')
    return redirect('chat:detail', pk=thread.pk)


@login_required
@require_POST
def unblock_user(request, pk: int):
    thread = _thread_for_user_or_404(request.user, pk)
    if not thread.has_member(request.user):
        raise Http404
    counterpart = (
        thread.owner if request.user.pk == thread.initiator_id else thread.initiator
    )
    UserBlock.objects.filter(blocker=request.user, blocked=counterpart).delete()
    messages.info(request, 'Blokir dibuka.')
    return redirect('chat:detail', pk=thread.pk)
