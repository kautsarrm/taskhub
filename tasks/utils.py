def format_rupiah(amount):
    """Format angka menjadi nominal rupiah, mis. 150000 -> 'Rp 150.000'."""
    try:
        value = int(amount)
    except (TypeError, ValueError):
        return amount
    sign = '-' if value < 0 else ''
    return f'{sign}Rp {abs(value):,}'.replace(',', '.')
