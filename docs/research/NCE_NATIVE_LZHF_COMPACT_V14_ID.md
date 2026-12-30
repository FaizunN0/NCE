# Native LZHF Compact Header v14 — NHL2

**Status:** eksperimen terisolasi; belum terhubung ke writer arsip.  
**CI:** [run 52734504543](https://github.com/FaizunN0/NCE/actions/runs/52734504543) — seluruh empat job Python sukses.

## Ide

Stream LZHF lama memakai header NHL1 dengan 529 byte tabel code-length Huffman ditambah magic 4 byte. Banyak tabel mempunyai rentang nol yang panjang. Eksperimen NHL2 menyimpan 529 byte tabel yang sama menggunakan zero-run/literal-run RLE, lalu menambahkan magic NHL2 dan panjang tabel terkompaksi. Bitstream Huffman sesudah tabel tidak diubah.

Encoder hanya memilih NHL2 ketika representasi tabel beserta prefix lebih kecil dari tabel NHL1. Jika RLE justru memperbesar tabel, encoder mengembalikan stream NHL1.

Decoder eksperimen membaca kedua bentuk:
- NHL1 diteruskan ke decoder v13.
- NHL2 di-expand menjadi header NHL1, lalu bitstream lama didekode dengan decoder v13.

## Hasil A/B — 256 KiB

Benchmark dijalankan dalam proses terpisah untuk tujuh fixture diagnostik deterministik. Masing-masing strategi baseline dan kandidat menjalani exact round-trip.

| Jalur | Korpus berlaku | Penghematan total | Median hemat per korpus |
|---|---:|---:|---:|
| LZHF langsung | 7/7 | 2.629 B | 393 B |
| BMTF + LZHF | 7/7 | 1.741 B | 252 B |
| NCB1 | 6/7 | 1.181 B | 147 B |

- Semua jalur yang berlaku lulus exact round-trip.
- Semua output kandidat memakai header NHL2: 7/7 untuk LZHF langsung, 7/7 untuk BMTF+LZHF, dan 6/6 untuk NCB1.
- Tidak ada output kandidat yang kompatibel dengan decoder lama v13: 0/20. Decoder eksperimen baru tetap dapat membaca NHL1 maupun NHL2.
- Hasil per strategi adalah perbandingan payload transform, bukan ukuran arsip akhir setelah selector hybrid, header arsip, indeks dan fallback RAW.
- Pada data acak, NHL2 juga sedikit memadatkan tabel header, tetapi kandidat BMTF tidak layak dan selector arsip seharusnya tetap memilih RAW.

Snapshot terperinci: `benchmarks/results/nce_lzhf_compact_v14_20261230.json`.

## Batas kompatibilitas dan keputusan

NHL2 **tidak kompatibel dengan decoder LZHF v13 lama**. Mengganti byte NHL1 menjadi NHL2 secara diam-diam di bawah codec ID lama tidak boleh dilakukan. Integrasi hanya dipertimbangkan setelah desain yang eksplisit untuk codec/transform ID baru atau versi format arsip baru, uji reader lama/baru, dan tes korupsi/batas panjang.

Karena itu NHL2 tetap eksperimen dan belum aktif pada hybrid writer atau Stable. Penghematan yang terukur cukup menjadikannya kandidat riset rasio berikutnya, bukan alasan untuk melewati gerbang kompatibilitas.

## Implementasi

- Source: `nce/native/lzhf_compact_v14.py`
- Tes header: `tests/unit/test_lzhf_compact_v14.py`
- Tes lintas-fixture: `tests/unit/test_lzhf_compact_v14_payloads.py`
- Benchmark: `benchmarks/suites/benchmark_lzhf_compact_v14.py`

