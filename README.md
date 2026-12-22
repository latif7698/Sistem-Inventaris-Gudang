# Sistem Inventaris Gudang API

API FastAPI untuk autentikasi, inventaris, pergerakan stok, laporan, dan unggah gambar. PostgreSQL menyimpan data; Redis dipakai untuk cache dan antrean Celery.

## Struktur kode

```text
app/
  main.py                 # aplikasi dan pendaftaran router
  api/                    # endpoint HTTP: auth, inventory, stock, images, reports, transactions
  core/config.py          # konfigurasi database, Redis, dan rahasia JWT
  core/security.py        # autentikasi JWT
  db/session.py           # koneksi dan sesi SQLAlchemy
  db/models.py            # model database
  schemas.py              # kontrak request/response
  services/inventory_support.py  # cache, rate limit, dan pencatatan transaksi
  tasks/worker.py         # aplikasi dan tugas Celery
alembic/                  # migrasi database
scripts/                  # seed dan utilitas database
tests/                   # tes API (lihat folder tests/)
```

Pemisahan modul memudahkan perubahan pada stok, gambar, dan laporan tanpa membuka satu router besar.

Inventaris, statistik, ekspor CSV, transaksi, log stok, dan gambar hanya dapat diakses oleh pemilik item. `GET /inventory/{id}` menyediakan detail item; item yang tidak ada atau milik pengguna lain menghasilkan 404. URL gambar `/static/images/{filename}` memerlukan token Bearer pemilik, termasuk untuk gambar yang sudah diunggah sebelumnya.

## Menjalankan lokal dengan Docker

Gunakan Docker dengan Compose v2 atau lebih baru yang mendukung `up --wait`. Dari root proyek baru, buat konfigurasi lokal berikut. Isi `DB_PASS` dan `SECRET_KEY` dengan dua nilai acak berbeda di `.env`, simpan file tersebut secara privat. Port host 5433 dan 6380 harus tersedia. API memakai 8000 secara default; jika sudah digunakan, set `API_HOST_PORT` di `.env`.

```bash
cp .env.example .env
# Isi DB_PASS dan SECRET_KEY sebelum melanjutkan.
docker compose up -d --wait db redis_server
docker compose build app
docker compose run --rm app alembic upgrade head
docker compose run --rm app alembic check
docker compose up -d app celery_worker
```

Buka `http://127.0.0.1:8000/docs` (sesuaikan port jika diubah). Langkah migrasi di atas untuk database baru yang kosong. Untuk database yang sudah berisi data, ikuti [panduan migrasi](docs/database-migrations.md) sebelum upgrade. Worker memproses simulasi notifikasi pembuatan barang. Untuk menjadwalkan pemeriksaan stok berkala, jalankan juga `docker compose up -d celery_beat`. Riwayat stok ditulis sinkron oleh API.

`nginx` dan `watchtower` berada di profil `production`; Quick Start lokal tidak memerlukan sertifikat TLS atau socket Docker untuk keduanya.

Kontrak database aplikasi adalah `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASS`, dan `DB_NAME`. Compose memakai `DB_USER`, `DB_PASS`, dan `DB_NAME` yang sama untuk PostgreSQL. `DATABASE_URL` tidak lagi didukung agar tidak ada sumber konfigurasi kedua yang dapat bertentangan; hapus variabel lama itu dari lingkungan sebelum menjalankan aplikasi. API, Celery worker, dan Celery Beat memakai `REDIS_URL` yang sama untuk Redis; Celery memakainya sebagai broker dan backend hasil.

Alembic membuat seluruh tabel aplikasi; startup API tidak membuat atau mengubah skema. Jalankan migrasi sebelum menerima request API.

Seed data contoh (memerlukan pengguna dengan ID 1): `docker compose exec app python -m scripts.seed`.

## Menjalankan API dari host

```bash
python -m venv venv
venv/bin/pip install -r requirements-dev.txt
docker compose up -d --wait db redis_server
DB_HOST=127.0.0.1 DB_PORT=5433 venv/bin/alembic upgrade head
DB_HOST=127.0.0.1 DB_PORT=5433 REDIS_URL=redis://127.0.0.1:6380/0 venv/bin/python -m uvicorn app.main:app --reload --no-proxy-headers
venv/bin/python -m pytest -q
DB_HOST=127.0.0.1 DB_PORT=5433 REDIS_URL=redis://127.0.0.1:6380/0 venv/bin/python -m celery -A app.tasks.worker:celery_app worker --loglevel=info
```

