# Drawing Adaptive + NCE Hybrid v1

**Status:** eksperimen terisolasi pada cabang experiment/drawing-v1. Belum menjadi codec arsip dan belum mengubah writer/reader .nce standar.

## 1. Adaptive grammar budget

Drawing v1 tetap memiliki perilaku default dua aturan melalui encode(raw). Eksperimen baru menambahkan:

- encode(raw, max_rules=N) untuk menguji satu batas aturan tertentu;
- encode_adaptive(raw, max_rules=8) untuk mencoba budget 0 sampai 8 dan memilih payload DRW1 terkecil;
- DRW1 v1 tetap dibatasi dua aturan. Jika stream benar-benar memakai lebih dari dua aturan, encoder menandainya sebagai DRW1 v2; decoder baru menerima v1 (maksimal dua aturan) dan v2 (maksimal delapan aturan). Reader v1 lama akan menolak v2 secara eksplisit, bukan menafsirkan format yang tidak dikenalnya.

Pemilihan ukuran memakai representasi DRW1 lengkap, bukan skor heuristik saja. Perubahan versi hanya terjadi bila jumlah aturan grammar aktual melebihi batas v1. Bila beberapa budget menghasilkan ukuran yang sama, budget pertama (aturan lebih sedikit) dipilih untuk menghindari pekerjaan decoder yang tidak diperlukan.

Pencarian ini sengaja bersifat opt-in. Pemanggilan encode() tanpa parameter tetap memakai dua aturan agar hasil v1 stabil. Biaya komputasi pencarian adaptive harus diukur; ia menjalankan encoder untuk beberapa budget dan bisa lebih lambat daripada mode tetap.

## 2. Hybrid selector

Modul nce/experiments/hybrid_selector_v1.py menyediakan selector per chunk dengan encoder/decoder NCE yang diinjeksi. Ini membuat selector dapat diuji memakai backend Python maupun native tanpa menambah dependency pihak ketiga.

Kandidat yang dibandingkan:

1. **NCE langsung:** ukuran payload codec NCE terbaik pada chunk asli.
2. **Drawing + NCE:** ukuran payload codec NCE terbaik pada transformasi DRW1, ditambah descriptor empat byte untuk panjang transformasi.

Drawing hanya dipilih bila kandidat lengkapnya benar-benar lebih kecil. Jika Drawing tidak eligible, membesar, atau seri, selector memilih NCE langsung. Decoder eksperimental memeriksa ukuran output dan CRC32.

Empat byte tersebut adalah biaya descriptor untuk prototipe, bukan perubahan format arsip. Saat integrasi .nce dirancang, descriptor harus digabung ke metadata chunk yang sudah ada atau dihitung ulang agar tidak terjadi hitung ganda.

## 3. Benchmark lintas ukuran chunk

Jalankan dari root repository:

    python -B -m unittest tests.unit.test_drawing_adaptive_v1 -v
    python -B -m unittest tests.unit.test_hybrid_selector_v1 -v
    python -B benchmarks/suites/benchmark_drawing_adaptive_v1.py --self-test --chunk-sizes 4096,16384
    python -B benchmarks/suites/benchmark_drawing_adaptive_v1.py --include-generated --chunk-sizes 65536,262144,1048576

Laporan mencatat ukuran payload baseline, kandidat Drawing, payload terpilih, jumlah kemenangan, distribusi aturan, waktu encode/decode, serta peak alokasi Python dari tracemalloc.

**Peringatan memori:** tracemalloc mengukur alokasi yang dikelola Python. Angka tersebut bukan RSS proses dan tidak mencakup alokasi internal backend native. Peak RSS per proses masih perlu diukur dengan proses benchmark terisolasi pada lingkungan target.

## 4. Batasan pengujian

- Hasil awal Drawing v1 yang tercatat sebelumnya berasal dari korpus sintetis proyek. Hasil itu tidak boleh digeneralisasi ke semua dokumen.
- Adaptive search kini punya batas delapan aturan, tetapi belum ada klaim bahwa delapan aturan selalu optimal atau lebih cepat.
- Belum ada pengukuran RSS per chunk yang terisolasi.
- Belum ada corpus natural multibahasa yang cukup luas untuk mengukur konsistensi.
- Belum dilakukan uji Android/ARM; pengujian tersebut masih ditunda.
- Selector ini adalah logika penelitian, bukan format arsip interoperabel.

