#!/usr/bin/env python3
"""NCE v1.4 portable terminal UI. Standard library only; archive engine v1.3 compatible."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import sys
from pathlib import Path
from typing import Callable, Optional

from nce_engine_v13 import (
    NCEArchiveEditor,
    NCEReader,
    NCEWriter,
    PACK_PROFILES,
)

VERSION = "1.4.3-alpha.1"


def safe_output_name(archive_name: str, object_id: str) -> str:
    """Reduce an untrusted archive object name to a safe local filename."""
    leaf = str(archive_name).replace("\\", "/").rsplit("/", 1)[-1]
    leaf = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", leaf).strip().rstrip(".")
    if leaf in {"", ".", ".."}:
        leaf = f"object_{object_id[:8]}.bin"
    return leaf


class UIAbort(Exception):
    """Raised for a clean user-initiated exit from a prompt."""


class NCETextUI:
    """Line-oriented TUI designed for desktop terminals and Android Termux."""

    def __init__(self, input_fn: Callable[[str], str] = input,
                 output_fn: Callable[[str], None] = print,
                 color: Optional[bool] = None):
        self.input = input_fn
        self.output = output_fn
        self.archive: Optional[Path] = None
        self.profile = os.environ.get("NCE_DEFAULT_PROFILE", "balanced")
        if self.profile not in PACK_PROFILES:
            self.profile = "balanced"
        self.running = True
        self.color = (bool(getattr(sys.stdout, "isatty", lambda: False)())
                      and os.environ.get("NO_COLOR") is None) if color is None else color

    def _paint(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def _line(self, char: str = "─", width: int = 62) -> None:
        self.output(char * width)

    def _pause(self) -> None:
        try:
            self.input("\nTekan Enter untuk kembali ke menu...")
        except (EOFError, KeyboardInterrupt):
            self.running = False

    def _ask(self, prompt: str, default: Optional[str] = None) -> str:
        suffix = f" [{default}]" if default is not None else ""
        try:
            value = self.input(f"{prompt}{suffix}: ").strip()
        except (EOFError, KeyboardInterrupt):
            raise UIAbort()
        return value if value else (default or "")

    def _path(self, value: str) -> Path:
        return Path(value).expanduser().resolve()

    def _require_archive(self) -> Path:
        if self.archive is None:
            self.output(self._paint("Belum ada arsip aktif. Pilih menu 2 untuk membuka arsip.", "33"))
            raise UIAbort()
        if not self.archive.is_file():
            self.archive = None
            self.output(self._paint("Arsip aktif tidak ditemukan lagi. Buka ulang arsipnya.", "31"))
            raise UIAbort()
        return self.archive

    def _objects(self) -> list[dict]:
        archive = self._require_archive()
        with NCEReader(archive) as reader:
            return reader.list_objects()

    def _choose_object(self, objects: list[dict]) -> Optional[dict]:
        if not objects:
            self.output("Arsip ini belum memiliki objek.")
            return None
        self._show_objects(objects)
        raw = self._ask("Nomor objek (Enter batal)")
        if not raw:
            return None
        try:
            index = int(raw) - 1
        except ValueError:
            self.output(self._paint("Masukkan nomor yang valid.", "31"))
            return None
        if index < 0 or index >= len(objects):
            self.output(self._paint("Nomor objek di luar daftar.", "31"))
            return None
        return objects[index]

    @staticmethod
    def _human_bytes(size: int) -> str:
        value = float(size)
        for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
            if value < 1024 or unit == "TiB":
                return f"{value:.1f} {unit}" if unit != "B" else f"{size:,} B"
            value /= 1024
        return f"{size:,} B"

    def _show_objects(self, objects: list[dict]) -> None:
        self._line("─")
        self.output(f"{'No.':<4} {'Nama objek':<30} {'Ukuran':>12}  {'Chunks':>6}")
        self._line("─")
        for i, obj in enumerate(objects, 1):
            name = obj.get("name", "(tanpa nama)")
            if len(name) > 29:
                name = name[:26] + "..."
            self.output(f"{i:<4} {name:<30} {self._human_bytes(obj.get('size', 0)):>12}  {obj.get('chunks', 0):>6}")
            self.output(f"     ID: {obj.get('object_id', '')}")
        self._line("─")

    def _status(self, message: str, ok: bool = True) -> None:
        self.output(self._paint(message, "32" if ok else "31"))

    def dashboard(self) -> None:
        self.output("")
        self._line("═")
        self.output(self._paint(" NCE · NEURALESE COMPRESSION ENGINE ", "1;36"))
        edition = os.environ.get("NCE_EDITION_NAME", "NCE Balanced Edition")
        self.output(f" TUI {VERSION}  |  {edition}  |  tanpa PIP  |  engine v1.3-compatible + native C LZSS/NWD1")
        self._line("═")
        active = str(self.archive) if self.archive else "(belum dipilih)"
        self.output(f"Arsip aktif : {active}")
        self.output(f"Profil pack : {self.profile}")
        self._line()
        entries = [
            ("1", "Buat arsip baru"),
            ("2", "Buka / pilih arsip"),
            ("3", "Lihat isi arsip"),
            ("4", "Verifikasi integritas"),
            ("5", "Ekstrak objek"),
            ("6", "Tambahkan file"),
            ("7", "Ganti isi objek"),
            ("8", "Hapus objek"),
            ("9", "Perbarui metadata objek"),
            ("10", "Baca rentang byte"),
            ("11", "Rapikan arsip (compact)"),
            ("12", "Pilih profil kompresi"),
            ("13", "Diagnostik perangkat / porting"),
            ("0", "Keluar"),
        ]
        for key, label in entries:
            self.output(f"  {self._paint(key.rjust(2), '36')}  {label}")
        self._line()

    def create_archive(self) -> None:
        target = self._path(self._ask("Lokasi arsip baru (.nce)"))
        if target.exists():
            self._status("File tujuan sudah ada. NCE tidak akan menimpanya.", False)
            return
        sources: list[Path] = []
        self.output("Masukkan file sumber satu per satu. Enter kosong untuk selesai.")
        while True:
            raw = self._ask("File sumber (path)")
            if not raw:
                break
            path = self._path(raw)
            if not path.is_file():
                self._status(f"Bukan file yang ditemukan: {path}", False)
                continue
            sources.append(path)
        if not sources:
            self.output("Tidak ada file dipilih; pembuatan dibatalkan.")
            return
        profile = PACK_PROFILES[self.profile]
        self.output(f"Membuat arsip dengan profil {self.profile}...")
        writer = NCEWriter(target, chunk_size=profile["chunk_size"],
                           workers=profile["workers"], codec_backend="auto")
        ids = []
        try:
            for source in sources:
                oid = writer.add_file(source, name=source.name,
                                      metadata={"source_path": source.name,
                                                "created_by": "NCE-TUI-1.4"})
                ids.append(oid)
            result = writer.finalize()
        except Exception:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        self.archive = target
        self._status(f"Arsip dibuat: {target}")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))
        for oid in ids:
            self.output(f"Object ID: {oid}")

    def open_archive(self) -> None:
        path = self._path(self._ask("Lokasi arsip .nce"))
        if not path.is_file():
            self._status("File arsip tidak ditemukan.", False)
            return
        with NCEReader(path) as reader:
            objects = reader.list_objects()
        self.archive = path
        self._status(f"Arsip aktif: {path}")
        self.output(f"Jumlah objek: {len(objects)}")

    def list_archive(self) -> None:
        objects = self._objects()
        self.output(f"Arsip: {self.archive}")
        self._show_objects(objects)

    def verify_archive(self) -> None:
        archive = self._require_archive()
        with NCEReader(archive) as reader:
            result = reader.verify()
        self._status(f"Verifikasi: {result.get('status', 'UNKNOWN')}",
                     result.get("status") == "PASS")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))

    def extract_object(self) -> None:
        archive = self._require_archive()
        obj = self._choose_object(self._objects())
        if obj is None:
            return
        default_name = safe_output_name(obj["name"], obj["object_id"])
        destination = self._path(self._ask("Simpan sebagai", default_name))
        if destination.exists():
            confirm = self._ask(f"File {destination} sudah ada. Ketik TIMPA untuk menimpa")
            if confirm != "TIMPA":
                self.output("Ekstraksi dibatalkan untuk melindungi file yang sudah ada.")
                return
        with NCEReader(archive) as reader:
            result = reader.extract_object(obj["object_id"], destination)
        self._status(f"Objek diekstrak ke: {destination}")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))

    def add_file(self) -> None:
        archive = self._require_archive()
        source = self._path(self._ask("File yang akan ditambahkan"))
        if not source.is_file():
            self._status("File sumber tidak ditemukan.", False)
            return
        result = NCEArchiveEditor(archive).add_file(
            source, name=source.name,
            metadata={"source_path": source.name, "created_by": "NCE-TUI-1.4"})
        self._status("File berhasil ditambahkan.")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))

    def replace_object(self) -> None:
        archive = self._require_archive()
        obj = self._choose_object(self._objects())
        if obj is None:
            return
        source = self._path(self._ask("File pengganti"))
        if not source.is_file():
            self._status("File pengganti tidak ditemukan.", False)
            return
        confirm = self._ask(f"Ketik GANTI untuk mengganti '{obj['name']}'")
        if confirm != "GANTI":
            self.output("Dibatalkan.")
            return
        result = NCEArchiveEditor(archive).replace_file(obj["object_id"], source,
                                                        name=source.name)
        self._status("Konten diganti; Object ID tetap dipertahankan.")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))

    def delete_object(self) -> None:
        archive = self._require_archive()
        obj = self._choose_object(self._objects())
        if obj is None:
            return
        confirm = self._ask(f"Ketik HAPUS untuk menghapus '{obj['name']}'")
        if confirm != "HAPUS":
            self.output("Dibatalkan.")
            return
        result = NCEArchiveEditor(archive).delete_object(obj["object_id"])
        self._status("Objek dihapus dari katalog aktif.")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))

    def update_metadata(self) -> None:
        archive = self._require_archive()
        obj = self._choose_object(self._objects())
        if obj is None:
            return
        raw = self._ask('Metadata JSON (contoh: {"tag":"dokumen"})')
        metadata = json.loads(raw)
        if not isinstance(metadata, dict):
            raise ValueError("Metadata harus berupa objek JSON.")
        result = NCEArchiveEditor(archive).update_metadata(obj["object_id"], metadata)
        self._status("Metadata berhasil diperbarui tanpa menulis ulang payload.")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))

    def read_range(self) -> None:
        archive = self._require_archive()
        obj = self._choose_object(self._objects())
        if obj is None:
            return
        start = int(self._ask("Offset awal byte", "0"))
        length = int(self._ask("Panjang byte", "256"))
        if start < 0 or length < 0:
            raise ValueError("Offset dan panjang tidak boleh negatif.")
        with NCEReader(archive) as reader:
            data = reader.read_range(obj["object_id"], start, length)
        destination = self._ask("Simpan ke file (Enter untuk preview)")
        if destination:
            path = self._path(destination)
            if path.exists():
                confirm = self._ask(f"File {path} sudah ada. Ketik TIMPA untuk menimpa")
                if confirm != "TIMPA":
                    self.output("Penyimpanan rentang dibatalkan.")
                    return
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self._status(f"Rentang {len(data)} byte disimpan ke {path}")
        else:
            self.output(f"Dibaca {len(data)} byte. Preview hex (maks. 128 byte):")
            self.output(data[:128].hex(" "))
            self.output("Preview teks UTF-8:")
            self.output(data[:128].decode("utf-8", errors="replace"))

    def compact_archive(self) -> None:
        archive = self._require_archive()
        old_size = archive.stat().st_size
        confirm = self._ask("Ketik RAPIKAN untuk menjalankan compact")
        if confirm != "RAPIKAN":
            self.output("Dibatalkan.")
            return
        result = NCEArchiveEditor(archive).compact()
        new_size = archive.stat().st_size
        self._status(f"Compact selesai: {self._human_bytes(old_size)} → {self._human_bytes(new_size)}")
        self.output(json.dumps(result, ensure_ascii=False, indent=2))

    def diagnostics(self) -> None:
        """Show local runtime/porting facts without compiling or mutating anything."""
        base = Path(__file__).resolve().parents[2]
        cc_setting = os.environ.get("CC", "gcc")
        cc_name = cc_setting.split()[0] if cc_setting.strip() else "gcc"
        compiler = shutil.which(cc_name)
        usage = shutil.disk_usage(base)
        native_sources = [
            base / "native" / "c" / "nce_lzhf_v13.c",
            base / "native" / "c" / "nce_worddict_v13.c",
            base / "native" / "c" / "nce_bmtf_v13.c",
            base / "native" / "c" / "nce_lzss_v14.c",
            base / "native" / "c" / "nce_worddict_decode_v14.c",
        ]
        native_libs = [
            base / "native" / "c" / "libnce_lzhf_v13.so",
            base / "native" / "c" / "libnce_worddict_v13.so",
            base / "native" / "c" / "libnce_bmtf_v13.so",
            base / "native" / "c" / "libnce_lzss_v14.so",
            base / "native" / "c" / "libnce_worddict_decode_v14.so",
        ]
        self.output("Diagnostik lokal NCE (tidak mengubah file):")
        self.output(f"  Python       : {sys.version.split()[0]}")
        self.output(f"  OS           : {platform.platform()}")
        self.output(f"  Arsitektur   : {platform.machine() or 'unknown'}")
        self.output(f"  Compiler CC  : {cc_setting} → {compiler or 'tidak ditemukan'}")
        self.output(f"  Source C     : {sum(p.is_file() for p in native_sources)}/{len(native_sources)} ditemukan")
        self.output(f"  Shared libs  : {sum(p.is_file() for p in native_libs)}/{len(native_libs)} sudah ada")
        self.output(f"  Ruang disk   : {self._human_bytes(usage.free)} tersedia dari {self._human_bytes(usage.total)}")
        self.output("  Dependensi   : Python standard library + compiler C11 untuk backend native")
        self.output("  Porting      : Android/ARM belum dinyatakan teruji hanya dari diagnostik ini.")

    def choose_profile(self) -> None:
        self.output("Profil tersedia:")
        self.output("  1. low-memory     (256 KiB, 1 worker)")
        self.output("  2. balanced       (1 MiB, 1 worker)")
        self.output("  3. maximum-ratio  (4 MiB, 1 worker; RAM lebih besar)")
        self.output("  4. swarm          (256 KiB, 2 worker)")
        choice = self._ask("Pilih profil", "2")
        mapping = {"1": "low-memory", "2": "balanced",
                   "3": "maximum-ratio", "4": "swarm"}
        if choice not in mapping:
            self._status("Pilihan profil tidak valid.", False)
            return
        self.profile = mapping[choice]
        self._status(f"Profil aktif: {self.profile}")

    def dispatch(self, choice: str) -> None:
        actions = {
            "1": self.create_archive,
            "2": self.open_archive,
            "3": self.list_archive,
            "4": self.verify_archive,
            "5": self.extract_object,
            "6": self.add_file,
            "7": self.replace_object,
            "8": self.delete_object,
            "9": self.update_metadata,
            "10": self.read_range,
            "11": self.compact_archive,
            "12": self.choose_profile,
            "13": self.diagnostics,
            "0": lambda: setattr(self, "running", False),
        }
        action = actions.get(choice)
        if action is None:
            self._status("Menu tidak dikenal.", False)
            return
        try:
            action()
        except UIAbort:
            pass
        except (OSError, ValueError, KeyError, RuntimeError, json.JSONDecodeError) as exc:
            self._status(f"Operasi gagal: {exc}", False)
        except Exception as exc:
            self._status(f"Kesalahan tak terduga ({type(exc).__name__}): {exc}", False)

    def run(self) -> int:
        while self.running:
            self.dashboard()
            try:
                choice = self._ask("Pilih menu")
            except UIAbort:
                break
            if choice == "0":
                self.running = False
                continue
            self.dispatch(choice)
            if self.running:
                self._pause()
        self.output("NCE TUI ditutup.")
        return 0


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] not in {"tui", "ui"}:
        from nce_engine_v13 import main as engine_main
        return engine_main(args)
    return NCETextUI().run()


if __name__ == "__main__":
    raise SystemExit(main())
