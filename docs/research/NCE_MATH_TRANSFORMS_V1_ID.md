# NCE Mathematical Transforms v1 — modular finite differences

**Status:** eksperimental, reversible, dan belum diintegrasikan ke writer/reader arsip .nce.

## 1. Prinsip matematis

Transform ini bekerja pada byte sebagai elemen bilangan modulo 256, bukan floating point. Untuk input x:

    d[0] = x[0]
    d[i] = (x[i] - x[i-1]) mod 256

Delta2 menerapkan operasi yang sama sekali lagi terhadap d. Inversnya adalah penjumlahan kumulatif modulo 256; untuk orde dua, invers diterapkan dua kali.

Karena modulo 256 membentuk operasi yang dapat dibalik dengan seed byte pertama, tidak ada informasi yang hilang. Panjang transformasi sama dengan panjang input. Transformasi sendiri bukan kompresi; ia hanya mengubah pola agar codec NCE mungkin melihat redundansi yang lebih mudah disandikan.

Contoh:

- Deret aritmetika byte modulo 256 menjadi satu nilai selisih yang berulang setelah byte awal pada Delta1.
- Deret kuadratik modulo 256 menghasilkan selisih kedua konstan setelah dua nilai awal pada Delta2.
- Teks natural dan data acak tidak otomatis membaik. Bila hasil NCE setelah transform lebih besar, selector harus memilih NCE langsung.

## 2. Multi-transform selector

Modul nce/experiments/multi_transform_selector_v1.py membandingkan:

1. NCE langsung;
2. Delta1 + NCE;
3. Delta2 + NCE;
4. Drawing Adaptive + NCE;
5. Context1 predictor + NCE;
6. Context2 predictor + NCE.

Semua kandidat membayar descriptor transform empat byte dalam benchmark. Context1 memakai predictor online order-1 dan dibatasi 1 MiB per chunk; Context2 memakai dictionary konteks order-2 dan dibatasi 64 KiB per chunk sampai pengukuran RSS lebih matang. Kandidat transform hanya dipilih bila total payload lengkapnya lebih kecil daripada NCE langsung. Seri selalu dimenangkan NCE langsung. Selector menyimpan nama strategi dan panjang intermediate untuk prototipe, tetapi belum mengubah format arsip.

Setiap kandidat eligible di-decode kembali dan dibandingkan byte-per-byte dengan input sebelum dianggap sah. Hasil terpilih juga diperiksa melalui ukuran dan CRC32.

## 3. Hasil CI smoke benchmark

Pengujian berjalan pada fixture sintetis terkontrol, chunk 4 KiB, dan backend native NCE yang tersedia di GitHub Actions. Ini membuktikan transform bekerja pada pola tertentu, bukan hasil generalisasi ke semua teks atau file.

| Fixture sintetis | Payload NCE langsung | Payload terpilih | Penghematan tambahan | Jalur terpilih |
|---|---:|---:|---:|---|
| Deret aritmetika modulo, 32 KiB | 2.680 B | 456 B | 82,9851% | Delta1 |
| Deret kuadratik modulo, 32 KiB | 2.680 B | 464 B | 82,6866% | Delta2 |
| Deret pseudo-acak deterministik, 32 KiB | 32.768 B | 32.768 B | 0% | NCE langsung |
| Teks berulang, 37.800 B | 1.081 B | 1.081 B | 0% | NCE langsung |

Payload hasil mencakup descriptor empat byte per chunk. Seluruh kandidat eligible pada 16 kasus smoke CI melewati round-trip byte-identik. Pada rangkuman chunk, selector memilih Delta1 10 kali, Delta2 10 kali, Drawing 3 kali, dan NCE langsung 30 kali.

Hasil tersebut sengaja memperlihatkan bahwa transform matematika memiliki domain yang spesifik. Deret yang dibentuk dengan aturan aritmetika sangat cocok untuk finite difference; teks berulang sudah ditangani lebih baik oleh NCE yang ada; data pseudo-acak tidak dipaksa menjadi lebih kecil.

## 4. Hasil stress test 256 KiB

GitHub Actions menjalankan empat fixture sintetis 256 KiB pada chunk 64 KiB dan 256 KiB. Payload mencakup descriptor transform empat byte per chunk. Persentase di bawah adalah **penghematan tambahan dibanding payload NCE langsung**, bukan penghematan terhadap input mentah.

