# TaskHub

Website tugas berbasis Django: user bisa membuat tugas dengan reward rupiah,
user lain bisa mengerjakannya, dan keduanya bisa bernegosiasi lewat chat.
Tersedia juga pencarian tugas dan akun, serta profil publik berisi tugas terbuka.

## Menjalankan di komputer sendiri

```powershell
.\env\Scripts\Activate.ps1
python manage.py migrate
python manage.py runserver
```

Buka `http://127.0.0.1:8000`.

## Mengakses dari semua perangkat (HP/tablet/PC lain)

1. Jalankan server agar mendengarkan semua network interface:

   ```powershell
   .\env\Scripts\python.exe manage.py runserver 0.0.0.0:8000
   ```

2. Cari IP komputer di jaringan yang sama:

   ```powershell
   ipconfig
   ```

   Contoh IPv4: `192.168.1.10`.

3. Buka `http://192.168.1.10:8000` dari perangkat lain.

4. Jika belum bisa dibuka, izinkan Python/port 8000 di Windows Firewall:

   ```powershell
   New-NetFirewallRule -DisplayName "TaskHub Dev 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow
   ```

Catatan:
- `DJANGO_ALLOWED_HOSTS=*` di `.env` membuat Django menerima semua host saat development.
- Perangkat harus berada di jaringan/WiFi yang sama. Jaringan publik (kafe/kantor)
  biasanya memblokir akses antar perangkat.

## Mengakses dari internet (publik)

Ada dua cara umum:

### 1. Tunnel untuk testing cepat

