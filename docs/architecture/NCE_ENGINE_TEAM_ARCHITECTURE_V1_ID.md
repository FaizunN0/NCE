# Arsitektur Tim Engine NCE — Rancangan v1

**Status:** rancangan arsitektur; belum menjadi router produksi.
**Cabang:** `experiment/drawing-v1`.
**Prinsip:** satu format arsip NCE, beberapa engine spesialis, satu coordinator.

## 1. Tujuan

NCE tidak perlu berubah menjadi empat aplikasi atau empat format arsip. NCE tetap satu engine arsip yang memakai chunk, object ID, index, deduplikasi, hash, dan reader yang kompatibel. Di dalamnya, empat peran kompresi dapat bekerja sama pada satu chunk sesuai jenis data dan anggaran resource.

Keempat peran adalah pembagian tanggung jawab logis. Implementasi saat ini masih berupa kumpulan codec dan transform yang dipanggil worker hybrid; **belum ada empat engine independen dengan scheduler dan lifecycle lengkap**.

## 2. Empat peran engine

| Peran | Tanggung jawab | Fondasi yang sudah ada | Status |
|---|---|---|---|
| **1. Core / General Engine** | Baseline byte-level, kompresi umum, fallback RAW | LZSS, LZHF, RAW | Aktif pada worker chunk |
| **2. Dictionary / Lexical Engine** | Menangkap kata/token yang berulang dan mengurangi representasi literal | NWD1 + LZHF | Aktif sebagai kandidat native |
| **3. Block Transform Engine** | Mengubah susunan data agar entropy coder lebih efektif | BMTF + LZHF, NCB1 | Aktif sebagai kandidat native |
| **4. Structural / Predictive Engine** | Mendeteksi struktur tingkat lebih tinggi dan menyimpan residual koreksi | Drawing, Math Delta, Context Predictor | Eksperimen terpisah; belum aktif di writer arsip |

### Posisi native C

**C bukan engine kelima.** C adalah backend lintas-engine untuk algoritma yang memiliki implementasi native. Misalnya, LZSS C menjalankan peran Core; BMTF C menjalankan peran Block Transform. Python tetap menjadi control plane, fallback portabel, pembanding kebenaran, dan tempat koordinasi.

```
                     NCE Archive Coordinator
                  /          |           \
             Core         Dictionary       Block Transform
              |                |                  |
          LZSS/LZHF           NWD1              BMTF/NCB1
              \                |                  /
               \               |                 /
                Structural / Predictive Engine
                     Drawing / Delta / Context

             Python control plane + optional native C backends
```

Diagram ini menunjukkan tanggung jawab, bukan urutan wajib atau empat proses yang selalu menyala bersamaan.

## 3. Kontrak kandidat bersama

Setiap engine bekerja pada input chunk terbatas. Engine tidak menulis file arsip, tidak mengubah object index, dan tidak memodifikasi object ID. Ia hanya menghasilkan kandidat atau menyatakan tidak layak.

Kontrak kandidat yang dituju:

| Field | Arti |
|---|---|
| `engine_name`, `role` | Identitas peran dan implementasi |
| `codec_or_transform_id`, `version` | Decoder yang dibutuhkan; versi wajib eksplisit |
| `payload`, `descriptor_bytes` | Byte yang benar-benar disimpan, termasuk deskriptor transform |
| `original_size`, `expected_intermediate_size` | Batas rekonstruksi yang dideklarasikan |
| `source_crc32` / hash | Pemeriksaan hasil terhadap input |
| `encode_ns`, `decode_ns` | Biaya waktu yang terukur |
| `peak_memory_estimate`, `max_working_set` | Kebutuhan RAM sementara |
| `decoder_available`, `compatibility_floor` | Apakah reader yang sesuai tersedia |

Setiap decoder harus memvalidasi ukuran, batas ekspansi, jenis versi, dan checksum. Prediksi boleh gagal; rekonstruksi tidak boleh berubah satu byte pun.

Codec ID 0–5 yang sudah digunakan arsip tidak boleh dialihkan. Transform eksperimen tetap berada di luar writer sampai decoder identity, versi, fixture kompatibilitas, dan hasil korpus independen siap.

## 4. Coordinator dan cara kolaborasi

Coordinator bertanggung jawab untuk:

1. Membagi input menjadi chunk dan menjaga object identity.
2. Menjalankan scouting ringan, bukan mengompres semua kandidat secara penuh secara membabi buta.
3. Selalu memasukkan Core/NCE sebagai baseline.
4. Memilih engine spesialis berdasarkan sinyal data dan batas resource.
5. Mengukur ukuran total kandidat, termasuk descriptor dan payload inner NCE.
6. Memilih ukuran akhir terkecil; tie tetap memilih NCE langsung.
7. Menjalankan decode verifikasi pada pengujian, lalu menyerahkan pemenang ke writer.
8. Menulis archive record, index, dedup map, dan hash hanya dari coordinator.

### Anggaran eksekusi

