# Kontribusi NCE

- Baca `NCE_PROJECT_STATE.md` dan `ROADMAP_V14_ID.md` sebelum mengubah kode.
- Jangan tambahkan dependensi PIP.
- Jalankan `python -B -m unittest discover -s tests -v`.
- Untuk perubahan codec, sertakan bukti byte-exact round-trip, corruption/truncation tests, dan A/B benchmark.
- Laporkan runtime, CPU/arsitektur, compiler, Python, ukuran chunk, worker, peak RSS, encode/decode speed, archive size, dan SHA-256.
- Jangan memasukkan corpus pihak ketiga tanpa lisensi/provenance yang tercatat.
- Jangan mengubah file atau proyek KirinCore milik pengguna.
- Jangan menandai tugas selesai jika hanya implementasi tanpa pengujian.
