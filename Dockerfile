FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# collectstatic dijalankan dalam mode produksi agar manifest WhiteNoise terbentuk.
RUN DJANGO_DEBUG=False \
    DJANGO_SECRET_KEY=build-only-secret \
    DJANGO_ALLOWED_HOSTS=localhost \
    python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py ensure_superuser && gunicorn taskhub.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 3"]