| Fixture 256 KiB | Ukuran chunk | NCE langsung | Payload terpilih | Tambahan hemat | Jalur |
|---|---:|---:|---:|---:|---|
| Aritmetika modulo | 64 KiB | 3.412 B | 2.240 B | 34,3494% | Delta1 |
| Aritmetika modulo | 256 KiB | 853 B | 560 B | 34,3494% | Delta1 |
| Kuadratik modulo | 64 KiB | 3.716 B | 2.244 B | 39,6125% | Delta2 |
| Kuadratik modulo | 256 KiB | 929 B | 561 B | 39,6125% | Delta2 |
| Teks sangat berulang | 64 KiB | 2.684 B | 851 B | 68,2936% | Drawing |
| Teks sangat berulang | 256 KiB | 673 B | 325 B | 51,7088% | Drawing |
| Pseudo-acak deterministik | 64 KiB | 262.144 B | 262.144 B | 0% | NCE |
| Pseudo-acak deterministik | 256 KiB | 262.144 B | 262.144 B | 0% | NCE |

Semua delapan kasus lolos pemeriksaan round-trip byte-identik. Pseudo-acak tidak dipaksa memakai transform; teks yang sangat berulang memilih Drawing; pola aritmetika memilih Delta1 atau Delta2 sesuai strukturnya.

Ini bukti awal bahwa beberapa transform dengan domain berbeda bisa hidup di belakang satu selector. Namun fixture tersebut dibuat dengan sengaja untuk membentuk pola tertentu. Angka ini **tidak** boleh digeneralisasi ke dokumen natural, file campuran, atau semua file 256 KiB. Kita masih membutuhkan korpus natural dengan provenance yang jelas, pengukuran multi-run, dan RSS proses.

## 5. Context predictor order-1/order-2

Eksperimen lama NCE memiliki predictor online yang dapat dipakai ulang sebagai transform reversibel. Wrapper baru menghubungkannya ke selector:

- **Context1:** memprediksi byte berikutnya dari byte sebelumnya; batas input 1 MiB per chunk.
- **Context2:** memprediksi dari dua byte sebelumnya; dictionary konteks dapat tumbuh, sehingga batas input sementara 64 KiB per chunk.
- Parameter yang diuji adalah jumlah kemunculan minimum (min_seen) dan ambang confidence.
- Decoder menggunakan byte yang telah direkonstruksi untuk memperbarui model dengan cara yang sama, sehingga hasilnya harus identik.

Context predictor bukan entropy coder dan residualnya tetap harus dikompres NCE. Hasil awal pada README/CHANGELOG/VERSIONS menunjukkan kandidat Context1 dan Context2 lebih besar daripada NCE langsung; selector tidak memilihnya. Artinya predictor tersebut belum terbukti cocok untuk teks dokumen biasa. Parameter sweep dibuat untuk mencari konfigurasi yang lebih tepat, bukan mengasumsikan order lebih tinggi selalu lebih baik.

## 6. Korpus teks terstruktur dan RSS proses

Benchmark sekarang memiliki delapan korpus fixture deterministik tambahan:

- prosa Bahasa Indonesia;
- prosa Bahasa Inggris;
- record JSONL;
- tabel CSV;
- source code Python;
- log aplikasi;
- teks Unicode multibahasa;
- catatan Markdown.

Fixture tersebut dibuat oleh proyek dan bukan korpus bahasa alami eksternal. Ia memperluas variasi struktur yang diuji, tetapi tidak boleh disebut benchmark natural-language independen. README, CHANGELOG, VERSIONS, dan dokumen proyek tetap menjadi sampel teks nyata yang berasal dari repository.

Perintah pengujian:

    python -B benchmarks/suites/benchmark_math_transforms_v1.py --generated-only --structured-text-self-test --chunk-sizes 8192

Hasil CI terukur (8 KiB chunks, satu proses Python 3.11/Linux):

| Korpus | Byte asli | Payload NCE | Payload terpilih | Tambahan hemat |
|---|---:|---:|---:|---:|
| Prosa Indonesia terstruktur | 59.268 | 7.107 | 7.107 | 0% |
| Prosa Inggris terstruktur | 56.912 | 5.830 | 5.801 | 0,4974% |
| JSONL records | 38.620 | 6.057 | 6.057 | 0% |
| CSV table | 23.430 | 3.579 | 3.566 | 0,3632% |
| Python source generated | 32.123 | 2.991 | 2.991 | 0% |
| Log records | 57.442 | 11.291 | 11.291 | 0% |
| Multilingual UTF-8 | 14.280 | 2.798 | 2.798 | 0% |
| Markdown notes | 24.232 | 3.906 | 3.906 | 0% |

Pada 14 berkas README, dokumen proyek, dan source module yang diuji, NCE langsung tetap terpilih. Dalam seluruh 22 kasus report, setiap kandidat yang eligible lulus round-trip; total chunk winner adalah 55 NCE langsung dan 2 Drawing. Ini menunjukkan Drawing hanya memberi kemenangan kecil pada dua jenis data fixture dan bukan peningkatan umum atas teks proyek.

