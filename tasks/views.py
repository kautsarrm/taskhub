from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_POST

from .forms import MessageForm, TaskForm
from .models import BalanceTransaction, Conversation, Profile, Task
from .utils import format_rupiah


def get_profile(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile


@login_required
def home(request):
    """Dashboard: saldo rupiah, tugas tersedia, pekerjaan, dan tugas buatan user."""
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
    my_tasks = (
        Task.objects.filter(creator=request.user)
        .select_related('worker')
        .annotate(chat_count=Count('conversations'))
    )

    context = {
        'profile': profile,
        'available_tasks': available_tasks,
        'my_jobs': my_jobs,
        'my_tasks': my_tasks,
        'status': Task.Status,
    }
    return render(request, 'home.html', context)


@login_required
def search(request):
    """Cari tugas yang relevan dan akun pengguna."""
    query = (request.GET.get('q') or '').strip()
    tasks = Task.objects.none()
    accounts = get_user_model().objects.none()

    if query:
        tasks = (
            Task.objects.filter(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(creator__username__icontains=query)
            )
            .select_related('creator', 'worker')
            .annotate(
                title_match=Case(
                    When(title__icontains=query, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                ),
                open_first=Case(
                    When(status=Task.Status.OPEN, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                ),
            )
            .order_by('title_match', 'open_first', '-created_at')[:50]
        )
        accounts = (
            get_user_model()
            .objects.filter(
                Q(username__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
            )
            .annotate(
                open_tasks=Count(
                    'created_tasks',
                    filter=Q(created_tasks__status=Task.Status.OPEN),
                )
            )
            .order_by('username')[:20]
        )

    context = {
        'query': query,
        'tasks': tasks,
        'accounts': accounts,
        'status': Task.Status,
    }
    return render(request, 'tasks/search.html', context)


@login_required
def profile_detail(request, username):
    """Profil publik ringkas: statistik tugas dan daftar tugas terbuka."""
    account = get_object_or_404(get_user_model(), username=username)
    open_tasks = (
        Task.objects.filter(creator=account, status=Task.Status.OPEN)
        .select_related('creator')
        .order_by('-created_at')[:50]
    )

    context = {
        'account': account,
        'open_tasks': open_tasks,
        'is_me': account.pk == request.user.pk,
        'stats': {
            'open': Task.objects.filter(
                creator=account, status=Task.Status.OPEN
            ).count(),
            'in_progress': Task.objects.filter(
                creator=account, status=Task.Status.IN_PROGRESS
            ).count(),
            'completed': Task.objects.filter(
                creator=account, status=Task.Status.COMPLETED
            ).count(),
        },
    }
    return render(request, 'tasks/profile.html', context)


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
                if reward > locked_profile.balance:
                    form.add_error(
                        'reward',
                        'Saldo tidak cukup. Kamu hanya punya '
                        f'{format_rupiah(locked_profile.balance)}.',
                    )
                else:
                    created_task = form.save(commit=False)
                    created_task.creator = request.user
                    created_task.save()

                    locked_profile.balance -= reward
                    locked_profile.save(update_fields=['balance'])
                    BalanceTransaction.objects.create(
                        user=request.user,
                        task=created_task,
                        amount=-reward,
                        description=f'Reward ditahan untuk tugas "{created_task.title}"',
                    )
            if created_task is not None:
                messages.success(
                    request,
                    f'Tugas "{created_task.title}" dibuat. '
                    f'{format_rupiah(reward)} ditahan dari saldo kamu.',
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
            worker_profile.balance += task.reward
            worker_profile.save(update_fields=['balance'])

            task.status = Task.Status.COMPLETED
            task.save(update_fields=['status', 'updated_at'])
            BalanceTransaction.objects.create(
                user=task.worker,
                task=task,
                amount=task.reward,
                description=f'Reward tugas "{task.title}" dari {task.creator.username}',
            )
            messages.success(
                request,
                f'Tugas "{task.title}" disetujui. '
                f'{format_rupiah(task.reward)} dikirim ke {task.worker.username}.',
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
            creator_profile.balance += task.reward
            creator_profile.save(update_fields=['balance'])

            task.status = Task.Status.CANCELLED
            task.save(update_fields=['status', 'updated_at'])
            BalanceTransaction.objects.create(
                user=request.user,
                task=task,
                amount=task.reward,
                description=f'Pengembalian reward tugas "{task.title}"',
            )
            messages.info(
                request,
                f'Tugas "{task.title}" dibatalkan. '
                f'{format_rupiah(task.reward)} dikembalikan.',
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


def can_send_message(user, task):
    """Chat hanya bisa dikirim selama tugas masih berjalan."""
    if task.status in (Task.Status.COMPLETED, Task.Status.CANCELLED):
        return False
    if task.creator_id == user.pk:
        return True
    if task.status == Task.Status.OPEN:
        return True
    return task.worker_id == user.pk


def decorate_conversations(conversations, user):
    """Lengkapi data terakhir untuk ditampilkan di daftar percakapan."""
    for conversation in conversations:
        thread = list(conversation.messages.all())
        conversation.last_message = thread[-1] if thread else None
        if conversation.task.creator_id == user.pk:
            conversation.counterpart = conversation.participant
        else:
            conversation.counterpart = conversation.task.creator
    return conversations


@login_required
def inbox(request):
    """Semua percakapan milik user, baik sebagai pembuat tugas maupun calon pengerja."""
    conversations = list(
        Conversation.objects.filter(
            Q(task__creator=request.user) | Q(participant=request.user)
        )
        .select_related('task', 'task__creator', 'participant')
        .prefetch_related('messages__sender')
    )
    conversations = decorate_conversations(conversations, request.user)
    return render(request, 'tasks/inbox.html', {'conversations': conversations})


@login_required
def task_chat(request, pk):
    """Buka chat untuk sebuah tugas.

    Pembuat melihat daftar calon pengerja; user lain langsung masuk ke
    percakapannya sendiri (dibuat otomatis jika tugas masih terbuka).
    """
    task = get_object_or_404(Task.objects.select_related('creator', 'worker'), pk=pk)

    if task.creator_id == request.user.id:
        if (
            task.worker_id
            and not task.conversations.filter(participant_id=task.worker_id).exists()
        ):
            Conversation.objects.create(task=task, participant=task.worker)

        conversations = list(
            task.conversations.select_related('participant').prefetch_related(
                'messages__sender'
            )
        )
        conversations = decorate_conversations(conversations, request.user)
        return render(
            request,
            'tasks/chat_list.html',
            {'task': task, 'conversations': conversations},
        )

    existing = Conversation.objects.filter(task=task, participant=request.user).first()
    if existing is not None:
        return redirect('conversation_detail', task_pk=task.pk, pk=existing.pk)

    if task.status != Task.Status.OPEN and task.worker_id != request.user.id:
        messages.error(
            request,
            'Tugas ini sudah diambil user lain. Kamu hanya bisa melihat chat yang sudah ada.',
        )
        return redirect('home')

    conversation, _ = Conversation.objects.get_or_create(
        task=task,
        participant=request.user,
    )
    return redirect('conversation_detail', task_pk=task.pk, pk=conversation.pk)


@login_required
def conversation_detail(request, task_pk, pk):
    """Tampilkan dan kirim pesan pada satu percakapan."""
    task = get_object_or_404(Task.objects.select_related('creator', 'worker'), pk=task_pk)
    conversation = get_object_or_404(
        Conversation.objects.select_related('participant', 'task__creator'),
        pk=pk,
        task=task,
    )
    if request.user.pk not in (task.creator_id, conversation.participant_id):
        raise Http404('Kamu tidak punya akses ke percakapan ini.')

    thread = list(conversation.messages.select_related('sender'))
    can_send = can_send_message(request.user, task)

    if request.method == 'POST':
        if not can_send:
            messages.error(request, 'Percakapan ini sudah ditutup karena tugas telah selesai.')
            return redirect('conversation_detail', task_pk=task.pk, pk=conversation.pk)

        form = MessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.conversation = conversation
            message.sender = request.user
            message.save()
            conversation.save(update_fields=['updated_at'])
            url = reverse(
                'conversation_detail',
                kwargs={'task_pk': task.pk, 'pk': conversation.pk},
            )
            return redirect(f'{url}#message-{message.pk}')
    else:
        form = MessageForm()

    context = {
        'task': task,
        'conversation': conversation,
        'counterpart': (
            conversation.participant
            if task.creator_id == request.user.pk
            else task.creator
        ),
        'thread': thread,
        'form': form,
        'can_send': can_send,
        'last_message_id': thread[-1].pk if thread else 0,
    }
    return render(request, 'tasks/conversation.html', context)


@login_required
def conversation_messages(request, task_pk, pk):
    """Endpoint JSON untuk memperbarui chat tanpa reload halaman."""
    task = get_object_or_404(Task, pk=task_pk)
    conversation = get_object_or_404(Conversation, pk=pk, task=task)
    if request.user.pk not in (task.creator_id, conversation.participant_id):
        raise Http404('Kamu tidak punya akses ke percakapan ini.')

    thread = conversation.messages.select_related('sender')
    after = request.GET.get('after', '')
    if after.isdigit():
        thread = thread.filter(pk__gt=int(after))

    payload = [
        {
            'id': message.pk,
            'sender': message.sender.username,
            'mine': message.sender_id == request.user.pk,
            'body': message.body,
            'created_at': date_format(
                timezone.localtime(message.created_at), 'd M Y, H:i'
            ),
        }
        for message in thread
    ]
    return JsonResponse({'messages': payload})
