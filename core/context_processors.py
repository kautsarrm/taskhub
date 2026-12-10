from __future__ import annotations


def navigation(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    profile = getattr(user, 'profile', None)
    return {
        'nav_profile': profile,
        'nav_is_staff': user.is_staff,
    }
