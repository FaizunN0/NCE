# Indeks riset NCE

Dokumen riset mencatat eksperimen dan bukti teknis. Tidak semua modul riset menjadi fitur Kandidat atau Stabil.

## BMTF / Hybrid

- [Native BMTF Memory v14](NCE_NATIVE_BMTF_MEMORY_V14_ID.md) — optimasi scratch array dan status patch Kandidat Stabil.
- Snapshot A/B: [BMTF v14 multi-size](../../benchmarks/results/nce_bmtf_memory_v14_multisize_repeat2_20261230.json).

## Aturan membaca benchmark

1. Bedakan fixture sintetis dan korpus alami.
2. Ukur payload dan ukuran arsip lengkap.
3. Verifikasi SHA-256 dan exact round-trip.
4. Laporkan waktu encode/decode serta peak RSS.
5. Hasil Kandidat belum menjadi hasil Stabil sebelum regresi terhadap baseline Stabil selesai.
