# Native BMTF Memory v14 — Kandidat Stabil

**Status:** patch terpilih pada `candidate/stable-next`; belum dipromosikan ke `main`.  
**Baseline:** BMTF v13 / NCE codec IDs 0–5.  
**Format:** tetap NBM1; tidak ada perubahan format arsip.

## Perubahan algoritma

BMTF v13 menggunakan empat array `uint32` ukuran input di tahap suffix-order/class-rank. V14 menggunakan ulang array rank sementara dan menukar pointer rank setelah counting sort, sehingga hanya memerlukan tiga array besar.

## Kompatibilitas

- Transform v14 menghasilkan prefix NBM1 dan transformed bytes yang identik dengan v13.
- Decoder v13 tetap dipakai untuk membaca hasil v14.
- Codec IDs 0–5 tidak berubah.
- Tidak ada dependency PIP baru; binding Python memanggil library C yang dikompilasi lokal.

## Bukti A/B sebelumnya

Linux x86-64, Python 3.11.18, tujuh fixture diagnostik; target chunk 256 KiB, 1 MiB, 4 MiB; dua pengulangan:

- 84/84 proses exact round-trip.
- 42/42 pasangan memiliki ukuran payload, SHA-256 payload, dan codec ID yang sama.
- Median peak RSS proses turun 0,89 MiB pada 256 KiB, 3,95 MiB pada 1 MiB, dan 16,05 MiB pada 4 MiB.
- Peak RSS adalah pengukuran seluruh proses (`ru_maxrss`), bukan alokasi buffer BMTF secara terisolasi.
- Hasil berasal dari fixture diagnostik; bukan jaminan untuk semua file atau perangkat.

Snapshot: [nce_bmtf_memory_v14_multisize_repeat2_20261230.json](../../benchmarks/results/nce_bmtf_memory_v14_multisize_repeat2_20261230.json).

## Uji pada Kandidat

Branch `candidate/stable-next` mengaktifkan v14 pada encoder hybrid dan mempertahankan decoder v13. Tes arsip penuh BMTF+LZHF dan NCB1 serta A/B full-archive sedang dijalankan dalam CI kandidat. Status promosi menunggu seluruh regresi arsip, CLI/TUI, packaging, dan tes korupsi.

Uji HP hanya dilakukan setelah seluruh gerbang Kandidat lulus.

## Source dan tes

- C source: `native/c/experiments/nce_bmtf_memory_v14.c`
- Header: `native/c/experiments/nce_bmtf_memory_v14.h`
- Python wrapper: `nce/native/bmtf_memory_v14.py`
- Unit: `tests/unit/test_bmtf_memory_v14.py`
- Integrasi arsip: `tests/integration/archive/test_bmtf_memory_v14_archive.py`
- Full-archive benchmark: `benchmarks/suites/benchmark_bmtf_memory_v14.py`
