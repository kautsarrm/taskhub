from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import LoginView, LogoutView
from django.http import JsonResponse
from django.shortcuts import redirect, render

from tasks.views import home as task_home


class TaskHubLoginView(LoginView):
    """Halaman login dengan template khusus TaskHub."""

    template_name = 'registration/login.html'
    redirect_authenticated_user = True


class TaskHubLogoutView(LogoutView):
    """Logout lewat POST, lalu kembali ke halaman login."""

    next_page = 'login'


@login_required
def home(request):
    """Halaman utama TaskHub (dashboard tugas)."""
    return task_home(request)


def register(request):
    """Buat akun baru, lalu langsung login."""
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('home')
    else:
        form = UserCreationForm()

    return render(request, 'registration/register.html', {'form': form})


def health(request):
    """Endpoint ringan untuk monitoring/uptime check."""
    return JsonResponse({'status': 'ok'})
