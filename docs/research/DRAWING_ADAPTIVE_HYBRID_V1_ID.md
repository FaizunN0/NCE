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