- **Low-Memory:** Core wajib; spesialis dijalankan bergiliran dengan satu kandidat tambahan pada satu waktu.
- **Balanced:** Core dan spesialis yang diprediksi relevan; concurrency dibatasi oleh ukuran chunk dan memory budget.
- **Maximum-Ratio:** lebih banyak kandidat boleh diuji, tetapi output lengkap tetap harus menang setelah seluruh biaya metadata dihitung.
- **Swarm:** parallelisme utama dilakukan antar-chunk independen. Menyalakan empat transform berat untuk chunk yang sama bisa menaikkan peak RSS dan mengurangi throughput.

Worker saat ini sudah memberi fondasi penting: kandidat dinilai per chunk dan coordinator menulis arsip. Worker v2 mengurangi jumlah payload kandidat yang ditahan sekaligus, tetapi satu benchmark 1 MiB sebelumnya tidak menunjukkan penurunan RSS terukur. Jadi pengelolaan RAM harus dibuktikan ulang, bukan diasumsikan.

## 5. Mengapa tidak semua engine dijalankan bersamaan?

Empat engine aktif sesuai peran bukan berarti setiap chunk harus melewati empat algoritma termahal. Biaya kompresi bisa meningkat sementara ukuran arsip tetap sama karena spesialis kalah dari kandidat lain.

Contoh hasil diagnostik:

- NCE hybrid memilih NCB1 untuk repeated-text, JSONL, Python source, dan multilingual pada satu fixture; BMTF+LZHF dipilih untuk CSV/logs; RAW untuk random.
- LZSS v15 chain-search memperkecil payload LZSS mandiri, tetapi tidak mengubah ukuran hybrid archive pada tujuh fixture karena worker tetap memilih kandidat yang lebih kecil.
- LZHF depth 1024 memberi penghematan total hanya 138 B pada tujuh fixture dibanding depth 128, dengan waktu encode gabungan naik dari sekitar 0,411 s menjadi 0,449 s.

Artinya coordinator perlu mengetahui kapan engine memang relevan, bukan sekadar menjalankan lebih banyak mesin.

## 6. Fondasi arsip dan diferensiasi bongkar-pasang

NCE memakai object/chunk index dan API untuk membaca object atau rentang. Jalur `NCEWriter.append_existing()` menyiapkan generation baru dengan memuat katalog/index; payload chunk lama tidak perlu diekstrak dan dikompres ulang hanya untuk menambahkan generation. Perubahan harus dipublikasikan melalui jalur temporary-copy/atomic commit yang disediakan editor.

Batas yang perlu dinyatakan:

- Membaca atau mengekstrak satu object/range tidak sama dengan mendekompresi seluruh arsip.
- Object yang byte-nya benar-benar berubah tetap membutuhkan pengodean ulang pada chunk yang berubah.
- `compact` pada dasarnya menulis ulang archive layout dan dapat memproses ulang data.
- Workspace v0 sudah mendemonstrasikan manifest file/folder, list, verify, extract, dan unpack, tetapi masih eksperimen dan belum menjadi API editor path-level produksi.
- Format khusus NCE adalah batas kompatibilitas, bukan enkripsi atau perlindungan terhadap pembacaan oleh implementasi lain.

Jadi keunggulan random-access/editability adalah arah produk yang nyata, tetapi klaim perintah add/replace/delete tingkat path perlu menunggu Workspace editor yang stabil.

## 7. Prioritas pengembangan

| Urutan | Fokus | Alasan |
|---:|---|---|
| 1 | Naikkan kualitas kandidat Block Transform (BMTF/NCB1) | Kandidat ini sering menang pada benchmark hybrid saat ini |
| 2 | Ukur dan pilih profil LZSS/LZHF dengan budget | Perbaikan codec langsung belum tentu mengubah ukuran hybrid |
| 3 | Bentuk scheduler empat peran berbasis scouting dan memory budget | Menghindari kerja ganda dan lonjakan RAM |
| 4 | Hubungkan Structural/Predictive secara bertahap melalui kontrak kandidat | Drawing/Delta/Context belum stabil untuk writer |
| 5 | Perkuat append/editor Workspace dan tes pemulihan per-object | Mengembangkan pembeda random-access/editability NCE |

Gerbang promosi setiap engine: exact round-trip, old-reader/new-reader compatibility, payload lengkap lebih kecil pada korpus yang relevan, throughput yang masuk akal, peak RSS yang terukur, serta stabilitas file rusak dan batas ukuran.

## 8. Batas klaim

NCE belum unggul dari semua kompresor publik dalam rasio atau kecepatan. Hasilnya sangat bergantung pada isi data, chunk size, codec, dan resource. Tujuan tim engine adalah membuat pemilihan spesialis yang terukur sambil menjaga arsip tetap lossless dan dapat dibongkar per object/chunk tanpa membangun ulang semua payload yang tidak berubah.

**Keputusan saat ini:** empat peran disepakati sebagai arah arsitektur. Implementasi masih bertahap; native C tetap backend lintas-engine, bukan mesin kelima.