## 5. Gerbang sebelum integrasi

Integrasi ke format arsip utama baru dipertimbangkan setelah:

1. korpus natural dan data campuran menunjukkan penghematan stabil di beberapa ukuran chunk;
2. waktu encode/decode dan penggunaan memori terukur, termasuk native RSS;
3. semua output lolos round-trip byte-identik dan pengujian data rusak;
4. descriptor dan identitas strategi dirancang kompatibel dengan pembaca arsip lama;
5. hasil Hybrid lebih baik daripada NCE langsung setelah seluruh metadata dan biaya komputasi dihitung.

main tetap menjadi baseline dan tidak diubah oleh eksperimen ini.

## 6. Drawing adaptive v2 (experimental wide search)

The next experiment adds encode_adaptive_v2() without changing the default encode() or the existing 0..8-rule encode_adaptive() behavior.

- Searches up to 24 grammar rules.
- Expands the frequent-pair shortlist from 24 to 256 candidates.
- Tokenizes the source once, then advances the grammar incrementally rather than rebuilding it independently for every rule budget.
- Serializes every candidate state and chooses the smallest complete Drawing payload; heuristic scores only decide which pair to try next.
- Uses DRW1 wire version 3 only when the selected stream requires more than eight grammar rules. The decoder validates the v3 rule limit and exact output CRC/size. Readers that only understand versions 1 or 2 must reject v3 explicitly.

The v2 encoder remains opt-in and is not connected to the NCE archive writer. The benchmark compares direct NCE, the previous adaptive Drawing search, and the wider search against checked-in NCE source and documentation files. It records actual nested payload bytes including the four-byte transform-length descriptor, transform time, selected route counts, encode/decode time and exact round-trip status.

Run:

    python -B -m unittest tests.unit.test_drawing_adaptive_v2 -v
    python -B benchmarks/suites/benchmark_drawing_v2.py --chunk-size 65536

Repository files are reproducible development fixtures, not a representative substitute for independently sourced natural text, binary, compressed, encrypted or mixed user files. Do not promote the new encoder based only on this corpus. Integration requires broader independent corpora, measured RSS on target devices, decode timing, compatibility planning and a repeatable win after full metadata costs.


## 9. Drawing Pattern Canvas v1: painter, sketch and residual

The user-facing Drawing analogy is implemented first as an experimental structured-text transform:

- **Detective:** scans line/token structure and identifies stable literals plus bounded variable fields (decimal values, long hexadecimal values, and mixed alphanumeric IDs depending on profile).
- **Painter/profile:** FAST, BALANCED and MASTER control detection breadth and candidate-search effort. These profiles do not trade away byte accuracy.
- **Downscale/sketch:** repeated line structures become compact templates; a line reference identifies the template.
- **Residual:** every changing field value is stored verbatim, and any line that does not match a selected template is stored as a literal residual.
- **Upscale/reconstruction:** decoder expands template literals and exact field values, then checks original size and CRC32.

The format identifies the deterministic DPT1 algorithm version and painter profile ID. That ID describes the encoder profile, not the human author of the source document. No language model, external weights or pip package is required.

The transform is a research pre-transform, not an integrated .nce codec. A complete nested-NCE comparison includes the four-byte transformed-length descriptor. It must beat direct NCE to be selected. Exact reconstruction does not mean the profile has semantic understanding; the current detector recognizes structural text patterns only.

Run:

    python -B -m unittest tests.unit.test_drawing_pattern_v1 -v
    python -B benchmarks/suites/benchmark_drawing_pattern_v1.py --size 65536 --profiles fast,balanced,master

The initial target corpora are repeated prose, JSONL-like records, CSV, source code, logs, multilingual UTF-8 and random bytes. Report exactness, template/residual counts, complete candidate bytes, encode/decode timing and process RSS. Do not use generated fixture wins as guarantees for arbitrary input.
