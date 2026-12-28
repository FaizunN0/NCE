# NCE Workspace — Kontainer Arsip Native NCE

**Status:** spesifikasi arsitektur tahap teks. Belum menjadi implementasi writer/reader. Workspace di sini berarti file arsip atau pohon direktori yang dikelola engine NCE, bukan IDE atau workspace coding.

## 1. Definisi produk

NCE Workspace adalah kontainer arsip milik NCE. Dari sisi penggunaan, ia memenuhi alur seperti ZIP:

- pengguna memilih satu file atau satu root folder;
- NCE mengemas struktur file dan folder ke satu kontainer native NCE;
- pengguna dapat melihat daftar isi tanpa mengekstrak semuanya;
- NCE dapat memverifikasi, membaca, dan mengembalikan struktur serta byte file asli.

Perbedaannya, format kontainer, indeks, metadata codec, dan pipeline kompresinya bukan ZIP. Software yang hanya memahami ZIP tidak otomatis dapat membaca NCE Workspace. Aplikasi harus memakai engine NCE melalui CLI, library, atau API yang kompatibel.

## 2. Engine sebagai decoder/runtime

Kontainer menyimpan data dan deklarasi format; engine NCE memahami cara membacanya. Engine memuat:

- parser header, manifest, index, dan footer;
- registry codec serta transform ID;
- decoder untuk semua versi format yang didukung;
- pemeriksaan hash, ukuran, CRC/checksum, dan batas resource;
- API list/read/verify/unpack.

File .nce tidak berjalan sendiri. Ia membutuhkan engine NCE yang kompatibel, sama seperti suatu format data khusus membutuhkan aplikasi atau library pembacanya. Aplikasi lain boleh memakai engine resmi sebagai dependency tanpa perlu mengimplementasikan codec sendiri.

**Catatan keamanan:** format proprietary dan kebutuhan engine menciptakan kompatibilitas khusus, bukan kerahasiaan kriptografis. Jika struktur format atau source engine tersedia, pihak lain secara teori dapat mempelajari atau membuat reader alternatif. Jangan memakai ketidakumuman format sebagai pengganti enkripsi. Bila kerahasiaan dibutuhkan, rancang enkripsi authenticated terpisah dengan kunci pengguna; kompresi dan enkripsi adalah dua lapisan berbeda.

## 3. Model input dan output

Input:

- satu file biasa;
- satu root directory beserta subfolder;
- kumpulan path yang dipilih pengguna, jika CLI kelak mendukung mode multi-input.

Output utama:

- satu file kontainer native NCE (ekstensi akhir ditetapkan saat format stabil);
- opsional folder kerja sementara untuk cache/index, bukan syarat agar arsip dapat dibuka.

Ketika dibuka oleh engine NCE, kontainer ditampilkan seperti pohon direktori virtual. Pengguna dapat men-list isi, mengekstrak satu file, mengekstrak semua, atau memverifikasi arsip.

## 4. Model kontainer konseptual

Arsip memiliki bagian-bagian berikut. Ukuran field, endian, magic final, dan versi format belum dibekukan:

- **Header:** magic, versi kontainer, flags/fitur wajib, panjang header, lokasi manifest/index/footer, dan checksum header.
- **Manifest:** root name, entri direktori dan file, relative path, tipe entri, ukuran asli 64-bit, metadata yang didukung, urutan chunk, dan hash file.
- **Chunk index:** ID chunk, content hash, ukuran asli, ukuran payload, offset, codec ID, transform ID/version, parameter, serta checksum.
- **Payload area:** byte RAW atau byte hasil pipeline NCE. Codec dan transform harus tercatat eksplisit; reader tidak boleh menebak dari isi payload.
- **Footer:** index akhir, panjang arsip yang tervalidasi, checksum metadata, dan/atau pointer untuk recovery/listing.

Header dan footer dirancang agar engine bisa menemukan manifest tanpa harus membaca seluruh payload. Manifest harus dibatasi ukuran dan jumlah entrinya agar file korup tidak memicu alokasi RAM tak terkendali.

