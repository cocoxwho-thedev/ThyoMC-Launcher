#!/usr/bin/env python3
"""Build the packages for ThyoMC Launcher v1.12.0 (CxW X Thyo).

Outputs, per architecture (Linux ``amd64``/``arm64``, macOS ``x86_64``/``arm64``,
Windows ``x86_64``/``arm64``):

* Windows: ``cxw-x-thyo-launcher-1.12.0-windows-<arch>-setup.exe`` — the
  Inno Setup installer (per-user install under
  ``%LOCALAPPDATA%\\Programs\\ThyoMC Launcher`` with Start-menu/desktop
  shortcuts and an uninstaller; needs ISCC on the build machine), plus
  ``cxw-x-thyo-launcher-1.12.0-windows-<arch>.zip`` — portable bundle
  (``launcher.py``, ``ThyoMC-Launcher.bat``, assets, optional
  ``game/cxw-x-thyo.exe``); run the ``.bat`` (needs Python 3 + Tkinter).
* macOS: ``cxw-x-thyo-launcher-1.12.0-macos-<arch>.dmg`` containing
  ``ThyoMC Launcher.app`` (built with ``hdiutil`` on a Mac host), plus
  ``cxw-x-thyo-launcher-1.12.0-macos-<arch>.zip`` containing the same
  ``ThyoMC Launcher.app`` (Info.plist, a wrapper that finds a Tk-capable
  python3, ``AppIcon.icns`` generated from ``wallp/logo.png``) and the
  plain portable layout at the tar root.
* ``cxw-x-thyo-launcher_1.12.0_<arch>.deb`` — a real Debian package,
  written with the standard library only (``ar`` + tar.gz members), so
  it builds on any host with a plain ``python3``. Layout:
  ``/usr/lib/cxw-x-thyo/`` (launcher, assets, optional game binary),
  ``/usr/bin/cxw-x-thyo-launcher``, the desktop entry and the icon.
* ``cxw-x-thyo-launcher-1.12.0-linux-<arch>.zip`` — the portable
  bundle: extract anywhere and run ``./cxw-x-thyo-launcher.sh``.

Pass ``--game-bin`` (and optionally ``--prepare-bin``) pointing at a
Linux build of the game for that architecture and the binary is bundled
into both packages, so the launcher's Install button installs straight
from the package. Without it, Install falls back to a download URL,
a ``CXW_X_THYO_GAME_BIN`` path, or a cargo build from a checkout —
see ``launcher.py``.

Examples (from the repository root, or anywhere):

    python3 cxw-x-thyo-launcher/packaging/build_packages.py --arch amd64
    python3 cxw-x-thyo-launcher/packaging/build_packages.py --arch arm64 \
        --game-bin target/release/cxw-x-thyo \
        --prepare-bin target/release/cxw-x-thyo-prepare
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import os
import shutil
import struct
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

APP_ID = "cxw-x-thyo"
PACKAGE = "cxw-x-thyo-launcher"
VERSION = "1.12.0"
ARCHES = ("amd64", "arm64")  # Linux (.deb) naming
MAC_ARCHES = ("x86_64", "arm64")  # macOS naming: Intel + Apple Silicon
WINDOWS_ARCHES = ("x86_64", "arm64")  # Windows naming: x64 + ARM64

LAUNCHER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = LAUNCHER_DIR.parent

BIN_WRAPPER = """#!/bin/sh
# ThyoMC Launcher — installed by the .deb package.
exec python3 /usr/lib/cxw-x-thyo/launcher.py "$@"
"""

INSTALL_DESKTOP_SH = """#!/bin/sh
# Pasang pintasan desktop untuk portable bundle (opsional).
set -eu
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor/256x256/apps"
sed "s|^Exec=.*|Exec=$DIR/cxw-x-thyo-launcher.sh|" \\
    "$DIR/desktop/cxw-x-thyo-launcher.desktop" > "$HOME/.local/share/applications/cxw-x-thyo-launcher.desktop"
cp "$DIR/assets/logo.png" "$HOME/.local/share/icons/hicolor/256x256/apps/cxw-x-thyo.png"
echo "Pintasan terpasang: ~/.local/share/applications/cxw-x-thyo-launcher.desktop"
# Nama pintasan di menu aplikasi: ThyoMC Launcher
"""

README_TXT = f"""\
ThyoMC Launcher {VERSION} — CxW X Thyo: Minecraft: Rust Edition
============================================================