Peak RSS proses tercatat **33.247.232 byte (31,7 MiB)**. Ini high-water mark satu proses benchmark, bukan angka RSS per kandidat. Korpus generated di atas adalah fixture buatan dan hasil ini belum mewakili file pengguna secara luas.

Laporan juga merekam `process_peak_rss_bytes` lewat `resource.getrusage`. Ini mencakup alokasi Python dan native C, tetapi merupakan high-water mark seluruh proses benchmark, bukan RSS terisolasi masing-masing kandidat. Pengukuran `tracemalloc` tetap dilaporkan terpisah sebagai peak alokasi Python pada pencarian kandidat per chunk.

Hasil sweep CI pada empat fixture deterministik 4 KiB: seluruh 4 file pulih byte-per-byte. Dari semua chunk, selector memilih NCE langsung sebanyak 18 kali, Delta1 sebanyak 8 kali, dan Delta2 sebanyak 8 kali. **Context1 dan Context2 tidak pernah menjadi pemenang**, termasuk pada 12 konfigurasi ambang tambahan. Jadi parameter sweep awal belum menemukan domain tempat predictor lama ini mengalahkan NCE/Delta. Kandidatnya tetap hanya untuk penelitian, bukan rekomendasi aktif.

Perintah sweep terbatas:

    python -B benchmarks/suites/benchmark_math_transforms_v1.py --generated-only --self-test --context-sweep --chunk-sizes 4096

Kandidat dengan parameter khusus membayar estimasi descriptor delapan byte; kandidat standar membayar empat byte pada prototipe. Descriptor final arsip belum dibekukan, jadi angka ini masih model biaya eksperimen.

## 6. Waktu dan memori

Benchmark mencatat waktu encode dan decode per kandidat. Peak memory yang dicatat berasal dari tracemalloc selama pencarian kandidat gabungan; ini adalah batas alokasi Python untuk proses tersebut, bukan RSS terpisah per kandidat dan tidak mencakup alokasi native. RSS proses penuh masih perlu diukur pada benchmark terisolasi.

Biaya transform Delta ringan dan linear terhadap jumlah byte, tetapi kandidat tetap harus melalui NCE. Drawing adaptive melakukan pencarian grammar beberapa kali, jadi bisa lebih mahal walaupun hasilnya lebih kecil. Pareto model merekam payload, waktu encode/decode, dan peak alokasi supaya pilihan selanjutnya tidak hanya mengejar ukuran.

Jalankan dari root repository:

    python -B -m unittest tests.unit.test_math_delta_v1 -v
    python -B -m unittest tests.unit.test_multi_transform_selector_v1 -v
    python -B -m unittest tests.unit.test_context_predictor_transform_v1 -v
    python -B benchmarks/suites/benchmark_math_transforms_v1.py --self-test --chunk-sizes 4096,16384
    python -B benchmarks/suites/benchmark_math_transforms_v1.py --include-generated --chunk-sizes 65536,262144,1048576
    python -B benchmarks/suites/benchmark_math_transforms_v1.py --generated-only --large-self-test --chunk-sizes 65536,262144

## 7. Batasan dan langkah lanjut

- Belum ada bukti bahwa Delta lebih baik untuk korpus natural umum.
- Stress CI 256 KiB menguji empat fixture terkontrol pada chunk 64 KiB dan 256 KiB; ini masih jauh dari uji file puluhan GB.
- Korpus bahasa nyata dan data multibahasa perlu ditambah dengan provenance yang jelas.
- Selector masih eksperimen per chunk; belum menyimpan transform ID dalam arsip.
- Context2 masih dibatasi 64 KiB karena dictionary konteks dapat tumbuh dan pemakaian RSS native/proses belum terukur.
- Context predictor pada dokumen proyek belum mengalahkan NCE langsung; parameter sweep dasar juga belum menunjukkan kemenangan Context. Tetap dibutuhkan korpus natural independen yang representatif.
- Korpus terstruktur tambahan bersifat generated fixtures; tidak menggantikan benchmark teks pengguna atau korpus publik yang lisensinya jelas.
- Benchmark RAM penuh dan pengukuran multi-run masih diperlukan.
- Model statistik H0/H1 belum menjadi entropy coder. Model storage/header harus ikut dibayar sebelum menguji range coder atau arithmetic coder.
- Integrasi format .nce hanya setelah reader/writer, backward compatibility, dan pemulihan arsip sudah lulus.

Fokus tetap teks. Multimodal dan Workspace root-directory belum diimplementasikan pada tahap ini.