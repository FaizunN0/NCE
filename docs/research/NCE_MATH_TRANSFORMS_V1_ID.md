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
4. Drawing Adaptive + NCE.

Semua kandidat membayar descriptor transform empat byte dalam benchmark. Kandidat transform hanya dipilih bila total payload lengkapnya lebih kecil daripada NCE langsung. Seri selalu dimenangkan NCE langsung. Selector menyimpan nama strategi dan panjang intermediate untuk prototipe, tetapi belum mengubah format arsip.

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

## 4. Waktu dan memori

Benchmark mencatat waktu encode dan decode per kandidat. Peak memory yang dicatat berasal dari tracemalloc selama pencarian kandidat gabungan; ini adalah batas alokasi Python untuk proses tersebut, bukan RSS terpisah per kandidat dan tidak mencakup alokasi native. RSS proses penuh masih perlu diukur pada benchmark terisolasi.

Biaya transform Delta ringan dan linear terhadap jumlah byte, tetapi kandidat tetap harus melalui NCE. Drawing adaptive melakukan pencarian grammar beberapa kali, jadi bisa lebih mahal walaupun hasilnya lebih kecil. Pareto model merekam payload, waktu encode/decode, dan peak alokasi supaya pilihan selanjutnya tidak hanya mengejar ukuran.

Jalankan dari root repository:

    python -B -m unittest tests.unit.test_math_delta_v1 -v
    python -B -m unittest tests.unit.test_multi_transform_selector_v1 -v
    python -B benchmarks/suites/benchmark_math_transforms_v1.py --self-test --chunk-sizes 4096,16384
    python -B benchmarks/suites/benchmark_math_transforms_v1.py --include-generated --chunk-sizes 65536,262144,1048576
    python -B benchmarks/suites/benchmark_math_transforms_v1.py --generated-only --large-self-test --chunk-sizes 65536,262144

## 5. Batasan dan langkah lanjut

- Belum ada bukti bahwa Delta lebih baik untuk korpus natural umum.
- Stress CI 256 KiB menguji empat fixture terkontrol pada chunk 64 KiB dan 256 KiB; ini masih jauh dari uji file puluhan GB.
- Korpus bahasa nyata dan data multibahasa perlu ditambah dengan provenance yang jelas.
- Selector masih eksperimen per chunk; belum menyimpan transform ID dalam arsip.
- Benchmark RAM penuh dan pengukuran multi-run masih diperlukan.
- Model statistik H0/H1 belum menjadi entropy coder. Model storage/header harus ikut dibayar sebelum menguji range coder atau arithmetic coder.
- Integrasi format .nce hanya setelah reader/writer, backward compatibility, dan pemulihan arsip sudah lulus.

Fokus tetap teks. Multimodal dan Workspace root-directory belum diimplementasikan pada tahap ini.