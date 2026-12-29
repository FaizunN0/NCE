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

## Benchmark full hybrid worker

Linux x86-64, Python 3.11.18, chunk target 1 MiB, tujuh korpus diagnostik. Baseline dan kandidat dijalankan dalam proses terpisah.

- 14/14 proses exact round-trip.
- 7/7 pasangan menghasilkan **ukuran payload** dan codec ID yang sama. Catatan penting: benchmark awal belum merekam SHA-256 payload arsip, sehingga tidak membuktikan byte payload hybrid identik. Kesamaan byte output transform BMTF diuji terpisah oleh `test_exact_transform_output_matches_v13`.
- Pada enam korpus yang menjalankan BMTF, peak RSS proses turun rata-rata **4.143.104 byte (3,95 MiB)** per proses. Rentang penurunan terukur sekitar 3,77–4,10 MiB.
- Rata-rata peak RSS proses pada enam korpus itu sekitar 47,04 MiB untuk v13 dan 43,08 MiB untuk v14 (sekitar 8,4% lebih rendah).
- Pada random, transform BMTF tidak dipilih; selisih 16 KiB diperlakukan sebagai variasi kecil proses/allocator, bukan manfaat algoritma.
- Ukuran hybrid dan codec ID tidak berubah pada semua korpus.

Angka RSS adalah peak proses terisolasi, bukan alokasi BMTF yang diukur langsung. Hasil perlu diulang pada ukuran chunk dan mesin lain sebelum menjadi klaim lintas-platform. Benchmark lanjutan sekarang memverifikasi SHA-256 payload secara langsung dan mengulang pasangan baseline/kandidat.

## Keputusan

Ini peningkatan penggunaan RAM bagi kandidat Block Transform: ukuran payload dan codec terpilih tetap sama dalam benchmark awal, sementara peak RSS turun pada korpus tempat BMTF berjalan. V14 tetap eksperimen. Jangan mengganti backend default sebelum benchmark ARM/Android, ukuran chunk lain, dan beberapa pengulangan RSS selesai.

## Source, tes, benchmark

- C source: `native/c/experiments/nce_bmtf_memory_v14.c`
- Header: `native/c/experiments/nce_bmtf_memory_v14.h`
- Python wrapper: `nce/native/bmtf_memory_v14.py`
- Tes: `tests/unit/test_bmtf_memory_v14.py`
- Benchmark: `benchmarks/suites/benchmark_bmtf_memory_v14.py`
- Snapshot: `benchmarks/results/nce_bmtf_memory_v14_20261228.json`