`requirements.txt` berisi dependensi aplikasi dan skrip seed; `requirements-dev.txt` menambah pytest dan HTTPX. Jalankan server dan worker di terminal terpisah. Untuk uji beban pada API terisolasi yang sudah berjalan, dari root proyek:

```bash
venv/bin/pip install -r requirements-load.txt
venv/bin/locust -f locustfile.py --host http://127.0.0.1:8000
```


Perintah lokal di atas membaca `DB_USER`, `DB_PASS`, `DB_NAME`, dan `SECRET_KEY` dari `.env`, lalu mengganti hostname dan port container dengan alamat host. Jalankan perintah dari root proyek.

## Rotasi `SECRET_KEY`

Jika fallback lama pernah digunakan, anggap semua JWT yang ditandatangani dengannya tidak tepercaya. Buat secret acak baru melalui secret manager, pasang sebagai `SECRET_KEY` yang sama pada semua instance API, lalu mulai ulang instance tersebut. JWT lama akan gagal diverifikasi; minta semua pengguna masuk kembali. Pastikan nilai fallback dan placeholder tidak tersisa di konfigurasi deployment. Prosedur ini hanya panduan; tidak ada rotasi deployment yang dilakukan oleh perubahan kode ini.

## Pengujian dan CI

Workflow GitHub Actions untuk pull request ke `main` dan push pada `main` menjalankan pytest, migrasi, tes PostgreSQL 16, dan limiter dengan Redis sementara. CI juga membangun image lokal, menjalankan Quick Start pada PostgreSQL kosong, memeriksa alur API, dan mengambil hasil tugas dari worker Celery melalui Redis. Workflow berhenti setelah pengujian dan build.

Perintah berikut memerlukan Linux dengan `postgresql-16`, `pg_virtualenv`, `pg_trgm`, `redis-server`, dan venv pengembangan. Setiap uji integrasi memakai layanan sementara.

```bash
venv/bin/python -m pytest -q
pg_virtualenv -t -v 16 bash tests/stock_constraints_postgres.sh
pg_virtualenv -t -v 16 venv/bin/python -m tests.atomic_inventory_postgres
pg_virtualenv -t -v 16 venv/bin/python -m tests.concurrent_stock_postgres
venv/bin/python -m tests.auth_limit_redis
```

Pada checkout pengujian bersih dengan Docker dan port Quick Start tersedia, `bash tests/quick_start_ci.sh` membuat proyek Compose sementara dan membersihkan volumenya setelah selesai. Pemeriksaan meliputi register, login, create, IN, OUT, riwayat, CSV, unggah dan baca gambar, serta eksekusi tugas notifikasi simulasi dan pemeriksaan stok oleh worker nyata. Hasil lokal dan status verifikasi jarak jauh tercatat di [progres perbaikan](docs/remediation-progress.md).

## Riwayat stok

`transactions` adalah sumber riwayat untuk `/transactions/`, `/transactions/item/{id}` dan `/inventory/{id}/logs`. Ketiganya mengembalikan skema transaksi. Untuk catatan baru, `delta = stock_after - stock_before`. Untuk IN/OUT, `quantity = abs(delta)`. Untuk aksi administratif, `quantity = 1` menghitung satu barang yang diproses. Stok awal dihitung dari nol. Kenaikan menghasilkan IN dan penurunan menghasilkan OUT. CREATE untuk stok awal nol, UPDATE metadata, SOFT_DELETE dan RESTORE memiliki delta nol. Satu permintaan yang mengubah metadata sekaligus stok menghasilkan dua catatan.

Dashboard menjumlahkan delta positif sebagai `total_in` dan besar delta negatif sebagai `total_out` untuk pemilik, termasuk riwayat barang yang dinonaktifkan. Transaksi sebelum migrasi mempertahankan label dan quantity asli. Ketiga kolom baru bernilai null untuk baris itu karena label IN/OUT lama juga dipakai untuk tindakan administratif. Total hanya mencakup mutasi dengan delta yang diketahui.

