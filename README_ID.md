# Neuralese Compression Engine (NCE)

NCE adalah engine arsip terkompresi **lossless** berbasis format `.nce`, dengan penyimpanan berbentuk chunk dan indeks objek. Tujuannya bukan sekadar membungkus ZIP, tetapi membangun format dan codec sendiri yang dapat diverifikasi, diperbarui, dan dibaca per rentang.

**Model pengembangan: Stabil dan Eksperimen.** NCE masih dalam pengembangan awal, tetapi tidak memakai label tahap Alpha/Beta untuk jalur pengembangan baru. Jalur **Stabil** adalah acuan publik di `main`; jalur **Eksperimen** berisi patch berbasis Stabil yang hanya dapat dipromosikan setelah terbukti lebih baik dan lulus gerbang kompatibilitas, kebenaran, performa, RAM, serta stabilitas. Hasil kompresi bergantung pada jenis data; benchmark sintetis bukan jaminan untuk semua file.

Lihat [aturan dua jalur dan syarat promosi](docs/architecture/NCE_VERSION_TRACKS_ID.md).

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

## Arsitektur engine dan eksperimen aktif

NCE sedang diarahkan menjadi satu archive engine dengan empat peran spesialis: Core/General, Dictionary/Lexical, Block Transform, dan Structural/Predictive. Native C adalah backend akselerasi lintas-peran, bukan format arsip atau codec ID kelima.

- [Rancangan tim empat peran engine](docs/architecture/NCE_ENGINE_TEAM_ARCHITECTURE_V1_ID.md)
- [Eksperimen LZSS native chain-search v15](docs/research/NCE_NATIVE_LZSS_CHAIN_V15_ID.md)
- [Eksperimen BMTF native memory v14](docs/research/NCE_NATIVE_BMTF_MEMORY_V14_ID.md)

BMTF v14 telah lulus 84/84 proses multi-size exact round-trip dan 42/42 pasangan memiliki ukuran + SHA-256 payload serta codec ID yang sama. Median peak RSS turun 0,88 MiB (256 KiB), 4,01 MiB (1 MiB), dan 16,00 MiB (4 MiB) pada Linux x86-64. Kini digunakan oleh encoder hybrid di branch Eksperimen; dua jalur arsip penuh (BMTF+LZHF dan NCB1) telah lulus exact round-trip dan verify. Belum dipromosikan ke Stabil.

LZSS v15 sudah lulus 49/49 round-trip dan CI empat versi Python. Depth 64 menghemat 5.356 B pada payload LZSS mandiri di tujuh fixture sintetis, tetapi belum mengubah ukuran hybrid NCE. V15 tetap eksperimen dan tidak mengubah jalur produksi.

## Jalur versi dan rilis

- **Stabil**: source yang direkomendasikan untuk pengguna umum dan menjadi pembanding resmi.
- **Eksperimen**: patch pengembangan yang harus dibuktikan lebih baik daripada Stabil sebelum dipilih untuk rilis berikutnya.
- Penamaan historis seperti `1.4.3-alpha.1` tetap dipertahankan pada catatan lama agar riwayat dan tag tidak berubah. Penamaan jalur baru memakai **Stabil** atau **Eksperimen**, bukan label Alpha/Beta.

Aturan lengkap: [NCE Version Tracks](docs/architecture/NCE_VERSION_TRACKS_ID.md).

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

## Riset Drawing Text Engine

**Pembaruan 28 Desember 2026:** Drawing sekarang memiliki dua jalur eksperimen teks: DRW1 untuk token/grammar dan DPT1 Pattern Canvas untuk template baris + residual. Keduanya belum menjadi codec arsip NCE.

- [Status utama, arsitektur, hasil benchmark, dan roadmap Drawing](docs/research/DRAWING_TEXT_ENGINE_STATUS_ID.md)
- [Indeks dokumentasi riset](docs/research/README_ID.md)
- Source: `nce/experiments/drawing_v1.py` dan `nce/experiments/drawing_pattern_v1.py`

Benchmark terakhir menjalankan 168 kombinasi DPT1 (7 korpus × 3 profil × 2 layout × 2 mode kata × 2 mode numeric delta), semuanya exact round-trip. Konfigurasi terbaik pada korpus diagnostik adalah BALANCED + columnar + word ON + delta ON: rute terpilih 72.294 B vs 75.516 B untuk NCE langsung (hemat 3.222 B / 4,27%). Delta hanya berlaku pada columnar; opsi tetap OFF secara default dan belum diintegrasikan ke arsip NCE.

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
