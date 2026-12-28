# Drawing v1 — catatan historis grammar teks

**Status:** eksperimen historis. Untuk status dan arah pengembangan terbaru, baca [Drawing Text Engine status](DRAWING_TEXT_ENGINE_STATUS_ID.md).

## Tujuan

DRW1 menguji pemetaan token dan struktur teks berulang menjadi vocabulary, grammar node, dan root sequence. Ia menerima teks UTF-8 valid dalam batas eksperimen. Spasi, kapitalisasi, tanda baca, ejaan, dan urutan harus dipulihkan persis.

## Representasi

1. Tokenizer memecah teks menjadi atom kata, tanda baca, dan whitespace.
2. Vocabulary menyimpan atom yang menguntungkan untuk direferensikan. Atom unik dapat ditulis inline.
3. Grammar node menyimpan pasangan simbol berulang dengan referensi ke simbol yang sudah ada.
4. Root sequence menjaga urutan permukaan sumber.
5. Decoder memperluas grammar dan memeriksa panjang, batas ekspansi, jumlah token, serta CRC32.

Fitur `LOCATIVE` pada `inspect()` hanya petunjuk diagnostik terbatas untuk pola `di/Di + whitespace + kata`. Itu bukan parser semantik dan tidak digunakan decoder.

## Versi eksperimen

- `encode()` mempertahankan jalur default dua aturan.
- `encode_adaptive()` mengevaluasi budget 0–8 aturan dan memilih stream DRW1 lengkap terkecil.
- `encode_adaptive_v2()` memperluas pencarian sampai 24 aturan, shortlist sampai 256 pasangan, dan membangun grammar secara inkremental.
- DRW1 wire version 3 diperlukan bila stream memakai lebih dari delapan aturan. Reader lama yang tidak mengenal versi tersebut harus menolak payload.

Seluruh jalur masih pre-transform eksperimental. Tidak ada codec ID baru dan tidak ada integrasi ke writer/reader arsip standar.

## Hasil historis

Eksperimen awal pada tiga korpus sintetis 5 MiB melaporkan penghematan tambahan 91 B (JSONL), 112 B (Markdown), dan 89 B (kalimat) setelah NCE. Hasil itu berasal dari fixture sintetis lama, bukan jaminan untuk korpus alami.

Benchmark repository yang lebih baru memakai 12 file dokumentasi/source pada chunk 64 KiB:

| Jalur | Total payload |
|---|---:|
| NCE langsung | 30.060 B |
| DRW1 adaptive lama + NCE | 40.108 B |
| DRW1 adaptive v2 + NCE | 40.146 B |

Tidak ada chunk yang dimenangkan Drawing pada sampel tersebut. Angka awal tidak boleh digunakan untuk mengklaim DRW1 selalu memperkecil file.

## Cara mengulang

```bash
python -B -m unittest tests.unit.test_drawing_v1 -v
python -B -m unittest tests.unit.test_drawing_adaptive_v1 -v
python -B -m unittest tests.unit.test_drawing_adaptive_v2 -v
python -B benchmarks/suites/benchmark_drawing_v2.py --chunk-size 65536
```

Untuk arsitektur text-only terbaru, metrik, benchmark DPT1, dan roadmap, lihat [halaman status utama](DRAWING_TEXT_ENGINE_STATUS_ID.md).
