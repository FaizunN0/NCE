# NCE Version Tracks — Stabil, Eksperimen, Kandidat

**Aturan kerja:** 30 Desember 2026.

## Tujuan

NCE masih dalam pengembangan awal, tetapi status kerja menggunakan tiga jalur. Label Alpha/Beta tidak digunakan untuk penamaan jalur baru. Nomor versi historis tetap dipertahankan.

## Stabil — `main`

Stabil adalah acuan publik:
- Memiliki fitur yang sudah melalui tes.
- Bug yang diketahui ditekan dan regresi penting ditangani.
- Format arsip lama, codec ID, dan perilaku reader dijaga.
- Menjadi baseline resmi untuk perbandingan.

Stabil tidak berarti mustahil memiliki bug; artinya risiko sudah ditekan dan perilaku yang dijanjikan sudah diverifikasi.

## Eksperimen — `experiment/*`

Eksperimen adalah jalur rekayasa aktif:
- Setiap patch punya tujuan dan baseline jelas.
- Perubahan dipisah sekecil mungkin.
- Hasil negatif juga dicatat.
- Lulus CI tidak otomatis membuat patch siap dipromosikan.
- Format tidak kompatibel harus diberi identitas dan versi eksplisit.

## Kandidat — `candidate/stable-next`

Kandidat dibuat dari commit Stabil terbaru dan menerima patch terpilih dari Eksperimen. Ia menguji apakah patch tetap unggul setelah diterapkan pada source Stabil yang sebenarnya.

Kandidat bukan rilis publik dan tidak menggantikan `main` otomatis. Jangan menggabungkan seluruh branch Eksperimen sekaligus.

## Gerbang wajib promosi

1. **Baseline terkunci:** SHA Stabil, runtime/compiler, profil, chunk, input dan SHA-256 dicatat.
2. **Kebenaran:** 100% exact round-trip; SHA-256 harus cocok.
3. **Kompatibilitas:** reader lama membuka arsip lama. Codec ID 0–5 tidak boleh dialihkan. Perubahan tidak kompatibel memerlukan identitas codec/format baru.
4. **Ketahanan:** tes arsip terpotong/rusak, batas panjang/ekspansi, checksum, dan kegagalan tulis.
5. **Benchmark lengkap:** ukuran arsip total termasuk header/index/descriptor, waktu encode/decode, throughput, peak RSS, serta beberapa pengulangan A/B.
6. **Tidak ada regresi:** CLI, TUI, API, packaging, random-access, append/copy-on-write, dan kompatibilitas arsip berjalan.
7. **CI:** seluruh versi Python dan semua tes sukses. Restore fixture wajib lulus Base64, gzip dan SHA-256.
8. **Keputusan promosi:** hanya patch yang menang pada sasaran terukur yang ditetapkan sebelum benchmark yang dapat dipilih.

Jika satu gerbang gagal, patch tetap Kandidat atau Eksperimen; tidak dipromosikan.

## Uji perangkat

Uji HP bukan bagian dari pekerjaan Eksperimen dan bukan alasan untuk memasukkan patch. Setelah Kandidat lulus gerbang 1–8, pengguna dapat menguji build Kandidat di HP sendiri. Baru sesudah hasil uji nyata dan pemeriksaan akhir lain, diputuskan apakah Kandidat menjadi Stabil publik berikutnya.

## Status Kandidat saat ini

- Baseline Stabil: `003a6dc0ac73170002cbb89faf39d832b9b51cd1`, tidak diubah.
- Kandidat: `candidate/stable-next`.
- Patch pertama: BMTF v14 scratch reuse; NBM1 output dan codec IDs 0–5 tetap.
- Bukti A/B Linux x86-64: 84/84 exact round-trips; 42/42 payload SHA/size/codec sama; median peak-RSS turun 0.89/3.95/16.05 MiB pada target chunk 256 KiB/1 MiB/4 MiB.
- CI Kandidat 4/4 versi Python, seluruh unit/integration suite, tes arsip, dan A/B arsip penuh sudah lulus. Patch siap untuk keputusan promosi ke Stabil; uji HP tetap ditunda sampai benar-benar berada di Stable.
- NHL2 tidak disertakan karena decoder lama tidak mengenal header barunya.

## Prinsip

Tujuan Kandidat adalah menghasilkan mesin Stabil berikutnya yang terbukti lebih kuat pada ukuran yang relevan, tanpa mengorbankan ketepatan, kompatibilitas, kestabilan, atau efisiensi RAM.
