from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect


def home(request):
    """Halaman utama adalah daftar task publik."""
    return redirect('tasks:list')


def health(request):
    """Health check ringan untuk load balancer / monitoring."""
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except Exception:  # noqa: BLE001
        return JsonResponse({'status': 'error', 'database': 'down'}, status=503)
    return JsonResponse({'status': 'ok', 'database': 'up'})
