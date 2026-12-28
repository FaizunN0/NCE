# Drawing Text Engine — status dan rancangan utama

**Diperbarui:** 28 Desember 2026  
**Cabang penelitian:** `experiment/drawing-v1`  
**Ruang lingkup aktif:** teks saja. Bukan image, video, audio, atau kompresi piksel.  
**Status:** prototipe penelitian; belum terintegrasi ke writer/reader arsip `.nce`.

Dokumen ini menjadi titik masuk utama untuk memahami tujuan, arsitektur, implementasi, benchmark, batasan, dan roadmap Drawing. Catatan DRW1 lama tetap dipertahankan sebagai riwayat, tetapi angka dan status terbaru dirangkum di sini.

## 1. Gagasan inti

Drawing adalah **mesin pengenal pola dan rekonstruksi teks**. Analogi RAW 4K yang diperkecil menjadi sketsa 140p lalu dikembalikan ke 4K menggambarkan alur:

- **RAW:** teks asli beserta setiap byte, spasi, tab, tanda baca, kapitalisasi, newline, dan urutannya.
- **Sketch / downscale:** representasi ringkas dari pola yang berulang seperti token, frasa, baris, dan blok.
- **Residual:** semua informasi yang tidak dapat dijelaskan dengan aman oleh pola, termasuk nilai yang berubah dan bagian unik.
- **Reconstruction / upscale:** menggabungkan sketch dan residual untuk membentuk ulang byte sumber.

Analogi itu tidak berarti detail boleh dibuang. Jika sebuah karakter atau nilai tidak bisa dipastikan dari pola, simpan sebagai residual. Decoder tidak boleh mengarang kata, memperbaiki ejaan, mengubah kalimat, atau menebak makna.

**Prinsip utama: prediksi boleh salah, rekonstruksi tidak boleh salah.** Jika detektor memilih template yang kurang cocok, encoder harus menyimpan perbedaan lengkap atau membatalkan transformasi. Output harus sama persis dengan RAW.

## 2. Pisahkan tebakan dari fakta

| Komponen | Tugas | Sifat |
|---|---|---|
| Detective / detector | Menemukan kemiripan, token, struktur, dan kandidat pola | Heuristik boleh digunakan |
| Predictor / painter | Memilih pola yang diperkirakan paling cocok | Prediksi boleh salah |
| Sketch encoder | Menulis template, dictionary, grammar, dan referensi | Harus deterministik |
| Residual encoder | Menyimpan seluruh nilai dan detail yang tidak diwakili sketch | Tidak boleh menghilangkan data |
| Reconstructor | Mengembangkan sketch + residual menjadi byte sumber | Deterministik, tanpa generasi bebas |
| Validator | Memeriksa batas, ukuran, referensi, checksum, dan hasil | Kegagalan harus ditolak |

### "Siapa yang menggambar?"

Dalam konteks teks, yang dicari adalah **pola atau gaya penulisan**, bukan identitas pribadi penulis. Ciri yang kelak dapat dianalisis antara lain bentuk baris, frekuensi kata, panjang kalimat, tanda baca, kapitalisasi, indentasi, nama field, dan pola pengulangan.

Versi sekarang belum memiliki pengenal gaya penulis atau model bahasa. Metadata FAST/BALANCED/MASTER hanya menandai konfigurasi pencarian encoder, bukan siapa pembuat dokumen atau seberapa pintar modelnya.

## 3. Arsitektur bertingkat yang dituju

| Tingkat | Unit | Contoh pola |
|---|---|---|
| 0 | Byte, karakter, whitespace | run dan pengulangan karakter |
| 1 | Token | kata, angka, delimiter, tanda baca |
| 2 | Frasa | rangkaian token yang berulang |
| 3 | Baris | pola log, CSV, JSONL, source code |
| 4 | Blok | kelompok baris atau record |
| 5 | Konteks lokal | hubungan pola antarbok yang berdekatan |

Tahapan ini adalah rancangan bertahap, bukan klaim bahwa seluruh tingkat sudah terimplementasi. Setiap tingkat harus menghasilkan kandidat yang dapat diukur dan dibandingkan. Tidak semua chunk perlu memakai semua tingkat.

## 4. Komponen mesin

### 4.1 Detective
Mengenali struktur tanpa mengubah data. Implementasi awal mencari token, baris, bagian literal, angka, nilai heksadesimal panjang, dan identifier campuran sesuai profil.

### 4.2 Pattern learner
Mengelompokkan struktur yang cukup mirip. Kemiripan saja tidak cukup: dua baris hanya boleh berbagi template jika seluruh perbedaannya dapat disimpan sebagai slot residual yang tervalidasi.

