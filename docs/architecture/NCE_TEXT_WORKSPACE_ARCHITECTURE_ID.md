# NCE Text Workspace — Arsitektur Arsip Direktori lossless

**Status:** rancangan arsitektur; belum menjadi implementasi writer/reader. Fokus tahap awal adalah file teks dan direktori. Tidak menggunakan ZIP sebagai kontainer di dalam NCE.

## 1. Tujuan

NCE nantinya harus menerima satu file atau satu root directory, menyimpan susunan folder dan file, lalu memulihkan pohon direktori dan konten file secara tepat. Ini adalah kemampuan arsip/workspace seperti ZIP dari sisi penggunaan, tetapi dengan format indeks dan payload NCE sendiri.

Workspace bukan alasan untuk menahan seluruh isi file di RAM. Targetnya pemrosesan streaming sehingga ukuran arsip puluhan GB tidak berarti kebutuhan RAM puluhan GB.

## 2. Model data

Arsip memiliki manifest dan tabel chunk:

- **Archive header:** magic, versi format, fitur, ukuran manifest, offset/index, dan checksum header.
- **Root entry:** nama root dan metadata direktori.
- **Entry manifest:** relative path, tipe entry, ukuran asli 64-bit, timestamp yang didukung, mode/atribut yang aman, dan daftar ID chunk berurutan.
- **Chunk table:** content hash SHA-256, ukuran asli, ukuran payload, codec/transform ID, offset payload, checksum, dan flags.
- **Payload area:** RAW atau pipeline NCE yang dipilih; Drawing hanya boleh menjadi jalur kandidat setelah lolos pengukuran dan versi decoder tersedia.
- **Footer/index:** lokasi manifest atau tabel chunk agar listing dan validasi dapat dilakukan tanpa membaca seluruh payload.

Manifest harus deterministik agar file yang sama dengan input dan konfigurasi sama bisa menghasilkan metadata yang stabil.

## 3. Alur pack

1. Buka root directory dan telusuri secara deterministik.
2. Normalisasi relative path; jangan menyimpan path absolut.
3. Baca file secara streaming dalam chunk.
4. Hash chunk; identifikasi chunk identik untuk deduplikasi.
5. Uji kandidat RAW/NCE/Drawing-Hybrid berdasarkan ukuran lengkap dan anggaran CPU/RAM.
6. Simpan chunk baru sekali; entry file hanya menyimpan urutan referensi chunk.
7. Tulis manifest, indeks, dan checksum.
8. Validasi arsip hasil tulis sebelum menyatakan pack sukses.

Untuk tahap pertama gunakan chunk fixed-size agar mudah diuji dan random-access. Content-defined chunking bisa menjadi eksperimen lanjutan karena lebih baik untuk deduplikasi ketika file bergeser sedikit, tetapi boundary algorithm dan metadata harus diuji ketat.

## 4. Alur list, verify, unpack

- **list:** tampilkan root, path, ukuran, tipe, dan metadata ringkas tanpa mengekstrak payload.
- **verify:** validasi header, manifest, referensi chunk, hash/checksum, serta decode sampel atau seluruh konten sesuai mode.
- **unpack:** tulis ke root tujuan dengan streaming; rekonstruksi chunk menurut urutan entry; verifikasi ukuran dan SHA-256 file setelah selesai.
- **read:** di tahap lanjut, baca rentang byte dengan indeks chunk tanpa ekstraksi seluruh file.

Ekstraksi harus aman: tolak path absolut, komponen '..', drive prefix yang tidak sesuai, nama duplikat setelah normalisasi, dan entry yang keluar dari root tujuan. Jangan mengikuti symlink arsip sebagai direktori tujuan. Jangan menimpa file secara diam-diam; sediakan kebijakan overwrite eksplisit. Tulis ke file sementara, fsync bila diminta, lalu rename atomik.

## 5. Deduplikasi dan komputasi

Hash SHA-256 digunakan untuk mengidentifikasi chunk identik, tetapi hash saja bukan bukti bahwa dua byte stream sama: verifikasi ukuran dan konten ketika diperlukan. Deduplikasi hanya menghilangkan salinan yang identik, bukan informasi.

Untuk teks, pipeline dapat mencoba beberapa transformasi reversibel (dictionary, grammar, modular finite differences, context model) dan codec NCE. Selector menghitung biaya total termasuk descriptor dan metadata. Chunk yang tidak mendapat manfaat memakai RAW atau codec biasa. Semua transformasi harus memiliki ID eksplisit dan decoder kompatibel sebelum dipakai di arsip.

Untuk mengendalikan biaya:
- Batasi jumlah kandidat dan kedalaman grammar.
- Tetapkan batas RAM per worker dan jumlah worker.
- Streaming satu atau beberapa chunk, bukan memuat seluruh file.
- Pisahkan mode cepat dan mode maksimal; keduanya lossless, tetapi punya anggaran komputasi berbeda.
- Rekam waktu pack/unpack, peak RSS, ukuran payload, metadata, dan hash hasil.

## 6. Kompatibilitas dan pemulihan

Setiap versi format perlu magic/version/flags yang eksplisit. Reader harus menolak fitur yang tidak dikenali, bukan menebak. Codec baru hanya diaktifkan setelah writer dan reader tersedia, dengan tes arsip lama yang membuktikan kompatibilitas.

Metadata sistem file yang platform-specific harus dipetakan dengan aturan jelas. Tahap awal cukup regular files dan directories; symlink, hardlink, sparse file, permission khusus, alternate streams, dan extended attributes dapat ditambahkan kemudian dengan kebijakan keamanan yang eksplisit.

## 7. Roadmap

1. Matangkan kompresi teks per chunk dan bukti round-trip.
2. Tambahkan file tunggal streaming dengan manifest sederhana.
3. Tambahkan root directory, path traversal protection, dan empty directories.
4. Tambahkan deduplikasi chunk dan indeks.
5. Tambahkan list, verify, unpack, serta uji pemulihan dari arsip yang rusak sebagian.
6. Setelah format stabil, baru perluas tipe konten dan evaluasi multimodal.

Multimodal belum menjadi target tahap ini. Jangan menambahkan image/audio/video transform sebelum format teks dan pemulihan direktori stabil.