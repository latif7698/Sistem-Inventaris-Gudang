# Migrasi database PostgreSQL

Jalankan semua perintah terhadap database yang sengaja dipilih melalui variabel `DB_*`. Periksa target dan buat backup sebelum mengubah database yang sudah berisi data. Jangan memakai `.env` yang belum dipastikan menunjuk ke database tujuan.

## Database baru yang kosong

Setelah PostgreSQL siap dan image aplikasi dibangun:

```bash
docker compose run --rm app alembic upgrade head
docker compose run --rm app alembic current
docker compose run --rm app alembic check
```

Revisi `0f6c8d9e1a2b` membuat `users`, `inventory`, foreign key dan indeks awal; revisi `f139c2b0ac56` membuat enum `logtype` dan `stock_logs`, lalu mengganti indeks nama inventaris; `4c82b8d93088` menambah `is_deleted`; `ccad41b63c9c` membuat `transactions`; `7b3e1f6c9a42` memeriksa data lama dan memasang CHECK stok serta jumlah log IN/OUT. Baseline memasang ekstensi PostgreSQL `pg_trgm` untuk indeks yang diharapkan revisi lama. Jika role migrasi tidak boleh memasangnya, administrator database perlu menyiapkan ekstensi itu sebelum upgrade. Setelah `current` menunjukkan head dan `check` tidak menemukan perubahan baru, aplikasi dapat dijalankan. API tidak menjalankan `metadata.create_all()` saat startup.

## Database yang sudah ada

Hentikan penulisan aplikasi, buat backup, lalu periksa revisi yang tercatat:

```bash
docker compose run --rm app alembic current
docker compose run --rm app alembic history
```

- Jika `alembic_version` sudah berisi `f139c2b0ac56`, `4c82b8d93088`, `ccad41b63c9c`, atau `7b3e1f6c9a42`, cocokkan tabel, foreign key, indeks, dan kolom dengan revisi itu sebelum menjalankan `alembic upgrade head`. ID dan SQL upgrade revisi lama tetap berlaku; hanya tautan pendahulu revisi pertama yang diarahkan ke baseline baru. Baseline tidak akan dijalankan ulang pada database yang sudah berada di revisi lama. Migrasi `7b3e1f6c9a42` berhenti dan menampilkan jumlah serta contoh ID jika stok negatif/NULL atau log IN/OUT tidak positif; perbaiki data secara eksplisit, lalu ulangi upgrade. Jika skemanya tidak sesuai atau revisinya tidak dikenal, hentikan migrasi dan perbaiki selisih berdasarkan backup serta migrasi yang ditinjau secara terpisah.
- Jika database tidak memiliki `alembic_version` tetapi sudah memiliki skema aplikasi lengkap sebelum CHECK baru, jalankan pemeriksaan read-only `docker compose run --rm app python -m scripts.verify_legacy_schema --pre-constraints`. Jika berhasil, jalankan `docker compose run --rm app alembic stamp ccad41b63c9c`, lalu `docker compose run --rm app alembic upgrade head` agar pemeriksaan data lama dan CHECK baru benar-benar dijalankan.
- Jika database tanpa `alembic_version` sudah memiliki kedua CHECK baru yang tervalidasi, jalankan `docker compose run --rm app python -m scripts.verify_legacy_schema` tanpa opsi. Hanya jika berhasil, jalankan `docker compose run --rm app alembic stamp 7b3e1f6c9a42`. Kedua mode verifier membandingkan tabel, kolom, tipe, foreign key, indeks, default, serta label enum; mode default juga menuntut kedua CHECK tervalidasi. Sesudah `stamp`, jalankan `alembic upgrade head` untuk menambah kolom riwayat tanpa backfill, lalu periksa `alembic current` dan `alembic check`. `stamp` hanya mencatat skema yang telah diverifikasi; tidak menjalankan DDL.
- Jika pemeriksaan gagal atau skema lama hanya sebagian, jangan `stamp` dan jangan memaksa `upgrade head` di atas tabel yang sudah ada. Rekonsiliasi perbedaan secara eksplisit pada salinan database, lalu ulangi verifikasi sebelum mengubah database asli.

Jangan melakukan downgrade pada database berisi data tanpa rencana pemulihan: downgrade menghapus tabel atau kolom yang ditambahkan revisi terkait. Uji downgrade dalam tugas ini hanya dilakukan pada PostgreSQL sementara yang dapat dibuang.

Revisi `b6e18cd19372` memeriksa transaksi sebelum memasang constraint. Item, pengguna, tipe, waktu dan quantity wajib terisi. Tipe yang diterima adalah IN, OUT, CREATE, UPDATE, SOFT_DELETE dan RESTORE. Quantity harus positif. Baris administratif lama dengan quantity nol juga menghentikan upgrade. Pesan memuat jumlah dan contoh ID. Tinjau baris pada salinan database dan sepakati koreksinya sebelum mengulang upgrade. Migrasi tidak melakukan backfill.
