# NCE Workspace — Kontainer Arsip Native NCE

**Status:** prototipe eksperimental v0 tersedia di `nce/experiments/workspace_v0.py`. Prototipe memakai `NCEWriter`/`NCEReader` dan kontainer NCE yang sudah ada, dengan satu manifest khusus untuk struktur file/folder. Belum terintegrasi CLI/TUI atau public API `nce`, belum stabil sebagai format rilis, dan belum menyimpan semua metadata sistem file.

## 1. Definisi produk

NCE Workspace adalah arsip native NCE. Dari sisi penggunaan, ia memenuhi alur seperti ZIP: pengguna memilih satu file atau root folder, mengemasnya menjadi satu file arsip, melihat daftar isi, memverifikasi, mengekstrak satu file, atau memulihkan seluruh pohon direktori.

Perbedaannya, kontainer biner dan payload adalah milik NCE. Software yang hanya memahami ZIP tidak otomatis dapat membaca NCE Workspace. Aplikasi harus memakai engine NCE dan reader Workspace yang memahami manifestnya.

Workspace bukan IDE atau ruang kerja coding. Workspace berarti satu file kontainer yang dapat mewakili sebuah file sumber atau satu pohon folder.

## 2. Engine sebagai decoder/runtime

Kontainer NCE menyimpan byte dan metadata; engine NCE memahami header/index/chunk dan codec. Workspace menambahkan satu lapisan interpretasi struktur folder di atas object API NCE.

File arsip tidak berjalan sendiri. Ia membutuhkan engine NCE yang kompatibel, sama seperti format data khusus membutuhkan aplikasi atau library pembacanya. Aplikasi lain dapat menggunakan engine resmi sebagai dependency.

**Catatan keamanan:** format proprietary dan kebutuhan engine menciptakan kompatibilitas khusus, bukan kerahasiaan kriptografis. Jika format atau source engine tersedia, pihak lain secara teori dapat mempelajari dan membuat reader alternatif. Jangan memakai ketidakumuman format sebagai pengganti enkripsi. Bila kerahasiaan dibutuhkan, rancang enkripsi authenticated terpisah dengan kunci pengguna.

## 3. Model data Workspace v0

NCE sudah memiliki kontainer biner, index chunk, payload, dan object API. Workspace v0 tidak membuat header/chunk format kedua. Ia menyimpan satu objek manifest khusus di dalam arsip NCE:

- **Manifest object:** object ID tetap berupa UUID 32-hex sesuai kontrak NCE; nama logis `NCE_WORKSPACE_MANIFEST_V0`.
- **Root descriptor:** jenis root (`file` atau `directory`) dan nama root.
- **Directory entries:** relative path folder, termasuk folder kosong.
- **File entries:** relative path, object ID NCE, ukuran asli, dan SHA-256.
- **File objects:** setiap file sumber disimpan sebagai objek NCE melalui `NCEWriter.add_file()`; metadata object menyimpan versi Workspace dan relative path.
- **Manifest JSON:** ditulis sebagai objek NCE melalui `NCEWriter.add_bytes()`, dengan batas ukuran 16 MiB dan batas jumlah entri.

NCEReader biasa dapat membaca objek arsip. `WorkspaceReader` menafsirkan manifest tersebut sebagai pohon direktori. Software ZIP biasa tidak memahami kontainer atau manifest NCE.

**Batas v0:** hanya regular file dan directory; symlink dan entry non-regular ditolak. Permission, timestamp, hardlink, sparse files, extended attributes, alternate streams, dan metadata platform khusus belum dipertahankan.

## 4. Alur pack prototipe

1. Validasi input root dan tolak symlink/non-regular entry.
2. Telusuri folder secara deterministik; simpan relative path POSIX yang dinormalisasi.
3. Hash setiap file secara streaming.
4. Tambahkan tiap file sebagai objek NCE melalui `NCEWriter.add_file()`.
5. Buat manifest yang menghubungkan relative path ke object ID, ukuran, dan SHA-256.
6. Simpan manifest sebagai objek NCE khusus.
7. Finalisasi arsip sementara, buka kembali, lalu jalankan verifikasi NCE dan validasi hash setiap file.
8. Publikasikan arsip yang sudah lolos verifikasi tanpa overwrite diam-diam.