### 4.3 Predictor / Painter
Memilih template atau grammar yang diperkirakan menguntungkan. Prediktor harus melaporkan kandidat dan biaya; keputusan akhir memakai ukuran payload lengkap, bukan skor heuristik semata.

### 4.4 Sketch encoder
Menyimpan definisi pola satu kali dan referensi ke pola itu. Sketch dapat berupa dictionary atom, grammar node, atau template baris.

### 4.5 Residual encoder
Menyimpan nilai slot, token, whitespace, delimiter, baris, atau blok yang tidak dapat digantikan template. Residual adalah bagian wajib dari representasi lossless.

### 4.6 Reconstructor / Upscaler
Menggabungkan sketch dan residual secara deterministik. Tidak ada generasi bahasa bebas, parafrasa, koreksi ejaan, atau pemulihan berdasarkan perkiraan.

### 4.7 Validator
Memeriksa ukuran dan jumlah record, referensi template, tipe slot, batas ekspansi, CRC32, dan hash chunk tingkat arsip jika digunakan melalui NCE.

## 5. Implementasi yang tersedia

| Komponen | Lokasi | Kemampuan saat ini | Status |
|---|---|---|---|
| DRW1 grammar | `nce/experiments/drawing_v1.py` | Token UTF-8, vocabulary, grammar pasangan, root sequence, decoder | Eksperimen |
| DRW1 adaptive v1 | File yang sama | Budget 0–8 aturan | Eksperimen |
| DRW1 adaptive v2 | File yang sama | Hingga 24 aturan, shortlist 256 pasangan, tokenisasi sekali, grammar inkremental | Eksperimen |
| DPT1 Pattern Canvas | `nce/experiments/drawing_pattern_v1.py` | Template baris, slot angka/hex/ID, residual literal dan slot konstan, decoder exact | Eksperimen |
| DPT1 wire v2 | File yang sama | Residual columnar per template dan posisi slot; decoder tetap mendukung wire v1 | Eksperimen |
| DPT1 wire v3/v4 | File yang sama | Slot kata identifier-like UTF-8 opsional: v3 interleaved, v4 columnar | Eksperimen |
| DPT1 invariant folding | File yang sama | Nilai slot yang identik pada semua baris satu pola dipindah ke literal template | Eksperimen |
| DPT1 profiles | File yang sama | FAST, BALANCED, MASTER mengatur lebar deteksi | Eksperimen |
| Benchmark DPT1 | `benchmarks/suites/benchmark_drawing_pattern_v1.py` | Membandingkan DPT1 + NCE dengan NCE langsung pada 7 korpus | Diagnostik |

### Format transformasi

- **DRW1** adalah transformasi token/grammar. Wire version 1 dan 2 mempertahankan batas grammar lama; adaptive v2 dapat menghasilkan wire version 3 bila aturan melebihi delapan.
- **DPT1 wire v1** menyimpan residual slot secara berurutan per baris; **wire v2** menyimpan referensi baris lebih dulu lalu residual per kolom/template.
- **Wire v3** menambahkan slot kata identifier-like UTF-8 pada layout interleaved; **wire v4** menggabungkannya dengan layout columnar. Decoder mendukung wire v1–v4 dan menolak slot kata jika versi header tidak mengizinkannya.
- Slot kata diaktifkan dengan opsi eksplisit `categorical_words=True`; default tetap OFF agar profil lama tidak berubah.
- DPT1 juga melipat slot yang nilainya identik di seluruh kemunculan pola menjadi literal template, sehingga nilainya tidak perlu diulang sebagai residual.
- Keduanya bukan format arsip NCE dan bukan codec ID baru.
- Reader yang tidak mengenal versi transformasi baru harus menolak payload secara eksplisit.

## 6. Profil pelukis

| Profil | Detector saat ini | Tujuan trade-off |
|---|---|---|
| FAST | Angka desimal dan pola berulang dengan pencarian terbatas | Usaha pencarian lebih kecil |
| BALANCED | Menambah nilai heksadesimal panjang dan pencarian menengah | Kompromi cakupan dan biaya |
| MASTER | Menambah identifier alfanumerik campuran dan pencarian lebih luas | Cakupan lebih luas, biaya lebih tinggi |

Profil ini bukan kualitas semantik. MASTER tidak berarti lebih memahami makna. Semua profil harus byte-identik. Belum ada profil produksi yang ditetapkan.

## 7. Benchmark terakhir yang tersedia