Gunakan [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
atau [ngrok](https://ngrok.com/), arahkan ke port 8000. Contoh:

```powershell
cloudflared tunnel --url http://localhost:8000
# atau
ngrok http 8000
```

Jika memakai HTTPS, tambahkan origin tunnel ke `.env`:

```env
DJANGO_CSRF_TRUSTED_ORIGINS=https://alamat-tunnel-kamu.example.com
```

### 2. Deploy ke server/VPS

Project ini sudah siap produksi dengan Gunicorn + WhiteNoise:

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn taskhub.wsgi:application --bind 0.0.0.0:8000 --workers 3
```

Lalu pasang reverse proxy Nginx/Caddy dengan HTTPS di depannya.

> Gunicorn tidak didukung di Windows. Untuk simulasi produksi di Windows,
> gunakan Docker, atau deploy ke server Linux.

Environment variable yang wajib diisi di server:

| Variable | Contoh | Keterangan |
| --- | --- | --- |
| `DJANGO_DEBUG` | `False` | Matikan debug di produksi |
| `DJANGO_SECRET_KEY` | string acak panjang | Wajib, jangan dibagikan |
| `DJANGO_ALLOWED_HOSTS` | `taskhub.example.com` | Domain yang boleh mengakses |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://taskhub.example.com` | Wajib jika HTTPS |

Aktifkan juga setelah HTTPS berjalan:

```env
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SESSION_COOKIE_SECURE=True
DJANGO_CSRF_COOKIE_SECURE=True
DJANGO_SECURE_HSTS_SECONDS=31536000
```

Platform yang mendukung `Procfile` (Render, Railway, Heroku) bisa langsung
menggunakan file tersebut. Jangan lupa mengatur environment variable di dashboard
platform.

## Deploy ke Render (langkah cepat)

Klik tombol ini untuk deploy langsung (login GitHub dulu):

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kautsarrm/taskhub)

Repositori ini sudah menyertakan `render.yaml`, jadi database PostgreSQL dan web
service bisa dibuat otomatis lewat Blueprint.

1. Push kode terbaru ke GitHub (`kautsarrm/taskhub`).
2. Buka [Render Dashboard](https://dashboard.render.com/) lalu **New → Blueprint**.
3. Hubungkan repository `kautsarrm/taskhub` dan klik **Apply**.
4. Render akan membuat:
   - Web service `taskhub`
   - Database PostgreSQL `taskhub-db`
   - Environment variable produksi secara otomatis
5. Setelah selesai, buka URL `https://taskhub-xxxx.onrender.com`.
6. Saat membuat Blueprint, Render akan meminta nilai untuk
   **`DJANGO_SUPERUSER_EMAIL`** dan **`DJANGO_SUPERUSER_PASSWORD`**.
   Akun admin `admin` dibuat otomatis saat deploy pertama.
   (Bisa juga diisi/diubah nanti di tab **Environment** lalu redeploy.)

Catatan Render free tier:
- Web service tidur setelah 15 menit tanpa aktivitas. Kunjungan pertama
  butuh sekitar 1 menit untuk bangun. UptimeRobot bisa dipakai agar tetap
  aktif, tetapi tetap ada batas jam gratis per bulan.
- Free web service **tidak punya akses Shell**, karena itu admin dibuat lewat
  `ensure_superuser` (environment variable), bukan `createsuperuser`.
- Free PostgreSQL **kedaluwarsa 30 hari setelah dibuat** (ada masa tenggang
  14 hari untuk upgrade). Untuk pemakaian jangka panjang, upgrade database ke
  paket berbayar atau pindahkan ke PostgreSQL lain.
- Hanya boleh ada satu database PostgreSQL free per workspace.
- Database free cocok untuk demo/pengembangan, bukan untuk produksi serius.
- Jika memakai custom domain, tambahkan domain tersebut ke
  `DJANGO_ALLOWED_HOSTS` dan `DJANGO_CSRF_TRUSTED_ORIGINS` di dashboard Render.
- Data production dimulai dari database kosong; database lokal SQLite tidak
  ikut ter-deploy.
- Selama `DJANGO_SUPERUSER_PASSWORD` masih diisi, password akun admin akan
  di-reset ke nilai itu setiap service restart. Setelah yakin, hapus variabel
  tersebut jika tidak ingin reset otomatis.

### Monitoring

Tersedia endpoint ringan untuk uptime check/monitoring:

```
GET /health  ->  {"status": "ok"}
```

Gunakan URL tersebut di layanan monitoring (UptimeRobot, BetterStack, dsb.).

### Deploy dengan Docker

```bash
docker build -t taskhub .
docker run -p 8000:8000 --env-file .env taskhub
```

Untuk data permanen, gunakan PostgreSQL (bukan SQLite di dalam container).

## Database

Default development memakai SQLite (`db.sqlite3`). Untuk produksi, gunakan
PostgreSQL dengan mengisi environment variable berikut:

```env
DB_ENGINE=django.db.backends.postgresql
DB_NAME=taskhub
DB_USER=taskhub
DB_PASSWORD=rahasia
DB_HOST=127.0.0.1
DB_PORT=5432
```

`psycopg2-binary` sudah ada di `requirements.txt`.

## Alur pengembangan

Struktur project:

```
taskhub/            # konfigurasi Django (settings, urls)
tasks/              # fitur tugas, saldo rupiah, chat
templates/          # template halaman
static/css/         # styling
```

Perintah yang sering dipakai:

```powershell
# membuat migration setelah mengubah model
.\env\Scripts\python.exe manage.py makemigrations

# menerapkan migration
.\env\Scripts\python.exe manage.py migrate

# menjalankan semua test
.\env\Scripts\python.exe manage.py test tasks

# membuat akun admin
.\env\Scripts\python.exe manage.py createsuperuser
```

Menambah fitur baru:
1. Tambahkan model di `tasks/models.py`.
2. Jalankan `makemigrations` lalu `migrate`.
3. Tambahkan form di `tasks/forms.py`, view di `tasks/views.py`, dan URL di `tasks/urls.py`.
4. Buat template di `templates/tasks/` dan tambahkan test di `tasks/tests.py`.

> Setelah menambah file baru di `tasks/templatetags/`, restart `runserver`
> supaya Django mendaftarkan tag library barunya.

## Keamanan sebelum publik

- Jangan pernah meng-commit `.env` atau `db.sqlite3`.
- Ganti `DJANGO_SECRET_KEY` dengan nilai acak baru untuk server.
- Set `DJANGO_DEBUG=False` di produksi.
- Gunakan HTTPS (SSL) di depan aplikasi.
- Backup database secara rutin.
- Ganti database production ke PostgreSQL jika pengguna sudah banyak.
