# Indeks dokumentasi riset NCE

Dokumen riset adalah eksperimen dan tidak otomatis menjadi fitur rilis. Periksa status, batas kompatibilitas, source, tes, dan benchmark setiap eksperimen.

## Fokus aktif — Drawing Text Engine

**Status:** penelitian aktif pada branch `experiment/drawing-v1`; ruang lingkup teks saja; belum menjadi codec arsip NCE.

- [Status utama Drawing Text Engine](DRAWING_TEXT_ENGINE_STATUS_ID.md) — arsitektur, implementasi, profil, hasil benchmark, metrik, batasan, dan roadmap.
- [DRW1 grammar awal](DRAWING_V1_EXPERIMENT_ID.md) — catatan historis tokenizer, vocabulary, grammar, dan hasil awal.
- [DRW1 adaptive + hybrid](DRAWING_ADAPTIVE_HYBRID_V1_ID.md) — eksperimen grammar budget dan selector.

Source:
- `nce/experiments/drawing_v1.py`
- `nce/experiments/drawing_pattern_v1.py`

Benchmark:
- `benchmarks/suites/benchmark_drawing_v2.py`
- `benchmarks/suites/benchmark_drawing_pattern_v1.py`

Tes:
- `tests/unit/test_drawing_v1.py`
- `tests/unit/test_drawing_adaptive_v1.py`
- `tests/unit/test_drawing_adaptive_v2.py`
- `tests/unit/test_drawing_pattern_v1.py`

## Arsitektur tim engine

- [Rancangan satu NCE dengan empat peran engine](../architecture/NCE_ENGINE_TEAM_ARCHITECTURE_V1_ID.md) — pembagian Core, Dictionary, Block Transform, Structural/Predictive, coordinator, dan backend C.

## Baseline hybrid dan hasil pemilihan codec

- [Hybrid codec winner sweep 2026-12-29](../../benchmarks/results/nce_hybrid_codec_winners_v1_20261229.json) — full archive pack/verify pada tujuh fixture diagnostik 256 KiB.

## Riset codec dan transform lain

- [Native LZHF compact header v14 (NHL2)](NCE_NATIVE_LZHF_COMPACT_V14_ID.md) — RLE untuk tabel code-length Huffman; penghematan payload terukur, tetapi belum kompatibel dengan decoder lama dan belum diintegrasikan ke writer.

| Dokumen | Ruang lingkup |
|---|---|
| [NCE native hybrid memory](NCE_NATIVE_HYBRID_MEMORY_V1_ID.md) | Lifecycle buffer, workspace memori, dan pilihan codec hybrid |
| [Native LZSS chain-search v15](NCE_NATIVE_LZSS_CHAIN_V15_ID.md) | Eksperimen pencarian match chain LZSS native; bukan default produksi |
| [Native BMTF memory v14](NCE_NATIVE_BMTF_MEMORY_V14_ID.md) | Reuse rank scratch untuk mengurangi satu array O(n), output NBM1 identik |
| [NCE mathematical model](NCE_MATH_MODEL_LOSSLESS_V1_ID.md) | Entropy dan profil struktur byte; estimasi bukan rasio terjamin |
| [NCE math transforms](NCE_MATH_TRANSFORMS_V1_ID.md) | Transformasi modular dan selector multi-transform |

## Aturan membaca laporan

1. Bedakan fixture sintetis dan korpus alami independen.
2. Hitung payload lengkap setelah seluruh descriptor/header.
3. Wajib verifikasi byte-identik.
4. Sertakan waktu encode/decode, peak RSS, environment, commit, dan hash input.
5. Eksperimen tidak mengubah writer, reader, codec ID, atau format arsip utama sebelum ada keputusan kompatibilitas.