CI terakhir pada Linux x86-64, Python 3.11; korpus diagnostik sintetis dengan target 64 KiB. Seluruh workflow matrix Python 3.10, 3.11, 3.12, dan 3.13 lulus pada [GitHub Actions run 52336943088](https://github.com/FaizunN0/NCE/actions/runs/52336943088). Snapshot 84 kasus tersedia di [drawing_pattern_categorical_word_ab_20261228.json](../../benchmarks/results/drawing_pattern_categorical_word_ab_20261228.json).

### 7.1 DPT1 Pattern Canvas: layout dan categorical-word A/B

Benchmark membandingkan tujuh korpus, tiga profil painter, dua layout residual, dan dua mode categorical words (OFF/ON): total **84 kasus**. Semua 84 kasus exact round-trip. Slot kata diuji untuk token identifier-like UTF-8; opsi ON menghasilkan wire v3/v4 hanya jika template yang dipilih benar-benar memakai slot kata. Opsi OFF tetap menghasilkan wire v1/v2.

Baseline NCE langsung pada tujuh korpus berjumlah 75.516 B. Angka kandidat adalah hasil lengkap Pattern + inner NCE, dengan fallback langsung NCE bila transformasi tidak dipilih.

| Profil | Layout | Words OFF | Words ON |
|---|---|---:|---:|
| FAST | Interleaved | 76.557 B (+1.041) | 76.729 B (+1.213) |
| FAST | Columnar | 76.441 B (+925) | 76.341 B (+825) |
| BALANCED | Interleaved | 75.922 B (+406) | 76.256 B (+740) |
| BALANCED | Columnar | 75.970 B (+454) | 76.022 B (+506) |
| MASTER | Interleaved | 75.868 B (+352) | 76.261 B (+745) |
| MASTER | Columnar | 75.921 B (+405) | 76.026 B (+510) |

Angka dalam kurung adalah selisih terhadap NCE langsung; tanda plus berarti kandidat lebih besar. Tidak ada konfigurasi yang menang secara agregat. OFF memberi hasil agregat lebih kecil pada lima dari enam pasangan profil/layout; satu-satunya pengecualian adalah FAST-columnar, yang ON lebih kecil 100 B daripada OFF, tetapi tetap 825 B lebih besar dari baseline.

**Dampak per korpus:**
- Repeated text dan Python source: kandidat Pattern + NCE lebih kecil dari NCE langsung pada seluruh enam kombinasi OFF maupun ON.
- CSV: OFF menang pada 3/6 kombinasi; ON menang pada 6/6 dan memperbesar penghematan kandidat pada korpus ini.
- Multilingual: OFF menghemat 377 B pada semua enam kombinasi; ON masih lebih kecil dari NCE langsung, tetapi hanya menghemat sekitar 150–158 B. Pada mode ON, selector keseluruhan memilih Grammar + NCE sebagai jalur yang lebih kecil.
- Structured JSONL dan logs: tidak ada kombinasi yang mengalahkan NCE langsung; random selalu fallback langsung.

Waktu transform total per kelompok berada pada rentang 0,081–0,132 s; peak RSS kelompok sekitar 29,4–30,7 MB. Angka RSS adalah puncak proses terisolasi, bukan alokasi Drawing saja atau kebutuhan RAM minimum perangkat.

**Keputusan:** categorical words dipertahankan sebagai opsi eksperimen dan **OFF secara default**. Ia berguna secara terarah untuk CSV, tetapi belum meningkatkan rasio agregat dan memperbesar sebagian korpus lain. Wire v1/v2 tetap menjadi jalur default; v3/v4 hanya dipakai saat opsi diaktifkan dan slot kata terpilih.

### 7.2 DRW1 adaptive v2

Benchmark 12 file dokumentasi dan source code NCE, chunk 64 KiB:

| Jalur | Total payload |
|---|---:|
| NCE langsung | 30.060 B |
| DRW1 adaptive lama + NCE | 40.108 B |
| DRW1 adaptive v2 + NCE | 40.146 B |

Tidak ada chunk pada sampel ini yang dimenangkan DRW1. Adaptive v2 juga 38 byte lebih besar daripada adaptive lama secara agregat. Memperluas jumlah grammar rule saja belum memperbaiki kompresi.

### 7.3 Cara membaca angka
1. Exact round-trip adalah syarat kebenaran, bukan bukti rasio kompresi yang baik.
2. Banyak template bukan keberhasilan jika template dan residual lebih besar daripada teks aslinya.
3. Kemenangan beberapa korpus tidak cukup jika total gabungan memburuk.
4. Data sintetis bukan jaminan untuk dokumen alami, file kecil, file campuran, atau file yang sudah terkompresi.
5. Profil lebih lambat tidak otomatis lebih akurat; semua profil tetap wajib 100% exact.

## 8. Metrik evaluasi wajib

| Metrik | Definisi |
|---|---|
| Exactness | Persentase output yang byte-identik; target 100% |
| Detector precision | Proporsi pola yang diterima dan benar-benar cocok dengan template |
| Detector coverage | Bagian pola berulang yang berhasil ditemukan |
| Residual ratio | Byte residual / byte RAW |
| Sketch overhead | Byte template, dictionary, grammar, referensi, dan descriptor |
| Complete payload | Semua byte transform dan framing yang diperlukan |
| Encode time | Detector, search, sketch, residual, dan inner NCE secara terpisah |
| Decode time | Reconstruction dan validasi |
| Peak RSS | Puncak RAM proses benchmark terisolasi |
| Stability | Perilaku pada input kosong, kecil, besar, rusak, dan berentropi tinggi |

Ukuran penentu adalah **complete payload Drawing + NCE** dibanding **complete payload NCE langsung** pada byte input yang sama.

## 9. Roadmap text-only

### Tahap A — Stabilkan Pattern Canvas
- Tambahkan korpus teks alami dengan asal dan lisensi jelas.
- Uji whitespace, tab, CRLF/LF, Unicode gabungan, token panjang, baris tanpa newline, dan baris campuran.
- Ukur precision/coverage detector dan residual ratio per tipe pola.
- Hindari template yang total biaya sketch + residual-nya lebih besar.

### Tahap B — Multi-scale text sketch
- Tingkatkan pola token dan frasa sebelum pola baris.
- Kelompokkan record berdasarkan struktur, bukan kemiripan string saja.
- Tambahkan template blok dan referensi lokal dengan batas memori eksplisit.
- Uji pola lintas chunk tanpa membuat decoder bergantung pada seluruh arsip.

### Tahap C — Writer-style fingerprint
- Analisis panjang kalimat, distribusi token, tanda baca, kapitalisasi, indentasi, dan format.
- Gunakan ciri tersebut sebagai petunjuk pemilihan model/template, bukan untuk mengubah makna.
- Jangan mengklaim dapat mengidentifikasi manusia dari teks.

### Tahap D — Prediction with correction
- Uji prediksi token, frasa, atau struktur berdasarkan konteks lokal.
- Ukur salah prediksi, biaya residual, dan waktu pencarian.
- Jika prediksi tidak pasti atau memperbesar payload, simpan literal atau batalkan transformasi.
- Decoder menggunakan data tersimpan, bukan menebak ulang.

### Tahap E — Gerbang integrasi
Integrasi hanya dipertimbangkan setelah ada penghematan lengkap yang konsisten pada korpus alami independen dan beberapa ukuran chunk, waktu encode/decode layak, RSS terkendali, serta desain kompatibilitas reader yang jelas.

## 10. Batasan dan keputusan

- Fokus aktif hanya teks UTF-8 dan struktur teks. Gambar, video, audio, dan piksel tidak termasuk roadmap aktif.
- Belum ada model bahasa atau model machine learning terlatih di Drawing.
- Belum ada pemahaman semantik bahasa umum.
- FAST/BALANCED/MASTER bukan identitas penulis.
- DRW1 dan DPT1 belum diintegrasikan ke writer/reader arsip `.nce`.
- Default encoder NCE dan format arsip tidak berubah.
- Hasil benchmark belum membuktikan Drawing menang agregat.
- Android/ARM ditunda.

## 11. Tes dan benchmark

Jalankan dari root repository, tanpa PIP:

```bash
python -B -m unittest tests.unit.test_drawing_v1 -v
python -B -m unittest tests.unit.test_drawing_adaptive_v1 -v
python -B -m unittest tests.unit.test_drawing_adaptive_v2 -v
python -B -m unittest tests.unit.test_drawing_pattern_v1 -v
python -B -m unittest tests.unit.test_hybrid_selector_v1 -v
python -B benchmarks/suites/benchmark_drawing_v2.py --chunk-size 65536
python -B benchmarks/suites/benchmark_drawing_pattern_v1.py --size 65536 --profiles fast,balanced,master
```

## 12. Riwayat dan source

- [DRW1 awal](DRAWING_V1_EXPERIMENT_ID.md)
- [DRW1 adaptive + hybrid](DRAWING_ADAPTIVE_HYBRID_V1_ID.md)
- [Benchmark Drawing v2](../../benchmarks/suites/benchmark_drawing_v2.py)
- [Benchmark Pattern Canvas](../../benchmarks/suites/benchmark_drawing_pattern_v1.py)
- [Source DRW1](../../nce/experiments/drawing_v1.py)
- [Source DPT1](../../nce/experiments/drawing_pattern_v1.py)
- [Tes DPT1](../../tests/unit/test_drawing_pattern_v1.py)
- [Provenance korpus](../benchmarks/CORPUS_PROVENANCE_ID.md)

---

**Keputusan saat ini:** Drawing dikembangkan sebagai text pattern detector + sketch + exact residual + deterministic reconstruction. Prioritasnya meningkatkan deteksi struktur, efisiensi residual, presisi, kecepatan, timing, dan penggunaan memori tanpa mengubah satu byte pun dari teks sumber.
