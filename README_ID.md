# Neuralese Compression Engine (NCE)

NCE adalah engine arsip terkompresi **lossless** berbasis format `.nce`, dengan penyimpanan berbentuk chunk dan indeks objek. Tujuannya bukan sekadar membungkus ZIP, tetapi membangun format dan codec sendiri yang dapat diverifikasi, diperbarui, dan dibaca per rentang.

**Jalur pengembangan: Stabil, Eksperimen, dan Kandidat.** `main` tetap menjadi acuan publik Stabil. Branch `experiment/*` berisi patch yang sedang diuji. Branch `candidate/stable-next` menggabungkan patch terpilih dari baseline Stabil untuk pemeriksaan akhir, tetapi belum menjadi rilis publik. Hasil kompresi bergantung pada jenis data; benchmark sintetis bukan jaminan untuk semua file.

Lihat [aturan jalur versi dan promosi](docs/architecture/NCE_VERSION_TRACKS_ID.md).

## Pilih edisi yang sesuai

Semua edisi menggunakan source engine, format arsip, dan fitur yang sama. Perbedaannya adalah profil kompresi bawaan dan konsekuensi pemakaian sumber daya. Arsip dari satu edisi dapat dibuka oleh edisi lain yang kompatibel.

| Edisi | Profil default | Chunk | Worker | Cocok untuk |
|---|---|---:|---:|---|
| **Low-Memory** | `low-memory` | 256 KiB | 1 | RAM terbatas, perangkat lama/HP |
| **Balanced** | `balanced` | 1 MiB | 1 | Penggunaan umum; pilihan awal yang disarankan |
| **Maximum-Ratio** | `maximum-ratio` | 4 MiB | 1 | Mengejar arsip lebih kecil pada data yang mudah dikompres; RAM lebih tinggi |
| **Swarm Experimental** | `swarm` | 256 KiB | 2 | Uji pemrosesan multi-worker; belum tentu lebih cepat |

Edisi bukan engine/fork berbeda dan tidak menghapus fitur. `Maximum-Ratio` tidak selalu menghasilkan arsip terkecil. `Swarm` bersifat eksperimental. Profil bisa diganti melalui menu TUI atau argumen CLI.

Unduhan resmi akan ditampilkan sebagai empat aset ZIP pada [GitHub Releases](https://github.com/FaizunN0/NCE/releases) setelah tag rilis dibuat dan workflow berjalan.

## Menjalankan

Persyaratan: Python 3.10 atau lebih baru. Tidak perlu PIP atau paket eksternal. Compiler C11 opsional; jika tersedia, komponen native dapat dikompilasi lokal.

```bash
python -B nce.py
```

CLI:

```bash
python -B nce.py pack arsip.nce dokumen.txt
python -B nce.py pack arsip.nce dokumen.txt --profile maximum-ratio
python -B nce.py list arsip.nce
python -B nce.py verify arsip.nce
```

## Status Kandidat Stabil

Patch BMTF v14 dipilih untuk diuji di `candidate/stable-next`. Dalam benchmark Linux x86-64 terpisah: 84/84 proses exact round-trip dan 42/42 pasangan menyamakan ukuran + SHA-256 payload serta codec ID. Median pengurangan peak RSS proses: 0,89 MiB pada chunk 256 KiB, 3,95 MiB pada 1 MiB, dan 16,05 MiB pada 4 MiB. Ini hasil fixture diagnostik, bukan jaminan untuk semua file.

**CI Kandidat lulus 4/4 versi Python (3.10–3.13)**, termasuk seluruh unit/integration suite dan benchmark arsip penuh. Pengujian arsip penuh 14/14 exact round-trip dan verify lulus; 7/7 pasangan mempertahankan hash payload, codec ID, dan ukuran arsip. Peak RSS turun pada 6 dari 7 korpus, sementara data acak naik sekitar 56 KiB. Snapshot: [A/B arsip penuh](benchmarks/results/nce_bmtf_v14_full_archive_ab_20261230.json).

Branch ini sudah melewati gerbang rekayasa 1–5 untuk patch BMTF v14. Namun, ia belum menjadi Stabil publik. Pengujian HP hanya dilakukan setelah patch dipromosikan ke Stabil.

## Versi

- v1.3.0-alpha: format arsip berindeks dan codec 0–5.
- v1.4.0-alpha: TUI dan launcher.
- v1.4.1-alpha: encoder/decoder LZSS native C yang mempertahankan bitstream lama.
- v1.4.2-alpha: decoder ekspansi NWD1 native C.
- v1.4.3-alpha: sistem edisi, dokumentasi, patch notes, dan packaging otomatis.
- v1.4.3-alpha.1: struktur source ditata ulang, API publik ditambahkan, build ZIP dibuat reproducible, dan semua edisi diuji ulang. Format arsip tidak berubah.

Baca [README.md](README.md), [VERSIONS.md](VERSIONS.md), [CHANGELOG.md](CHANGELOG.md), [laporan rilis v1.4.3](docs/releases/NCE_V143_RELEASE_REPORT_ID.md), [catatan penataan source](docs/releases/SOURCE_LAYOUT_REFACTOR.md), [laporan validasi struktur](docs/reports/NCE_SOURCE_LAYOUT_VALIDATION.md), serta direktori [patch notes](docs/releases/patch-notes).

## Validasi dan batasan

Hasil engine v1.4.2 sudah diuji di Linux x86-64. Android/ARM/Termux, Windows, macOS, data natural 1 GiB, fault injection saat proses tulis, dan audit keamanan independen belum divalidasi. Lihat [laporan tes](docs/reports/NCE_V14_TEST_REPORT_ID.md) dan [laporan benchmark](docs/reports/NCE_V14_BENCHMARK_REPORT_ID.md).

### Membuat ulang korpus benchmark sintetis

Agar paket unduhan tetap kecil, file korpus 15 MiB tidak digandakan ke setiap edisi. Buat ulang fixture sintetis buatan proyek saat perlu menjalankan benchmark:

```bash
python -B tools/generate_synthetic_corpus.py
python -B benchmarks/suites/benchmark_compression_v13.py
```

Korpus yang dibuat ulang adalah fixture baru dan tidak boleh dianggap identik byte dengan korpus laporan benchmark terdahulu.

## Riset dan hasil

- [Catatan riset BMTF v14](docs/research/NCE_NATIVE_BMTF_MEMORY_V14_ID.md)
- [Snapshot A/B BMTF v14](benchmarks/results/nce_bmtf_memory_v14_multisize_repeat2_20261230.json)

## Struktur source

- `nce/core/`: engine arsip dan pipeline codec utama.
- `nce/native/`: binding Python untuk codec C.
- `native/c/`: source dan header C11.
- `nce/interfaces/`: TUI.
- `nce/config/`: konfigurasi edisi.
- `tests/`: tes unit dan integrasi.
- `benchmarks/suites/`: program benchmark; `benchmarks/results/`: hasil JSON historis.
- `docs/`: arsitektur, format, panduan, riset, laporan, dan riwayat rilis.

Nama modul lama di direktori utama tetap tersedia sebagai shim kompatibilitas.
