# Catatan Porting NCE v1.4

Antarmuka Python menggunakan standard library dan menjadi jalur utama lintas platform. Backend native dibangun dari source C11 secara lokal; jangan mengandalkan binary `.so`, `.dll`, atau `.dylib` yang dibundel untuk satu mesin.

Kompiler dan ABI berbeda antar-OS/arsitektur. Jika build/load native gagal, gunakan fallback Python selama backend yang dibutuhkan tersedia. Pengujian Android/ARM/Termux ditunda dan belum boleh diklaim lulus. Porting baru harus mencatat versi Python, compiler, arsitektur, hasil round-trip, hash, RAM dan benchmark.
