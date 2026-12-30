# NCE Version Tracks — Stabil dan Eksperimen

**Tanggal aturan:** 29 Desember 2026  
**Status:** kebijakan kerja untuk pengembangan NCE.

## 1. Prinsip

NCE masih berada pada tahap pengembangan awal. Namun, proyek tidak perlu memberi label Alpha, Beta, atau tahap pemasaran lain untuk setiap perubahan. Status pengembangan dibagi menjadi dua jalur yang jelas: **Stabil** dan **Eksperimen**.

Kedua jalur tetap bagian dari satu proyek dan satu format arsip NCE. Eksperimen bukan cabang untuk mencoba hal acak tanpa ukuran keberhasilan. Eksperimen adalah patch terarah yang bertujuan memperbaiki mesin Stabil dan berpotensi menjadi generasi Stabil berikutnya.

## 2. Jalur Stabil

- Branch acuan publik: `main`.
- Berisi fitur yang sudah melalui validasi, memiliki bug yang diketahui seminimal mungkin, dan menjaga kompatibilitas arsip.
- Menjadi baseline resmi untuk benchmark A/B dan perbandingan semua patch.
- Perubahan yang belum terbukti tidak boleh masuk hanya karena terlihat lebih canggih atau memiliki angka benchmark dari satu fixture.
- Rilis publik dibuat dari commit Stabil yang sudah ditinjau dan diuji.

"Stabil" tidak berarti mustahil memiliki bug. Artinya risiko yang diketahui telah ditekan, regresi kritis tidak diterima, dan perilaku yang dijanjikan sudah diuji.

## 3. Jalur Eksperimen

- Branch kerja: `experiment/*`, saat ini `experiment/drawing-v1`.
- Setiap eksperimen harus menyebut baseline Stabil yang dibandingkan, tujuan teknis, source/test/benchmark, dan batas kompatibilitas.
- Perubahan harus dipisah menjadi patch sekecil mungkin agar yang terbukti bagus dapat dipilih tanpa membawa riset yang belum siap.
- Eksperimen boleh kalah dari Stabil. Hasil negatif tetap dicatat; tidak boleh disamarkan.
- Lulus CI saja tidak otomatis menjadikan eksperimen layak masuk Stabil.

Eksperimen harus menjawab satu pertanyaan yang terukur, misalnya: "apakah penghematan RAM BMTF dapat dipertahankan pada ukuran chunk dan perangkat ARM yang berbeda tanpa mengubah payload?"

## 4. Gerbang promosi ke Stabil berikutnya

Sebuah patch hanya boleh dipromosikan setelah seluruh gerbang wajib berikut terpenuhi:

1. **Baseline terkunci.** Catat SHA commit Stabil, versi compiler/runtime, ukuran chunk, profil, input, dan SHA-256 setiap fixture.
2. **Kebenaran 100%.** Round-trip harus byte-identik; checksum/hash harus cocok. Uji kasus kosong, kecil, batas ukuran, Unicode/biner, dan data tidak dapat dikompres sesuai ruang lingkup.
3. **Kompatibilitas.** Reader Stabil harus tetap membuka arsip lama. Jika decoder baru diperlukan, identitas codec/transform dan versinya harus eksplisit serta memiliki jalur kompatibilitas. Codec ID 0–5 tidak boleh dipakai ulang.
4. **Ketahanan.** Uji arsip terpotong/rusak, panjang yang tidak valid, batas ekspansi, serta kegagalan proses tulis pada bagian yang berubah. Tidak boleh ada korupsi diam-diam.
5. **Perbandingan lengkap.** Ukur ukuran arsip total termasuk header, index, descriptor, dan payload; waktu encode dan decode; peak RSS; throughput; serta kegagalan. Jalankan beberapa pengulangan dan laporkan median serta sebarannya.
6. **Menang atas Stabil.** Patch harus menunjukkan peningkatan yang bisa direproduksi pada sasaran yang dinyatakan sejak awal, tanpa regresi pada kebenaran, kompatibilitas, atau stabilitas. Ambang penerimaan ditetapkan sebelum benchmark, bukan dipilih setelah melihat hasil.
7. **CI dan platform.** Seluruh tes CI wajib lulus. Jalur Python standar-library harus tetap berfungsi; backend C bersifat opsional dan harus memiliki fallback yang benar.
8. **Uji perangkat target.** Sebelum rilis publik berikutnya, lakukan uji Android/ARM/Termux pada perangkat nyata untuk pack, list, verify, extract, dan operasi yang relevan. Catat versi Python/compiler, profil, ukuran file, waktu, RAM, dan kegagalan.

