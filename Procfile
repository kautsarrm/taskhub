web: sh -c "python manage.py migrate --noinput && python manage.py ensure_superuser && gunicorn taskhub.wsgi:application --bind 0.0.0.0:$PORT --workers 3"
