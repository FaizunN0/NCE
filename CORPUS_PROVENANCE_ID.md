# Provenance Korpus NCE v1.3

Seluruh tiga korpus utama v1.3 dibuat secara sintetis khusus untuk eksperimen ini. Tidak ada dataset eksternal atau dokumen pihak ketiga yang disalin ke dalam korpus ini.

| Berkas | Byte | SHA-256 |
|---|---:|---|
| `varied_sentences_5MiB.txt` | 5.242.594 | `3b7233d00d6fe53c59a3cfc45f88f74242d51c006045f1a23e0eb8dc80238793` |
| `synthetic_jsonl_5MiB.jsonl` | 5.243.023 | `872753fb8610b0698fbd823995880735a12bd3914101cd16f13e636207c7f7c8` |
| `synthetic_markdown_5MiB.md` | 5.243.072 | `89d58d854399b608315bb5de7ecfd5799d6cf5f37b39ed1ad591c8358c6407bd` |

Korpus kalimat terdiri atas record bahasa Indonesia dengan variasi identitas, nama fiktif, angka, klausa, dan struktur. JSONL berisi record terstruktur dengan key dan pesan sintetis. Markdown berisi heading, paragraf, dan metadata berulang.

Arsip `NCE_V12_NativeC_LZHF_5MiB.nce` adalah fixture kompatibilitas dari rilis NCE v1.2; fixture ini bukan bagian dari korpus sintetis baru.

Laporan benchmark menyimpan ukuran dan hash byte sumber. SHA-256 manifest rilis memverifikasi snapshot yang dibagikan.
