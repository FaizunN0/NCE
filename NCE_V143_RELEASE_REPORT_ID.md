# Laporan Rilis NCE v1.4.3-alpha

Tanggal: 27 Desember 2026. Lingkungan uji: Linux x86-64, Python 3.13.5, toolchain GCC C11.

## Edisi

| Paket | Profil default | Chunk | Worker | Hasil tes pack + verify |
|---|---|---:|---:|---|
| Low-Memory | `low-memory` | 262,144 B | 1 | PASS |
| Balanced | `balanced` | 1,048,576 B | 1 | PASS |
| Maximum-Ratio | `maximum-ratio` | 4,194,304 B | 1 | PASS |
| Swarm Experimental | `swarm` | 262,144 B | 2 | PASS |

Semua edisi memakai engine, fitur, format arsip, dan codec ID yang sama. Pengujian dilakukan dengan membuat arsip dari setiap ZIP yang sudah diekstrak, memeriksa chunk size di header, lalu menjalankan `verify`.

## Tes

- Unit test dari Source ZIP: **44/44 PASS**.
- Test regressi native build concurrency: empat proses Python memaksa rebuild NWD1 native library secara bersamaan; seluruh proses sukses.
- Test ZIP CRC dan SHA-256 manifest: semua paket PASS.
- Semua paket berisi konfigurasi `nce_edition.json` yang tepat.

## Perubahan implementasi

Swarm mengungkap race saat beberapa proses melakukan kompilasi shared library yang sama dengan nama `.tmp.so` tetap. Wrapper native kini membuat path sementara unik dengan PID dan UUID untuk library serta build stamp, kemudian memakai `os.replace` untuk publikasi atomik.

## Batasan

- Ini rilis packaging, dokumentasi, konfigurasi edisi, dan perbaikan race build. Tidak ada perubahan codec ID, format arsip, atau klaim rasio kompresi baru.
- Linux x86-64 yang tervalidasi. Android/ARM/Termux, Windows, macOS, dan perangkat RAM rendah belum tervalidasi langsung.
- Maximum-Ratio bukan jaminan ukuran terkecil untuk semua input. Swarm tidak dijamin lebih cepat di semua perangkat.