NCEWriter tetap bertanggung jawab atas chunking, kompresi, deduplikasi, dan penyimpanan objek. Drawing/Delta/Context belum dipaksakan masuk ke writer. Transform baru hanya boleh masuk setelah format descriptor dan decoder-nya stabil serta terbukti mengurangi biaya lengkap.

## 5. Alur list, verify, extract, unpack

API eksperimen yang sudah tersedia:

- `WorkspaceReader.list_entries()`: baca entri file dan direktori dari manifest tanpa mengekstrak payload.
- `WorkspaceReader.verify()`: jalankan verifikasi NCE, lalu hash ulang file dengan `read_range()` per blok.
- `WorkspaceReader.extract_file(path, destination)`: ekstrak satu file ke lokasi sementara; validasi ukuran dan SHA-256 sebelum penempatan akhir.
- `WorkspaceReader.unpack(destination)`: bangun kembali root file/folder termasuk folder kosong.

API tersebut berada di modul eksperimen, belum terhubung ke CLI/TUI utama atau public API `nce`. CLI mandiri eksperimental tersedia melalui `python -m nce.experiments.workspace_cli_v0` dengan subperintah pack/list/verify/unpack/extract. File di-hash dan diekstrak secara streaming; manifest dibaca sebagai satu objek dengan batas ukuran.

## 6. Skala besar dan resource

Target puluhan GB harus dicapai lewat streaming, bukan dengan memuat keseluruhan arsip ke RAM:

- NCEWriter membaca setiap file sebagai chunk;
- hashing dan verifikasi menggunakan blok terbatas;
- manifest memiliki batas ukuran dan jumlah entri;
- jumlah worker dan ukuran chunk dibatasi;
- ekstraksi menulis file sementara sebelum verifikasi dan rename.

Ukuran chunk memengaruhi rasio, RAM, waktu, indeks, dan random access. Nilai final harus berasal dari benchmark lebih banyak ukuran file dan chunk. Prototipe v0 belum membuktikan performa pada direktori puluhan GB; pengujian itu masih menjadi gerbang berikutnya.

## 7. Keamanan pack dan unpack

Implementasi menolak path absolut, drive prefix, komponen '..', backslash ambigu, nama duplikat setelah normalisasi, object ID yang tidak sesuai kontrak UUID NCE, symlink, dan file non-regular.

Unpack tidak boleh mengikuti symlink dari arsip keluar dari root tujuan. Overwrite harus eksplisit. File diekstrak ke lokasi sementara, lalu ukuran dan SHA-256 diperiksa sebelum penempatan. Pengujian terhadap arsip korup, crash, disk penuh, race filesystem, dan semua kasus path berbahaya perlu diperluas sebelum rilis.

## 8. API / CLI yang dituju

Bentuk perintah konseptual; belum dihubungkan ke CLI:

    nce pack ./folder-sumber -o arsip.nce
    nce pack ./dokumen.txt -o dokumen.nce
    nce list arsip.nce
    nce verify arsip.nce
    nce unpack arsip.nce -o ./hasil
    nce extract arsip.nce path/di/dalam/file.txt -o ./tujuan

Library NCE nantinya menyediakan API ekuivalen agar TUI/GUI dan aplikasi lain menggunakan engine yang sama.

## 9. Tahapan rilis

1. Matangkan codec teks, selector, dan pengujian korpus yang lebih representatif.
2. Uji Workspace v0 pada single file, folder, file kosong, Unicode, folder kosong, dan binary.
3. Perkuat validasi manifest, batas resource, serta uji arsip rusak dan path berbahaya.
4. Ukur RSS/waktu pada pohon direktori besar dan uji proses terhenti/disk penuh.
5. Integrasikan list/verify/unpack/extract ke CLI setelah API stabil.
6. Pertimbangkan metadata filesystem tambahan dan deduplikasi lintas-file.
7. Setelah teks serta pemulihan direktori stabil, evaluasi multimodal sebagai payload baru tanpa merusak kompatibilitas teks.

**Multimodal belum menjadi target implementasi.** Prioritas sekarang adalah arsip teks/direktori lossless yang dapat diverifikasi dan memulihkan byte serta struktur sumber.