Klien yang memakai bentuk respons lama dari `/inventory/{id}/logs` dapat membaca arsip `stock_logs` di `/inventory/{id}/legacy-logs`. Arsip dapat tumpang tindih dengan transaksi lama dan tidak ikut dijumlahkan.

### Penulisan stok bersamaan

Pada PostgreSQL, PATCH stok, PUT stok, dan PUT barang mengunci baris barang dengan `SELECT ... FOR UPDATE` sebelum membaca saldo. Operasi administratif yang mencatat saldo memakai kunci yang sama. Kunci dilepas saat transaksi selesai. PATCH menghitung saldo dan memeriksa kecukupan stok setelah mendapat kunci. PUT menetapkan nilai absolut dengan aturan *last-write-wins*: PUT yang mendapat kunci terakhir dan berhasil commit menentukan saldo akhir. Urutan kedatangan HTTP tidak menentukan pemenang. Endpoint riwayat transaksi mengurutkan ID menurun sehingga audit per barang mengikuti urutan penulisan, termasuk ketika transaksi yang lebih awal mulai justru mendapat kunci belakangan.

### Gambar inventaris

`POST /inventory/{id}/image` menerima satu file multipart JPEG, PNG, atau WebP hingga 5 MiB (5.242.880 byte). Server mendekode dan mengenkode ulang gambar ke format asal, lalu menerbitkan file dengan rename atomik. Batas per sisi adalah 8.192 piksel dan totalnya 16 juta piksel, dijumlahkan untuk semua frame gambar animasi. Respons mengembalikan URL privat yang membutuhkan token pemilik saat dibaca.

Compose menyimpan gambar pada volume `inventory_images` di `/app/static/images`. Sebelum mengganti container lama yang masih menyimpan unggahan di filesystem container, salin direktori tersebut dan pulihkan isinya ke volume dengan nama file yang sama. Pertahankan volume saat membuat ulang container; `docker compose down -v` menghapus volume proyek.

### Registrasi dan batas percobaan autentikasi

Registrasi memerlukan password minimal 8 karakter. Login tetap memverifikasi hash yang tersimpan, termasuk untuk akun lama dengan password pendek.

Setelah validasi bentuk permintaan, login dan registrasi masing-masing memiliki dua kuota independen: per IP (`AUTH_IP_LIMIT`, default 60) dan per nama akun (`AUTH_ACCOUNT_LIMIT`, default 10). `AUTH_WINDOW_SECONDS` menentukan durasi jendela sejak percobaan pertama untuk setiap penghitung (default 60 detik). Ketiga nilai harus berupa bilangan bulat positif. Percobaan berhasil maupun gagal menggunakan kuota. Jika salah satu kuota habis, kedua endpoint mengembalikan 429 dengan `Retry-After` dalam detik. Permintaan yang diblokir tidak memperpanjang jendela. Jika Redis tidak dapat memutuskan, kedua endpoint berhenti sebelum mengakses akun dan mengembalikan 503.

Limiter memakai IP klien dari server ASGI. Compose mengabaikan header proxy secara default. Di belakang Nginx, tetapkan `FORWARDED_ALLOW_IPS` ke alamat peer Nginx yang tepercaya agar setiap klien mendapat kuota IP sendiri. Hindari wildcard. Nginx mengganti X-Forwarded-For dengan alamat koneksi yang diterimanya. Untuk kuota akun, username dinormalisasi dengan Unicode NFKC, trim, dan casefold; pencarian akun saat login tetap mengikuti nama asli. Redis menyimpan pengenal HMAC untuk IP dan akun. Limiter tidak mencatat input autentikasi.

### Input daftar dan ekspor CSV

Database menetapkan ID barang baru. Field tambahan seperti `id` pada body create diabaikan. Daftar inventaris menerima `sort_by` berupa `id`, `name`, `price`, atau `stock` dan `order` berupa `asc` atau `desc` (huruf besar juga diterima). Daftar inventaris dan riwayat mendukung `skip >= 0` dan `limit` dari 1 hingga 100. Default limit adalah 10 untuk inventaris dan 50 untuk riwayat. Nilai parameter yang tidak valid menghasilkan HTTP 422.

CSV hanya berisi barang aktif milik pengguna. Sel teks dengan awalan formula atau karakter kontrol diberi apostrof saat ekspor. Koma, kutip, serta baris baru di dalam teks tetap mengikuti aturan CSV. Nilai asli di database tidak berubah.
