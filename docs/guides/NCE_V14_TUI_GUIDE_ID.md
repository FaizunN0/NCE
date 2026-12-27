# Panduan TUI NCE v1.4

Jalankan dengan `python -B nce.py` atau `python -B -m nce`. Tidak memerlukan PIP. Pilih menu untuk membuat/membuka arsip, melihat objek, verifikasi, ekstraksi, menambahkan/mengganti/menghapus objek, memperbarui metadata, membaca rentang byte, compact, mengubah profil dan diagnostik.

Sebelum menimpa file hasil ekstraksi, TUI meminta konfirmasi. Nama/path dari arsip diperlakukan sebagai input tidak tepercaya dan dibersihkan sebelum menjadi nama lokal. Lakukan verifikasi integritas sebelum memakai data arsip dari sumber tidak tepercaya.

Compiler C11 bersifat opsional. Jika tidak tersedia, gunakan backend Python yang kompatibel untuk operasi yang didukung.
