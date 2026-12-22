# AGENTS.md — Aturan kerja agen

## Cakupan

Aturan kerja untuk proyek Sistem Inventaris Gudang. File ini hanya berisi rules eksekusi, bukan daftar tugas, penjadwal, atau sumber status progres. Pengguna mengirim prompt tugas secara terpisah. Lingkup dan kriteria selesai berasal dari prompt aktif.

## Mengikuti prompt aktif

- Kerjakan hanya tugas pada prompt terbaru pengguna. Nomor tugas bukan perintah untuk menjalankan seluruh tugas sebelumnya.
- Jangan memilih tugas otomatis, memulai ulang dari tugas pertama, atau melanjutkan ke tugas berikutnya tanpa prompt pengguna.
- Jika pengguna sedang menjalankan prompt 04, tetap pada prompt 04 sampai selesai atau sampai pengguna mengubah instruksi. Jangan menganggapnya sudah selesai atau berpindah ke prompt 05.
- Gunakan konteks percakapan dan catatan proyek yang tersedia. Pernyataan progres terbaru pengguna tidak boleh diabaikan hanya karena tracker belum diperbarui.
- Jangan mengulang pekerjaan yang telah selesai. Periksa bagian sebelumnya hanya jika ada bukti masalah yang langsung menghalangi tugas aktif.
- Instruksi terbaru pengguna menentukan scope. Jangan memperluasnya menggunakan daftar temuan laporan atau asumsi pribadi.

## Memulai pekerjaan

1. Baca prompt aktif dan instruksi repositori yang berlaku.
2. Periksa status Git dan sumber terkait secukupnya. Pertahankan perubahan pengguna.
3. Baca catatan progres jika tersedia; jangan membuat ulang atau mereset daftar seluruh tugas.
4. Nyatakan target singkat, lalu implementasikan perubahan yang diminta.

Laporan analisis adalah petunjuk pemeriksaan, bukan bukti bahwa kode saat ini masih bermasalah. Verifikasi temuan pada sumber terkait; jangan mengulang audit seluruh repositori atau bergantung pada nomor baris lama.

## Batas implementasi

- Buat perubahan sekecil mungkin yang menyelesaikan tugas aktif.
- Ikuti struktur, gaya kode, dan versi dependensi proyek. Jangan mengganti framework atau melakukan refactor besar di luar kebutuhan tugas.
- Jangan mencampurkan konteks proyek ini dengan proyek pengguna lainnya.
- Pertahankan kontrak API dan kompatibilitas data sejauh scope mengizinkan. Laporkan perubahan yang memengaruhi klien.
- Ikuti keputusan produk dalam prompt aktif dan keputusan yang sudah disepakati. Jangan menetapkan kebijakan akses, batas input, atau desain bisnis baru melalui file rules ini.
- Jika keputusan penting belum tersedia, kerjakan bagian independen dahulu dan tanyakan hanya keputusan yang benar-benar menghalangi penyelesaian.
- Jangan menimpa perubahan pengguna, melakukan reset/clean, atau menghapus file di luar scope.
- Jangan melakukan push, merge, deployment, perubahan production, atau rotasi secret deployment kecuali pengguna meminta tindakan tersebut secara eksplisit.

## Database dan secret

- Gunakan database dan layanan pengujian yang terisolasi. Jangan menganggap koneksi dari .env sebagai koneksi tes.
- Jangan mencetak atau menyimpan secret, token, password, connection string lengkap, atau data pengguna dalam respons, log, dokumentasi, maupun Git.
- .env.example hanya berisi placeholder.
- Jangan menjalankan operasi destruktif pada database yang belum terbukti khusus pengujian dan dapat dibuang.
- Jangan menulis ulang migrasi yang telah digunakan atau memakai alembic stamp untuk menyembunyikan ketidaksesuaian skema.
- Jika tugas menyentuh transaksi, pastikan kepemilikan commit/rollback jelas dan perilakunya sesuai prompt aktif.

## Pengujian yang relevan

- Jalankan pengujian yang membuktikan kriteria selesai tugas aktif; perluas hanya jika dampak perubahan memerlukannya.
- Tambahkan tes regresi untuk perubahan perilaku yang relevan. Jangan menghapus, melemahkan, atau melewati tes agar terlihat lulus.
- Gunakan PostgreSQL nyata untuk membuktikan migrasi, constraint, transaksi, dan konkurensi PostgreSQL. Hasil SQLite tidak cukup untuk klaim tersebut.
- Tes konkurensi memakai koneksi/session terpisah dan sinkronisasi yang benar-benar membuat operasi bersaing.
- Jangan mengklaim worker Celery nyata berfungsi hanya dari tes eager jika perilaku worker termasuk lingkup tugas.
- Bedakan hasil lokal, hasil CI, dan perilaku deployment. Jangan mengklaim pemeriksaan yang tidak dijalankan.

## Menghindari pengulangan tanpa hasil

- Jika pemeriksaan gagal atau macet, gunakan error/output terakhir untuk menentukan langkah berikutnya.
- Jangan mengulang perintah identik tanpa perubahan atau bukti baru. Batasi proses yang macet dengan timeout yang sesuai.
- Jangan berganti-ganti solusi tanpa memverifikasi penyebab dan hasilnya.
- Setelah pemeriksaan yang relevan lulus dan kriteria selesai terpenuhi, hentikan investigasi serta refactor tambahan.
- Jika terhalang lingkungan, jelaskan blocker secara spesifik, pertahankan hasil kerja yang valid, dan nyatakan verifikasi yang belum dilakukan. Jangan menyebut tugas DONE jika kriteria wajib belum terpenuhi.
- Masalah baru di luar scope cukup dicatat singkat, kecuali perbaikannya diperlukan untuk menyelesaikan tugas aktif.

## Progres dan laporan akhir

- Jika proyek sudah memakai docs/remediation-progress.md, perbarui hanya entri tugas aktif dengan hasil aktual. Pertahankan catatan sebelumnya.
- Jangan menginisialisasi semua tugas menjadi TODO atau mengubah status tugas lain hanya karena buktinya tidak ada dalam konteks sesi saat ini.
- Bedakan status menurut laporan pengguna dengan bukti pemeriksaan yang dijalankan sendiri; jangan mengarang hasil tes.
- Jika tidak ada tracker, ikuti permintaan pencatatan dalam prompt aktif; jangan membuat sistem dokumentasi baru yang tidak diperlukan.
- Akhiri dengan laporan singkat: status tugas aktif, perubahan utama/file terkait, pemeriksaan dan hasil aktual, serta blocker/keterbatasan jika ada.
- Setelah laporan, berhenti dan tunggu prompt tugas berikutnya. Jangan membuat prompt lanjutan atau mengeksekusi tugas berikutnya secara otomatis.
