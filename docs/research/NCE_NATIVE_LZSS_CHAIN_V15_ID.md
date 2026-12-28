# Native LZSS Chain Search v15 — catatan eksperimen

**Status:** eksperimen C terpisah, bukan backend produksi.  
**Cabang:** `experiment/drawing-v1`.  
**CI:** [run 52348999537](https://github.com/FaizunN0/NCE/actions/runs/52348999537) — Python 3.10, 3.11, 3.12, 3.13 sukses.

## Tujuan

Encoder LZSS v14 hanya memeriksa satu posisi sebelumnya untuk key tiga byte yang sama. Jika kemunculan paling baru menghasilkan match pendek, kemunculan yang lebih tua tidak ikut diperiksa. V15 menambah rantai posisi sebelumnya dan batas kedalaman pencarian.

- Format token tetap menggunakan bentuk LZSS v14.
- Decoder v14 dapat membaca output v15.
- Depth 1 wajib byte-for-byte identik dengan v14; unit test membuktikannya.
- Depth yang diuji: 1, 2, 4, 8, 16, 32, 64.
- V14 tidak diubah dan v15 belum dipasang sebagai default NCE.

## Benchmark

Linux x86-64, Python 3.11.18, tujuh korpus diagnostik sintetis, target 64 KiB per korpus: 49 kasus, semua exact round-trip.

| Depth | Total payload LZSS | Hemat vs depth 1 | Total hybrid NCE |
|---:|---:|---:|---:|
| 1 | 96.548 B | 0 B | 75.516 B |
| 2 | 95.518 B | 1.030 B | 75.516 B |
| 4 | 91.876 B | 4.672 B | 75.516 B |
| 8 | 91.544 B | 5.004 B | 75.516 B |
| 16 | 91.483 B | 5.065 B | 75.516 B |
| 32 | 91.400 B | 5.148 B | 75.516 B |
| 64 | 91.192 B | 5.356 B | 75.516 B |

Depth 64 menurunkan ukuran gabungan LZSS mandiri sekitar **5,55%** terhadap depth 1. Namun tidak ada penghematan tambahan di ukuran hybrid NCE: worker memilih NCB1 pada lima korpus, BMTF+LZHF pada satu, dan RAW pada random. LZSS bukan kandidat pemenang pada tujuh fixture ini.

Biaya LZSS mandiri bertambah: total encode sekitar 4,266 ms pada depth 1 dan 4,980 ms pada depth 64. Peak RSS maksimum proses benchmark berkisar 28,996–29,147 MB; ini puncak proses terisolasi dan bukan alokasi LZSS saja. V15 menambah array link `uint16` sepanjang input, sehingga kebutuhan workspace tambahan kira-kira 2 byte per input byte, di luar buffer lain.

## Keputusan

V15 membuktikan pencarian yang lebih dalam dapat memperkecil payload LZSS pada fixture diagnostik, tetapi belum meningkatkan ukuran arsip NCE hybrid. Jangan promosikan depth 64 sebagai default. Lakukan pengujian pada korpus independen dan workload yang benar-benar memilih LZSS sebelum mengintegrasikan profil apa pun.

## Source, tes, benchmark

- C source: `native/c/experiments/nce_lzss_chain_v15.c`
- Header: `native/c/experiments/nce_lzss_chain_v15.h`
- Python wrapper: `nce/native/lzss_chain_v15.py`
- Tes: `tests/unit/test_lzss_chain_v15.py`
- Benchmark: `benchmarks/suites/benchmark_lzss_chain_v15.py`
- Snapshot 49 kasus: `benchmarks/results/nce_lzss_chain_v15_20261228.json`

No codec ID, archive format, stable writer/reader, or production v14 change.