Jika satu gerbang wajib belum terpenuhi, patch tetap Eksperimen. Tidak ada pengecualian berdasarkan perkiraan atau janji performa.

## 5. Cara promosi yang aman

1. Pilih patch yang sudah lulus gerbang, bukan seluruh branch Eksperimen.
2. Terapkan patch terpilih ke branch kandidat yang dibuat dari commit Stabil terbaru.
3. Jalankan ulang semua tes dan benchmark pada kandidat gabungan; hasil patch yang berdiri sendiri tidak cukup jika interaksinya berubah.
4. Periksa format, codec IDs, API, CLI/TUI, paket ZIP, dokumentasi, dan file kompatibilitas.
5. Setelah gerbang akhir lulus, commit hasilnya ke `main`, lalu buat tag/rilis publik dengan catatan perubahan dan hasil uji.

Jangan mengubah `main` atau membuat rilis publik hanya untuk menandai bahwa eksperimen selesai.

## 6. Status bukti saat ini

| Patch/fitur | Bukti yang sudah ada | Keputusan sekarang |
|---|---|---|
| BMTF v14 scratch reuse | 14/14 exact round-trip; 7/7 ukuran payload dan codec sama (payload arsip belum di-hash pada benchmark awal); rata-rata peak RSS proses turun 3,95 MiB pada enam fixture BMTF aktif di Linux x86-64 | Kandidat kuat untuk uji lanjutan; belum siap dipromosikan; integrasi arsip penuh dan tes kompatibilitas Linux lulus, tetapi kandidat Stabil gabungan tetap perlu seluruh gerbang promosi. Uji HP menunggu kandidat Stabil |
| LZSS v15 chain search | Payload LZSS mandiri turun 5,55% pada fixture sintetis, tetapi ukuran arsip hybrid NCE tidak berubah | Belum memberi peningkatan arsip; tetap eksperimen |
| DPT1/Drawing | 168/168 exact round-trip; pengurangan 4,27% pada total fixture diagnostik terpilih | Tetap riset; belum masuk writer Stabil |
| Coordinator empat peran | Pembagian tanggung jawab dan kontrak sudah didokumentasikan | Belum ada scheduler produksi yang boleh diklaim aktif |

Dengan demikian, NCE sudah memiliki peningkatan terukur pada efisiensi memori BMTF. Karakterisasi hybrid awal juga menunjukkan BMTF+LZHF menjadi pemenang pada empat korpus, NCB1 pada dua, dan RAW pada satu korpus acak. Ini menentukan area eksperimen berikutnya, tetapi belum membuktikan keunggulan global atas Stabil. Hasil dan batasan rinci dicatat dalam snapshot benchmark.

## 7. Penamaan versi baru

- Gunakan label jalur **Stabil** atau **Eksperimen** pada dokumentasi, laporan, dan komunikasi pengembangan.
- Nomor versi/tag rilis publik ditentukan ketika patch benar-benar siap dipromosikan.
- Nama historis lama, termasuk suffix `-alpha`, tidak diubah agar riwayat commit, tag, dan rilis tetap konsisten.
- Jangan membuat tag rilis untuk patch Eksperimen yang belum lulus gerbang promosi.
