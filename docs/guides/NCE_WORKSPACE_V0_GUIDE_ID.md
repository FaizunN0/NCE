# Panduan NCE Workspace v0 (eksperimental)

Workspace v0 mengemas satu file atau satu direktori menjadi arsip native NCE. Ini bukan file ZIP. Gunakan engine NCE dan reader Workspace untuk melihat atau memulihkan isi arsip.

**Status:** eksperimen. Format manifest dan CLI belum menjadi kontrak rilis stabil.

## Menjalankan

Semua perintah berikut memakai Python standard library dan engine NCE dari repository:

    python -m nce.experiments.workspace_cli_v0 --help

### Pack satu folder

    python -m nce.experiments.workspace_cli_v0 pack ./folder-sumber -o ./arsip.nce

### Pack satu file

    python -m nce.experiments.workspace_cli_v0 pack ./catatan.txt -o ./catatan.nce

### Melihat isi arsip

    python -m nce.experiments.workspace_cli_v0 list ./arsip.nce

Perintah list membaca manifest Workspace dan tidak mengekstrak seluruh file.

### Memverifikasi

    python -m nce.experiments.workspace_cli_v0 verify ./arsip.nce

Verify memeriksa struktur arsip melalui NCE engine lalu menghitung ulang SHA-256 setiap file melalui pembacaan terbatas.

### Memulihkan seluruh folder

    python -m nce.experiments.workspace_cli_v0 unpack ./arsip.nce -o ./hasil

Untuk file root tunggal, perintah ini mengembalikan file ke folder output dengan nama aslinya.

### Mengekstrak satu file

    python -m nce.experiments.workspace_cli_v0 extract ./arsip.nce docs/catatan.txt -o ./catatan.txt

### Opsi penting

- `--chunk-size`: 4 KiB hingga 4 MiB; default 64 KiB.
- `--workers`: 1 hingga 32; default 1.
- `--codec-backend`: `auto`, `native`, atau `python`.
- `--overwrite`: mengizinkan penggantian output file. Pada directory unpack ke folder yang sudah ada, mode overwrite melakukan merge dan tidak menghapus file ekstra yang sudah ada. Merge overwrite belum transaksional; tanpa overwrite, folder dipulihkan di staging lalu dipublikasikan setelah verifikasi selesai.

## Batas Workspace v0

- Mendukung regular file dan direktori, termasuk direktori kosong.
- Menolak symlink dan tipe filesystem khusus.
- Mempertahankan byte file secara lossless, tetapi belum mempertahankan permission, timestamp, hardlink, sparse extents, dan extended attributes.
- Manifest dibatasi 16 MiB dan 1.000.000 entri.
- Belum terintegrasi ke CLI utama/TUI dan public API NCE.
- Belum diuji pada direktori puluhan GB, crash di tengah penulisan, atau kegagalan disk penuh.
- Belum ada enkripsi. Kebutuhan engine NCE adalah batas kompatibilitas, bukan perlindungan kerahasiaan.

Gunakan arsip eksperimen ini untuk uji dan evaluasi. Jangan anggap manifest v0 sebagai format arsip rilis yang sudah dibekukan.