Portable (Linux amd64/arm64):
  ./cxw-x-thyo-launcher.sh
  Script di atas butuh python3 + python3-tk (dan python3-pil bila ada),
  plus library runtime game (alsa, udev, vulkan):
    sudo apt install python3 python3-tk python3-pil libasound2t64 libudev1 libvulkan1

.deb:
  sudo apt install ./cxw-x-thyo-launcher_{VERSION}_<arch>.deb
  Lalu buka "ThyoMC Launcher" dari menu aplikasi.

Cara pakai:
  Tombol utama bertuliskan Install sebelum game terpasang, lalu berubah
  menjadi Play. Lokasi install default /home/<user>/com.cocoxwho.thyomc
  dan bisa diubah di Pengaturan (sidebar kiri), sama seperti Cek Update.
  Install mengunduh Minecraft Java Edition 26.3 dari Mojang dan Java 25
  (JDK Eclipse Temurin untuk OS/arsitekturmu — hanya bila belum ada
  Java 25+ di mesin) otomatis, lalu menyiapkan resources. Tanpa akun
  Microsoft/Ely.by: Play langsung jalan, login Ely.by hanya opsional.
"""


def binary_arch(path: Path) -> str | None:
    """Arch of an ELF or Mach-O binary (amd64/x86_64 normalized per OS later).

    Returns "amd64"/"arm64"/"x86_64"/"universal", or None for non-binaries
    (scripts, test stubs), which the arch check then lets through.
    """
    with open(path, "rb") as fh:
        head = fh.read(20)
    if len(head) < 20:
        return None
    if head[:4] == b"\x7fELF":
        machine = int.from_bytes(head[18:20], "little" if head[5] == 1 else "big")
        return {62: "amd64", 183: "arm64"}.get(machine, f"elf-{machine}")
    if head[:4] == b"\xca\xfe\xba\xbe":  # Mach-O fat/universal
        return "universal"
    if head[:4] in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf"):  # Mach-O 64-bit
        endian = "little" if head[:4] == b"\xcf\xfa\xed\xfe" else "big"
        cputype = int.from_bytes(head[4:8], endian)
        return {0x01000007: "x86_64", 0x0100000C: "arm64"}.get(cputype, f"macho-{cputype}")
    if head[:2] == b"MZ":  # Windows PE: e_lfanew at 0x3C, machine after "PE\0\0"
        with open(path, "rb") as fh:
            dos = fh.read(0x40)
            if len(dos) < 0x40:
                return None
            pe_off = int.from_bytes(dos[0x3C:0x40], "little")
            fh.seek(pe_off)
            sig = fh.read(6)
        if len(sig) < 6 or sig[:4] != b"PE\x00\x00":
            return None
        machine = int.from_bytes(sig[4:6], "little")
        return {0x8664: "amd64", 0xAA64: "arm64"}.get(machine, f"pe-{machine:#x}")
    return None


def elf_arch(path: Path) -> str | None:
    """Backwards-compatible alias: the arch of an ELF/Mach-O binary."""
    detected = binary_arch(path)
    return "amd64" if detected == "x86_64" else detected


def make_icns(png_bytes: bytes) -> bytes:
    """A .icns icon built from logo.png (its bytes are the source).

    With Pillow the icon gets the standard size set (16..1024); without
    it the original PNG is embedded as the ic10 (1024) entry, which
    macOS also accepts.
    """
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data) + 8) + tag + data

    chunks: list[bytes] = []
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        for size, tag in (
            (1024, b"ic10"), (512, b"ic09"), (256, b"ic08"), (128, b"ic07"),
            (64, b"icp6"), (32, b"icp5"), (16, b"icp4"),
        ):
            buf = io.BytesIO()
            img.resize((size, size), Image.LANCZOS).save(buf, format="PNG")
            chunks.append(chunk(tag, buf.getvalue()))
    except Exception:
        chunks = [chunk(b"ic10", png_bytes)]
    body = b"".join(chunks)
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def make_ico(png_bytes: bytes) -> bytes:
    """A Windows .ico from logo.png (PNG-compressed entries, 256px down to 16px).

    With Pillow each size is a real resized PNG; without it the source
    PNG is embedded as the single 256 entry (Windows scales it), so the
    installer icon is never missing.
    """
    entries: list[tuple[int, bytes]] = []
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        for size in (256, 128, 64, 32, 16):
            buf = io.BytesIO()
            img.resize((size, size), Image.LANCZOS).save(buf, format="PNG")
            entries.append((size, buf.getvalue()))
    except Exception:
        entries = [(256, png_bytes)]
    out = io.BytesIO()
    out.write(struct.pack("<HHH", 0, 1, len(entries)))
    offset = 6 + 16 * len(entries)
    blobs = []
    for size, data in entries:
        side = 0 if size >= 256 else size
        out.write(
            struct.pack(
                "<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset
            )
        )
        blobs.append(data)
        offset += len(data)
    for data in blobs:
        out.write(data)
    return out.getvalue()


def _tar_bytes(files: dict[str, tuple[bytes, int]]) -> bytes:
    """Deterministic .tar.gz of {path: (bytes, mode)}."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name in sorted(files):
            data, mode = files[name]
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            tf.addfile(info, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", compresslevel=6, mtime=0, fileobj=out) as gz:
        gz.write(raw.getvalue())
    return out.getvalue()


def _ar_member(name: str, data: bytes) -> bytes:
    header = f"{name:<16}{0:<12}{0:<6}{0:<6}{0o100644:<8}{len(data):<10}`\n"
    blob = header.encode("ascii") + data
    return blob + b"\n" if len(data) % 2 else blob


def build_deb(arch: str, files: dict[str, tuple[bytes, int]], out: Path) -> Path:
    """files: data.tar paths like './usr/lib/...' -> (bytes, mode)."""
    control = (
        f"Package: {PACKAGE}\n"
        f"Version: {VERSION}\n"
        f"Section: games\n"
        "Priority: optional\n"
        f"Architecture: {arch}\n"
        "Depends: python3 (>= 3.10), python3-tk, python3-pil, xdg-utils, "
        "libasound2t64 | libasound2, libudev1, libvulkan1\n"
        "Maintainer: CoCo X Who?\n"
        f"Description: ThyoMC Launcher {VERSION} — CxW X Thyo\n"
        " Launcher untuk Minecraft: Rust Edition (CxW X Thyo).\n"
        " Tombol Install memasang game ke /home/<user>/com.cocoxwho.thyomc\n"
        " (bisa diubah di Pengaturan), lalu berubah menjadi Play.\n"
        " Ada Cek Update terhadap rilis GitHub terbaru. Linux amd64/arm64.\n"
    )
    deb = b"!<arch>\n"
    deb += _ar_member("debian-binary", b"2.0\n")
    deb += _ar_member("control.tar.gz", _tar_bytes({"./control": (control.encode(), 0o644)}))
    deb += _ar_member("data.tar.gz", _tar_bytes(files))
    out.write_bytes(deb)
    return out


def build_zip(arch: str, files: dict[str, tuple[bytes, int]], out: Path) -> Path:
    """Portable .zip (Linux and macOS). Unix mode bits are preserved via
    external_attr + create_system=3, so scripts and the game binary in
    the bundle stay executable after extraction."""
    deb_name = f"{PACKAGE}_{VERSION}_{arch}.deb"
    assert deb_name not in files  # the zip holds the bundle, not the .deb
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for name in sorted(files):
            data, mode = files[name]
            info = zipfile.ZipInfo(filename=name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3  # Unix
            info.external_attr = (mode & 0xFFFF) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return out


# Backwards-compatible alias (the portable bundle used to be .tar.gz).
def build_tarball(arch: str, files: dict[str, tuple[bytes, int]], out: Path) -> Path:
    return build_zip(arch, files, out)


def _collect_game_files(
    arch: str,
    game_bin: Path | None,
    prepare_bin: Path | None,
) -> dict[str, tuple[bytes, int]]:
    """Bundled game payload: {game/..., research-lock.json} -> (bytes, mode)."""
    game_files: dict[str, tuple[bytes, int]] = {}
    if game_bin is None:
        return game_files
    detected = binary_arch(game_bin)
    # ELF says amd64, Mach-O says x86_64 — both mean the same Intel arch.
    normalized = {"amd64": "x86_64"}.get(detected or "", detected or "")
    wanted = {"amd64": "x86_64"}.get(arch, arch)
    if detected is not None and detected != "universal" and normalized != wanted:
        raise SystemExit(f"--game-bin adalah {detected}, bukan {arch}: {game_bin}")
    game_files[f"game/{game_bin.name}"] = (game_bin.read_bytes(), 0o755)
    if prepare_bin is not None:
        game_files[f"game/{prepare_bin.name}"] = (prepare_bin.read_bytes(), 0o755)
    # research-lock.json pins the prepared resources. Look beside this
    # repo first, then walking up from the game binary (a CI checkout of
    # the game source: <src>/target/release/cxw-x-thyo).
    lock_candidates = [REPO_ROOT / "cxw-x-thyo" / "research-lock.json",
                       REPO_ROOT / "research-lock.json"]
    lock_candidates += [p / "research-lock.json" for p in game_bin.resolve().parents]
    source_root: Path | None = None
    for lock in lock_candidates:
        if lock.is_file():
            game_files["research-lock.json"] = (lock.read_bytes(), 0o644)
            source_root = lock.parent
            break
    if source_root is not None:
        # Prepare payload: the parity exporter sources the prepare tool
        # verifies/compiles at Play time (mods/cxw-x-thyo/...), a
        # precompiled exporters/ bundle when the build produced one,
        # and the exporters.rs the bundle key hashes.
        for sub in ("mods/cxw-x-thyo", "exporters"):
            folder = source_root / sub
            if folder.is_dir():
                for path in sorted(p for p in folder.rglob("*") if p.is_file()):
                    rel = path.relative_to(source_root).as_posix()
                    game_files[rel] = (path.read_bytes(), 0o644)
        exporter_rs = source_root / "crates" / "cxw-x-thyo-prepare" / "src" / "exporters.rs"
        if exporter_rs.is_file():
            game_files["crates/cxw-x-thyo-prepare/src/exporters.rs"] = (
                exporter_rs.read_bytes(), 0o644)
    return game_files


MACOS_WRAPPER = """#!/bin/sh
# ThyoMC Launcher (CxW X Thyo) — macOS app entry point.
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
RES="$DIR/../Resources"
for py in /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if [ -x "$py" ] || command -v "$py" >/dev/null 2>&1; then
        if "$py" -c 'import tkinter' >/dev/null 2>&1; then
            exec "$py" "$RES/launcher.py" "$@"
        fi
    fi
done
echo "ThyoMC Launcher butuh Python 3 dengan modul Tkinter." >&2
echo "Install: brew install python-tk python3-pil   (atau build python.org)" >&2
exit 1
"""


def _info_plist() -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>ThyoMC Launcher</string>
    <key>CFBundleDisplayName</key>
    <string>ThyoMC Launcher</string>
    <key>CFBundleIdentifier</key>
    <string>com.cocoxwho.thyomc.launcher</string>
    <key>CFBundleExecutable</key>
    <string>ThyoMC-Launcher</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>{VERSION}</string>
    <key>CFBundleVersion</key>
    <string>{VERSION}</string>
    <key>LSMinimumSystemVersion</key>
    <string>11.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>LSApplicationCategoryType</key>
    <string>public.app-category.games</string>
</dict>
</plist>
""".encode("utf-8")


MACOS_README = f"""\
ThyoMC Launcher {VERSION} — CxW X Thyo: Minecraft: Rust Edition (macOS)
====================================================================

Buka aplikasi:
  Dari .dmg: buka file .dmg-nya, lalu seret "ThyoMC Launcher.app" ke
  folder Applications (atau jalankan langsung dari dalam .dmg).
  Dari .zip: ekstrak, lalu seret "ThyoMC Launcher.app" ke folder
  Applications dan buka dua kali klik.
  Bila macOS memblokir app tak bertanda tangan: klik kanan > Open,
  atau jalankan:  xattr -dr com.apple.quarantine "ThyoMC Launcher.app"

Butuh Python 3 dengan Tkinter (ikon app berasal dari logo.png):
  brew install python-tk python3-pil
  (Apple Silicon: /opt/homebrew, Intel: /usr/local — keduanya dicoba otomatis.)

Portable:
  ./cxw-x-thyo-launcher.sh

Cara pakai: tombol utama Install -> berubah jadi Play setelah terpasang.
Lokasi install default /home/<user>/com.cocoxwho.thyomc setara
~/com.cocoxwho.thyomc di macOS, bisa diubah di Pengaturan.
Ada halaman Login Ely.by dan Cek Update di sidebar kiri.
"""


def gather_macos_files(
    arch: str,
    game_bin: Path | None,
    prepare_bin: Path | None,
) -> dict[str, tuple[bytes, int]]:
    """Portable macOS zip files: the .app bundle plus the plain
    portable layout (launcher.py + .sh) at the tar root."""
    launcher_py = LAUNCHER_DIR / "launcher.py"
    run_sh = LAUNCHER_DIR / "cxw-x-thyo-launcher.sh"
    logo = REPO_ROOT / "wallp" / "logo.png"
    banner = REPO_ROOT / "wallp" / "rust.png"
    for needed in (launcher_py, run_sh, logo, banner):
        if not needed.is_file():
            raise SystemExit(f"file wajib tidak ditemukan: {needed}")

    game_files = _collect_game_files(arch, game_bin, prepare_bin)
    py_bytes = launcher_py.read_bytes()
    logo_bytes = logo.read_bytes()
    banner_bytes = banner.read_bytes()
    root = f"{PACKAGE}-{VERSION}-macos-{arch}"
    app = f"{root}/ThyoMC Launcher.app"
    tar_files: dict[str, tuple[bytes, int]] = {
        f"{app}/Contents/Info.plist": (_info_plist(), 0o644),
        f"{app}/Contents/MacOS/ThyoMC-Launcher": (MACOS_WRAPPER.encode(), 0o755),
        f"{app}/Contents/Resources/launcher.py": (py_bytes, 0o644),
        f"{app}/Contents/Resources/AppIcon.icns": (make_icns(logo_bytes), 0o644),
        f"{app}/Contents/Resources/assets/logo.png": (logo_bytes, 0o644),
        f"{app}/Contents/Resources/assets/rust.png": (banner_bytes, 0o644),
        f"{root}/launcher.py": (py_bytes, 0o644),
        f"{root}/cxw-x-thyo-launcher.sh": (run_sh.read_bytes(), 0o755),
        f"{root}/assets/logo.png": (logo_bytes, 0o644),
        f"{root}/assets/rust.png": (banner_bytes, 0o644),
        f"{root}/README.txt": (MACOS_README.encode(), 0o644),
    }
    for rel, blob in game_files.items():
        tar_files[f"{app}/Contents/Resources/{rel}"] = blob
        tar_files[f"{root}/{rel}"] = blob
    return tar_files


def gather_files(
    arch: str,
    game_bin: Path | None,
    prepare_bin: Path | None,
) -> tuple[dict[str, tuple[bytes, int]], dict[str, tuple[bytes, int]]]:
    """(deb data.tar files, portable zip files) for one architecture."""
    launcher_py = LAUNCHER_DIR / "launcher.py"
    run_sh = LAUNCHER_DIR / "cxw-x-thyo-launcher.sh"
    desktop = LAUNCHER_DIR / "desktop" / "cxw-x-thyo-launcher.desktop"
    logo = REPO_ROOT / "wallp" / "logo.png"
    banner = REPO_ROOT / "wallp" / "rust.png"
    for needed in (launcher_py, run_sh, desktop, logo, banner):
        if not needed.is_file():
            raise SystemExit(f"file wajib tidak ditemukan: {needed}")

    game_files = _collect_game_files(arch, game_bin, prepare_bin)

    py_bytes = launcher_py.read_bytes()
    deb_files: dict[str, tuple[bytes, int]] = {
        "./usr/lib/cxw-x-thyo/launcher.py": (py_bytes, 0o644),
        "./usr/lib/cxw-x-thyo/assets/logo.png": (logo.read_bytes(), 0o644),
        "./usr/lib/cxw-x-thyo/assets/rust.png": (banner.read_bytes(), 0o644),
        "./usr/bin/cxw-x-thyo-launcher": (BIN_WRAPPER.encode(), 0o755),
        "./usr/share/applications/cxw-x-thyo-launcher.desktop": (
            desktop.read_bytes(),
            0o644,
        ),
        "./usr/share/icons/hicolor/256x256/apps/cxw-x-thyo.png": (
            logo.read_bytes(),
            0o644,
        ),
        "./usr/share/doc/cxw-x-thyo-launcher/README.txt": (
            README_TXT.encode(),
            0o644,
        ),
    }
    for rel, blob in game_files.items():
        deb_files[f"./usr/lib/cxw-x-thyo/{rel}"] = blob

    root = f"{PACKAGE}-{VERSION}-linux-{arch}"
    tar_files: dict[str, tuple[bytes, int]] = {
        f"{root}/launcher.py": (py_bytes, 0o644),
        f"{root}/cxw-x-thyo-launcher.sh": (run_sh.read_bytes(), 0o755),
        f"{root}/install-desktop.sh": (INSTALL_DESKTOP_SH.encode(), 0o755),
        f"{root}/assets/logo.png": (logo.read_bytes(), 0o644),
        f"{root}/assets/rust.png": (banner.read_bytes(), 0o644),
        f"{root}/desktop/cxw-x-thyo-launcher.desktop": (desktop.read_bytes(), 0o644),
        f"{root}/README.txt": (README_TXT.encode(), 0o644),
    }
    for rel, blob in game_files.items():
        tar_files[f"{root}/{rel}"] = blob
    return deb_files, tar_files


WINDOWS_BAT = """\
@echo off
rem ThyoMC Launcher (CxW X Thyo) — Windows portable entry point.
cd /d "%~dp0"
where pythonw >nul 2>&1
if %ERRORLEVEL%==0 (
    start "" pythonw launcher.py %*
) else (
    python launcher.py %*
)
"""

WINDOWS_README_TXT = f"""\
ThyoMC Launcher {VERSION} — CxW X Thyo: Minecraft: Rust Edition (Windows)
=========================================================================

Buka launcher:
  Bila memakai installer setup .exe, buka "ThyoMC Launcher" dari menu
  Start atau pintasan desktop yang dibuat installer. Installer ini
  per-pengguna (tanpa admin) dan memasang ke
  %LOCALAPPDATA%\\Programs\\ThyoMC Launcher.

  Portable .zip: klik dua kali ThyoMC-Launcher.bat (butuh Python 3
  dengan Tkinter; python.org installer menyertakan Tkinter — centang
  "tcl/tk" saat install, plus Pillow bila ada:  pip install pillow).

Cara pakai:
  Tombol utama Install -> berubah jadi Play setelah terpasang. Install
  mengunduh game (bila belum ikut di paket), Minecraft Java Edition 26.3
  dari Mojang, dan Java 25 (JDK Eclipse Temurin untuk Windows x64/ARM64
  sesuai mesinmu — hanya bila belum ada Java 25+) otomatis, lalu
  menyiapkan resources. Tanpa akun Microsoft/Ely.by: Play langsung
  jalan; login Ely.by di Pengaturan hanya opsional untuk skin/nama
  premium di server online.
  Lokasi install default: %USERPROFILE%\\com.cocoxwho.thyomc
  (bisa diubah di Pengaturan). Pengaturan disimpan di
  %APPDATA%\\CxW X Thyo\\settings.json.
"""


def gather_windows_files(
    arch: str,
    game_bin: Path | None,
    prepare_bin: Path | None,
) -> dict[str, tuple[bytes, int]]:
    """Portable Windows zip files: launcher.py + .bat + assets + game/."""
    launcher_py = LAUNCHER_DIR / "launcher.py"
    logo = REPO_ROOT / "wallp" / "logo.png"
    banner = REPO_ROOT / "wallp" / "rust.png"
    for needed in (launcher_py, logo, banner):
        if not needed.is_file():
            raise SystemExit(f"file wajib tidak ditemukan: {needed}")

    game_files = _collect_game_files(arch, game_bin, prepare_bin)
    root = f"{PACKAGE}-{VERSION}-windows-{arch}"
    tar_files: dict[str, tuple[bytes, int]] = {
        f"{root}/launcher.py": (launcher_py.read_bytes(), 0o644),
        f"{root}/ThyoMC-Launcher.bat": (WINDOWS_BAT.encode(), 0o644),
        f"{root}/assets/logo.png": (logo.read_bytes(), 0o644),
        f"{root}/assets/rust.png": (banner.read_bytes(), 0o644),
        f"{root}/README.txt": (WINDOWS_README_TXT.encode(), 0o644),
    }
    for rel, blob in game_files.items():
        tar_files[f"{root}/{rel}"] = blob
    return tar_files


def _find_inno_compiler() -> Path | None:
    """ISCC.exe from PATH (Chocolatey shim) or Inno Setup's install folders."""
    for name in ("ISCC", "iscc"):
        found = shutil.which(name)
        if found:
            return Path(found)
    candidates: list[Path] = []
    for env in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"):
        base = os.environ.get(env)
        if base:
            candidates.append(Path(base) / "Inno Setup 6" / "ISCC.exe")
    candidates.append(Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"))
    candidates.append(Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _windows_setup_script(stage: Path, out_dir: Path, arch: str, icon: Path) -> str:
    stage_posix = stage.as_posix()
    lines = [
        "; ThyoMC Launcher Windows installer, generated by build_packages.py.",
        f'#define MyAppName "ThyoMC Launcher"',
        f'#define MyAppVersion "{VERSION}"',
        f'#define MyAppPublisher "CoCo X Who?"',
        f'#define MyAppURL "https://github.com/cocoxwho-thedev/ThyoMC-Launcher"',
        "[Setup]",
        "AppId={{8F3A2C41-6D5E-4B07-9A12-3C4D5E6F7A8B}",
        "AppName={#MyAppName}",
        "AppVersion={#MyAppVersion}",
        "AppPublisher={#MyAppPublisher}",
        "AppPublisherURL={#MyAppURL}",
        "AppSupportURL={#MyAppURL}",
        "DefaultDirName={localappdata}\\Programs\\ThyoMC Launcher",
        "DefaultGroupName=ThyoMC Launcher",
        "DisableProgramGroupPage=yes",
        "PrivilegesRequired=lowest",
        f"OutputDir={out_dir.as_posix()}",
        f"OutputBaseFilename={PACKAGE}-{VERSION}-windows-{arch}-setup",
        "Compression=lzma2",
        "SolidCompression=yes",
        "WizardStyle=modern",
        "UninstallDisplayName=ThyoMC Launcher",
        f"SetupIconFile={icon.as_posix()}",
        "[Tasks]",
        'Name: "desktopicon"; Description: "Buat pintasan di Desktop"; GroupDescription: "Pintasan:"',
        "[Files]",
        f'Source: "{stage_posix}\\*"; DestDir: "{{app}}"; Flags: ignoreversion recursesubdirs createallsubdirs',
        "[Icons]",
        'Name: "{group}\\ThyoMC Launcher"; Filename: "{app}\\ThyoMC-Launcher.bat"; WorkingDir: "{app}"; IconFilename: "{app}\\ThyoMC-Launcher.ico"',
        'Name: "{autodesktop}\\ThyoMC Launcher"; Filename: "{app}\\ThyoMC-Launcher.bat"; WorkingDir: "{app}"; IconFilename: "{app}\\ThyoMC-Launcher.ico"; Tasks: desktopicon',
        'Name: "{group}\\Uninstall ThyoMC Launcher"; Filename: "{uninstallexe}"',
        "[Run]",
        'Filename: "{app}\\ThyoMC-Launcher.bat"; Description: "Jalankan ThyoMC Launcher"; Flags: postinstall nowait skipifsilent',
        "",
    ]
    return "\n".join(lines)


def build_windows_installer(arch: str, files: dict[str, tuple[bytes, int]], out: Path) -> Path | None:
    """The Windows setup .exe via Inno Setup (ISCC), or None when unavailable.

    Per-user install (no admin) into %LOCALAPPDATA%\\Programs, so the
    folder stays writable for the launcher's own companion files; the
    game data itself installs to %USERPROFILE%\\com.cocoxwho.thyomc as
    with the portable zip.
    """
    iscc = _find_inno_compiler()
    if iscc is None:
        print(
            "::warning::Inno Setup (ISCC) not found — skipping the Windows "
            "setup .exe; the portable .zip is still built.",
            flush=True,
        )
        return None
    root = f"{PACKAGE}-{VERSION}-windows-{arch}"
    with tempfile.TemporaryDirectory(prefix="thyomc-win-installer-") as tmp:
        stage = Path(tmp) / "stage"
        logo: bytes | None = None
        for name, (data, _mode) in files.items():
            rel = name[len(root) + 1:] if name.startswith(root + "/") else name
            if rel == "assets/logo.png":
                logo = data
            dest = stage / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        icon = stage / "ThyoMC-Launcher.ico"
        icon.write_bytes(make_ico(logo or b""))
        script = Path(tmp) / "ThyoMC-Launcher.iss"
        script.write_text(_windows_setup_script(stage, out.parent, arch, icon), encoding="utf-8")
        subprocess.run([str(iscc), str(script)], check=True)
    if not out.is_file() or out.stat().st_size == 0:
        raise SystemExit(f"Inno Setup selesai tetapi {out} tidak dibuat")
    return out


def build_macos_dmg(arch: str, files: dict[str, tuple[bytes, int]], out: Path) -> Path | None:
    """The macOS .dmg holding ThyoMC Launcher.app, via hdiutil (Mac hosts only).

    The staging folder deliberately holds only the .app (plus README) —
    no Applications symlink, which hdiutil could dereference into a
    copy of the whole Applications folder.
    """
    hdiutil = shutil.which("hdiutil")
    if hdiutil is None:
        print(
            "::warning::hdiutil not found — skipping the macOS .dmg; "
            "the .app .zip is still built.",
            flush=True,
        )
        return None
    root = f"{PACKAGE}-{VERSION}-macos-{arch}"
    app_prefix = f"{root}/ThyoMC Launcher.app/"
    with tempfile.TemporaryDirectory(prefix="thyomc-macos-dmg-") as tmp:
        stage = Path(tmp) / "ThyoMC Launcher.dmg-root"
        stage.mkdir(parents=True)
        for name, (data, mode) in sorted(files.items()):
            if name.startswith(app_prefix):
                dest = stage / name[len(root) + 1:]
            elif name == f"{root}/README.txt":
                dest = stage / "README.txt"
            else:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            try:
                dest.chmod(mode)
            except OSError:
                pass
        subprocess.run(
            [
                hdiutil,
                "create",
                "-volname",
                "ThyoMC Launcher",
                "-srcfolder",
                str(stage),
                "-ov",
                "-format",
                "UDIZ",
                str(out),
            ],
            check=True,
        )
    if not out.is_file() or out.stat().st_size == 0:
        raise SystemExit(f"hdiutil selesai tetapi {out} tidak dibuat")
    return out


def build_all(arches, game_bin, prepare_bin, out_dir: Path, os_name: str = "linux") -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    built: list[Path] = []
    for arch in arches:
        if os_name == "macos":
            mac_files = gather_macos_files(arch, game_bin, prepare_bin)
            bundle = out_dir / f"{PACKAGE}-{VERSION}-macos-{arch}.zip"
            built.append(build_zip(arch, mac_files, bundle))
            dmg = build_macos_dmg(
                arch, mac_files, out_dir / f"{PACKAGE}-{VERSION}-macos-{arch}.dmg"
            )
            if dmg is not None:
                built.append(dmg)
            continue
        if os_name == "windows":
            win_files = gather_windows_files(arch, game_bin, prepare_bin)
            bundle = out_dir / f"{PACKAGE}-{VERSION}-windows-{arch}.zip"
            built.append(build_zip(arch, win_files, bundle))
            setup_exe = build_windows_installer(
                arch,
                win_files,
                out_dir / f"{PACKAGE}-{VERSION}-windows-{arch}-setup.exe",
            )
            if setup_exe is not None:
                built.append(setup_exe)
            continue
        deb_files, tar_files = gather_files(arch, game_bin, prepare_bin)
        deb = out_dir / f"{PACKAGE}_{VERSION}_{arch}.deb"
        built.append(build_deb(arch, deb_files, deb))
        bundle = out_dir / f"{PACKAGE}-{VERSION}-linux-{arch}.zip"
        built.append(build_zip(arch, tar_files, bundle))
    return built


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build ThyoMC Launcher packages (CxW X Thyo)")
    parser.add_argument("--os", choices=("linux", "macos", "windows"), default="linux")
    parser.add_argument("--arch", choices=(*ARCHES, *MAC_ARCHES, *WINDOWS_ARCHES, "all"), default="all")
    parser.add_argument("--game-bin", type=Path, help="Linux game binary for the arch, bundled into the packages")
    parser.add_argument("--prepare-bin", type=Path, help="Linux prepare binary, bundled with --game-bin")
    parser.add_argument("--out", type=Path, default=LAUNCHER_DIR / "dist")
    args = parser.parse_args(argv)

    if args.prepare_bin and not args.game_bin:
        parser.error("--prepare-bin needs --game-bin")
    for label, path in (("--game-bin", args.game_bin), ("--prepare-bin", args.prepare_bin)):
        if path is not None and not path.is_file():
            parser.error(f"{label} not found: {path}")

    pool = (
        MAC_ARCHES if args.os == "macos"
        else WINDOWS_ARCHES if args.os == "windows"
        else ARCHES
    )
    if args.arch != "all" and args.arch not in pool:
        parser.error(f"--arch {args.arch} is not a {args.os} arch (choose from {pool})")
    arches = pool if args.arch == "all" else (args.arch,)
    if args.game_bin and len(arches) > 1 and binary_arch(args.game_bin) not in (None, "universal"):
        # One binary can only match one arch; building both would ship the
        # wrong-arch binary in the other package.
        detected = binary_arch(args.game_bin)
        normalized = {"amd64": "x86_64"}.get(detected or "", detected or "")
        arches = (normalized,) if normalized in arches else arches[:1]
        print(f"--game-bin is {detected}; building only that arch")

    for path in build_all(arches, args.game_bin, args.prepare_bin, args.out, os_name=args.os):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"{path}  {path.stat().st_size} bytes  sha256:{digest}")
    if not args.game_bin:
        print(
            "note: no --game-bin given, so the packages are launcher-only;\n"
            "Install on the target machine then uses CXW_X_THYO_GAME_URL,\n"
            "a CXW_X_THYO_GAME_BIN path, or a cargo build from a checkout."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
