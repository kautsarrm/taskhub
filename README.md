# TaskHub

Marketplace tugas peer-to-peer berbasis Django. Fase 0–1 mencakup akun,
verifikasi dasar, CRUD tugas, chat, moderasi, dan audit. Alur uang/escrow
dikerjakan pada fase berikutnya.

## Stack

- Django 5.2 + PostgreSQL 16 (SQLite hanya untuk development lokal)
- Template Django + HTMX + Alpine.js
- Gunicorn + WhiteNoise untuk produksi
- pytest untuk pengujian

## Menjalankan lokal

1. Salin konfigurasi lingkungan:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Buat kunci enkripsi field, lalu isi `FIELD_ENCRYPTION_KEY` di `.env`:

   ```powershell
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

3. Pasang dependensi, migrasi, dan seed data awal:

   ```powershell
   python -m pip install -r requirements.txt -r requirements-dev.txt
   python manage.py migrate
   python manage.py seed_phase1
   python manage.py createsuperuser
   python manage.py runserver
   ```

   Buka <http://127.0.0.1:8000>.

Development lokal memakai SQLite secara default (`DB_ENGINE=sqlite`). Untuk
PostgreSQL, set `DB_ENGINE=postgres` dan isi `POSTGRES_*`.

## Konfigurasi penting

| Variabel | Keterangan |
| --- | --- |
| `DJANGO_SECRET_KEY` | Wajib. Kunci rahasia Django. |
| `DJANGO_DEBUG` | `1` untuk development, `0` untuk produksi. |
| `DJANGO_ALLOWED_HOSTS` | Daftar host dipisah koma. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Origin HTTPS yang dipercaya. |
| `DB_ENGINE` | `sqlite` atau `postgres`. Alias lama `django.db.backends.postgresql` tetap didukung. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | Koneksi PostgreSQL. Nama lama `DB_*` juga dibaca sebagai fallback. |
| `FIELD_ENCRYPTION_KEY` | Kunci enkripsi data sensitif. String acak akan diturunkan menjadi kunci Fernet valid. |
| `HASH_PEPPER` | Pepper untuk HMAC pencarian nomor HP. |
| `SITE_URL` | URL publik untuk tautan verifikasi. Otomatis memakai `RENDER_EXTERNAL_URL` bila tersedia. |

Saat `DJANGO_DEBUG=0`, `FIELD_ENCRYPTION_KEY` dan `HASH_PEPPER` wajib diisi.
File `.env` tidak boleh di-commit.

## Pengujian

```powershell
python -m pytest
```

CI (`.github/workflows/ci.yml`) menjalankan check, migrasi, dan pytest terhadap
PostgreSQL 16.

## Docker

```powershell
docker compose up --build
```

Compose menjalankan PostgreSQL, `collectstatic`, migrasi, lalu Gunicorn.

## Deploy ke Render

`render.yaml` sudah menyiapkan web service + PostgreSQL. Setelah membuat
Blueprint, isi dua secret berikut di dashboard Render:

- `DJANGO_SUPERUSER_EMAIL`
- `DJANGO_SUPERUSER_PASSWORD`

Superuser dibuat otomatis saat start melalui `python manage.py ensure_superuser`.
Health check tersedia di `/health/`.

## Struktur aplikasi

- `accounts` — user kustom (login email), verifikasi, OTP, perangkat, blokir.
- `catalog` — kategori, area, kata kunci terlarang.
- `tasks` — tugas, visibilitas, moderasi, batas verifikasi.
- `chat` — thread, pesan terenkripsi, log akses.
- `moderation` — laporan, flag, antrean review admin.
- `audit` — audit log append-only.
- `core` — kriptografi, rate limit, template filter, seed command.
