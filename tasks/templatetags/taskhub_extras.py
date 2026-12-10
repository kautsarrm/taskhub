from django import template

from tasks.utils import format_rupiah

register = template.Library()


@register.filter
def rupiah(value):
    """Tampilkan angka sebagai nominal rupiah, mis. 50000 -> Rp 50.000."""
    return format_rupiah(value)
