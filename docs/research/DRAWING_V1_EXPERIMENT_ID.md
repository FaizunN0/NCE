# Drawing v1 — eksperimen graf struktur lossless

**Status:** eksperimental, belum diaktifkan di writer \`.nce\` standar.

Drawing menguji gagasan memetakan token dan struktur berulang sebelum data masuk ke codec NCE yang sudah ada. Ia bukan NLP generatif dan tidak menebak ulang kalimat. Jalur akar selalu menyimpan urutan simbol asli, sedangkan decoder hanya memperluas kamus dan aturan grammar yang tersimpan.

## Representasi

1. **Surface tokenizer** memisahkan atom kata/tanda baca dan spasi yang melekat. Ejaan, kapitalisasi, tanda baca, whitespace, dan urutan dipertahankan.
2. **Vocabulary** menyimpan atom yang memang menguntungkan bila dipakai sebagai referensi. Atom sekali pakai tetap ditulis inline agar kamus tidak membayar biaya untuk kata unik.
3. **Grammar graph** menyimpan pasangan atom/struktur berulang sebagai node baru \`N -> (A, B)\`. Node dibuat berurutan dan hanya boleh merujuk terminal atau node sebelumnya, sehingga graf selalu DAG tanpa siklus.
4. **Root sequence** mempertahankan urutan permukaan. Referensi grammar ditulis sebagai ID; token langka tetap inline.
5. Decoder membangun ulang byte UTF-8, memeriksa ukuran, jumlah atom, batas ekspansi, dan CRC32. Pada \`.nce\`, hash SHA-256 chunk tetap menjadi pemeriksaan integritas luarnya.

\`inspect()\` juga menampilkan petunjuk edge \`LOCATIVE\` untuk pola permukaan Indonesia \`di/Di + whitespace + kata\`. Ini hanya anotasi diagnostik heuristik; decoder tidak bergantung pada analisis makna atau anotasi tersebut. Dengan demikian, salah klasifikasi relasi tidak dapat mengubah hasil rekonstruksi.

## Penggunaan dalam eksperimen

Modul \`nce/experiments/drawing_v1.py\` menghasilkan transformasi biner \`DRW1\`. Transformasi ini kemudian dikompres memakai pipeline kandidat NCE yang sama seperti input langsung. Benchmark membandingkan jumlah byte payload lengkap:

- baseline: codec NCE terbaik untuk chunk asli;
- Drawing: \`u32(panjang DRW1) + codec NCE terbaik(DRW1)\`.

Header chunk \`.nce\` di luar kedua kandidat sama, jadi tidak memengaruhi perbandingan. Kandidat Drawing hanya dipilih oleh benchmark bila payload akhirnya lebih kecil. Implementasi ini **belum mengubah format arsip atau menambahkan codec ID baru**, untuk menjaga kompatibilitas reader lama selama eksperimen.

Jalankan dari root repository:

\`\`\`bash
python -B benchmarks/suites/benchmark_drawing_v1.py --include-generated
python -B -m unittest tests.unit.test_drawing_v1 -v
\`\`\`

Gunakan korpus sintetis dengan provenance jelas. Data biner atau teks UTF-8 tidak valid otomatis tidak eligible. Ukuran input eksperimen dibatasi sesuai batas chunk NCE dan pembatas resource Drawing.

## Hasil awal terukur

Pengukuran lokal memakai backend native yang tersedia, ukuran chunk 1 MiB, dan tiga korpus sintetis buatan proyek masing-masing 5 MiB. Ini adalah hasil pengembangan pada fixture sintetis, bukan jaminan untuk data pengguna.

| Korpus | Payload NCE langsung | Payload terpilih | Pengurangan tambahan | Chunk Drawing menang |
|---|---:|---:|---:|---:|
| JSONL sintetis | 4.257 B | 4.166 B | 91 B (2,14%) | 5/5 |
| Markdown sintetis | 4.485 B | 4.373 B | 112 B (2,50%) | 5/5 |
| Kalimat sintetis | 4.201 B | 4.112 B | 89 B (2,12%) | 5/5 |

Ketiga eksperimen round-trip tepat byte-per-byte. Pada pengukuran ini waktu encode total Drawing (transform + kompresi inner) masing-masing sekitar 2,02 s, 1,53 s, dan 1,56 s, sedangkan encode baseline langsung sekitar 2,84 s, 2,64 s, dan 2,42 s. Waktu ini hanya berlaku pada mesin dan sesi pengukuran tersebut; belum merupakan benchmark lintas perangkat.

Contoh empat kalimat dari rancangan awal berukuran 136 byte. Direct NCE menghasilkan payload 135 byte; Drawing tidak dipilih karena tidak lebih kecil. Ini perilaku yang diharapkan untuk teks pendek: tidak memaksakan transformasi yang justru menambah overhead.

Dokumen hasil lengkap dan hash input tersimpan pada \`benchmarks/results/drawing_v1_v1.json\`.

## Batasan dan langkah lanjut

- Aturan grammar v1 dibatasi dua node tambahan per chunk sebagai kompromi performa/ukuran; konfigurasi empat node diuji terpisah dan memberi tambahan penghematan kecil, tetapi waktu transformasinya lebih tinggi.
- Pola relasi semantik masih berupa anotasi terbatas, bukan parser bahasa Indonesia umum.
- Belum diuji pada korpus natural besar, log campuran, source code, PDF hasil ekstraksi, maupun perangkat Android/ARM.
- Belum terintegrasi sebagai codec arsip. Integrasi baru layak dilakukan setelah uji pada korpus natural yang lebih beragam, pengukuran RAM/latensi di perangkat rendah, dan pembuktian bahwa biaya transformasi sepadan dengan penghematan.
- Semua fallback harus memilih payload NCE biasa saat Drawing tidak menang. Kualitas lossless tidak boleh dikorbankan untuk rasio.
