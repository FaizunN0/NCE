> **Status sinkronisasi repositori (27 Desember 2026):** README, changelog, panduan versi, metadata edisi, serta definisi workflow sudah masuk ke branch `main`. Source engine lengkap dan folder tes **belum tersedia di branch `main`**, sehingga checkout GitHub belum bisa dijalankan sebagai source lengkap. Paket Source ZIP v1.4.3 yang berisi engine dan tes sudah dibangun terpisah dan diverifikasi; sinkronisasi file sumber ke repositori masih berlangsung.

# Neuralese Compression Engine (NCE)

NCE adalah engine arsip terkompresi **lossless** berbasis format `.nce`, dengan penyimpanan berbentuk chunk dan indeks objek. Tujuannya bukan sekadar membungkus ZIP, tetapi membangun format dan codec sendiri yang dapat diverifikasi, diperbarui, dan dibaca per rentang.

**Status: alpha/eksperimental.** Hasil kompresi bergantung pada jenis data. Angka benchmark saat ini berasal dari korpus sintetis buatan untuk pengujian, bukan jaminan untuk semua file.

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

## Versi

- v1.3.0-alpha: format arsip berindeks dan codec 0–5.
- v1.4.0-alpha: TUI dan launcher.
- v1.4.1-alpha: encoder/decoder LZSS native C yang mempertahankan bitstream lama.
- v1.4.2-alpha: decoder ekspansi NWD1 native C.
- v1.4.3-alpha: sistem edisi, dokumentasi, patch notes, dan packaging otomatis. Format arsip tidak berubah.

Baca [README.md](README.md), [VERSIONS.md](VERSIONS.md), [CHANGELOG.md](CHANGELOG.md), [laporan rilis v1.4.3](NCE_V143_RELEASE_REPORT_ID.md), serta direktori [PATCH_NOTES](PATCH_NOTES).

## Validasi dan batasan

Hasil engine v1.4.2 sudah diuji di Linux x86-64. Android/ARM/Termux, Windows, macOS, data natural 1 GiB, fault injection saat proses tulis, dan audit keamanan independen belum divalidasi. Lihat [laporan tes](NCE_V14_TEST_REPORT_ID.md) dan [laporan benchmark](NCE_V14_BENCHMARK_REPORT_ID.md).

### Membuat ulang korpus benchmark sintetis

Agar paket unduhan tetap kecil, file korpus 15 MiB tidak digandakan ke setiap edisi. Buat ulang fixture sintetis buatan proyek saat perlu menjalankan benchmark:

```bash
python -B tools/generate_synthetic_corpus.py
python -B benchmarks/benchmark_compression_v13.py
```

Korpus yang dibuat ulang adalah fixture baru dan tidak boleh dianggap identik byte dengan korpus laporan benchmark terdahulu.
