from django import template

register = template.Library()


@register.filter
def rupiah(value):
    try:
        return f'Rp{int(value):,}'.replace(',', '.')
    except (TypeError, ValueError):
        return value
