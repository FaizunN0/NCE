# NCE Math Model — Lossless Decision Layer v1

**Status:** eksperimen diagnostik dan pemilihan biaya. Modul ini belum menjadi codec dan tidak mengubah satu byte pun dari data sumber.

## 1. Batas matematis kompresi lossless

Kompresi lossless harus memungkinkan decoder mengembalikan representasi byte asli dengan tepat. Tidak ada pemetaan satu-ke-satu yang dapat memendekkan setiap kemungkinan input: bila seluruh string N-byte dipetakan ke output yang selalu lebih pendek dari N byte, jumlah output yang tersedia lebih sedikit daripada jumlah input. Karena itu, beberapa input wajib tetap sama besar atau menjadi lebih besar setelah overhead.

Penghematan besar dimungkinkan ketika sumber memiliki redundansi yang bisa direpresentasikan lebih murah: pengulangan byte/kata/frasa, struktur berulang, blok identik, pola jarak, distribusi simbol yang tidak merata, atau data yang dapat direkonstruksi dari basis yang ikut disimpan.

Target kita adalah mendekati kebutuhan informasi data yang memang berulang, bukan mengklaim bahwa data acak 10 GB dapat selalu dipadatkan menjadi ukuran kecil. Decoder harus tetap memiliki seluruh informasi yang diperlukan untuk pemulihan.

## 2. Pengukuran statistik

Modul nce/experiments/math_model_v1.py menghitung:

- Entropi nol-orde H0 per byte, dari frekuensi 256 nilai byte;
- entropi kondisional orde satu H1, dari pasangan byte berurutan;
- estimasi sederhana biaya penyimpanan tabel frekuensi H0 dan tabel transisi H1.
- jumlah pasangan byte unik, jumlah run, dan panjang run maksimum;
- rasio pengulangan run dan profil kasar karakteristik blok.

Perkiraan entropy-only H0 dan H1 tidak sama dengan ukuran hasil kompresi. Model, tabel, header, framing, konteks yang belum teramati, dan biaya CPU/RAM tetap harus dibayar. Karena itu laporan juga menyediakan estimasi tabel frekuensi eksplisit yang sederhana. Estimasi tabel ini bukan format coding final, tetapi mencegah angka seperti H1 = 0 bit/byte disalahartikan sebagai output satu byte. Statistik ini hanya membantu memahami sumber dan menyusun eksperimen yang lebih terarah.

Benchmark:

    python -B -m unittest tests.unit.test_math_model_v1 -v
    python -B benchmarks/suites/benchmark_math_model_v1.py --self-test --chunk-sizes 4096,16384,65536
    python -B benchmarks/suites/benchmark_math_model_v1.py --include-generated

## 3. Optimasi sebagai masalah multi-kriteria

Setiap kandidat harus lebih dahulu lolos round-trip byte-identik. Setelah itu, kandidat diukur dengan vektor:

    C = (payload_bytes, encode_time, decode_time, peak_memory)

Pareto frontier mempertahankan kandidat yang tidak didominasi pada semua ukuran biaya. Pemilih dengan batas CPU/RAM memilih payload terkecil di antara kandidat yang memenuhi batas tersebut. Kandidat lossy atau yang belum lolos rekonstruksi tidak boleh masuk ke seleksi.

Ini lebih sehat daripada mengejar rasio saja: kompresi yang hanya menghemat sedikit byte tetapi membutuhkan CPU/RAM berlebihan dapat ditolak oleh anggaran sistem.

## 4. Integrasi dengan Drawing, Delta, dan Hybrid

Math Model menghitung statistik dan mencatat biaya kandidat, tetapi tidak boleh menjadikan H0/H1 sebagai jaminan ukuran akhir. Drawing, Delta1/Delta2, dan NCE diuji dengan membandingkan payload lengkap. Selector multi-transform hanya memilih transform bila payload sesudah NCE plus descriptor benar-benar lebih kecil. Statistik H0/H1 dapat mengurutkan percobaan pada tahap lanjut, tetapi tidak boleh meniadakan baseline atau mengubah keputusan akhir berdasarkan dugaan.

Selector final nantinya harus mempertimbangkan descriptor, metadata, checksum, indeks, kamus lintas chunk, biaya dekompresi, dan kebutuhan RAM. Ukuran data transformasi saja bukan biaya final.

## 5. Gerbang kualitas

1. Hasil harus identik byte-per-byte.
2. Statistik dibandingkan dengan ukuran hasil aktual; tidak boleh dipasarkan sebagai garansi.
3. Waktu dan peak RSS perlu diukur di proses terisolasi, termasuk alokasi native.
4. Korpus harus mencakup teks natural, JSON/CSV, Markdown, kode, log, teks multibahasa, data repetitif, dan data berentropi tinggi.
5. Semua hasil harus menyimpan identitas sumber, ukuran, hash, konfigurasi, dan backend.

Belum ada dukungan multimodal yang ditambahkan. Fokus eksperimen ini tetap byte dan teks.