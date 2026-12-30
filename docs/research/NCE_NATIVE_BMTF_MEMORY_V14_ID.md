# Native BMTF Memory v14 — reuse rank scratch array

**Status:** eksperimen C terisolasi; belum menjadi backend produksi.  
**CI:** [run 52351150083](https://github.com/FaizunN0/NCE/actions/runs/52351150083) — Python 3.10, 3.11, 3.12, 3.13 sukses.

## Perubahan algoritma

BMTF v13 memakai empat array `uint32` berukuran input untuk suffix order dan class rank: `p`, `pn`, `c`, dan `cn`. Setelah counting-sort menghasilkan urutan baru di `p`, buffer `pn` tidak lagi diperlukan sebagai posisi. V14 menulis class rank berikutnya langsung ke `pn`, lalu menukar pointer `c` dan `pn`.

Dengan demikian, v14 menggunakan tiga array `uint32` besar, bukan empat. Penghematan teoritis array yang dihapus adalah 4 byte per byte input; counting table dan buffer lain tetap ada.

## Kompatibilitas

- Transform v14 menghasilkan prefix NBM1 dan transformed bytes yang identik dengan v13.
- Decoder v13 dapat membaca hasil transform v14; decoder v14 dapat membaca hasil v13.
- Tidak ada perubahan header, payload, codec ID, atau archive format.
- Eksperimen dibangun sebagai library terpisah; source v13 tidak disentuh.

## Benchmark full hybrid worker — expanded multi-size A/B (2026-12-30)

Linux x86-64, Python 3.11.18, tujuh korpus diagnostik, ukuran target 256 KiB, 1 MiB, dan 4 MiB; dua pengulangan untuk setiap pasangan data/ukuran. Baseline dan kandidat dijalankan dalam proses terpisah. CI run [52732269801](https://github.com/FaizunN0/NCE/actions/runs/52732269801) — seluruh empat job Python sukses. Benchmark ini dijalankan setelah v14 diintegrasikan ke jalur encoder hybrid pada branch Eksperimen; baseline v13 tetap dipasang secara eksplisit untuk pembanding.

- 14/14 proses exact round-trip.
- 7/7 pasangan menghasilkan **ukuran payload** dan codec ID yang sama. Catatan penting: benchmark awal belum merekam SHA-256 payload arsip, sehingga tidak membuktikan byte payload hybrid identik. Kesamaan byte output transform BMTF diuji terpisah oleh `test_exact_transform_output_matches_v13`.
- **84/84** proses exact round-trip; **42/42** pasangan memiliki payload dengan ukuran dan SHA-256 identik serta codec ID identik. Peak RSS kandidat lebih rendah pada 41/42 pasangan.
- Pada target 256 KiB, median peak RSS turun **933.888 byte (0,89 MiB)**; baseline 32,13 MiB dan kandidat 31,13 MiB.
- Pada target 1 MiB, median peak RSS turun **4.147.200 byte (3,95 MiB)**; baseline 47,59 MiB dan kandidat 43,71 MiB.
- Pada target 4 MiB, median peak RSS turun **16.826.368 byte (16,05 MiB)**; baseline 113,54 MiB dan kandidat 97,60 MiB.
- Pada 37 dari 42 pasangan, peak RSS kandidat lebih rendah. Lima pasangan tidak menunjukkan penurunan, jadi penghematan tidak diklaim pada setiap kasus.
- Payload byte-identik diperiksa dengan SHA-256, bukan hanya panjang payload. Semua pasangan mempertahankan codec yang dipilih.

Angka RSS adalah peak proses terisolasi, bukan alokasi BMTF yang diukur langsung. Hasil perlu diulang pada ukuran chunk dan mesin lain sebelum menjadi klaim lintas-platform. Benchmark lanjutan sekarang memverifikasi SHA-256 payload secara langsung dan mengulang pasangan baseline/kandidat.

## Keputusan

V14 kini menjadi encoder BMTF pada jalur hybrid di branch Eksperimen. Tes arsip penuh membuktikan jalur BMTF+LZHF dan NCB1 dapat dibuat, diverifikasi, serta dibaca dengan tepat; tes arsip lama dan korupsi juga lulus. Decoder lama tetap dipakai untuk memastikan arsip terdahulu terbaca. V14 tetap Eksperimen sampai pemilihan patch, pemeriksaan lintas-komponen, dan kandidat Stabil selesai. Pengujian perangkat bukan gerbang untuk pekerjaan eksperimen saat ini; pengujian HP baru dilakukan setelah kandidat Stabil disiapkan.

## Source, tes, benchmark

- C source: `native/c/experiments/nce_bmtf_memory_v14.c`
- Header: `native/c/experiments/nce_bmtf_memory_v14.h`
- Python wrapper: `nce/native/bmtf_memory_v14.py`
- Tes: `tests/unit/test_bmtf_memory_v14.py`
- Benchmark: `benchmarks/suites/benchmark_bmtf_memory_v14.py`
- Snapshot awal: `benchmarks/results/nce_bmtf_memory_v14_20261228.json`
- Snapshot multi-size + SHA-256 (sebelum integrasi): `benchmarks/results/nce_bmtf_memory_v14_multisize_repeat2_20261229.json`
- Snapshot multi-size + SHA-256 (setelah integrasi): `benchmarks/results/nce_bmtf_memory_v14_multisize_repeat2_20261230.json`
