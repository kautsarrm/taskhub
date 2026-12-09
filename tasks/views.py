from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import TaskForm
from .models import CreditTransaction, Profile, Task


def get_profile(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


@login_required
def home(request):
    """Dashboard: saldo kredit, tugas tersedia, pekerjaan, dan tugas buatan user."""
    profile = get_profile(request.user)

    available_tasks = (
        Task.objects.filter(status=Task.Status.OPEN)
        .exclude(creator=request.user)
        .select_related('creator')
    )
    my_jobs = (
        Task.objects.filter(worker=request.user)
        .exclude(status=Task.Status.COMPLETED)
        .select_related('creator')
    )
    my_tasks = Task.objects.filter(creator=request.user).select_related('worker')

    context = {
        'profile': profile,
        'available_tasks': available_tasks,
        'my_jobs': my_jobs,
        'my_tasks': my_tasks,
        'status': Task.Status,
    }
    return render(request, 'home.html', context)


@login_required
def create_task(request):
    """Buat tugas baru; reward langsung ditahan dari saldo pembuat."""
    profile = get_profile(request.user)

    if request.method == 'POST':
        form = TaskForm(request.POST, user=request.user)
        if form.is_valid():
            reward = form.cleaned_data['reward']
            created_task = None
            with transaction.atomic():
                locked_profile = Profile.objects.select_for_update().get(pk=profile.pk)
                if reward > locked_profile.credits:
                    form.add_error(
                        'reward',
                        f'Saldo tidak cukup. Kamu hanya punya {locked_profile.credits} kredit.',
                    )
                else:
                    created_task = form.save(commit=False)
                    created_task.creator = request.user
                    created_task.save()

                    locked_profile.credits -= reward
                    locked_profile.save(update_fields=['credits'])
                    CreditTransaction.objects.create(
                        user=request.user,
                        task=created_task,
                        amount=-reward,
                        description=f'Reward ditahan untuk tugas "{created_task.title}"',
                    )
            if created_task is not None:
                messages.success(
                    request,
                    f'Tugas "{created_task.title}" dibuat. {reward} kredit ditahan dari saldo kamu.',
                )
                return redirect('home')
    else:
        form = TaskForm(user=request.user)

    return render(request, 'tasks/task_form.html', {'form': form, 'profile': profile})


@login_required
@require_POST
def take_task(request, pk):
    """Ambil tugas yang masih terbuka. Pembuat tidak boleh mengerjakan tugasnya sendiri."""
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if task.creator_id == request.user.id:
            messages.error(request, 'Kamu tidak bisa mengambil tugas yang kamu buat sendiri.')
        elif task.status != Task.Status.OPEN:
            messages.error(request, 'Tugas ini sudah tidak tersedia.')
        else:
            task.worker = request.user
            task.status = Task.Status.IN_PROGRESS
            task.save(update_fields=['worker', 'status', 'updated_at'])
            messages.success(request, f'Kamu mengambil tugas "{task.title}".')
    return redirect('home')


@login_required
@require_POST
def submit_task(request, pk):
    """Pengerja menandai tugas selesai, menunggu persetujuan pembuat."""
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if task.worker_id != request.user.id:
            messages.error(request, 'Hanya pengerja tugas ini yang bisa menandainya selesai.')
        elif task.status != Task.Status.IN_PROGRESS:
            messages.error(request, 'Status tugas ini tidak bisa diselesaikan sekarang.')
        else:
            task.status = Task.Status.SUBMITTED
            task.save(update_fields=['status', 'updated_at'])
            messages.success(
                request,
                f'Tugas "{task.title}" dikirim. Menunggu persetujuan pembuat.',
            )
    return redirect('home')


@login_required
@require_POST
def approve_task(request, pk):
    """Pembuat menyetujui hasil kerja; reward diteruskan ke pengerja."""
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if task.creator_id != request.user.id:
            messages.error(request, 'Hanya pembuat tugas yang bisa menyetujui hasil kerja.')
        elif task.status != Task.Status.SUBMITTED:
            messages.error(request, 'Tugas ini belum menunggu persetujuan.')
        elif task.worker is None:
            messages.error(request, 'Tugas ini tidak punya pengerja.')
        else:
            worker_profile, _ = Profile.objects.select_for_update().get_or_create(
                user=task.worker
            )
            worker_profile.credits += task.reward
            worker_profile.save(update_fields=['credits'])

            task.status = Task.Status.COMPLETED
            task.save(update_fields=['status', 'updated_at'])
            CreditTransaction.objects.create(
                user=task.worker,
                task=task,
                amount=task.reward,
                description=f'Reward tugas "{task.title}" dari {task.creator.username}',
            )
            messages.success(
                request,
                f'Tugas "{task.title}" disetujui. {task.reward} kredit dikirim ke {task.worker.username}.',
            )
    return redirect('home')


@login_required
@require_POST
def reject_task(request, pk):
    """Pembuat meminta perbaikan; tugas kembali dikerjakan."""
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if task.creator_id != request.user.id:
            messages.error(request, 'Hanya pembuat tugas yang bisa menolak hasil kerja.')
        elif task.status != Task.Status.SUBMITTED:
            messages.error(request, 'Tugas ini belum menunggu persetujuan.')
        else:
            task.status = Task.Status.IN_PROGRESS
            task.save(update_fields=['status', 'updated_at'])
            messages.info(request, f'Tugas "{task.title}" dikembalikan untuk diperbaiki.')
    return redirect('home')


@login_required
@require_POST
def cancel_task(request, pk):
    """Pembuat membatalkan tugas yang belum diambil; reward dikembalikan."""
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if task.creator_id != request.user.id:
            messages.error(request, 'Hanya pembuat tugas yang bisa membatalkannya.')
        elif task.status != Task.Status.OPEN:
            messages.error(request, 'Tugas yang sudah diambil tidak bisa dibatalkan.')
        else:
            creator_profile, _ = Profile.objects.select_for_update().get_or_create(
                user=request.user
            )
            creator_profile.credits += task.reward
            creator_profile.save(update_fields=['credits'])

            task.status = Task.Status.CANCELLED
            task.save(update_fields=['status', 'updated_at'])
            CreditTransaction.objects.create(
                user=request.user,
                task=task,
                amount=task.reward,
                description=f'Pengembalian reward tugas "{task.title}"',
            )
            messages.info(
                request,
                f'Tugas "{task.title}" dibatalkan. {task.reward} kredit dikembalikan.',
            )
    return redirect('home')


@login_required
@require_POST
def abandon_task(request, pk):
    """Pengerja melepas tugas sehingga kembali terbuka untuk user lain."""
    with transaction.atomic():
        task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
        if task.worker_id != request.user.id:
            messages.error(request, 'Kamu bukan pengerja tugas ini.')
        elif task.status != Task.Status.IN_PROGRESS:
            messages.error(request, 'Tugas ini tidak bisa dilepas saat ini.')
        else:
            task.worker = None
            task.status = Task.Status.OPEN
            task.save(update_fields=['worker', 'status', 'updated_at'])
            messages.info(request, f'Kamu melepas tugas "{task.title}". Tugas kembali terbuka.')
    return redirect('home')
