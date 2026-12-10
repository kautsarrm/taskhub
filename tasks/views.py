from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.services import can_create_task, get_verification_level
from catalog.models import Area, TaskCategory

from .forms import TaskForm, TaskReportForm
from .models import Task, TaskReport
from .services import cancel_task, publish_task, report_task


def _visible_task_or_404(request, pk: int) -> Task:
    task = get_object_or_404(
        Task.objects.select_related('creator', 'creator__profile', 'category', 'area'),
        pk=pk,
    )
    is_staff = request.user.is_authenticated and request.user.is_staff
    if not task.is_publicly_visible and task.creator_id != getattr(request.user, 'id', None):
        if not is_staff:
            raise Http404
    return task


def task_list(request):
    tasks = Task.objects.public().select_related(
        'creator', 'creator__profile', 'category', 'area'
    )

    q = (request.GET.get('q') or '').strip()
    category_slug = (request.GET.get('category') or '').strip()
    area_id = (request.GET.get('area') or '').strip()

    if q:
        tasks = tasks.filter(
            Q(title__icontains=q) | Q(public_description__icontains=q)
        )
    if category_slug:
        tasks = tasks.filter(category__slug=category_slug)
    if area_id.isdigit():
        tasks = tasks.filter(area_id=int(area_id))

    paginator = Paginator(tasks, 12)
    page = paginator.get_page(request.GET.get('page'))

    return render(
        request,
        'tasks/task_list.html',
        {
            'page_obj': page,
            'tasks': page.object_list,
            'q': q,
            'selected_category': category_slug,
            'selected_area': area_id,
            'categories': TaskCategory.objects.filter(is_active=True),
            'areas': Area.objects.filter(is_active=True),
        },
    )


@login_required
def my_tasks(request):
    tasks = (
        Task.objects.filter(creator=request.user)
        .select_related('category', 'area')
        .order_by('-created_at')
    )
    return render(
        request,
        'tasks/my_tasks.html',
        {'tasks': tasks, 'level': get_verification_level(request.user)},
    )


def task_detail(request, pk: int):
    task = _visible_task_or_404(request, pk)
    is_owner = request.user.is_authenticated and task.creator_id == request.user.pk
    can_start_chat = False
    existing_thread = None
    if request.user.is_authenticated and not is_owner:
        can_start_chat = (
            request.user.verification_level >= 1
            and task.status in (Task.Status.PUBLISHED, Task.Status.NEGOTIATING)
            and task.is_publicly_visible
        )
        from chat.models import ChatThread

        existing_thread = ChatThread.objects.filter(
            task=task, initiator=request.user
        ).first()

    can_report = (
        request.user.is_authenticated
        and not is_owner
        and task.is_publicly_visible
        and not TaskReport.objects.filter(task=task, reporter=request.user).exists()
    )

    return render(
        request,
        'tasks/task_detail.html',
        {
            'task': task,
            'is_owner': is_owner,
            'can_start_chat': can_start_chat,
            'existing_thread': existing_thread,
            'can_report': can_report,
            'can_view_private': task.can_view_private(request.user),
        },
    )


@login_required
def task_create(request):
    level = get_verification_level(request.user)
    if request.user.verification_level < 1:
        messages.error(request, 'Verifikasi email dan nomor HP dulu untuk membuat task.')
        return redirect('accounts:verify_phone')

    if request.method == 'POST':
        form = TaskForm(request.POST, user=request.user)
        if form.is_valid():
            task = form.save(commit=False)
            allowed, message = can_create_task(
                request.user, task.category, task.budget
            )
            if not allowed:
                form.add_error(None, message)
            else:
                task.save()
                if request.POST.get('action') == 'publish':
                    try:
                        publish_task(task, request.user, request=request)
                    except ValidationError as exc:
                        messages.error(request, exc.messages[0])
                        return redirect('tasks:detail', pk=task.pk)
                    messages.success(request, 'Task berhasil dipublish.')
                else:
                    messages.success(request, 'Draft task disimpan.')
                return redirect('tasks:detail', pk=task.pk)
    else:
        form = TaskForm(user=request.user)

    return render(
        request,
        'tasks/task_form.html',
        {'form': form, 'level': level, 'is_edit': False},
    )


@login_required
def task_edit(request, pk: int):
    task = get_object_or_404(Task, pk=pk)
    if task.creator_id != request.user.pk:
        raise Http404
    if task.status != Task.Status.DRAFT:
        messages.error(request, 'Hanya draft yang bisa diedit.')
        return redirect('tasks:detail', pk=task.pk)

    if request.method == 'POST':
        form = TaskForm(request.POST, instance=task, user=request.user)
        if form.is_valid():
            task = form.save()
            if request.POST.get('action') == 'publish':
                try:
                    publish_task(task, request.user, request=request)
                except ValidationError as exc:
                    messages.error(request, exc.messages[0])
                    return redirect('tasks:detail', pk=task.pk)
                messages.success(request, 'Task berhasil dipublish.')
            else:
                messages.success(request, 'Draft task diperbarui.')
            return redirect('tasks:detail', pk=task.pk)
    else:
        form = TaskForm(instance=task, user=request.user)

    return render(
        request,
        'tasks/task_form.html',
        {
            'form': form,
            'task': task,
            'level': get_verification_level(request.user),
            'is_edit': True,
        },
    )


@login_required
@require_POST
def task_publish(request, pk: int):
    task = get_object_or_404(Task, pk=pk)
    try:
        publish_task(task, request.user, request=request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.success(request, 'Task berhasil dipublish.')
    return redirect('tasks:detail', pk=task.pk)


@login_required
@require_POST
def task_cancel(request, pk: int):
    task = get_object_or_404(Task, pk=pk)
    try:
        cancel_task(task, request.user, request=request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
    else:
        messages.info(request, 'Task dibatalkan.')
    return redirect('tasks:detail', pk=task.pk)


@login_required
def task_report(request, pk: int):
    task = get_object_or_404(Task, pk=pk)
    if not task.is_publicly_visible and task.creator_id != request.user.pk:
        raise Http404
    if task.creator_id == request.user.pk:
        messages.error(request, 'Kamu tidak bisa melaporkan task milik sendiri.')
        return redirect('tasks:detail', pk=task.pk)
    if request.method == 'POST':
        form = TaskReportForm(request.POST)
        if form.is_valid():
            try:
                report_task(
                    task,
                    request.user,
                    form.cleaned_data['reason'],
                    form.cleaned_data['note'],
                    request=request,
                )
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
                return redirect('tasks:detail', pk=task.pk)
            messages.success(
                request, 'Laporan diterima. Admin akan meninjau task ini.'
            )
            return redirect('tasks:detail', pk=task.pk)
    else:
        form = TaskReportForm()
    return render(request, 'tasks/task_report.html', {'task': task, 'form': form})
