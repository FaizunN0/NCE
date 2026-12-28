# DRW1 adaptive + NCE hybrid — catatan implementasi

**Status:** eksperimen terisolasi pada branch `experiment/drawing-v1`. DRW1 belum mengalahkan NCE langsung pada benchmark repository yang lebih baru.

Untuk visi umum Drawing, arsitektur, hasil DPT1, dan roadmap, baca [Drawing Text Engine status](DRAWING_TEXT_ENGINE_STATUS_ID.md).

## 1. Selector hybrid

Selector membandingkan:
1. payload codec NCE terbaik untuk byte sumber langsung;
2. descriptor panjang transformasi + payload codec NCE terbaik untuk hasil DRW1.

Drawing hanya boleh dipilih jika biaya kandidat lengkap lebih kecil. Seri atau kalah berarti NCE langsung dipilih. Decoder memeriksa panjang output dan CRC32.

## 2. Adaptive grammar

| Jalur | Budget aturan | Shortlist pasangan | Tokenisasi |
|---|---:|---:|---|
| Default DRW1 | 2 | 24 | Sekali |
| Adaptive v1 | 0–8 | 24 | Diulang tiap budget |
| Adaptive v2 | 0–24 | 256 | Sekali; grammar inkremental |

DRW1 wire version 1 membatasi dua aturan, version 2 membatasi delapan aturan, dan version 3 memperbolehkan hingga 24 aturan. Reader yang tidak mengenal versi harus menolak payload secara eksplisit.

## 3. Benchmark repository

12 file dokumentasi/source diuji pada chunk target 64 KiB. Semua 12 korpus lulus exact round-trip.

| Kandidat | Total bytes |
|---|---:|
| NCE langsung | 30.060 |
| Adaptive lama + NCE | 40.108 |
| Adaptive v2 + NCE | 40.146 |

Tidak ada chunk yang dimenangkan DRW1 pada benchmark ini. Adaptive v2 lebih besar 38 B daripada adaptive lama secara agregat.

## 4. Perintah tes

```bash
python -B -m unittest tests.unit.test_drawing_adaptive_v1 -v
python -B -m unittest tests.unit.test_drawing_adaptive_v2 -v
python -B -m unittest tests.unit.test_hybrid_selector_v1 -v
python -B benchmarks/suites/benchmark_drawing_v2.py --chunk-size 65536
```

## 5. Batas integrasi

- Belum menjadi codec ID arsip.
- Belum mengubah writer/reader .nce.
- Ukuran transform saja tidak boleh dipakai sebagai klaim kemenangan.
- Harus diuji pada korpus alami independen, beberapa ukuran chunk, waktu encode/decode, dan RSS.
- Decoder wajib menjaga batas referensi, ukuran, CRC, dan kompatibilitas versi.