## 5. Kompresi dan identitas data

Pipeline teks dapat mencoba codec NCE serta transform reversibel seperti Drawing, Delta1, Delta2, dan model lain yang kelak terbukti. Setiap chunk memiliki satu strategi yang eksplisit. Selector membandingkan seluruh biaya candidate, termasuk descriptor dan metadata yang benar-benar akan diserialisasi.

Aturan wajib:

1. RAW/NCE langsung selalu menjadi fallback.
2. Transform hanya dipilih bila byte hasil akhirnya lebih kecil atau bila mode pengguna secara eksplisit memilih strategi lain.
3. Semua strategi harus memiliki decoder dan tes round-trip sebelum masuk registry arsip.
4. Hash SHA-256 chunk dan file memvalidasi identitas konten; checksum cepat dapat dipakai untuk deteksi kerusakan selama streaming.
5. Deduplikasi menggabungkan chunk yang byte-nya identik; ia tidak menghilangkan perbedaan informasi.
6. Model dictionary lintas chunk hanya boleh dipakai bila model itu disimpan/diidentifikasi dengan benar dan random access serta pemulihan tetap mungkin.

## 6. Skala besar dan streaming

Target puluhan GB dicapai melalui streaming, bukan menampung seluruh data di RAM:

- baca satu chunk atau sejumlah kecil chunk per worker;
- hash, analisis, kompres, dan tulis secara bertahap;
- simpan offset/chunk index untuk listing dan random access;
- batasi antrean worker, buffer, candidate count, dan RAM maksimum;
- dekompresi secara streaming ke file sementara, kemudian verifikasi ukuran dan SHA-256 sebelum rename final.

Ukuran chunk memengaruhi rasio, RAM, waktu, indeks, dan random access. Ukuran final harus dipilih dari benchmark beberapa ukuran file dan chunk, bukan asumsi tunggal.

## 7. Keamanan pack dan unpack

Engine harus menolak path absolut, komponen '..', drive prefix yang tidak sesuai, nama duplikat setelah normalisasi, offset/length overflow, chunk overlap yang ilegal, referensi chunk tak dikenal, codec ID tak dikenal, dan manifest yang melampaui batas.

Unpack tidak boleh mengikuti symlink dari arsip keluar dari root tujuan. Jangan overwrite diam-diam. Tulis ke file sementara di root target, validasi, lalu rename. Bila terjadi kegagalan, jangan meninggalkan file seolah-olah sudah selesai dipulihkan.

## 8. API / CLI konseptual

Contoh bentuk perintah; nama akhir belum dibekukan:

    nce pack ./folder-sumber -o arsip.nce
    nce pack ./dokumen.txt -o dokumen.nce
    nce list arsip.nce
    nce verify arsip.nce
    nce unpack arsip.nce -o ./hasil
    nce extract arsip.nce path/di/dalam/file.txt -o ./tujuan

Library NCE nantinya menyediakan API ekuivalen agar GUI/TUI dan aplikasi lain dapat memakai engine yang sama.

## 9. Tahapan rilis

1. Matangkan transform teks, selector, dan benchmark korpus natural.
2. Bekukan registry codec/transform dan kontrak decoder.
3. Implementasikan kontainer single-file streaming minimal.
4. Tambahkan directory manifest, safe path, empty directories, dan metadata terbatas.
5. Tambahkan deduplikasi chunk dan random access.
6. Bangun list, verify, unpack, extract, dan tes recovery.
7. Uji arsip besar dengan RSS terukur, proses terputus, disk penuh, dan data rusak.
8. Setelah teks dan format arsip stabil, evaluasi multimodal sebagai tipe payload/codec baru tanpa merusak kompatibilitas teks.

**Tidak ada multimodal pada tahap ini.** Prioritasnya adalah arsip teks native yang efisien, aman, kompatibel, dan dapat memulihkan byte asli.