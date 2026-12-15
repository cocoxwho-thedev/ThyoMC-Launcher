#!/usr/bin/env python3
"""ThyoMC Launcher — CxW X Thyo: Minecraft: Rust Edition (Linux/macOS/Windows, Python).

The window mirrors the reference mockup: a pale-blue sidebar with the
logo (Minecraft: Rust Edition, Pengaturan/Settings, Cek Update), a
1920x1080 banner (``wallp/rust.png``, shown full-frame at 16:9), and one
large action button. That button reads **Install** until the game is
installed into the install folder — by default
``~/com.cocoxwho.thyomc``, changeable in Pengaturan — then it becomes
**Play**. Cek Update compares against the latest GitHub release of
``cocoxwho-thedev/ThyoMC-Launcher``.

Install sources, in order:

1. ``CXW_X_THYO_GAME_BIN`` (and ``CXW_X_THYO_PREPARE_BIN``) if set;
2. a binary bundled beside this script (``game/``, ``bin/`` or the
   script folder itself — the portable tarball / ``.deb`` layout);
3. an already-built binary in a source checkout (``target/release``);
4. ``cargo build`` from the vendored game source in ``cxw-x-thyo/``
   (next to this launcher folder in the repository), when cargo is
   available;
5. a download of this repository's latest release package (which
   bundles the binary) — automatic, no URL to configure;
   ``CXW_X_THYO_GAME_URL`` overrides the download URL when set.

Install then also sets up everything Play needs, automatically — no
official launcher is required:

* **Minecraft: Java Edition 26.3** is downloaded from Mojang's public
  CDN (piston-meta / piston-data / libraries.minecraft.net /
  resources.download.minecraft.net) into ``<home>/minecraft`` in the
  official-launcher layout (``versions/26.3/``, ``libraries/``,
  ``assets/``). The version JSON is the exact file pinned by the game's
  ``research-lock.json`` and every file is SHA-1-verified.
* **Java 25 only when needed**: an existing JDK 25+ (``CXW_X_THYO_JAVA_HOME``,
  ``JAVA_HOME``, or ``java`` on PATH) is reused as-is; otherwise the
  Eclipse Temurin JDK 25 build for *this* OS/architecture (Linux/macOS
  tar.gz, Windows zip; x86_64 or arm64/aarch64 via Adoptium) is
  downloaded into ``<home>/runtime/jdk-25/`` (SHA-256-verified). A JDK,
  not a JRE, because the game's exporters are compiled with ``javac``
  on first prepare when no precompiled bundle is shipped.
* **No account check, ever**: neither Install nor Play asks for (or
  requires) a Microsoft account — the Mojang downloads above come from
  the public CDN, and Play starts straight away. Ely.by login stays
  optional (premium name/skin on online servers); without a session
  the game plays offline.
* The game's prepare tool then builds the resources from those files
  (``--prepare --complete`` with ``--minecraft-dir``, ``--server-jar``
  and ``--java-home`` pointed at the downloads above), so Play works
  straight away. ``CXW_X_THYO_SKIP_RUNTIME=1`` skips the Minecraft/Java
  downloads (binary-only install, e.g. for tests).

Play passes the prepared resources the game needs. When no prepared
resources are found yet, Play completes any missing runtime downloads
and runs the prepare tool first (with its JSON progress).

The GUI is plain Tkinter (the ``python3-tk`` package on Debian/Ubuntu).
Pillow (``python3-pil``) is used when present for crisp, rounded banner
resizing and only improves the fallback rendering otherwise.

Headless use (scripts, tests, CI):

    launcher.py --check        print install state as JSON, exit 0
    launcher.py --install      install without a window
    launcher.py --play  -- <game args...>
    launcher.py --print-launch-command   show the Play command as JSON
    launcher.py --check-update print latest-release info as JSON
    launcher.py --version

``CXW_X_THYO_HOME`` overrides the install folder (used by tests so no
real home folder is ever touched); the folder chosen in Pengaturan is
saved in the settings file (``CXW_X_THYO_CONFIG`` overrides its path).
"""

from __future__ import annotations

import argparse
import errno
import getpass
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.error
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

APP_NAME = "CxW X Thyo"
LAUNCHER_NAME = "ThyoMC Launcher"
GAME_TITLE = "Minecraft: Rust Edition"
VERSION = "1.12.0"
# The launcher's GitHub home: Cek Update reads its latest release. The
# game itself is CxW X Thyo underneath ThyoMC Launcher's name.
DEFAULT_UPDATE_REPO = "cocoxwho-thedev/ThyoMC-Launcher"
DEFAULT_INSTALL_DIRNAME = "com.cocoxwho.thyomc"

# File names of the compiled game: the game source vendored in
# ``cxw-x-thyo/`` builds ``cxw-x-thyo`` / ``cxw-x-thyo-prepare``. The
# pre-rebrand names are still recognised when locating a binary bundled
# by an older package.
_EXE = ".exe" if os.name == "nt" else ""
GAME_BIN_NAME = f"cxw-x-thyo{_EXE}"
PREPARE_BIN_NAME = f"cxw-x-thyo-prepare{_EXE}"
LEGACY_GAME_BIN_NAME = f"cxw-rust-system{_EXE}"
LEGACY_PREPARE_BIN_NAME = f"cxw-rust-prepare{_EXE}"
DISPLAY_GAME_NAME = GAME_BIN_NAME
RESOURCES_MANIFEST = "cxw-x-thyo-resources.json"
LEGACY_RESOURCES_MANIFEST = "cxw-rust-resources.json"
STATE_FILE = "state.json"

# Pinned runtime the game needs: Minecraft: Java Edition 26.3 and a
# Java 25 runtime (a JDK — see ensure_java). The authoritative pins live
# in the game's research-lock.json (load_lock); these fallbacks mirror
# the current lock so the downloads still verify when no lock file is
# nearby (e.g. a launcher-only package).
MINECRAFT_VERSION = "26.3"
JAVA_MAJOR = 25
PINNED_MANIFEST_SHA1 = "11f1aefe473eefba0af62e3286c33b692807b2eb"
PINNED_CLIENT_SHA1 = "e877b6a07acd633fb3bb475002175cec036e7b87"
PINNED_SERVER_SHA1 = "33680f5f2ac32864d6d7cf5e56a705fdb3e05f4c"
ACCEPTED_MANIFEST_SHA1 = {
    PINNED_MANIFEST_SHA1,
    "4fe1aa1ef8da1cb95c5bad1fb98890ca56dd8ca3",
    "702fe59163c6ee6578607daa85811d9bc9c7cc40",
    "61fff1316bd50312624a858bbb5eb18fa45208ed",
    "5df1795e16eea19d75b923d66ecca9ce183353c5",
    "80608ff6753705b6a82e2cb86a5937d4d233abd4",
    "9f67e10ed013deeaad20ac3c800652765d493408",
    "969f7ab0ce024e8dcf95372971bcf291b34ed9f7",
    "ead839cbccf0ddf013c3f935f2840080b5cb0d26",
    "5f217ef4e6d440e2049d5d91ffcb09ade0da79c0",
}
MOJANG_VERSION_MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
MOJANG_PACKAGES_BASE = "https://piston-meta.mojang.com/v1/packages"
MOJANG_RESOURCES_BASE = "https://resources.download.minecraft.net"
ADOPTIUM_ASSETS_URL = (
    "https://api.adoptium.net/v3/assets/feature_releases/{major}/ga"
    "?architecture={arch}&heap_size=normal&image_type=jdk&jvm_impl=hotspot"
    "&os={os}&project=jdk&vendor=eclipse"
)

ENV_HOME = "CXW_X_THYO_HOME"
ENV_GAME_BIN = "CXW_X_THYO_GAME_BIN"
ENV_PREPARE_BIN = "CXW_X_THYO_PREPARE_BIN"
ENV_GAME_URL = "CXW_X_THYO_GAME_URL"
ENV_RESOURCES = "CXW_X_THYO_RESOURCES"
ENV_CONFIG = "CXW_X_THYO_CONFIG"
ENV_UPDATE_REPO = "CXW_X_THYO_UPDATE_REPO"
ENV_START_PAGE = "CXW_X_THYO_START_PAGE"
ENV_SESSION = "CXW_X_THYO_SESSION"
ENV_NO_SPLASH = "CXW_X_THYO_NO_SPLASH"
ENV_SPLASH_MS = "CXW_X_THYO_SPLASH_MS"
ENV_OFFLINE = "CXW_X_THYO_OFFLINE"
ENV_SKIP_RUNTIME = "CXW_X_THYO_SKIP_RUNTIME"
ENV_MINECRAFT_DIR = "CXW_X_THYO_MINECRAFT_DIR"
ENV_VERSION_JSON_URL = "CXW_X_THYO_VERSION_JSON_URL"
ENV_JAVA_HOME = "CXW_X_THYO_JAVA_HOME"
ENV_JAVA_URL = "CXW_X_THYO_JAVA_URL"
ENV_JAVA_SHA256 = "CXW_X_THYO_JAVA_SHA256"

# platform.machine() -> (release-archive arch, .deb arch)
ARCHES = {
    "x86_64": ("x86_64", "amd64"),
    "amd64": ("x86_64", "amd64"),
    "aarch64": ("arm64", "arm64"),
    "arm64": ("arm64", "arm64"),
}

LogFn = object  # callable(str) -> None
ProgressFn = object  # callable(float | None) -> None


def _noop(*_args):
    return None


def machine_arches() -> tuple[str, str]:
    """(release arch, deb arch) for this machine, e.g. ("x86_64", "amd64")."""
    return ARCHES.get(platform.machine().lower(), (platform.machine().lower(),) * 2)


def pure_default_home() -> Path:
    """The factory install folder: /home/<user>/com.cocoxwho.thyomc."""
    return Path.home() / DEFAULT_INSTALL_DIRNAME


def settings_path() -> Path:
    """Where Pengaturan choices live (overridable for tests).

    Windows uses ``%APPDATA%\\CxW X Thyo\\settings.json``; elsewhere the
    XDG location (``~/.config/cxw-x-thyo/settings.json``) is unchanged
    so existing Linux/macOS settings and accounts keep being found.
    """
    override = os.environ.get(ENV_CONFIG)
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "CxW X Thyo" / "settings.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "cxw-x-thyo" / "settings.json"


def load_settings(path: Path | None = None) -> dict:
    try:
        data = json.loads((path or settings_path()).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data: dict, path: Path | None = None) -> Path:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    merged = {**load_settings(target), **data}
    target.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def resolve_install_home() -> Path:
    """Install folder: env override, then the Pengaturan choice, then default."""
    override = os.environ.get(ENV_HOME)
    if override:
        return Path(override).expanduser()
    saved = load_settings().get("install_home")
    if saved:
        return Path(str(saved)).expanduser()
    return pure_default_home()


def default_home() -> Path:
    """Where the game installs right now (see resolve_install_home)."""
    return resolve_install_home()


def resolve_update_repo() -> str:
    env_repo = os.environ.get(ENV_UPDATE_REPO)
    if env_repo:
        return env_repo
    saved = load_settings().get("update_repo")
    return str(saved) if saved else DEFAULT_UPDATE_REPO


def version_tuple(text: str) -> tuple[int, ...]:
    """'v1.10.2' / '1.10.2' -> (1, 10, 2); trailing junk after numbers is ignored."""
    cleaned = str(text).strip().lstrip("vV")
    parts: list[int] = []
    for piece in cleaned.split("."):
        digits = ""
        for ch in piece:
            if ch.isdigit():
                digits += ch
            else:
                break
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def parse_release(payload: dict, current_version: str = VERSION) -> dict:
    """One GitHub release payload -> update info for the current version."""
    tag = str(payload.get("tag_name", "")).strip()
    if not tag:
        raise RuntimeError("Respons rilis GitHub tidak berisi tag_name.")
    latest = tag.lstrip("vV")
    current_tuple = version_tuple(current_version)
    latest_tuple = version_tuple(latest)
    width = max(len(current_tuple), len(latest_tuple))
    current_tuple += (0,) * (width - len(current_tuple))
    latest_tuple += (0,) * (width - len(latest_tuple))
    return {
        "current_version": current_version,
        "latest_version": latest,
        "tag": tag,
        "update_available": latest_tuple > current_tuple,
        "release_name": payload.get("name") or tag,
        "release_url": payload.get("html_url") or "",
        "published_at": payload.get("published_at") or "",
        "repo": resolve_update_repo(),
    }


def _fetch_latest_release(repo: str) -> dict:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"ThyoMC-Launcher/{VERSION}",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - fixed GitHub API host
        return json.loads(response.read().decode("utf-8"))


def check_update(current_version: str = VERSION, repo: str | None = None, fetch=None) -> dict:
    """Ask GitHub for the launcher's latest release and compare versions.

    ``fetch`` may be injected (repo -> payload dict) by tests.
    """
    repo = repo or resolve_update_repo()
    try:
        payload = (fetch or _fetch_latest_release)(repo)
    except Exception as exc:
        raise RuntimeError(
            f"Tidak bisa cek update ke github.com/{repo} ({exc}). "
            "Periksa koneksi internetmu, lalu coba lagi."
        ) from exc
    if isinstance(payload, (bytes, str)):
        payload = json.loads(payload)
    info = parse_release(payload, current_version)
    info["repo"] = repo
    return info


# --------------------------------------------------------------------------
# Ely.by account (the game's signed-in session, user_type "elyby").
# Protocol: the legacy authserver flow — authenticate/validate/refresh at
# authserver.ely.by/auth — the same one this ecosystem's earlier launcher
# used, rebranded end to end: every request this launcher makes identifies
# as ThyoMC Launcher / CxW X Thyo and the stored session carries the brand.
# At Play the token is handed to the game in a fresh (0600, <120 s old)
# session file it reads once and deletes; see write_session_handoff.

ELY_AUTH_BASE = "https://authserver.ely.by/auth"
ELY_USER_AGENT = f"ThyoMC-Launcher/{VERSION} (CxW X Thyo)"


class ElyAuthError(RuntimeError):
    """An Ely.by login/validate/refresh failure with a player-facing message."""


def _ely_post_default(url: str, payload: dict, timeout: float = 20):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": ELY_USER_AGENT},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed Ely.by host
            body = response.read().decode("utf-8", "replace")
            return response.status, (json.loads(body) if body.strip() else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace") if exc.fp else ""
        try:
            return exc.code, (json.loads(body) if body.strip() else {})
        except ValueError:
            return exc.code, {}
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ElyAuthError(
            f"Tidak bisa menghubungi Ely.by ({exc}). Periksa koneksi internetmu."
        ) from exc


def _ely_error_text(status: int, data: dict) -> str:
    message = str(data.get("errorMessage") or data.get("error") or f"HTTP {status}")
    if "two factor" in message.lower() or "twofactor" in message.lower():
        message += (
            " Akunmu memakai 2FA: masukkan password dengan format "
            "password:token (token dari aplikasi autentikator)."
        )
    return message


def ely_login(username: str, password: str, transport=None, client_token: str | None = None) -> dict:
    """Log in at Ely.by; returns the stored account dict (token included)."""
    username = (username or "").strip()
    if not username or not password:
        raise ElyAuthError("Username dan password Ely.by wajib diisi.")
    post = transport or _ely_post_default
    status, data = post(
        f"{ELY_AUTH_BASE}/authenticate",
        {
            "username": username,
            "password": password,
            "clientToken": client_token or uuid.uuid4().hex,
            "requestUser": True,
        },
    )
    if status != 200:
        raise ElyAuthError(f"Login Ely.by gagal: {_ely_error_text(status, data)}")
    profile = data.get("selectedProfile") or {}
    profile_id = str(profile.get("id") or "")
    if not data.get("accessToken") or not profile_id:
        raise ElyAuthError("Respons Ely.by tidak berisi profil akun. Coba lagi.")
    return {
        "type": "elyby",
        "username": str(profile.get("name") or username),
        "uuid": profile_id.replace("-", ""),
        "access_token": str(data["accessToken"]),
        "client_token": str(data.get("clientToken") or client_token or ""),
    }


def ely_validate(account: dict, transport=None) -> bool:
    post = transport or _ely_post_default
    status, _data = post(
        f"{ELY_AUTH_BASE}/validate",
        {"accessToken": account["access_token"], "clientToken": account["client_token"]},
    )
    return status == 204


def ely_refresh(account: dict, transport=None) -> dict:
    post = transport or _ely_post_default
    status, data = post(
        f"{ELY_AUTH_BASE}/refresh",
        {
            "accessToken": account["access_token"],
            "clientToken": account["client_token"],
            "requestUser": True,
        },
    )
    if status != 200 or not data.get("accessToken"):
        raise ElyAuthError(
            f"Sesi Ely.by kedaluwarsa atau ditolak: {_ely_error_text(status, data)} "
            "Silakan login ulang di halaman Login Ely.by."
        )
    updated = dict(account)
    updated["access_token"] = str(data["accessToken"])
    profile = data.get("selectedProfile") or {}
    if profile.get("name"):
        updated["username"] = str(profile["name"])
    if profile.get("id"):
        updated["uuid"] = str(profile["id"]).replace("-", "")
    if data.get("clientToken"):
        updated["client_token"] = str(data["clientToken"])
    return updated


def ensure_ely_valid(account: dict, transport=None) -> dict:
    """Return a still-valid Ely.by account, refreshing the token when needed."""
    if ely_validate(account, transport=transport):
        return dict(account)
    return ely_refresh(account, transport=transport)


def session_path() -> Path:
    """Where Ely.by accounts are stored (owner-only multi-account file)."""
    override = os.environ.get(ENV_SESSION)
    if override:
        return Path(override).expanduser()
    return settings_path().parent / "accounts.json"


# Backwards-readable alias: the accounts store replaced the single session.
def accounts_path() -> Path:
    return session_path()


def _write_private_json(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    try:
        tmp.chmod(0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    return path


def _account_record(account: dict) -> dict:
    return {
        **account,
        "brand": APP_NAME,
        "launcher": LAUNCHER_NAME,
        "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _read_accounts_file(path: Path) -> dict:
    """Raw store: {"active_id", "accounts": [...]}; a legacy single-session
    file (one account object at the top level) reads as a one-item store."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"active_id": None, "accounts": []}
    if not isinstance(data, dict):
        return {"active_id": None, "accounts": []}
    if isinstance(data.get("accounts"), list):
        accounts = [a for a in data["accounts"] if isinstance(a, dict) and a.get("type") == "elyby"
                    and all(a.get(k) for k in ("username", "uuid", "access_token", "client_token"))]
        active = data.get("active_id") or (accounts[0]["uuid"] if accounts else None)
        return {"active_id": active, "accounts": accounts}
    if data.get("type") == "elyby" and all(
        data.get(k) for k in ("username", "uuid", "access_token", "client_token")
    ):
        return {"active_id": data["uuid"], "accounts": [data]}
    return {"active_id": None, "accounts": []}


def _write_accounts_file(store: dict, path: Path) -> Path:
    payload = {
        "brand": APP_NAME,
        "launcher": LAUNCHER_NAME,
        "active_id": store.get("active_id"),
        "accounts": store.get("accounts", []),
    }
    return _write_private_json(path, payload)


def load_accounts(path: Path | None = None) -> list[dict]:
    return _read_accounts_file(path or session_path())["accounts"]


def get_active_account(path: Path | None = None) -> dict | None:
    store = _read_accounts_file(path or session_path())
    for account in store["accounts"]:
        if account.get("uuid") == store.get("active_id"):
            return account
    return store["accounts"][0] if store["accounts"] else None


def save_account(account: dict, path: Path | None = None) -> Path:
    """Add or update an account and make it the active one."""
    target = path or session_path()
    store = _read_accounts_file(target)
    record = _account_record(account)
    rest = [a for a in store["accounts"] if a.get("uuid") != record.get("uuid")]
    store["accounts"] = rest + [record]
    store["active_id"] = record.get("uuid")
    return _write_accounts_file(store, target)


def set_active_account(account_uuid: str, path: Path | None = None) -> bool:
    target = path or session_path()
    store = _read_accounts_file(target)
    if not any(a.get("uuid") == account_uuid for a in store["accounts"]):
        return False
    store["active_id"] = account_uuid
    _write_accounts_file(store, target)
    return True


def remove_account(account_uuid: str, path: Path | None = None) -> bool:
    """Forget one account; the next saved account becomes active, if any."""
    target = path or session_path()
    store = _read_accounts_file(target)
    before = len(store["accounts"])
    store["accounts"] = [a for a in store["accounts"] if a.get("uuid") != account_uuid]
    if len(store["accounts"]) == before:
        return False
    if store.get("active_id") == account_uuid:
        store["active_id"] = store["accounts"][0]["uuid"] if store["accounts"] else None
    _write_accounts_file(store, target)
    return True


def save_session(account: dict, path: Path | None = None) -> Path:
    """Backwards-compatible name: save (upsert + activate) one account."""
    return save_account(account, path)


def load_session(path: Path | None = None) -> dict | None:
    """The active Ely.by account (what Play hands to the game)."""
    return get_active_account(path)


def clear_session(path: Path | None = None) -> None:
    """Forget the active account (logout); other saved accounts stay."""
    target = path or session_path()
    active = get_active_account(target)
    if active is not None:
        remove_account(str(active["uuid"]), target)
        return
    try:
        target.unlink(missing_ok=True)
    except OSError:
        pass


def _get_default(url: str, timeout: float = 15) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url, headers={"User-Agent": ELY_USER_AGENT}, method="GET"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed Ely.by host
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except (urllib.error.URLError, TimeoutError):
        return 0, b""


def fetch_ely_profile_textures(account_uuid: str, transport_get=None) -> dict:
    """The account's Ely.by textures: {"skin": png|None, "cape": png|None, "slim": bool}.

    Mirrors how the game resolves an Ely profile: session profile ->
    textures property -> SKIN/CAPE url -> texture bytes. The GUI crops
    the face (8,8)-(16,16) out of the skin for the profile avatar and
    renders the full skin (plus cape) on the Skins page.
    """
    empty = {"skin": None, "cape": None, "slim": False}
    get = transport_get or _get_default
    undashed = str(account_uuid).replace("-", "")
    status, body = get(f"https://authserver.ely.by/session/profile/{undashed}?unsigned=true")
    if status != 200 or not body:
        return empty
    try:
        profile = json.loads(body.decode("utf-8", "replace"))
        import base64

        value = ""
        for prop in profile.get("properties") or []:
            if prop.get("name") == "textures":
                value = str(prop.get("value") or "")
                break
        textures = json.loads(base64.b64decode(value).decode("utf-8", "replace")) if value else {}
        entries = textures.get("textures") or {}
    except Exception:
        return empty

    def _texture(kind):
        # Ely.by texture URLs are direct storage links
        # (http://ely.by/storage/skins/<hash>.png), not Mojang-style
        # hash-only URLs — fetch the URL as given, like the game does.
        # The textures.ely.by/<hash> form is only a fallback.
        url = str((entries.get(kind) or {}).get("url") or "")
        if not url:
            return None
        st, png = get(url)
        if st == 200 and png:
            return png
        if url.startswith("http://"):
            st, png = get("https://" + url[len("http://"):])
            if st == 200 and png:
                return png
        hash_ = url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".png")
        if hash_:
            st, png = get(f"https://textures.ely.by/textures/{hash_}")
            if st == 200 and png:
                return png
        return None

    skin_meta = (entries.get("SKIN") or {}).get("metadata") or {}
    return {
        "skin": _texture("SKIN"),
        "cape": _texture("CAPE"),
        "slim": str(skin_meta.get("model") or "") == "slim",
    }


def fetch_ely_skin_png(account_uuid: str, transport_get=None) -> bytes | None:
    """The account's skin texture PNG from Ely.by, or None when unavailable."""
    return fetch_ely_profile_textures(account_uuid, transport_get=transport_get)["skin"]


# Skin UV layout (classic 64x64): each part is a box (w, h, d) whose
# faces live at a parametric origin — top=(ox+d,oy), right=(ox,oy+d),
# front=(ox+d,oy+d), left=(ox+d+w,oy+d), back=(ox+d+w+d,oy+d). The head
# overlay (hat) at (32,0) is the one second layer whose origin is
# unambiguous; jacket/sleeve overlays are left to the game itself.
_SKIN_PARTS = {
    # name: (origin_x, origin_y, w, h, d)
    "head": (0, 0, 8, 8, 8),
    "torso": (16, 16, 8, 12, 4),
    "right_arm": (40, 16, 4, 12, 4),
    "left_arm": (32, 48, 4, 12, 4),
    "right_leg": (4, 16, 4, 12, 4),
    "left_leg": (16, 48, 4, 12, 4),
}
_HEAD_OVERLAY_ORIGIN = (32, 0)

# Second-layer (overlay) origins in the 64x64 layout: jacket, sleeves and
# pants. Rendered inflated by half a texel over the base parts, like the
# head overlay above — the layers a real skin actually wears in game.
_OVERLAY_ORIGINS = {
    "torso": (20, 32),
    "right_arm": (44, 16),
    "left_arm": (36, 48),
    "right_leg": (4, 32),
    "left_leg": (20, 48),
}


def _skin_parts_for(slim: bool = False) -> dict:
    """UV parts for the classic or slim (Alex) model.

    Slim arms are 3 texels wide (not 4); every other part is identical.
    """
    parts = dict(_SKIN_PARTS)
    if slim:
        parts["right_arm"] = (40, 16, 3, 12, 4)
        parts["left_arm"] = (32, 48, 3, 12, 4)
    return parts


def _skin_faces(skin, ox, oy, w, h, d):
    def region(x, y, ww, hh):
        return skin.crop((x, y, x + ww, y + hh))

    return {
        "top": region(ox + d, oy, w, d),
        "bottom": region(ox + d + w, oy, w, d),
        "right": region(ox, oy + d, d, h),
        "front": region(ox + d, oy + d, w, h),
        "left": region(ox + d + w, oy + d, d, h),
        "back": region(ox + d + w + d, oy + d, w, h),
    }


def _blit_quad(canvas, src, dst_pts):
    """Paste ``src`` (a face texture) onto the parallelogram dst_pts TL,TR,BR,BL."""
    from PIL import Image, ImageChops, ImageDraw

    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = dst_pts
    fw, fh = max(src.width, 1), max(src.height, 1)
    # dst = TL + u*(TR-TL)/fw? Solve dst->src affine: src = M^-1 (dst - TL).
    ux, uy = (x1 - x0) / fw, (y1 - y0) / fw
    vx, vy = (x3 - x0) / fh, (y3 - y0) / fh
    det = ux * vy - uy * vx
    if abs(det) < 1e-9:
        return
    a, b = vy / det, -vx / det
    d_, e = -uy / det, ux / det
    c = -(a * x0 + b * y0)
    f = -(d_ * x0 + e * y0)
    face = src.transform(canvas.size, Image.AFFINE, (a, b, c, d_, e, f), resample=Image.NEAREST)
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).polygon([(x0, y0), (x1, y1), (x2, y2), (x3, y3)], fill=255)
    face.putalpha(ImageChops.multiply(face.split()[3], mask))
    canvas.alpha_composite(face)


def render_skin_preview(skin_png, cape_png=None, *, back: bool = False, scale: int = 7, slim: bool = False):
    """A 3D-ish preview image of a skin (front or back), or None without Pillow.

    Drawn in texel space (front faces textured, top/right faces textured
    parallelograms) then upscaled NEAREST. ``cape_png`` (Ely.by web cape
    or the launcher's custom cape) hangs behind the torso; in back view
    it covers the back as in game.
    """
    try:
        from PIL import Image
    except Exception:
        return None
    try:
        skin = Image.open(io.BytesIO(skin_png)).convert("RGBA")
    except Exception:
        return None
    if skin.size == (64, 32):  # legacy: mirror right limbs into the left ones
        full = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        full.paste(skin, (0, 0))
        # right leg (4,16) -> left leg (16,48); right arm (40,16) -> left arm (32,48), mirrored
        for (sx, sy, dx, dy) in ((4, 16, 16, 48), (40, 16, 32, 48)):
            box = full.crop((sx, sy, sx + 16, sy + 16))
            full.paste(box.transpose(Image.FLIP_LEFT_RIGHT), (dx, dy))
        skin = full
    if skin.size != (64, 64):
        return None

    # Model layout in texels: depth extrudes up-right by (3,-3).
    DX, DY = 3, -3
    W, H = 16 + DX + 1, 38
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    parts = _skin_parts_for(slim)
    faces = {name: _skin_faces(skin, *spec) for name, spec in parts.items()}
    head_over = _skin_faces(skin, *_HEAD_OVERLAY_ORIGIN, 8, 8, 8)
    for kind in ("front", "back", "top", "right", "left"):
        base = faces["head"][kind]
        over = head_over[kind].copy()
        base.alpha_composite(over)
        faces["head"][kind] = base
    # Flat second layers composited over the base faces (jacket/sleeves/pants).
    for name, (ox, oy) in _OVERLAY_ORIGINS.items():
        _pw, _ph, _pd = parts[name][2], parts[name][3], parts[name][4]
        over_faces = _skin_faces(skin, ox, oy, _pw, _ph, _pd)
        for kind in ("front", "back", "top", "right", "left"):
            faces[name][kind].alpha_composite(over_faces[kind])

    def draw_part(name, faces_map, x, y):
        w, h = parts[name][2], parts[name][3]
        main = faces_map[name]["back" if back else "front"]
        side = faces_map[name]["left" if back else "right"]
        _blit_quad(canvas, side, [(x + w, y), (x + w + DX, y + DY), (x + w + DX, y + h + DY), (x + w, y + h)])
        _blit_quad(canvas, faces_map[name]["top"], [(x, y), (x + DX, y + DY), (x + w + DX, y + DY), (x + w, y)])
        _blit_quad(canvas, main, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])

    def draw_cape():
        if not cape_png:
            return
        try:
            cape = Image.open(io.BytesIO(cape_png)).convert("RGBA")
        except Exception:
            return
        # Cape texture front face is the (0,0)-(10,16) region (64x32 sheet).
        cw = min(10, cape.width)
        ch = min(16, cape.height)
        face = cape.crop((0, 0, cw, ch))
        x0, y0 = 4 + (8 - cw) // 2, 12
        _blit_quad(canvas, face, [(x0, y0), (x0 + cw, y0), (x0 + cw, y0 + ch), (x0, y0 + ch)])

    # Draw order: legs, cape (front view: behind torso), arms, torso,
    # head. In back view the cape is drawn over the torso back instead.
    # Viewer-left shows the character's right limbs in front view and
    # the left limbs in back view.
    leg_l = "right_leg" if back else "left_leg"   # viewer-left leg
    leg_r = "left_leg" if back else "right_leg"
    arm_l = "left_arm" if back else "right_arm"   # viewer-left arm (character right in front view)
    arm_r = "right_arm" if back else "left_arm"
    draw_part(leg_l, faces, 4, 24)
    draw_part(leg_r, faces, 8, 24)
    if not back:
        draw_cape()
    draw_part(arm_l, faces, 0, 12)
    draw_part("torso", faces, 4, 12)
    draw_part(arm_r, faces, 13 if slim else 12, 12)
    if back:
        draw_cape()
    draw_part("head", faces, 4, 4)
    result = canvas.resize((W * scale, H * scale), Image.NEAREST)
    return result


# --------------------------------------------------------------------------
# True-3D skin preview: box parts with pivots, per-face perspective
# texturing, painter sorting, and pose/animation support (walk, run,
# jump, sneak, wave, attack, eat, swim). Pure Pillow; render_skin_3d is
# headless-testable like the flat preview above.

SKIN_ANIMATIONS = {
    "diam": "Diam (idle)",
    "jalan": "Berjalan",
    "lari": "Berlari",
    "lompat": "Melompat",
    "jongkok": "Jongkok",
    "lambai": "Melambai",
    "serang": "Serang",
    "makan": "Makan",
    "berenang": "Berenang",
}

# part: (pivot, box min, box max, uv origin, w, h, d) — box coords are
# relative to the pivot, in texels; character faces +z, up is +y.
_PART_BOXES = {
    "head": ((0, 24, 0), (-4, 0, -4), (4, 8, 4), (0, 0), 8, 8, 8),
    "torso": ((0, 12, 0), (-4, 0, -2), (4, 12, 2), (16, 16), 8, 12, 4),
    "right_arm": ((-4, 24, 0), (-4, -12, -2), (0, 0, 2), (40, 16), 4, 12, 4),
    "left_arm": ((4, 24, 0), (0, -12, -2), (4, 0, 2), (32, 48), 4, 12, 4),
    "right_leg": ((-2, 12, 0), (-2, -12, -2), (2, 0, 2), (4, 16), 4, 12, 4),
    "left_leg": ((2, 12, 0), (-2, -12, -2), (2, 0, 2), (16, 48), 4, 12, 4),
}
def _part_boxes_for(slim: bool = False) -> dict:
    """Box geometry for the classic or slim (Alex) model.

    Slim arms are 3 texels wide and hug the outer shoulder edge; all
    other parts keep the classic geometry.
    """
    boxes = dict(_PART_BOXES)
    if slim:
        boxes["right_arm"] = ((-4, 24, 0), (0, -12, -2), (3, 0, 2), (40, 16), 3, 12, 4)
        boxes["left_arm"] = ((4, 24, 0), (-3, -12, -2), (0, 0, 2), (32, 48), 3, 12, 4)
    return boxes


_UPPER_PARTS = {"head", "torso", "right_arm", "left_arm"}
_HIP = (0.0, 12.0, 0.0)


def _neutral_pose() -> dict:
    pose = {name: (0.0, 0.0, 0.0) for name in _PART_BOXES}
    pose.update({"body_pitch": 0.0, "body_yaw": 0.0, "root_y": 0.0,
                 "root_pitch": 0.0, "cape_sway": 0.0})
    return pose


def _animation_pose(name: str, t: float) -> dict:
    """Joint angles (radians) for animation ``name`` at time ``t`` seconds."""
    import math

    pose = _neutral_pose()
    s = math.sin
    if name == "diam":
        pose["right_arm"] = (0.05 * s(t * 1.7), 0, 0.03)
        pose["left_arm"] = (0.05 * s(t * 1.7 + 0.4), 0, -0.03)
        pose["head"] = (0.03 * s(t * 1.7 + 1.0), 0.18 * s(t * 0.45), 0)
        pose["root_y"] = 0.15 * s(t * 1.7)
    elif name == "jalan":
        ph = t * 2 * math.pi / 1.0
        pose["right_leg"] = (0.75 * s(ph), 0, 0)
        pose["left_leg"] = (-0.75 * s(ph), 0, 0)
        pose["right_arm"] = (-0.65 * s(ph), 0, 0.04)
        pose["left_arm"] = (0.65 * s(ph), 0, -0.04)
        pose["root_y"] = 0.3 * s(2 * ph)
        pose["head"] = (0, 0.08 * s(ph), 0)
    elif name == "lari":
        ph = t * 2 * math.pi / 0.62
        pose["right_leg"] = (1.15 * s(ph), 0, 0)
        pose["left_leg"] = (-1.15 * s(ph), 0, 0)
        pose["right_arm"] = (-0.5 - 0.9 * s(ph), 0, 0.08)
        pose["left_arm"] = (-0.5 + 0.9 * s(ph), 0, -0.08)
        pose["body_pitch"] = 0.22
        pose["root_y"] = 0.8 * s(2 * ph)
        pose["head"] = (-0.15, 0, 0)
    elif name == "lompat":
        period = 1.4
        p = (t % period) / period
        air = s(math.pi * p)
        pose["root_y"] = 7.0 * air
        pose["right_leg"] = (-1.0 * air, 0, 0)
        pose["left_leg"] = (0.55 * air, 0, 0)
        pose["right_arm"] = (-2.2 * air, 0, -0.35 * air)
        pose["left_arm"] = (-2.0 * air, 0, 0.35 * air)
        pose["body_pitch"] = 0.15 * air
        pose["head"] = (-0.2 * air, 0, 0)
    elif name == "jongkok":
        pose["body_pitch"] = 0.65 + 0.02 * s(t * 1.3)
        pose["head"] = (-0.35, 0, 0)
        pose["right_arm"] = (-0.55, 0, 0.05)
        pose["left_arm"] = (-0.55, 0, -0.05)
        pose["right_leg"] = (-0.5, 0, 0)
        pose["left_leg"] = (0.35, 0, 0)
        pose["root_y"] = -2.2
    elif name == "lambai":
        pose["right_arm"] = (-0.2, 0, -2.7 + 0.45 * s(t * 7))
        pose["left_arm"] = (0.05 * s(t * 1.7), 0, -0.03)
        pose["head"] = (0, 0.15 * s(t * 0.8), 0.12)
    elif name == "serang":
        ph = t * 2 * math.pi / 0.95
        swing = s(ph - 1.1)
        pose["right_arm"] = (-1.5 + 1.25 * swing, 0, -0.15)
        pose["left_arm"] = (0.4 * s(ph), 0, 0.1)
        pose["body_yaw"] = 0.35 * swing
        pose["head"] = (0, -0.18 * swing, 0)
    elif name == "makan":
        pose["right_arm"] = (-2.0 + 0.55 * s(t * 4.5), 0, -0.25)
        pose["left_arm"] = (-0.3, 0, -0.05)
        pose["head"] = (0.25 + 0.18 * s(t * 4.5 + 0.6), 0, 0)
    elif name == "berenang":
        ph = t * 2 * math.pi / 1.1
        pose["root_pitch"] = 1.35
        pose["root_y"] = 9.0
        pose["right_arm"] = (ph, 0, 0)
        pose["left_arm"] = (ph + math.pi, 0, 0)
        pose["right_leg"] = (0.45 * s(t * 9), 0, 0)
        pose["left_leg"] = (-0.45 * s(t * 9), 0, 0)
        pose["head"] = (-0.85, 0, 0)
        pose["cape_sway"] = 1.0
    return pose


def _rx(a):
    import math

    c, s = math.cos(a), math.sin(a)
    return ((1, 0, 0), (0, c, -s), (0, s, c))


def _ry(a):
    import math

    c, s = math.cos(a), math.sin(a)
    return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def _rz(a):
    import math

    c, s = math.cos(a), math.sin(a)
    return ((c, -s, 0), (s, c, 0), (0, 0, 1))


def _mm(A, B):
    return tuple(
        tuple(sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3))
        for i in range(3)
    )


def _mv(M, v):
    return tuple(sum(M[i][k] * v[k] for k in range(3)) for i in range(3))


def _euler(rx, ry, rz):
    return _mm(_rz(rz), _mm(_ry(ry), _rx(rx)))


def _solve_perspective(dst_pts, src_w, src_h):
    """Coefficients mapping dst quad -> src rect (PIL PERSPECTIVE data)."""
    src_pts = [(0, 0), (src_w, 0), (src_w, src_h), (0, src_h)]
    rows = []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    n = 8
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-12:
            return None
        rows[col], rows[pivot] = rows[pivot], rows[col]
        for r in range(n):
            if r != col and rows[r][col]:
                factor = rows[r][col] / rows[col][col]
                for c in range(col, n + 1):
                    rows[r][c] -= factor * rows[col][c]
    return tuple(rows[i][8] / rows[i][i] for i in range(n))


def _blit_perspective(canvas, src, dst_pts, brightness=1.0):
    from PIL import Image, ImageChops, ImageDraw, ImageEnhance

    xs = [p[0] for p in dst_pts]
    ys = [p[1] for p in dst_pts]
    minx, miny = int(min(xs)), int(min(ys))
    bw = max(1, int(max(xs) - minx + 1))
    bh = max(1, int(max(ys) - miny + 1))
    rel = [(x - minx, y - miny) for x, y in dst_pts]
    coeffs = _solve_perspective(rel, src.width, src.height)
    if coeffs is None:
        return
    face_src = src
    if brightness != 1.0:
        face_src = ImageEnhance.Brightness(src).enhance(brightness)
    face = face_src.transform((bw, bh), Image.PERSPECTIVE, coeffs, resample=Image.NEAREST)
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).polygon(rel, fill=255)
    alpha = ImageChops.multiply(face.split()[3], mask)
    face.putalpha(alpha)
    canvas.paste(face, (minx, miny), alpha)


def _box_faces(box_min, box_max):
    """(kind, corners, normal) per face; corners in texture order TL,TR,BR,BL."""
    x0, y0, z0 = box_min
    x1, y1, z1 = box_max
    return [
        ("front", [(x0, y1, z1), (x1, y1, z1), (x1, y0, z1), (x0, y0, z1)], (0, 0, 1)),
        ("back", [(x1, y1, z0), (x0, y1, z0), (x0, y0, z0), (x1, y0, z0)], (0, 0, -1)),
        ("left", [(x1, y1, z1), (x1, y1, z0), (x1, y0, z0), (x1, y0, z1)], (1, 0, 0)),
        ("right", [(x0, y1, z0), (x0, y1, z1), (x0, y0, z1), (x0, y0, z0)], (-1, 0, 0)),
        ("top", [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], (0, 1, 0)),
        ("bottom", [(x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0)], (0, -1, 0)),
    ]


def render_skin_3d(skin_png, cape_png=None, *, yaw=0.0, pitch=0.0, pan=(0.0, 0.0),
                   zoom=1.0, pose=None, width=560, height=400, slim=False):
    """Render a real 3D view of a skin (and optional cape) with Pillow.

    ``yaw``/``pitch`` orbit the camera (radians), ``pan`` is a pixel
    offset, ``zoom`` scales, ``slim`` selects the Alex arm model.
    ``pose`` comes from _animation_pose (or _neutral_pose). Returns a
    PIL Image (transparent background) or None when Pillow/a valid
    skin is unavailable. Second-layer regions (jacket, sleeves, pants,
    hat) are rendered inflated over the base parts, as in game.
    """
    try:
        from PIL import Image, ImageEnhance  # noqa: F401
    except Exception:
        return None
    try:
        skin = Image.open(io.BytesIO(skin_png)).convert("RGBA")
    except Exception:
        return None
    if skin.size == (64, 32):
        full = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        full.paste(skin, (0, 0))
        for (sx, sy, dx, dy) in ((4, 16, 16, 48), (40, 16, 32, 48)):
            box = full.crop((sx, sy, sx + 16, sy + 16))
            full.paste(box.transpose(Image.FLIP_LEFT_RIGHT), (dx, dy))
        skin = full
    if skin.size != (64, 64):
        return None
    pose = pose or _neutral_pose()
    width = max(int(width), 40)
    height = max(int(height), 40)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    body_m = _mm(_rx(pose.get("body_pitch", 0.0)), _ry(pose.get("body_yaw", 0.0)))
    orbit_m = _mm(_ry(yaw), _rx(pitch + pose.get("root_pitch", 0.0)))
    light = (0.45, 0.75, 0.65)
    llen = (light[0] ** 2 + light[1] ** 2 + light[2] ** 2) ** 0.5
    light = tuple(c / llen for c in light)

    def to_world(part, v_local):
        if part == "cape":
            v = tuple(v_local)  # already in body space
        else:
            pivot = _PART_BOXES[part][0]
            m = _euler(*pose.get(part, (0.0, 0.0, 0.0)))
            v = _mv(m, v_local)
            v = tuple(v[i] + pivot[i] for i in range(3))
        if part in _UPPER_PARTS or part == "cape":
            rel = tuple(v[i] - _HIP[i] for i in range(3))
            turned = _mv(body_m, rel)
            v = tuple(turned[i] + _HIP[i] for i in range(3))
        v = (v[0], v[1] + pose.get("root_y", 0.0), v[2])
        return _mv(orbit_m, v)

    def face_normal(part, n_local):
        m = _euler(*pose.get(part, (0.0, 0.0, 0.0)))
        n = _mv(m, n_local)
        if part in _UPPER_PARTS or part == "cape":
            n = _mv(body_m, n)
        return _mv(orbit_m, n)

    faces = []

    def add_faces(part, box_min, box_max, faces_map):
        for kind, corners, normal in _box_faces(box_min, box_max):
            src = faces_map[kind]
            if src.getbbox() is None:
                continue
            n_view = face_normal(part, normal)
            if n_view[2] <= 0.02:
                continue
            world = [to_world(part, c) for c in corners]
            faces.append((world, src, n_view))

    boxes = _part_boxes_for(slim)
    for part, (pivot, bmin, bmax, (ox, oy), w, h, d) in boxes.items():
        add_faces(part, bmin, bmax, _skin_faces(skin, ox, oy, w, h, d))
    # Second layers, each inflated by half a texel over its base part:
    # hat, jacket, sleeves and pants.
    hmin = tuple(c - 0.5 for c in boxes["head"][1])
    hmax = tuple(c + 0.5 for c in boxes["head"][2])
    add_faces("head", hmin, hmax, _skin_faces(skin, *_HEAD_OVERLAY_ORIGIN, 8, 8, 8))
    for part, (ox, oy) in _OVERLAY_ORIGINS.items():
        _piv, bmin, bmax, _uv, w, h, d = boxes[part]
        omin = tuple(c - 0.5 for c in bmin)
        omax = tuple(c + 0.5 for c in bmax)
        add_faces(part, omin, omax, _skin_faces(skin, ox, oy, w, h, d))

    if cape_png:
        try:
            cape = Image.open(io.BytesIO(cape_png)).convert("RGBA")
        except Exception:
            cape = None
        if cape is not None:
            cw = min(10, cape.width)
            ch = min(16, cape.height)
            front_src = cape.crop((0, 0, cw, ch))
            sway = pose.get("cape_sway", 0.0) * 1.5
            top_l, top_r = (-5, 24, -2.6), (5, 24, -2.6)
            bot_r = (5, 10, -3.4 - sway)
            bot_l = (-5, 10, -3.4 - sway)
            for corners, src, normal in (
                ([top_l, top_r, bot_r, bot_l], front_src, (0, 0, -1)),
                ([top_r, top_l, bot_l, bot_r], front_src.transpose(Image.FLIP_LEFT_RIGHT), (0, 0, 1)),
            ):
                n_view = face_normal("cape", normal)
                if n_view[2] <= 0.02:
                    continue
                world = [to_world("cape", c) for c in corners]
                faces.append((world, src, n_view))

    unit = zoom * min(width / 26.0, height / 40.0)
    focal = 120.0
    base_y = height * 0.84 + pan[1]
    center_x = width / 2 + pan[0]

    def project(v):
        d = focal - v[2]
        s = unit * focal / d if d > 12 else unit * 3.0
        return (center_x + v[0] * s, base_y - v[1] * s)

    faces.sort(key=lambda f: sum(v[2] for v in f[0]))
    for world, src, n_view in faces:
        dot = sum(n_view[i] * light[i] for i in range(3))
        brightness = 0.58 + 0.42 * max(0.0, dot)
        _blit_perspective(canvas, src, [project(v) for v in world], brightness)
    return canvas


def custom_cape_path() -> Path:
    """Where the launcher stores the user's custom cape PNG."""
    return settings_path().parent / "cape.png"


def load_custom_cape_png() -> bytes | None:
    path = custom_cape_path()
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return None


def game_env(extra: dict | None = None) -> dict:
    """Environment for the game process, with the custom cape wired in.

    The game uses CXW_X_THYO_OFFLINE_CAPE when the signed-in profile
    has no cape of its own (an Ely.by web cape still wins); the skin
    itself always comes from the account/web, never from a local file.
    """
    env = dict(os.environ)
    cape = str(load_settings().get("cape_file") or "")
    path = Path(cape).expanduser() if cape else custom_cape_path()
    if path.is_file():
        env["CXW_X_THYO_OFFLINE_CAPE"] = str(path)
    if extra:
        env.update(extra)
    return env


def build_game_session(account: dict) -> dict:
    """The exact JSON the game parses (user_type "elyby" selects Ely auth)."""
    return {
        "name": str(account["username"]),
        "uuid": str(account["uuid"]).replace("-", ""),
        "access_token": str(account["access_token"]),
        "user_type": "elyby",
    }


def write_session_handoff(layout: "Layout", account: dict) -> Path:
    """Write the one-shot session file the game reads at launch and deletes.

    It must be private (0600 on Unix) and fresh (<120 s old when the game
    loads it), so Play writes it immediately before starting the game —
    never reuse the long-lived stored session file for this.
    """
    layout.home.mkdir(parents=True, exist_ok=True)
    return _write_private_json(
        layout.home / "session-handoff.json", build_game_session(account)
    )


@dataclass(frozen=True)
class Layout:
    """Every folder the launcher owns, derived from one home directory."""

    home: Path

    @property
    def game_dir(self) -> Path:
        return self.home / "game"

    @property
    def game_binary(self) -> Path:
        return self.game_dir / GAME_BIN_NAME

    @property
    def display_binary(self) -> Path:
        """The rebranded name linked next to the game binary, when present."""
        linked = self.game_dir / DISPLAY_GAME_NAME
        return linked if linked.exists() or linked.is_symlink() else self.game_binary

    @property
    def prepare_binary(self) -> Path:
        return self.game_dir / PREPARE_BIN_NAME

    @property
    def resources(self) -> Path:
        return self.home / "resources"

    @property
    def instance(self) -> Path:
        """The game's own folder: saves, options.txt, logs."""
        return self.home / "instance"

    @property
    def state_file(self) -> Path:
        return self.home / STATE_FILE

    @property
    def minecraft_dir(self) -> Path:
        """Where Minecraft 26.3 is downloaded (official-launcher layout)."""
        override = os.environ.get(ENV_MINECRAFT_DIR)
        if override:
            return Path(override).expanduser()
        return self.home / "minecraft"

    @property
    def server_jar(self) -> Path:
        return self.minecraft_dir / "server" / f"{MINECRAFT_VERSION}.jar"

    @property
    def java_dir(self) -> Path:
        """The managed JDK 25 home (or the CXW_X_THYO_JAVA_HOME override)."""
        override = os.environ.get(ENV_JAVA_HOME)
        if override:
            return Path(override).expanduser()
        return self.home / "runtime" / f"jdk-{JAVA_MAJOR}"

    @property
    def java_bin(self) -> Path:
        return self.java_dir / "bin" / ("java.exe" if os.name == "nt" else "java")

    def is_installed(self) -> bool:
        return _is_executable(self.game_binary)

    def is_ready(self) -> bool:
        """Binary present, runtime downloaded and resources prepared."""
        return (
            self.is_installed()
            and minecraft_ready(self)
            and java_ready(self)
            and find_resources(self) is not None
        )

    def read_state(self) -> dict:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}


def _is_executable(path: Path) -> bool:
    if not path.is_file():
        return False
    return os.name == "nt" or os.access(path, os.X_OK)


def launcher_dir() -> Path:
    return Path(__file__).resolve().parent


def find_asset(name: str, start: Path | None = None) -> Path | None:
    """Locate logo/banner: bundled ``assets/``, repo ``wallp/``, or either
    walking up from the script (source checkout, portable, /usr/lib)."""
    start = start or launcher_dir()
    candidates = [start / "assets" / name, start / "wallp" / name]
    for parent in start.parents:
        candidates += [parent / "assets" / name, parent / "wallp" / name]
    candidates.append(Path("/usr/lib/cxw-x-thyo/assets") / name)
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def find_source_repo(start: Path | None = None) -> Path | None:
    """The game source root, walking up from the launcher.

    In this repository the game source is vendored in ``cxw-x-thyo/``
    next to the launcher folder; a standalone checkout (the folder
    itself) works too.
    """
    start = (start or launcher_dir()).resolve()
    for folder in (start, *start.parents):
        for cand in (folder / "cxw-x-thyo", folder):
            if (cand / "crates" / "cxw-x-thyo-game" / "Cargo.toml").is_file() and (
                cand / "Cargo.toml"
            ).is_file():
                return cand
    return None


def find_lock_file(start: Path | None = None) -> Path | None:
    start = (start or launcher_dir()).resolve()
    for folder in (start, *start.parents):
        lock = folder / "research-lock.json"
        if lock.is_file():
            return lock
    return None


@dataclass(frozen=True)
class GameSource:
    game: Path
    prepare: Path | None
    lock_file: Path | None
    description: str
    # Folder holding research-lock.json, the mods/ parity sources and an
    # optional precompiled exporters/ bundle (checkout root or the
    # folder a package bundled the game into). install_game copies that
    # payload next to the binaries: the prepare tool needs it at Play.
    root: Path | None = None


def _bundled_candidates(base: Path) -> list[Path]:
    names = (GAME_BIN_NAME, LEGACY_GAME_BIN_NAME)
    return [
        base / sub / name
        for sub in ("game", "bin", "games", "")
        for name in names
    ]


def _sibling(path: Path, src: Path) -> Path | None:
    cand = src.parent / path.name
    return cand if cand.is_file() else None


def _prepare_sibling(game: Path) -> Path | None:
    """The prepare binary next to a game binary (either naming era)."""
    for name in (PREPARE_BIN_NAME, LEGACY_PREPARE_BIN_NAME):
        cand = game.parent / name
        if cand.is_file():
            return cand
    return None


def _download_source(url_template: str, log) -> GameSource:
    release_arch, deb_arch = machine_arches()
    url = url_template.replace("{arch}", release_arch)
    url = url.replace("{deb_arch}", deb_arch).replace("{version}", VERSION)
    log(f"Mengunduh game dari {url}")
    tmp = Path(tempfile.mkdtemp(prefix="cxw-x-thyo-download-"))
    archive = tmp / "game.zip"
    urllib.request.urlretrieve(url, archive)  # noqa: S310 - URL is the user's env config
    extract = tmp / "extracted"
    extract.mkdir()
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(extract)
    else:
        import tarfile

        with tarfile.open(archive) as tf:
            tf.extractall(extract)  # noqa: S202 - release archive chosen by the user
    games = sorted(p for p in extract.rglob(GAME_BIN_NAME) if p.is_file())
    if not games:
        games = sorted(p for p in extract.rglob(LEGACY_GAME_BIN_NAME) if p.is_file())
    if not games:
        raise RuntimeError(f"Arsip unduhan tidak berisi {GAME_BIN_NAME}: {url}")
    game = games[0]
    lock_file = next((p for p in extract.rglob("research-lock.json") if p.is_file()), None)
    # The payload (mods/, lock) sits beside the lock file, which in a
    # release package is the bundle folder around game/.
    return GameSource(
        game=game,
        prepare=_prepare_sibling(game),
        lock_file=lock_file,
        description=f"unduhan {url}",
        root=lock_file.parent if lock_file else extract,
    )


def _default_game_url() -> str:
    """Release-package URL used as the automatic download fallback.

    Points at this repository's latest GitHub release portable package
    for this OS/arch (it bundles the game binary + prepare payload), so
    Install can always obtain the binary without the user configuring
    anything. CXW_X_THYO_GAME_URL still overrides it when set.
    """
    release_arch, _deb_arch = machine_arches()
    if sys.platform == "darwin":
        os_name = "macos"
    elif sys.platform.startswith("win"):
        os_name = "windows"
    else:
        os_name = "linux"
    return (
        "https://github.com/cocoxwho-thedev/ThyoMC-Launcher/releases/latest/download/"
        f"cxw-x-thyo-launcher-{VERSION}-{os_name}-{release_arch}.zip"
    )


def _cargo_build_source(repo: Path, log) -> GameSource:
    cargo = shutil.which("cargo")
    if cargo is None:
        raise RuntimeError("cargo tidak ditemukan di PATH")
    log("Build game dari source (cargo build --release) — ini bisa lama…")
    cmd = [
        cargo,
        "build",
        "--locked",
        "--release",
        "-p",
        "cxw-x-thyo-game",
        "--bin",
        GAME_BIN_NAME,
        "-p",
        "cxw-x-thyo-prepare",
        "--bin",
        PREPARE_BIN_NAME,
    ]
    proc = subprocess.Popen(
        cmd, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    tail: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            log(line)
            tail.append(line)
    if proc.stdout is not None:
        proc.stdout.close()
    if proc.wait() != 0:
        raise RuntimeError(
            "cargo build gagal:\n" + "\n".join(tail[-15:])
        )
    game = repo / "target" / "release" / GAME_BIN_NAME
    if not game.is_file():
        raise RuntimeError(f"Build selesai tetapi {GAME_BIN_NAME} tidak ditemukan di target/release")
    return GameSource(
        game=game,
        prepare=_prepare_sibling(game),
        lock_file=find_lock_file(repo),
        description="build dari source checkout",
        root=repo,
    )


def locate_game_source(
    log=_noop,
    *,
    start: Path | None = None,
    allow_download: bool = True,
    allow_build: bool = True,
) -> GameSource:
    """Find where the game binary comes from. See the module docstring."""
    start = (start or launcher_dir()).resolve()

    env_game = os.environ.get(ENV_GAME_BIN)
    if env_game:
        game = Path(env_game).expanduser()
        if not game.is_file():
            raise RuntimeError(f"{ENV_GAME_BIN} menunjuk ke file yang tidak ada: {game}")
        env_prepare = os.environ.get(ENV_PREPARE_BIN)
        prepare = Path(env_prepare).expanduser() if env_prepare else _prepare_sibling(game)
        lock = find_lock_file(start) or find_lock_file(game.parent)
        root = lock.parent if lock else game.parent
        return GameSource(game, prepare, lock, f"{ENV_GAME_BIN}", root=root)

    for base in (start, *start.parents[:1]):
        for cand in _bundled_candidates(base):
            if cand.is_file():
                # game/<bin> sits under the bundle root that also holds
                # research-lock.json and the mods/ payload.
                root = cand.parent.parent if cand.parent.name in ("game", "bin", "games") else cand.parent
                return GameSource(
                    cand,
                    _prepare_sibling(cand),
                    find_lock_file(cand.parent) or find_lock_file(root),
                    f"bundel di {cand.parent}",
                    root=root,
                )

    repo = find_source_repo(start)
    if repo is not None:
        for profile in ("release", "fast"):
            game = repo / "target" / profile / GAME_BIN_NAME
            if game.is_file():
                return GameSource(
                    game,
                    _prepare_sibling(game),
                    find_lock_file(repo),
                    f"build lokal {profile} di checkout",
                    root=repo,
                )

    errors: list[str] = []
    # From a source checkout with cargo available, build locally first
    # (that is the binary the checkout describes). Otherwise — and as a
    # fallback when the build fails — download the release package,
    # which bundles the same binary. Neither step needs the user to
    # configure a URL; CXW_X_THYO_GAME_URL overrides the download only.
    cargo_tried = False
    if allow_build and repo is not None and shutil.which("cargo"):
        cargo_tried = True
        try:
            return _cargo_build_source(repo, log)
        except Exception as exc:  # fall through to the download
            errors.append(str(exc))

    url = os.environ.get(ENV_GAME_URL) or _default_game_url()
    if allow_download and os.environ.get(ENV_OFFLINE) != "1":
        try:
            return _download_source(url, log)
        except Exception as exc:  # keep trying the next source
            errors.append(str(exc))

    if allow_build and repo is not None and not cargo_tried:
        errors.append("cargo tidak ditemukan di PATH (butuh Rust untuk build dari source)")

    _release_arch, deb_arch = machine_arches()
    hint = (
        f"Binary game {GAME_BIN_NAME} ({deb_arch}) tidak ditemukan di mesin ini.\n"
        "Install tidak butuh URL apa pun — pilih salah satu:\n"
        "• pakai paket rilis (.deb / portable .zip) yang sudah berisi binary game, atau\n"
        "• jalankan launcher ini dari folder repo ThyoMC-Launcher: binary akan "
        "di-build otomatis dengan cargo dari source di cxw-x-thyo/, atau\n"
        f"• taruh binary hasil build di samping launcher: game/{GAME_BIN_NAME}"
    )
    if repo is not None and shutil.which("cargo") is None:
        hint += (
            "\n\nSource game ditemukan di cxw-x-thyo/, tetapi Rust/cargo belum "
            "terinstall. Pasang Rust (https://rustup.rs), lalu tekan Install lagi — "
            "binary akan di-build otomatis dari source tersebut."
        )
    if errors:
        hint += "\nPercobaan terakhir:\n" + "\n".join(errors[-3:])
    raise RuntimeError(hint)


def install_game(
    layout: Layout,
    source: GameSource,
    log=_noop,
    progress=_noop,
) -> dict:
    """Copy the game into the install folder and write the state file."""
    progress(0.05)
    layout.game_dir.mkdir(parents=True, exist_ok=True)
    layout.instance.mkdir(parents=True, exist_ok=True)
    log(f"Memasang {GAME_TITLE} ke {layout.game_dir} (dari {source.description})…")

    def _copy(src: Path, dst: Path) -> None:
        tmp = dst.with_suffix(dst.suffix + ".tmp")
        shutil.copy2(src, tmp)
        if os.name != "nt":
            tmp.chmod(0o755)
        os.replace(tmp, dst)
        log(f"  {dst.name}")

    progress(0.3)
    _copy(source.game, layout.game_binary)
    if source.prepare and source.prepare.is_file():
        _copy(source.prepare, layout.prepare_binary)
    else:
        log(f"  (prepare tool {PREPARE_BIN_NAME} tidak ikut — resources harus sudah siap)")

    if source.lock_file and source.lock_file.is_file():
        shutil.copy2(source.lock_file, layout.game_dir / "research-lock.json")
        log("  research-lock.json")

    # Prepare payload next to the binaries: the prepare tool reads the
    # parity exporter sources (mods/cxw-x-thyo/...) and uses a shipped
    # precompiled exporters/ bundle when one is present. Without the
    # sources it cannot verify/compile the exporters at Play time.
    root = source.root
    if root is not None and root.is_dir():
        def _copy_tree(rel: str, label: str) -> None:
            src = root / rel
            if src.is_dir():
                dst = layout.game_dir / rel
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
                count = sum(1 for _ in dst.rglob("*") if _.is_file())
                log(f"  {label} ({count} file)")

        _copy_tree("mods/cxw-x-thyo", "mods/cxw-x-thyo")
        _copy_tree("exporters", "exporters (precompiled)")
        exporter_rs = root / "crates" / "cxw-x-thyo-prepare" / "src" / "exporters.rs"
        if exporter_rs.is_file():
            dst = layout.game_dir / "crates" / "cxw-x-thyo-prepare" / "src"
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copy2(exporter_rs, dst / "exporters.rs")
            log("  crates/cxw-x-thyo-prepare/src/exporters.rs")

    # Rebranded entry point next to the binary the workspace builds
    # (only when the display name differs from the built name).
    if DISPLAY_GAME_NAME != GAME_BIN_NAME:
        linked = layout.game_dir / DISPLAY_GAME_NAME
        try:
            if linked.exists() or linked.is_symlink():
                linked.unlink()
            linked.symlink_to(GAME_BIN_NAME)
        except (OSError, NotImplementedError):
            pass  # the plain binary name still works everywhere

    progress(0.9)
    state = {
        "app": APP_NAME,
        "launcher_version": VERSION,
        "game": GAME_TITLE,
        "binary": str(layout.game_binary),
        "source": source.description,
        "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    layout.home.mkdir(parents=True, exist_ok=True)
    layout.state_file.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    progress(1.0)
    log("Instalasi selesai.")
    return state


# --------------------------------------------------------------------------
# Runtime downloads: Minecraft 26.3 (Mojang CDN, pinned by the game's
# research-lock.json) and a managed Eclipse Temurin JDK 25 (Adoptium).
# Everything lands in the install folder in the official-launcher layout
# (minecraft/versions/<v>/, minecraft/libraries/, minecraft/assets/',
# runtime/jdk-25/) so the prepare tool reads it exactly like a copy the
# official launcher downloaded — no official launcher needed any more.
# Downloads are checksum-verified and resumable: a file whose hash
# already matches is never fetched again.


def _file_digest(path: Path, algorithm: str = "sha1") -> str:
    h = hashlib.new(algorithm)
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_ok(path: Path, sha1: str | None) -> bool:
    return bool(sha1) and path.is_file() and _file_digest(path, "sha1") == sha1


def _format_space(count: int) -> str:
    value = float(count)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{int(count)} B"  # unreachable


def _existing_ancestor(path: Path) -> Path:
    """The closest existing ancestor of ``path`` (itself when it exists)."""
    candidate = Path(path)
    while not candidate.exists():
        if candidate.parent == candidate:
            break
        candidate = candidate.parent
    return candidate


def _free_space(path: Path) -> int | None:
    try:
        return shutil.disk_usage(_existing_ancestor(path)).free
    except OSError:
        return None


def _is_no_space_error(exc: BaseException) -> bool:
    """True when ``exc`` (or anything it was raised from) is a full disk."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, OSError) and (
            current.errno == errno.ENOSPC
            or getattr(current, "winerror", None) in (28, 112)
        ):
            return True
        text = str(current).lower()
        if (
            "no space left" in text
            or "[errno 28]" in text
            or "not enough space on the disk" in text
            or "ruang disk penuh" in text
            or "ruang disk tidak cukup" in text
        ):
            return True
        current = current.__cause__ or current.__context__
    return False


def _no_space_message(where: Path, needed: int | None = None) -> str:
    anchor = _existing_ancestor(where)
    free = _free_space(where)
    detail = ""
    if free is not None:
        detail = f" (sisa ruang di {anchor}: {_format_space(free)}"
        detail += f", butuh sekitar {_format_space(needed)}" if needed else ""
        detail += ")"
    return (
        f"Ruang disk penuh di {anchor}{detail}. Kosongkan ruang di drive itu, "
        "atau pindah Lokasi install di Pengaturan ke folder/drive lain yang masih "
        "kosong, lalu coba Install lagi — file yang sudah terunduh dan "
        "terverifikasi akan dipakai ulang, tidak diunduh dari awal."
    )


def _check_free_space(dest: Path, needed: int, what: str) -> None:
    """Fail fast with a disk-full message when ``dest`` cannot hold ``needed``."""
    if needed <= 0:
        return
    free = _free_space(dest)
    if free is not None and free < needed:
        raise RuntimeError(
            f"Ruang disk tidak cukup untuk {what} (butuh sekitar "
            f"{_format_space(needed)}, tersisa {_format_space(free)} di "
            f"{_existing_ancestor(dest)}). {_no_space_message(dest)}"
        )


def load_lock(layout: Layout | None = None, start: Path | None = None) -> dict:
    """The game's pins (research-lock.json), with built-in fallbacks.

    Accepts the real nested shape ({"minecraft": {...}}) and a flat
    {"version": ...} stub. Searches the install's game folder, beside
    the launcher, and the vendored ``cxw-x-thyo/`` checkout.
    """
    dirs: list[Path] = []
    if start is not None:
        dirs.append(Path(start))
    if layout is not None:
        dirs.append(layout.game_dir)
    here = launcher_dir()
    dirs += [here, here.parent / "cxw-x-thyo", here.parent]
    lock: dict = {}
    seen: set[Path] = set()
    for folder in dirs:
        cand = folder / "research-lock.json"
        if cand in seen or not cand.is_file():
            continue
        seen.add(cand)
        try:
            data = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            lock = data.get("minecraft") if isinstance(data.get("minecraft"), dict) else data
            break
    accepted = set(ACCEPTED_MANIFEST_SHA1)
    raw_accepted = lock.get("accepted_manifest_sha1")
    if isinstance(raw_accepted, list):
        accepted |= {str(x) for x in raw_accepted}
    manifest_sha1 = str(lock.get("manifest_sha1") or PINNED_MANIFEST_SHA1)
    accepted.add(manifest_sha1)
    try:
        java_major = int(lock.get("java_major") or JAVA_MAJOR)
    except (TypeError, ValueError):
        java_major = JAVA_MAJOR
    return {
        "version": str(lock.get("version") or MINECRAFT_VERSION),
        "java_major": java_major,
        "manifest_sha1": manifest_sha1,
        "accepted_manifest_sha1": accepted,
        "client_sha1": str(lock.get("client_sha1") or PINNED_CLIENT_SHA1),
        "server_sha1": str(lock.get("server_sha1") or PINNED_SERVER_SHA1),
    }


def _fetch_bytes(url: str, timeout: float = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": ELY_USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - Mojang/Adoptium CDNs
        return response.read()


def _fetch_json(url: str, timeout: float = 60) -> dict:
    return json.loads(_fetch_bytes(url, timeout=timeout).decode("utf-8"))


def _download_file(url, dest: Path, *, sha1=None, sha256=None, on_bytes=_noop,
                   fetcher=None, timeout: float = 120) -> bool:
    """Fetch ``url`` to ``dest`` (verified, atomic). False when cached.

    ``fetcher`` (url -> bytes) may be injected by tests; the real path
    streams so progress can be reported for the big jars/JDK.
    """
    dest = Path(dest)
    if sha1 and _sha_ok(dest, sha1):
        on_bytes(dest.stat().st_size)
        return False
    if sha256 and dest.is_file() and _file_digest(dest, "sha256") == sha256:
        on_bytes(dest.stat().st_size)
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    try:
        if fetcher is not None:
            data = fetcher(url)
            tmp.write_bytes(data)
            on_bytes(len(data))
        else:
            request = urllib.request.Request(url, headers={"User-Agent": ELY_USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response, open(tmp, "wb") as fh:  # noqa: S310
                while True:
                    chunk = response.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
                    on_bytes(len(chunk))
        if sha1 and _file_digest(tmp, "sha1") != sha1:
            raise RuntimeError(f"SHA-1 tidak cocok untuk {dest.name} (file rusak/tidak asli)")
        if sha256 and _file_digest(tmp, "sha256") != sha256:
            raise RuntimeError(f"SHA-256 tidak cocok untuk {dest.name} (file rusak/tidak asli)")
        os.replace(tmp, dest)
    except OSError as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        if _is_no_space_error(exc):
            raise RuntimeError(_no_space_message(dest)) from exc
        raise
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return True


def _download_many(items: list[dict], label: str, on_bytes, fetcher=None) -> None:
    """Download verified item dicts {url, dest, sha1, sha256, label} in parallel."""
    if not items:
        return
    # Fail fast when the install drive cannot even hold everything still
    # missing, instead of filling the disk halfway through the parallel
    # downloads and blaming the network for it (the reported failure was
    # "[Errno 28] No space left on device" on a library file).
    needed = 0
    for item in items:
        dest = Path(item["dest"])
        if item.get("sha1") and _sha_ok(dest, str(item["sha1"])):
            continue
        if (
            item.get("sha256")
            and dest.is_file()
            and _file_digest(dest, "sha256") == item["sha256"]
        ):
            continue
        needed += int(item.get("size") or 0)
    _check_free_space(Path(items[0]["dest"]), needed, f"mengunduh {label}")

    errors: list[tuple[str, Exception]] = []

    def task(item):
        return _download_file(
            item["url"], item["dest"], sha1=item.get("sha1"), sha256=item.get("sha256"),
            on_bytes=on_bytes, fetcher=fetcher,
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(task, item): item for item in items}
        for fut in as_completed(futures):
            item = futures[fut]
            try:
                fut.result()
            except Exception as exc:  # reported together below
                errors.append((f"{item.get('label', item['dest'])}: {exc}", exc))
    if errors:
        lines = [text for text, _exc in errors[:5]]
        if any(_is_no_space_error(exc) for _text, exc in errors):
            raise RuntimeError(
                f"Unduhan {label} gagal ({len(errors)} file) karena ruang disk penuh:\n"
                + "\n".join(lines)
            )
        raise RuntimeError(
            f"Unduhan {label} gagal ({len(errors)} file). Periksa koneksi internetmu:\n"
            + "\n".join(lines)
        )


def _byte_counter(total: float, progress, lo: float, hi: float):
    """(on_bytes callback, done-box) mapping bytes to progress in [lo, hi]."""
    done = [0]
    lock = threading.Lock()

    def on_bytes(n):
        with lock:
            done[0] += int(n)
            if total > 0:
                progress(lo + (hi - lo) * min(1.0, done[0] / total))

    return on_bytes, done


def library_allowed(library: dict) -> bool:
    """Mojang library rules for this OS/arch (last matching rule decides)."""
    rules = library.get("rules")
    if not rules:
        return True
    system = sys.platform
    os_name = "linux" if system.startswith("linux") else "osx" if system == "darwin" else "windows" if system.startswith("win") else system
    arch = platform.machine().lower()
    if arch == "amd64":
        arch = "x86_64"
    if arch == "arm64":
        arch = "aarch64"
    allowed = False
    for rule in rules:
        if rule.get("features"):
            continue  # a feature-gated rule never matches a plain install
        osr = rule.get("os") or {}
        if osr.get("name", os_name) != os_name:
            continue
        if osr.get("arch") and not re.fullmatch(str(osr["arch"]), arch):
            continue
        if osr.get("version") and not re.search(str(osr["version"]), platform.release()):
            continue
        allowed = rule.get("action") == "allow"
    return allowed


def _minecraft_paths(layout: Layout, version: str) -> dict:
    mc = layout.minecraft_dir
    return {
        "root": mc,
        "version_json": mc / "versions" / version / f"{version}.json",
        "client_jar": mc / "versions" / version / f"{version}.jar",
        "server_jar": layout.server_jar,
        "libraries_dir": mc / "libraries",
        "assets_dir": mc / "assets",
    }


def minecraft_ready(layout: Layout, lock: dict | None = None) -> bool:
    """True when the pinned 26.3 files are all present and verified."""
    try:
        lock = lock or load_lock(layout)
        paths = _minecraft_paths(layout, lock["version"])
        manifest_file = paths["version_json"]
        if not manifest_file.is_file():
            return False
        if _file_digest(manifest_file, "sha1") not in lock["accepted_manifest_sha1"]:
            return False
        if not _sha_ok(paths["client_jar"], lock["client_sha1"]):
            return False
        if not _sha_ok(paths["server_jar"], lock["server_sha1"]):
            return False
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        index_id = str((manifest.get("assetIndex") or {}).get("id") or "")
        if not index_id:
            return False
        index_file = paths["assets_dir"] / "indexes" / f"{index_id}.json"
        if not index_file.is_file():
            return False
        # Every asset object must be present at the indexed size, so a
        # half-finished download is completed instead of looking ready.
        index = json.loads(index_file.read_text(encoding="utf-8"))
        for entry in (index.get("objects") or {}).values():
            h = str(entry.get("hash") or "")
            if len(h) != 40:
                return False
            obj = paths["assets_dir"] / "objects" / h[:2] / h
            if not obj.is_file() or obj.stat().st_size != int(entry.get("size") or -1):
                return False
        return True
    except Exception:
        return False


def ensure_minecraft(layout: Layout, log=_noop, progress=_noop, *, fetcher=None) -> dict:
    """Download the pinned Minecraft 26.3 files into <home>/minecraft.

    Layout mirrors the official launcher so the prepare tool can read
    it via --minecraft-dir/--server-jar exactly like a copy downloaded
    by the official launcher. Idempotent: verified files are reused.
    """
    lock = load_lock(layout)
    version = lock["version"]
    paths = _minecraft_paths(layout, version)
    if minecraft_ready(layout, lock):
        log(f"Minecraft Java Edition {version} sudah lengkap di {paths['root']}.")
        return {**paths, "version": version, "manifest_sha1": lock["manifest_sha1"]}
    if os.environ.get(ENV_OFFLINE) == "1":
        raise RuntimeError(
            f"Minecraft Java Edition {version} belum terunduh dan mode offline aktif "
            f"({ENV_OFFLINE}=1). Matikan mode offline / sambungkan internet, lalu coba lagi."
        )
    get = fetcher or _fetch_bytes
    url = os.environ.get(ENV_VERSION_JSON_URL) or (
        f"{MOJANG_PACKAGES_BASE}/{lock['manifest_sha1']}/{version}.json"
    )
    log(f"Mengunduh Minecraft Java Edition {version} dari Mojang (version JSON pinned)…")
    raw = _download_file(url, paths["version_json"], sha1=None, fetcher=fetcher) if fetcher else None
    if raw is None:
        manifest_bytes = _fetch_bytes(url)
        paths["version_json"].parent.mkdir(parents=True, exist_ok=True)
        paths["version_json"].write_bytes(manifest_bytes)
    else:
        manifest_bytes = paths["version_json"].read_bytes()
    digest = hashlib.sha1(manifest_bytes).hexdigest()
    if digest not in lock["accepted_manifest_sha1"]:
        raise RuntimeError(
            f"Version JSON {version} yang terunduh tidak dikenal (sha1 {digest}). "
            "Mojang mungkin menerbitkannya ulang — perbarui ThyoMC Launcher ke versi "
            "terbaru (Cek Pembaruan), lalu coba Install lagi."
        )
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    downloads = manifest.get("downloads") or {}
    client = downloads.get("client") or {}
    server = downloads.get("server") or {}
    if client.get("sha1") != lock["client_sha1"] or server.get("sha1") != lock["server_sha1"]:
        raise RuntimeError(
            "Version JSON tidak cocok dengan pin research-lock.json "
            f"(client {client.get('sha1')}, server {server.get('sha1')})."
        )
    items: list[dict] = [
        {"url": client["url"], "dest": paths["client_jar"], "sha1": client["sha1"],
         "size": client.get("size") or 0, "label": "client.jar"},
        {"url": server["url"], "dest": paths["server_jar"], "sha1": server["sha1"],
         "size": server.get("size") or 0, "label": "server.jar"},
    ]
    for lib in manifest.get("libraries") or []:
        if not library_allowed(lib):
            continue
        art = (lib.get("downloads") or {}).get("artifact")
        if not art or not art.get("path") or not art.get("url"):
            continue
        rel = art["path"].replace("\\", "/")
        if rel.startswith("/") or ".." in rel.split("/"):
            continue
        items.append({"url": art["url"], "dest": paths["libraries_dir"] / rel,
                      "sha1": art.get("sha1"), "size": art.get("size") or 0,
                      "label": lib.get("name", rel)})
    index_info = manifest.get("assetIndex") or {}
    index_id = str(index_info.get("id") or "")
    if not index_id or not index_info.get("url"):
        raise RuntimeError("Version JSON tidak memuat assetIndex.")
    items.append({"url": index_info["url"],
                  "dest": paths["assets_dir"] / "indexes" / f"{index_id}.json",
                  "sha1": index_info.get("sha1"), "size": index_info.get("size") or 0,
                  "label": f"assets/indexes/{index_id}.json"})
    total = sum(int(i["size"]) for i in items)
    on_bytes, _done = _byte_counter(total, progress, 0.02, 0.35)
    log(f"Mengunduh client/server jar + {len(items) - 3} library + asset index…")
    _download_many(items, f"Minecraft {version}", on_bytes, fetcher=fetcher)

    index_file = paths["assets_dir"] / "indexes" / f"{index_id}.json"
    index = json.loads(index_file.read_text(encoding="utf-8"))
    objects: dict[str, int] = {}
    for entry in (index.get("objects") or {}).values():
        h = str(entry.get("hash") or "")
        if len(h) == 40:
            objects[h] = int(entry.get("size") or 0)
    obj_items = [
        {"url": f"{MOJANG_RESOURCES_BASE}/{h[:2]}/{h}",
         "dest": paths["assets_dir"] / "objects" / h[:2] / h,
         "sha1": h, "size": size, "label": f"assets/objects/{h[:2]}/{h}"}
        for h, size in sorted(objects.items())
    ]
    total_obj = sum(i["size"] for i in obj_items)
    on_bytes, _done = _byte_counter(total_obj, progress, 0.35, 0.98)
    log(f"Mengunduh {len(obj_items)} asset object Minecraft {version}…")
    _download_many(obj_items, f"asset Minecraft {version}", on_bytes, fetcher=fetcher)
    progress(1.0)
    meta = {
        "minecraft_version": version,
        "manifest_sha1": digest,
        "client_sha1": lock["client_sha1"],
        "server_sha1": lock["server_sha1"],
        "asset_index_id": index_id,
        "asset_objects": len(obj_items),
        "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    paths["root"].mkdir(parents=True, exist_ok=True)
    (paths["root"] / "cxw-x-thyo-minecraft.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    log(f"Minecraft Java Edition {version} lengkap di {paths['root']}.")
    return {**paths, "version": version, "manifest_sha1": digest}


def parse_java_major(text: str) -> int | None:
    """'openjdk version "25.0.1"' / 'javac 25' / 'java version "1.8"' -> major."""
    m = re.search(r'(?:version|javac)\s+"?(\d+)(?:\.(\d+))?', text or "")
    if not m:
        return None
    first = int(m.group(1))
    if first == 1 and m.group(2):
        return int(m.group(2))
    return first


def java_major_of(java_bin: Path) -> int | None:
    try:
        proc = subprocess.run(
            [str(java_bin), "-version"], capture_output=True, text=True, timeout=30,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_java_major((proc.stdout or "") + (proc.stderr or ""))


def _java_bin_in(home: Path) -> Path:
    return Path(home) / "bin" / ("java.exe" if os.name == "nt" else "java")


def existing_java_homes(layout: Layout) -> list[Path]:
    """Java homes worth reusing before downloading anything.

    In order: the managed JDK in the install folder, ``CXW_X_THYO_JAVA_HOME``,
    ``JAVA_HOME``, and the ``java`` executable found on PATH. Only
    candidates whose ``java -version`` reports >= JAVA_MAJOR count —
    an older system Java is ignored, never silently downgraded to.
    """
    candidates: list[Path] = [layout.java_dir]
    for env_key in (ENV_JAVA_HOME, "JAVA_HOME"):
        value = os.environ.get(env_key)
        if value:
            candidates.append(Path(value).expanduser())
    on_path = shutil.which("java")
    if on_path:
        path_bin = Path(on_path)
        # <home>/bin/java(.exe) -> <home>; a bare PATH entry has no home.
        if path_bin.parent.name.lower() == "bin":
            candidates.append(path_bin.parent.parent)
        else:
            candidates.append(path_bin)
    seen: set[Path] = set()
    unique: list[Path] = []
    for cand in candidates:
        key = str(cand).lower() if os.name == "nt" else str(cand)
        if key not in seen:
            seen.add(key)
            unique.append(cand)
    return unique


def find_existing_java(layout: Layout) -> Path | None:
    """The first already-installed Java home with major >= JAVA_MAJOR."""
    for home in existing_java_homes(layout):
        major = java_major_of(_java_bin_in(home))
        if major is not None and major >= JAVA_MAJOR:
            return home
    return None


def java_ready(layout: Layout) -> bool:
    return find_existing_java(layout) is not None


def resolved_java_home(layout: Layout) -> Path:
    """Java home to hand the prepare tool: the reusable one, else managed."""
    return find_existing_java(layout) or layout.java_dir


def platform_label() -> str:
    """'os/arch' for logs/status, e.g. 'windows/x86_64', 'linux/aarch64'."""
    system = platform.system().lower()
    os_name = (
        "windows" if system.startswith("win")
        else "macos" if system == "darwin"
        else system or "unknown"
    )
    return f"{os_name}/{platform.machine().lower() or 'unknown'}"


ADOPTIUM_ARCHES = {
    "x86_64": "x64",
    "amd64": "x64",
    "aarch64": "aarch64",
    "arm64": "aarch64",
}


def adoptium_os_arch(system: str | None = None, machine: str | None = None) -> tuple[str, str]:
    """(Adoptium os, Adoptium arch) for this OS/architecture.

    Linux -> arch ``linux`` builds (tar.gz), macOS -> ``mac``, Windows
    -> ``windows`` (zip). Intel -> ``x64``, ARM -> ``aarch64``.
    """
    system = (system if system is not None else platform.system()).lower()
    os_name = (
        "windows" if system.startswith("win")
        else "mac" if system == "darwin"
        else "linux" if system == "linux"
        else ""
    )
    machine = (machine if machine is not None else platform.machine()).lower()
    arch = ADOPTIUM_ARCHES.get(machine, "")
    if not os_name or not arch:
        raise RuntimeError(
            f"Platform {platform.system()} {platform.machine()} tidak didukung unduhan Java otomatis. "
            f"Pasang JDK {JAVA_MAJOR} manual lalu set {ENV_JAVA_HOME}."
        )
    return os_name, arch


def _adoptium_os_arch() -> tuple[str, str]:
    return adoptium_os_arch()


def _jdk_home_under(dest: Path) -> Path:
    """The JDK home (folder holding bin/java[.exe]) extracted under ``dest``."""
    homes = sorted(
        (
            p.parent.parent
            for p in dest.rglob("bin/java*")
            if p.is_file() and p.name in ("java", "java.exe")
        ),
        key=lambda h: len(h.parts),
    )
    if not homes:
        raise RuntimeError("Arsip JDK tidak berisi bin/java.")
    return homes[0]


def _extract_jar_tar(archive: Path, dest: Path) -> Path:
    """Extract a JDK tar.gz safely; return the JDK home (folder with bin/java)."""
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tf:
        for member in tf.getmembers():
            parts = Path(member.name).parts
            if member.name.startswith("/") or ".." in parts:
                raise RuntimeError(f"Arsip JDK berisi path tidak aman: {member.name}")
        try:
            tf.extractall(dest, filter="data")
        except TypeError:  # Python < 3.12 without the data filter
            tf.extractall(dest)
    return _jdk_home_under(dest)


def _extract_jdk_zip(archive: Path, dest: Path) -> Path:
    """Extract a JDK zip (the Windows Adoptium build) safely."""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for member in zf.namelist():
            parts = Path(member).parts
            if member.startswith("/") or ".." in parts or ":" in parts[0]:
                raise RuntimeError(f"Arsip JDK berisi path tidak aman: {member}")
        zf.extractall(dest)
    return _jdk_home_under(dest)


def _extract_jdk(archive: Path, dest: Path) -> Path:
    """Extract a downloaded JDK archive (.zip on Windows, .tar.gz elsewhere)."""
    if zipfile.is_zipfile(archive):
        return _extract_jdk_zip(archive, dest)
    return _extract_jar_tar(archive, dest)


def ensure_java(layout: Layout, log=_noop, progress=_noop, *, fetcher=None, json_fetcher=None) -> Path:
    """Ensure a Java 25+ home, downloading JDK 25 only when needed.

    An existing JDK 25+ (managed folder, ``CXW_X_THYO_JAVA_HOME``,
    ``JAVA_HOME``, or PATH) is returned as-is with no download. A JDK
    (with javac), not a JRE, is downloaded otherwise: the prepare tool
    compiles the vanilla exporters on first prepare when no
    precompiled bundle is shipped, and the Adoptium build picked is
    the one for this OS/architecture (``.tar.gz`` on Linux/macOS,
    ``.zip`` on Windows).
    """
    home = layout.java_dir
    existing = find_existing_java(layout)
    if existing is not None:
        major = java_major_of(_java_bin_in(existing))
        log(
            f"Java {major} sudah tersedia di {existing} — "
            "unduhan JDK dilewati."
        )
        return existing
    if os.environ.get(ENV_OFFLINE) == "1":
        raise RuntimeError(
            f"Java {JAVA_MAJOR} belum terpasang dan mode offline aktif ({ENV_OFFLINE}=1). "
            "Sambungkan internet agar JDK bisa diunduh, atau set " + ENV_JAVA_HOME + "."
        )
    direct_url = os.environ.get(ENV_JAVA_URL)
    expected_size = 0
    if direct_url:
        url = direct_url
        sha256 = os.environ.get(ENV_JAVA_SHA256) or None
        name = url.rstrip("/").rsplit("/", 1)[-1]
        release_name = name
    else:
        os_name, arch = _adoptium_os_arch()
        api = ADOPTIUM_ASSETS_URL.format(major=JAVA_MAJOR, arch=arch, os=os_name)
        log(f"Mencari JDK {JAVA_MAJOR} terbaru (Adoptium, {os_name}/{arch})…")
        try:
            data = (json_fetcher or _fetch_json)(api)
        except Exception:
            # Adoptium publishes no Windows ARM64 JDK build: fall back to
            # the x64 build (Windows runs it under ARM64 emulation) and
            # say so, instead of dying on a bare HTTP 404.
            if not (os_name == "windows" and arch == "aarch64"):
                raise
            log(
                "JDK Temurin untuk Windows ARM64 tidak tersedia di Adoptium — "
                "memakai build Windows x64 (dijalankan lewat emulasi ARM64 "
                "Windows). Pasang JDK ARM64 manual + set "
                f"{ENV_JAVA_HOME} untuk native."
            )
            arch = "x64"
            api = ADOPTIUM_ASSETS_URL.format(major=JAVA_MAJOR, arch=arch, os=os_name)
            data = (json_fetcher or _fetch_json)(api)
        try:
            release = data[0]
            package = release["binaries"][0]["package"]
            url, sha256, name = package["link"], package.get("checksum"), package["name"]
            expected_size = int(package.get("size") or 0)
            release_name = release.get("release_name") or name
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Respons Adoptium tidak dikenal: {exc}") from exc
    downloads = layout.home / "runtime" / "downloads"
    archive = downloads / name
    # The archive stays in downloads/ and the extracted JDK beside it, so
    # the peak need is roughly 3x the archive size (skipped when the
    # Adoptium payload carries no size, e.g. a direct ENV_JAVA_URL).
    archive_cached = bool(
        sha256 and archive.is_file() and _file_digest(archive, "sha256") == sha256
    )
    if expected_size and not archive_cached:
        _check_free_space(
            archive,
            expected_size * 3,
            f"mengunduh dan mengekstrak JDK {release_name}",
        )
    log(f"Mengunduh {name} ({release_name})…")
    on_bytes, _done = _byte_counter(0, progress, 0.0, 0.0)
    if fetcher is not None:
        _download_file(url, archive, sha256=sha256, fetcher=fetcher)
        progress(0.7)
    else:
        # Streamed download with byte progress via on_bytes into a phase.
        total_box: list[int] = [0]

        def _stream_progress(n):
            total_box[0] += int(n)
            progress(min(0.7, total_box[0] / (200 * 1024 * 1024)))

        _download_file(url, archive, sha256=sha256, on_bytes=_stream_progress)
    log("Mengekstrak JDK…")
    extracted = layout.home / "runtime" / "extracted"
    if extracted.exists():
        shutil.rmtree(extracted)
    try:
        jdk_home = _extract_jdk(archive, extracted)
    except OSError as exc:
        if _is_no_space_error(exc):
            raise RuntimeError(_no_space_message(layout.home)) from exc
        raise
    if home.exists():
        shutil.rmtree(home)
    shutil.move(str(jdk_home), str(home))
    shutil.rmtree(extracted, ignore_errors=True)
    bin_dir = home / "bin"
    if bin_dir.is_dir() and os.name != "nt":
        for tool in bin_dir.iterdir():
            try:
                tool.chmod(0o755)
            except OSError:
                pass
    major = java_major_of(layout.java_bin)
    if major is None or major < JAVA_MAJOR:
        raise RuntimeError(f"JDK terunduh tidak valid (java -version: {major}).")
    meta = {
        "release": release_name,
        "archive": name,
        "url": url,
        "sha256": sha256,
        "java_major": major,
        "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (layout.home / "runtime").mkdir(parents=True, exist_ok=True)
    (layout.home / "runtime" / "java.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    progress(1.0)
    log(f"JDK {release_name} (Java {major}) terpasang di {home}.")
    return home


def _scaled(progress, lo: float, hi: float):
    def _fn(frac):
        if frac is None:
            progress(None)
        else:
            progress(lo + (hi - lo) * max(0.0, min(1.0, float(frac))))

    return _fn


def find_resources(layout: Layout, start: Path | None = None) -> Path | None:
    """Prepared resources folder (the one holding the manifest), if any."""
    env_res = os.environ.get(ENV_RESOURCES)
    candidates: list[Path] = []
    if env_res:
        candidates.append(Path(env_res).expanduser())
    candidates.append(layout.resources)
    start = (start or launcher_dir()).resolve()
    for base in (start, *start.parents):
        candidates.append(base / "game" / "resources")
        for local_name in ("cxw-x-thyo", "cxw-rust-system"):
            local = base / ".local" / local_name
            if local.is_dir():
                candidates.extend(sorted(p for p in local.glob("*") if p.is_dir()))
    for cand in candidates:
        if (cand / RESOURCES_MANIFEST).is_file() or (cand / LEGACY_RESOURCES_MANIFEST).is_file():
            return cand
    return None


PREPARE_HELP = (
    "Resources game belum siap.\n\n"
    "Tekan Install: launcher akan mengunduh Minecraft Java Edition 26.3 "
    "dari Mojang dan Java 25 (JDK Temurin) otomatis, lalu menyiapkan "
    "resources — tidak perlu launcher resmi.\n"
    "1) Pastikan terhubung ke internet (unduhan sekali ini).\n"
    "2) Tekan Install, tunggu sampai selesai, lalu tekan Play."
)


def ensure_resources(layout: Layout, log=_noop, progress=_noop, start: Path | None = None,
                     *, runtime: bool = True, mc_info: dict | None = None,
                     java_home: Path | None = None) -> Path:
    """Return prepared resources, running the prepare tool first if needed.

    Missing runtime pieces (Minecraft 26.3 / JDK 25) are downloaded
    first unless ``runtime`` is off (CXW_X_THYO_SKIP_RUNTIME=1 or an
    offline/binary-only install); already-downloaded pieces are reused
    without touching the network.
    """
    found = find_resources(layout, start)
    if found is not None:
        return found
    prepare = layout.prepare_binary
    if not _is_executable(prepare):
        raise RuntimeError(PREPARE_HELP)
    lock = load_lock(layout)
    complete = False
    prep_base = 0.0
    if runtime and os.environ.get(ENV_SKIP_RUNTIME) != "1":
        if mc_info is None:
            if minecraft_ready(layout, lock):
                mc_info = {**_minecraft_paths(layout, lock["version"]), "version": lock["version"]}
            else:
                mc_info = ensure_minecraft(layout, log=log, progress=_scaled(progress, 0.0, 0.35))
                prep_base = 0.35
        if java_home is None:
            existing_java = find_existing_java(layout)
            if existing_java is not None:
                java_home = existing_java
            else:
                java_home = ensure_java(layout, log=log, progress=_scaled(progress, 0.35, 0.5))
                prep_base = max(prep_base, 0.5)
        complete = minecraft_ready(layout, lock)
    layout.resources.mkdir(parents=True, exist_ok=True)
    log("Menyiapkan resources game dari Minecraft Java Edition 26.3…")
    cmd = [
        str(prepare),
        "--prepare",
        "--root",
        str(layout.game_dir),
        "--output",
        str(layout.resources),
        "--progress",
        "json",
    ]
    if mc_info is not None:
        cmd += ["--minecraft-dir", str(mc_info["root"]), "--server-jar", str(mc_info["server_jar"])]
        complete = complete or minecraft_ready(layout, lock)
    elif layout.server_jar.is_file():
        cmd += ["--minecraft-dir", str(layout.minecraft_dir), "--server-jar", str(layout.server_jar)]
        complete = complete or minecraft_ready(layout, lock)
    if java_home is not None:
        cmd += ["--java-home", str(java_home)]
    elif java_ready(layout):
        cmd += ["--java-home", str(resolved_java_home(layout))]
    if complete:
        cmd.append("--complete")
    proc = subprocess.Popen(
        cmd,
        cwd=layout.game_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    errors: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except ValueError:
            log(line)
            continue
        if "message" in payload:
            log(str(payload["message"]))
        elif "fraction" in payload:
            try:
                progress(prep_base + float(payload["fraction"]) * (1.0 - prep_base) * 0.98)
            except (TypeError, ValueError):
                pass
        elif "error" in payload:
            errors.append(str(payload["error"]))
    if proc.stdout is not None:
        proc.stdout.close()
    if proc.wait() != 0 or not (
        (layout.resources / RESOURCES_MANIFEST).is_file()
        or (layout.resources / LEGACY_RESOURCES_MANIFEST).is_file()
    ):
        detail = "\n".join(errors[-3:]) if errors else "prepare tool berhenti tanpa pesan error."
        raise RuntimeError(f"{PREPARE_HELP}\n\nDetail: {detail}")
    progress(1.0)
    log(f"Resources siap: {layout.resources}")
    return layout.resources


def install_all(layout: Layout, log=_noop, progress=_noop, *, source: GameSource | None = None,
                runtime: bool = True) -> dict:
    """Full Install: game binary + Minecraft 26.3 + JDK 25 + prepared resources.

    With ``runtime=False`` (or CXW_X_THYO_SKIP_RUNTIME=1) this is the
    binary-only install (used by tests). Returns the merged state dict
    written to state.json.
    """
    want_runtime = runtime and os.environ.get(ENV_SKIP_RUNTIME) != "1"
    if source is None:
        source = locate_game_source(log=log)
    if want_runtime:
        state = install_game(layout, source, log=log, progress=_scaled(progress, 0.0, 0.12))
        lock = load_lock(layout)
        mc_info = ensure_minecraft(layout, log=log, progress=_scaled(progress, 0.12, 0.55))
        java_home = ensure_java(layout, log=log, progress=_scaled(progress, 0.55, 0.7))
        if _is_executable(layout.prepare_binary):
            ensure_resources(
                layout, log=log, progress=_scaled(progress, 0.7, 1.0),
                runtime=False, mc_info=mc_info, java_home=java_home,
            )
        else:
            log(f"(prepare tool tidak ikut terpasang — resources disiapkan saat Play)")
            progress(1.0)
        resources = find_resources(layout)
        state = {**state,
                 "minecraft": {"version": mc_info["version"], "dir": str(mc_info["root"]),
                               "ready": minecraft_ready(layout, lock)},
                 "java": {"major": JAVA_MAJOR, "home": str(java_home), "ready": java_ready(layout)},
                 "resources": str(resources) if resources else None,
                 "resources_ready": resources is not None}
        layout.state_file.write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return state
    return install_game(layout, source, log=log, progress=progress)


def build_launch_command(layout: Layout, resources: Path, extra_args=(), session_file: Path | None = None) -> list[str]:
    layout.instance.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(layout.display_binary),
        "--resources",
        str(resources),
        "--game-dir",
        str(layout.instance),
    ]
    if session_file is not None:
        cmd += ["--session-file", str(session_file)]
    cmd += [str(a) for a in extra_args]
    return cmd


def play_game(
    layout: Layout,
    extra_args=(),
    log=_noop,
    progress=_noop,
    wait: bool = False,
    account: dict | None = None,
    ely_transport=None,
):
    """Ensure resources, then start the game. Returns (process, command).

    With an Ely.by ``account`` the token is validated/refreshed first and
    handed to the game via a fresh one-shot session file written right
    before launch (the game refuses session files older than 120 s).
    """
    if not layout.is_installed():
        raise RuntimeError("Game belum terinstall. Tekan Install terlebih dahulu.")
    resources = ensure_resources(layout, log=log, progress=progress)
    session_file = None
    if account is not None:
        log(f"Memeriksa sesi Ely.by untuk {account.get('username', '?')}…")
        account = ensure_ely_valid(account, transport=ely_transport)
        try:
            save_session(account)
            log(f"Sesi Ely.by valid sebagai {account.get('username', '?')}.")
        except OSError as exc:
            log(f"Sesi Ely.by valid, tetapi gagal disimpan ulang: {exc}")
        session_file = write_session_handoff(layout, account)
    cmd = build_launch_command(layout, resources, extra_args, session_file=session_file)
    log("Menjalankan: " + " ".join(cmd))
    proc = subprocess.Popen(cmd, cwd=layout.instance, env=game_env())
    progress(1.0)
    if wait:
        proc.wait()
    return proc, cmd


def open_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("linux"):
        opener = shutil.which("xdg-open") or shutil.which("gio")
        if opener and "gio" in Path(opener).name:
            subprocess.Popen([opener, "open", str(path)])
        elif opener:
            subprocess.Popen([opener, str(path)])
        else:
            raise RuntimeError("xdg-open tidak ditemukan; buka folder ini manual:\n" + str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    elif os.name == "nt":
        os.startfile(path)  # noqa: S603 - opening the user's folder
    else:
        raise RuntimeError(f"Tidak tahu cara membuka folder di platform ini: {path}")


def write_log(layout: Layout, message: str) -> Path | None:
    """Append one timestamped line to <install>/logs/launcher.log.

    The window shows no log panel (progress + current step only); the
    full detail stays on disk for bug reports. Best-effort: logging
    must never break an install.
    """
    try:
        log_file = layout.home / "logs" / "launcher.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(log_file, "a", encoding="utf-8") as fh:
            fh.write(f"{stamp} {message}\n")
        return log_file
    except OSError:
        return None


def status_text(layout: Layout) -> str:
    if layout.is_ready():
        return f"Terinstall • {GAME_TITLE} v{VERSION} • Minecraft {MINECRAFT_VERSION} + Java {JAVA_MAJOR} siap • siap dimainkan"
    if layout.is_installed():
        return (
            f"Terinstall • {GAME_TITLE} v{VERSION} • "
            "runtime/resources akan dilengkapi otomatis (Minecraft "
            f"{MINECRAFT_VERSION} + Java {JAVA_MAJOR})"
        )
    return (
        "Belum terinstall — tekan Install untuk memasang game, "
        f"Minecraft {MINECRAFT_VERSION}, dan Java {JAVA_MAJOR} otomatis"
    )


def status_dict(layout: Layout) -> dict:
    lock = load_lock(layout)
    resources = find_resources(layout)
    mc_ready = minecraft_ready(layout, lock)
    j_ready = java_ready(layout)
    return {
        "app": LAUNCHER_NAME,
        "brand": APP_NAME,
        "version": VERSION,
        "update_repo": resolve_update_repo(),
        "game": GAME_TITLE,
        "installed": layout.is_installed(),
        "ready": layout.is_installed() and mc_ready and j_ready and resources is not None,
        "button": "Play" if layout.is_installed() else "Install",
        "home": str(layout.home),
        "binary": str(layout.game_binary) if layout.game_binary.is_file() else None,
        "resources": str(resources) if resources else None,
        "resources_ready": resources is not None,
        "minecraft_version": lock["version"],
        "minecraft_dir": str(layout.minecraft_dir),
        "minecraft_ready": mc_ready,
        "java_major": JAVA_MAJOR,
        "java_home": str(resolved_java_home(layout)),
        "java_ready": j_ready,
        "platform": platform_label(),
        "account_required": False,
        "elyby_logged_in": load_session() is not None,
        "elyby_username": (load_session() or {}).get("username"),
    }


# --------------------------------------------------------------------------
# GUI (Tkinter). Imported lazily so the core above works headless.


def run_gui(layout: Layout, extra_args=()) -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    # 1.12.0 clean redesign: soft slate sidebar, indigo-blue accent,
    # white cards with hairline borders, system font per platform.
    NAVY = "#10243a"
    BLUE = "#2563eb"
    BLUE_DARK = "#1d4ed8"
    BLUE_LIGHT = "#e6eefc"
    SIDEBAR_BG = "#f3f6fb"
    BORDER = "#d7e1ee"
    MUTED = "#64748b"
    OK_BG = "#dcf2e3"
    OK_FG = "#16713c"
    TODO_BG = "#fdf0d5"
    TODO_FG = "#8a5a00"
    FONT = (
        "Segoe UI" if sys.platform.startswith("win")
        else "Helvetica" if sys.platform == "darwin"
        else "DejaVu Sans"
    )

    def rounded_points(x0, y0, x1, y1, r):
        return [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
        ]

    class RoundedButton(tk.Canvas):
        def __init__(self, parent, text, command, kind="primary", align="center"):
            super().__init__(parent, highlightthickness=0, bd=0, takefocus=1)
            self._text = text
            self._command = command
            self._kind = kind
            self._align = align
            self._enabled = True
            self._hover = False
            self._active = False
            self.bind("<Button-1>", self._click)
            self.bind("<Enter>", lambda _e: self._set_hover(True))
            self.bind("<Leave>", lambda _e: self._set_hover(False))
            self.bind("<space>", self._key)
            self.bind("<Return>", self._key)
            self.bind("<Configure>", lambda _e: self._draw())

        def set_text(self, text):
            self._text = text
            self._draw()

        def set_enabled(self, enabled):
            self._enabled = enabled
            self.configure(cursor="arrow" if enabled else "watch")
            self._draw()

        def set_active(self, active):
            self._active = active
            self._draw()

        def _set_hover(self, on):
            self._hover = on
            self._draw()

        def _click(self, _event=None):
            if self._enabled and self._command:
                self._command()

        def _key(self, _event=None):
            if self._enabled and self._command:
                self._command()

        def _draw(self):
            self.delete("all")
            w = max(self.winfo_width(), 2)
            h = max(self.winfo_height(), 2)
            r = min(16, h // 2 - 1)
            pts = rounded_points(1, 1, w - 2, h - 2, r)
            if self._kind == "primary":
                fill = BLUE_DARK if self._hover and self._enabled else BLUE
                if not self._enabled:
                    fill = "#93b4e8"
                self.create_polygon(pts, smooth=True, fill=fill, outline="")
                # lighter top whose rounded corners sit inside the body
                top = rounded_points(3, 3, w - 4, h // 2 + 6, max(r - 3, 4))
                self.create_polygon(top, smooth=True, fill="#3b82f6" if self._enabled else "#b6c9e8", outline="")
                fg = "white"
            elif self._kind == "sidebar":
                if self._active:
                    fill = BLUE
                    fg = "white"
                else:
                    fill = BLUE_LIGHT if not self._hover else "#dbe7fd"
                    fg = NAVY
                self.create_polygon(pts, smooth=True, fill=fill, outline="")
                if not self._active:
                    self.create_polygon(pts, smooth=True, fill="", outline=BORDER, width=1)
            else:  # secondary, white pill
                fill = "#ffffff" if not self._hover else BLUE_LIGHT
                if not self._enabled:
                    fill = "#eef3f8"
                self.create_polygon(pts, smooth=True, fill=fill, outline=BORDER, width=2)
                fg = NAVY
            size = {"primary": 16, "sidebar": 11}.get(self._kind, 13)
            x = 20 if self._align == "left" else w // 2
            anchor = "w" if self._align == "left" else "center"
            self.create_text(
                x, h // 2 + 1, text=self._text, fill=fg, anchor=anchor,
                font=(FONT, size, "bold"),
            )

    root = tk.Tk()
    root.title(LAUNCHER_NAME)
    root.geometry("1180x780")
    root.minsize(1000, 620)
    try:  # window icon from the logo, when available
        logo_path = find_asset("logo.png")
        if logo_path:
            logo_img = tk.PhotoImage(file=str(logo_path))
            icon = logo_img.subsample(24, 24) if logo_img.width() >= 24 else logo_img
            root.iconphoto(True, icon)
            root._icon_ref = icon  # keep alive
    except tk.TclError:
        pass

    root.configure(bg="#ffffff")

    # Loading screen: white background, blue CxW X Thyo in the middle,
    # "By CoCo X Who?" under it, then a progress bar. The real window
    # stays withdrawn until the splash finishes.
    splash = None
    splash_bar = None
    splash_status = None
    splash_ms = 1400
    try:
        splash_ms = max(0, int(os.environ.get(ENV_SPLASH_MS, "1400")))
    except ValueError:
        splash_ms = 1400
    if os.environ.get(ENV_NO_SPLASH) != "1" and splash_ms > 0:
        root.withdraw()
        try:
            splash = tk.Toplevel(root)
            try:
                splash.overrideredirect(True)
            except tk.TclError:
                pass
            splash.configure(bg="#ffffff")
            splash.geometry("560x340")
            tk.Label(
                splash, text=APP_NAME, bg="#ffffff", fg=BLUE,
                font=(FONT, 34, "bold"),
            ).pack(expand=True, pady=(110, 2))
            tk.Label(
                splash, text="By CoCo X Who?", bg="#ffffff", fg=MUTED,
                font=(FONT, 15),
            ).pack(pady=(0, 26))
            splash_bar = ttk.Progressbar(
                splash, mode="determinate", maximum=100, value=0, length=320
            )
            splash_bar.pack(pady=(0, 8))
            splash_status = tk.Label(
                splash, text="Memuat…", bg="#ffffff", fg=MUTED,
                font=(FONT, 11),
            )
            splash_status.pack(pady=(0, 30))
            splash.update_idletasks()
            sw = splash.winfo_screenwidth()
            sh = splash.winfo_screenheight()
            splash.geometry(f"560x340+{(sw - 560) // 2}+{(sh - 340) // 2}")
        except tk.TclError:
            splash = None
            splash_bar = None

    root.columnconfigure(1, weight=1)
    root.rowconfigure(0, weight=1)

    events = []  # ("log", str) | ("progress", float|None) | ("done", callable) | ("error", str)

    def log(msg):
        events.append(("log", str(msg)))

    def progress(frac):
        events.append(("progress", frac))

    # --- avatar canvases (sidebar card + account rows) ----------------------
    # Defined before the sidebar below, whose profile card already uses it.
    avatar_png_cache: dict[str, bytes | None] = {}
    avatar_state = {"uuid": None}

    def draw_avatar(canvas, name, account_uuid=None, size=44):
        canvas.delete("all")
        png = avatar_png_cache.get(account_uuid) if account_uuid else None
        if png:
            try:
                from PIL import Image

                skin = Image.open(io.BytesIO(png)).convert("RGBA")
                face = skin.crop((8, 8, 16, 16))
                if skin.size == (64, 64):
                    # Hat layer front face (40,8)-(48,16) over the base face.
                    face.alpha_composite(skin.crop((40, 8, 48, 16)))
                face = face.resize((size, size), Image.NEAREST)
                buf = io.BytesIO()
                face.save(buf, "PNG")
                # tk.PhotoImage(data=...) needs no PIL.ImageTk (split
                # into its own package on Debian/Ubuntu).
                photo = tk.PhotoImage(data=buf.getvalue())
                canvas._photo = photo
                canvas.create_image(size // 2, size // 2, image=photo, anchor="center")
                return
            except Exception:
                pass
        canvas.create_oval(2, 2, size - 2, size - 2, fill=BLUE, outline="")
        words = str(name or "").split()
        if len(words) >= 2:
            initials = (words[0][0] + words[1][0]).upper()
        elif words and len(words[0]) >= 2:
            initials = words[0][:2].upper()
        else:
            initials = "?"
        canvas.create_text(
            size // 2, size // 2 + 1, text=initials, fill="white",
            font=(FONT, 14 if size >= 44 else 12, "bold"),
        )

    # ---- sidebar -------------------------------------------------------
    sidebar = tk.Frame(root, bg=SIDEBAR_BG, width=248)
    sidebar.grid(row=0, column=0, sticky="nsew")
    sidebar.grid_propagate(False)
    sidebar.columnconfigure(0, weight=1)

    # Profile card at the very top of the sidebar: avatar + name when
    # logged in (Ely.by CxW X Thyo), a login prompt when not. "+" opens
    # the account page to add/switch accounts; "Keluar" forgets the
    # active account.
    profile_card = tk.Frame(
        sidebar, bg="#ffffff", highlightthickness=1, highlightbackground=BORDER
    )
    profile_card.grid(row=0, column=0, padx=16, pady=(16, 6), sticky="ew")
    profile_card.columnconfigure(1, weight=1)
    profile_avatar = tk.Canvas(
        profile_card, width=44, height=44, bg="#ffffff", highlightthickness=0
    )
    profile_avatar.grid(row=0, column=0, padx=(10, 8), pady=8, sticky="w")
    draw_avatar(profile_avatar, "", None, 44)
    profile_texts = tk.Frame(profile_card, bg="#ffffff")
    profile_texts.grid(row=0, column=1, pady=8, sticky="ew")
    profile_name_label = tk.Label(
        profile_texts, text="Belum login", bg="#ffffff", fg=NAVY,
        font=(FONT, 13, "bold"), anchor="w",
    )
    profile_name_label.pack(anchor="w", fill="x")
    profile_status_label = tk.Label(
        profile_texts, text="Klik untuk login Ely.by", bg="#ffffff", fg=MUTED,
        font=(FONT, 10), anchor="w", wraplength=150,
    )
    profile_status_label.pack(anchor="w", fill="x")
    profile_buttons = tk.Frame(profile_card, bg="#ffffff")
    profile_buttons.grid(row=1, column=0, columnspan=3, padx=(10, 8), pady=(0, 8), sticky="ew")
    card_add_btn = RoundedButton(
        profile_buttons, "+ Tambah", command=lambda: show_page("login"), kind="secondary"
    )
    card_add_btn.pack(side="left", fill="x", expand=True)
    card_add_btn.configure(width=80, height=28)
    card_logout_btn = RoundedButton(
        profile_buttons, "Keluar", command=lambda: _card_logout(), kind="secondary"
    )
    card_logout_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))
    card_logout_btn.configure(width=80, height=28)
    for widget in (profile_avatar, profile_name_label, profile_status_label):
        widget.bind("<Button-1>", lambda _e: show_page("login"))
        widget.configure(cursor="hand2")

    logo_canvas = tk.Canvas(sidebar, bg=SIDEBAR_BG, highlightthickness=0, height=118)
    logo_canvas.grid(row=1, column=0, padx=24, pady=(10, 2), sticky="ew")

    def draw_logo():
        logo_canvas.delete("all")
        w = max(logo_canvas.winfo_width(), 10)
        h = max(logo_canvas.winfo_height(), 10)
        path = find_asset("logo.png")
        if path is None:
            logo_canvas.create_text(
                w // 2, h // 2, text="CxW X Thyo", fill=NAVY,
                font=(FONT, 22, "bold"),
            )
            return
        try:
            from PIL import Image, ImageDraw

            img = Image.open(path).convert("RGBA")
            img.thumbnail((108, 108))
            mask = Image.new("L", img.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                [0, 0, img.size[0] - 1, img.size[1] - 1], radius=22, fill=255
            )
            img.putalpha(mask)
            buf = io.BytesIO()
            img.save(buf, "PNG")
            photo = tk.PhotoImage(data=buf.getvalue())
            logo_canvas._logo = photo
            logo_canvas.create_image(w // 2, h // 2, image=photo, anchor="center")
            return
        except Exception:
            pass
        try:
            photo = tk.PhotoImage(file=str(path))
            k = max(1, round(photo.width() / 150)) if photo.width() > 150 else 1
            if k > 1:
                photo = photo.subsample(k, k)
            logo_canvas._logo = photo
            logo_canvas.create_image(w // 2, h // 2, image=photo, anchor="center")
        except tk.TclError:
            pass

    logo_canvas.bind("<Configure>", lambda _e: draw_logo())

    tk.Label(
        sidebar, text="ThyoMC", bg=SIDEBAR_BG, fg=NAVY,
        font=(FONT, 26, "bold"),
    ).grid(row=2, column=0, pady=(0, 0))
    tk.Label(
        sidebar, text="Launcher", bg=SIDEBAR_BG, fg=MUTED,
        font=(FONT, 14),
    ).grid(row=3, column=0, pady=(0, 2))
    tk.Label(
        sidebar, text=f"v{VERSION}", bg=SIDEBAR_BG, fg=MUTED,
        font=(FONT, 10, "bold"),
    ).grid(row=4, column=0, pady=(0, 10))

    divider = tk.Frame(sidebar, bg="#cfdff0", height=2)
    divider.grid(row=5, column=0, padx=34, pady=(4, 14), sticky="ew")

    side_btns = {}

    def _sidebar_button(row, key, text, page):
        btn = RoundedButton(
            sidebar, text, command=lambda: show_page(page),
            kind="sidebar", align="left",
        )
        btn.grid(row=row, column=0, padx=22, pady=(0, 8), sticky="ew")
        btn.configure(height=50)
        side_btns[key] = btn
        return btn

    # The sidebar holds exactly two destinations; everything else lives
    # in the sub-navbars inside those pages (Play/Skins under the game
    # page, Umum/Cek Pembaruan/Akun Ely.by under Pengaturan). The only
    # other sidebar element is the profile card at the very top.
    game_btn = _sidebar_button(6, "game", f"▸  {GAME_TITLE}", "game")
    settings_btn = _sidebar_button(7, "settings", "⚙  Pengaturan", "settings")
    sidebar.rowconfigure(8, weight=1)

    # ---- main pages: two sidebar destinations, each with a sub-navbar --
    # Game page sub-navbar: Play (default) / Skins. Settings sub-navbar:
    # Umum (the default settings) / Cek Pembaruan / Akun Ely.by. The
    # content frames below keep their historical variable names
    # (game_page = Play content, settings_page = Umum content) so the
    # widgets built into them further down stay untouched.
    main = tk.Frame(root, bg="#ffffff")
    main.grid(row=0, column=1, sticky="nsew")
    main.columnconfigure(0, weight=1)
    main.rowconfigure(0, weight=1)

    game_top = tk.Frame(main, bg="#ffffff")
    settings_top = tk.Frame(main, bg="#ffffff")
    for page in (game_top, settings_top):
        page.grid(row=0, column=0, sticky="nsew")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)

    game_subnav = tk.Frame(game_top, bg="#ffffff")
    game_subnav.grid(row=0, column=0, padx=26, pady=(16, 4), sticky="ew")
    game_body = tk.Frame(game_top, bg="#ffffff")
    game_body.grid(row=1, column=0, sticky="nsew")
    game_body.columnconfigure(0, weight=1)
    game_body.rowconfigure(0, weight=1)
    game_page = tk.Frame(game_body, bg="#ffffff")
    skins_page = tk.Frame(game_body, bg="#ffffff")
    for page in (game_page, skins_page):
        page.grid(row=0, column=0, sticky="nsew")
        page.columnconfigure(0, weight=1)

    settings_subnav = tk.Frame(settings_top, bg="#ffffff")
    settings_subnav.grid(row=0, column=0, padx=26, pady=(16, 4), sticky="ew")
    settings_body = tk.Frame(settings_top, bg="#ffffff")
    settings_body.grid(row=1, column=0, sticky="nsew")
    settings_body.columnconfigure(0, weight=1)
    settings_body.rowconfigure(0, weight=1)
    settings_page = tk.Frame(settings_body, bg="#ffffff")
    update_page = tk.Frame(settings_body, bg="#ffffff")
    login_page = tk.Frame(settings_body, bg="#ffffff")
    for page in (settings_page, update_page, login_page):
        page.grid(row=0, column=0, sticky="nsew")
        page.columnconfigure(0, weight=1)

    game_tabs: dict[str, RoundedButton] = {}
    settings_tabs: dict[str, RoundedButton] = {}

    def _subnav_button(parent, tabs, key, text, command):
        btn = RoundedButton(parent, text, command=command, kind="sidebar", align="center")
        btn.pack(side="left", padx=(0, 8))
        btn.configure(width=150, height=36)
        tabs[key] = btn
        return btn

    def show_game_tab(name):
        page = skins_page if name == "skins" else game_page
        page.tkraise()
        for key, btn in game_tabs.items():
            btn.set_active(key == name)

    def show_settings_tab(name):
        page = {"update": update_page, "login": login_page}.get(name, settings_page)
        page.tkraise()
        for key, btn in settings_tabs.items():
            btn.set_active(key == name)

    _subnav_button(game_subnav, game_tabs, "play", "▶  Play",
                   lambda: show_game_tab("play"))
    _subnav_button(game_subnav, game_tabs, "skins", "Skins",
                   lambda: show_game_tab("skins"))
    _subnav_button(settings_subnav, settings_tabs, "general", "Umum",
                   lambda: show_settings_tab("general"))
    _subnav_button(settings_subnav, settings_tabs, "update", "↻  Cek Pembaruan",
                   lambda: show_settings_tab("update"))
    _subnav_button(settings_subnav, settings_tabs, "login", "Akun Ely.by",
                   lambda: show_settings_tab("login"))

    def show_page(name):
        # "update"/"login"/"skins"/"play" are sub-pages (also accepted
        # for backwards compatibility with older start-page settings).
        if name in ("play", "skins"):
            show_game_tab(name)
            name = "game"
        elif name in ("update", "login"):
            show_settings_tab(name)
            name = "settings"
        elif name == "general":
            show_settings_tab("general")
            name = "settings"
        page = settings_top if name == "settings" else game_top
        page.tkraise()
        for key, btn in side_btns.items():
            btn.set_active(key == name)

    show_game_tab("play")
    show_settings_tab("general")

    banner = tk.Canvas(game_page, bg="#ffffff", highlightthickness=0, height=300)
    banner.grid(row=0, column=0, padx=26, pady=(22, 12), sticky="nsew")
    game_page.rowconfigure(0, weight=1)

    banner_job = {"id": None}

    def draw_banner():
        w = banner.winfo_width()
        h = banner.winfo_height()
        if w < 60 or h < 60:
            return
        banner.delete("all")
        path = find_asset("rust.png") or find_asset("banner.png")
        if path is None:
            pts = rounded_points(1, 1, w - 2, h - 2, 18)
            banner.create_polygon(pts, smooth=True, fill=BLUE_LIGHT, outline="")
            banner.create_text(
                w // 2, h // 2, text=GAME_TITLE, fill=NAVY,
                font=(FONT, 26, "bold"),
            )
            return
        try:
            from PIL import Image, ImageDraw

            # The banner source is 1920x1080 (16:9) and the canvas keeps
            # that ratio (see on_banner_resize), so show it full-frame.
            img = Image.open(path).convert("RGB")
            img = img.resize((w, h), Image.LANCZOS).convert("RGBA")
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=22, fill=255)
            img.putalpha(mask)
            buf = io.BytesIO()
            img.save(buf, "PNG")
            photo = tk.PhotoImage(data=buf.getvalue())
            banner._photo = photo
            banner.create_image(0, 0, image=photo, anchor="nw")
            badge_path = find_asset("logo.png")
            if badge_path:
                badge = Image.open(badge_path).convert("RGBA")
                badge.thumbnail((54, 54))
                bmask = Image.new("L", badge.size, 0)
                ImageDraw.Draw(bmask).rounded_rectangle(
                    [0, 0, badge.size[0] - 1, badge.size[1] - 1], radius=12, fill=255
                )
                badge.putalpha(bmask)
                bbuf = io.BytesIO()
                badge.save(bbuf, "PNG")
                bphoto = tk.PhotoImage(data=bbuf.getvalue())
                banner._badge = bphoto
                banner.create_image(16, 16, image=bphoto, anchor="nw")
            return
        except Exception:
            try:
                photo = tk.PhotoImage(file=str(path))
                if photo.width() > w:
                    kw = max(1, round(photo.width() / w))
                    photo = photo.subsample(kw, kw)
                banner._photo = photo
                banner.create_image(w // 2, h // 2, image=photo, anchor="center")
            except tk.TclError:
                pass
        # small logo badge, top-left inside the banner, like the mockup
        logo = find_asset("logo.png")
        if logo:
            try:
                badge = tk.PhotoImage(file=str(logo))
                k = max(1, round(badge.width() / 56)) if badge.width() > 56 else 1
                if k > 1:
                    badge = badge.subsample(k, k)
                banner._badge = badge
                banner.create_image(30, 32, image=badge, anchor="center")
            except tk.TclError:
                pass

    def on_banner_resize(event=None):
        # Keep the banner box at the source's 1920x1080 ratio: height = width * 9/16.
        if event is not None and event.width >= 120:
            desired = max(120, round(event.width * 9 / 16))
            if abs(desired - banner.winfo_height()) > 2:
                banner.configure(height=desired)
        if banner_job["id"]:
            root.after_cancel(banner_job["id"])
        banner_job["id"] = root.after(90, draw_banner)

    banner.bind("<Configure>", on_banner_resize)

    tk.Label(
        game_page, text=GAME_TITLE, bg="#ffffff", fg=NAVY,
        font=(FONT, 30, "bold"), anchor="w",
    ).grid(row=1, column=0, padx=28, sticky="ew")
    tk.Label(
        game_page, text=f"{APP_NAME}  •  {LAUNCHER_NAME} v{VERSION}", bg="#ffffff",
        fg=BLUE_DARK, font=(FONT, 14), anchor="w",
    ).grid(row=2, column=0, padx=28, pady=(2, 10), sticky="ew")

    status_label = tk.Label(
        game_page, text=status_text(layout), bg="#ffffff", fg=MUTED,
        font=(FONT, 12), anchor="w",
    )
    status_label.grid(row=3, column=0, padx=28, pady=(0, 8), sticky="ew")

    # Runtime chips (1.12.0): what is already on this machine for this
    # OS/arch — green when ready, amber when Install/Play will fetch it.
    chips_frame = tk.Frame(game_page, bg="#ffffff")
    chips_frame.grid(row=4, column=0, padx=28, pady=(0, 12), sticky="ew")
    runtime_chips: dict[str, tk.Label] = {}
    for key, text in (
        ("minecraft", f"Minecraft {MINECRAFT_VERSION}"),
        ("java", f"Java {JAVA_MAJOR} • {platform_label()}"),
        ("resources", "Resources"),
    ):
        chip = tk.Label(
            chips_frame, text=text, bg=TODO_BG, fg=TODO_FG,
            font=(FONT, 10, "bold"), padx=10, pady=3,
        )
        chip.pack(side="left", padx=(0, 8))
        runtime_chips[key] = chip

    def refresh_runtime_chips():
        info = status_dict(layout)
        state = {
            "minecraft": (f"Minecraft {info['minecraft_version']}", info["minecraft_ready"]),
            "java": (f"Java {JAVA_MAJOR} • {info['platform']}", info["java_ready"]),
            "resources": ("Resources", info["resources_ready"]),
        }
        for key, chip in runtime_chips.items():
            text, ready = state[key]
            if ready:
                chip.config(text=f"✓ {text} — Siap", bg=OK_BG, fg=OK_FG)
            else:
                chip.config(
                    text=f"{text} — diunduh otomatis", bg=TODO_BG, fg=TODO_FG
                )

    buttons = tk.Frame(game_page, bg="#ffffff")
    buttons.grid(row=5, column=0, padx=28, pady=(0, 12), sticky="ew")
    buttons.columnconfigure(0, weight=3)
    buttons.columnconfigure(1, weight=2)

    state = {"busy": False, "proc": None}

    def refresh_main_button():
        if state["busy"]:
            return
        if state["proc"] is not None and state["proc"].poll() is None:
            main_btn.set_text("Sedang Bermain…")
            main_btn.set_enabled(False)
        elif layout.is_installed():
            main_btn.set_text("▶  Play")
            main_btn.set_enabled(True)
        else:
            main_btn.set_text("↓  Install")
            main_btn.set_enabled(True)
        status_label.config(text=status_text(layout))
        refresh_runtime_chips()

    def set_busy(busy, text=None):
        state["busy"] = busy
        main_btn.set_enabled(not busy)
        if busy:
            show_overlay(text or "Memproses…")
        else:
            hide_overlay()
        if text:
            main_btn.set_text(text)
        if not busy:
            refresh_main_button()

    def on_main():
        if state["busy"]:
            return
        if layout.is_installed():
            # 1.12.0: no account gate. Play starts immediately — with an
            # Ely.by session when one is saved, offline when there is
            # none. No Microsoft (or Ely.by) check stands in the way.
            if load_session() is None:
                log_append(
                    "Tanpa login — main offline langsung. "
                    "Login Ely.by opsional (Pengaturan → Akun Ely.by) "
                    "untuk nama/skin premium di server online."
                )
            _play_async()
        else:
            _install_async()

    def _install_async():
        set_busy(True, "Menginstall…")
        status_label.config(text="Sedang menginstall game, Minecraft 26.3, dan Java 25…")

        def work():
            try:
                install_all(layout, log=log, progress=progress)
                events.append(("done", lambda: log_append("Siap — sekarang tekan Play.")))
            except Exception as exc:
                message = str(exc)
                if _is_no_space_error(exc) and "ruang disk" not in message.lower():
                    message += "\n\n" + _no_space_message(layout.home)
                events.append(("error", f"Install gagal.\n\n{message}"))

        threading.Thread(target=work, daemon=True).start()

    def _play_async():
        set_busy(True, "Menyiapkan…")

        def work():
            try:
                proc, _cmd = play_game(
                    layout,
                    extra_args=extra_args,
                    log=log,
                    progress=progress,
                    wait=False,
                    account=load_session(),
                )
                events.append(("started", proc))
            except Exception as exc:
                events.append(("error", f"Play gagal.\n\n{exc}"))

        threading.Thread(target=work, daemon=True).start()

    main_btn = RoundedButton(buttons, "↓  Install", command=on_main, kind="primary")
    main_btn.grid(row=0, column=0, padx=(0, 12), sticky="ew")
    main_btn.configure(height=58)

    def _open_folder():
        try:
            open_directory(layout.home)
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=root)

    folder_btn = RoundedButton(
        buttons, "Buka Folder", command=_open_folder, kind="secondary"
    )
    folder_btn.grid(row=0, column=1, sticky="ew")
    folder_btn.configure(height=58)

    # Modern install/play feedback: a centered progress card (current
    # step + bar + percent). There is deliberately no log panel in the
    # window; detail goes to <install>/logs/launcher.log via write_log.
    overlay = tk.Frame(
        game_page, bg="#f8fafc", highlightthickness=1, highlightbackground=BORDER
    )
    overlay_title = tk.Label(
        overlay, text="Memproses…", bg="#f8fafc", fg=NAVY,
        font=(FONT, 17, "bold"), anchor="w",
    )
    overlay_title.pack(fill="x", padx=22, pady=(18, 2))
    overlay_msg = tk.Label(
        overlay, text="", bg="#f8fafc", fg=MUTED,
        font=(FONT, 11), anchor="w", justify="left", wraplength=460,
    )
    overlay_msg.pack(fill="x", padx=22, pady=(0, 12))
    overlay_bar = ttk.Progressbar(overlay, mode="indeterminate", maximum=100)
    overlay_bar.pack(fill="x", padx=22, pady=(0, 4))
    overlay_pct = tk.Label(
        overlay, text="", bg="#f8fafc", fg=BLUE_DARK,
        font=(FONT, 11, "bold"), anchor="e",
    )
    overlay_pct.pack(fill="x", padx=22, pady=(0, 4))
    tk.Label(
        overlay,
        text="Tetap di jendela ini — selesai otomatis tanpa perlu klik lagi.\nDetail proses tersimpan di folder install: logs/launcher.log",
        bg="#f8fafc", fg=MUTED, font=(FONT, 10), anchor="w", justify="left",
    ).pack(fill="x", padx=22, pady=(0, 18))

    def show_overlay(title):
        overlay_title.config(text=title)
        overlay_bar.config(mode="indeterminate", value=0)
        overlay_bar.start(12)
        overlay_pct.config(text="")
        overlay.place(
            relx=0.5, rely=0.44, anchor="center", width=520, height=238
        )
        overlay.lift()

    def hide_overlay():
        overlay_bar.stop()
        overlay.place_forget()

    def log_append(msg):
        msg = str(msg).rstrip()
        write_log(layout, msg)
        if overlay.winfo_ismapped():
            overlay_msg.config(text=msg[-220:])

    # ---- Pengaturan page ---------------------------------------------------
    tk.Label(
        settings_page, text="Pengaturan", bg="#ffffff", fg=NAVY,
        font=(FONT, 28, "bold"), anchor="w",
    ).grid(row=0, column=0, padx=28, pady=(26, 4), sticky="ew")
    tk.Label(
        settings_page,
        text="Atur lokasi pemasangan game. Perubahan berlaku setelah disimpan;\n"
             "install lama di lokasi sebelumnya tidak ikut dipindah.",
        bg="#ffffff", fg=MUTED, font=(FONT, 12), anchor="w", justify="left",
    ).grid(row=1, column=0, padx=28, pady=(0, 18), sticky="ew")

    tk.Label(
        settings_page, text="Lokasi Install", bg="#ffffff", fg=NAVY,
        font=(FONT, 14, "bold"), anchor="w",
    ).grid(row=2, column=0, padx=28, pady=(0, 6), sticky="ew")

    home_var = tk.StringVar(value=str(layout.home))
    tk.Entry(
        settings_page, textvariable=home_var, font=(FONT, 12),
        bg="#f8fafc", fg=NAVY, relief="flat",
        highlightthickness=1, highlightbackground=BORDER,
    ).grid(row=3, column=0, padx=28, pady=(0, 10), sticky="ew")

    settings_buttons = tk.Frame(settings_page, bg="#ffffff")
    settings_buttons.grid(row=4, column=0, padx=28, pady=(0, 12), sticky="ew")
    for col in range(3):
        settings_buttons.columnconfigure(col, weight=1)

    def _browse_home():
        picked = filedialog.askdirectory(
            title="Pilih lokasi install", initialdir=home_var.get() or str(Path.home())
        )
        if picked:
            home_var.set(picked)

    def _use_default_home():
        home_var.set(str(pure_default_home()))

    def _save_settings():
        nonlocal layout
        new_home = Path(home_var.get().strip()).expanduser()
        if not str(new_home):
            messagebox.showerror(APP_NAME, "Lokasi install tidak boleh kosong.", parent=root)
            return
        try:
            save_settings({"install_home": str(new_home)})
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Pengaturan gagal disimpan:\n{exc}", parent=root)
            return
        layout = Layout(new_home)
        home_var.set(str(new_home))
        refresh_settings_info()
        refresh_main_button()
        msg = (
            f"Lokasi install disimpan: {new_home}\n"
            + (
                "Game sudah ada di folder ini — tombol utama: Play."
                if layout.is_installed()
                else "Folder ini belum berisi game — tombol utama: Install."
            )
        )
        log_append(msg)
        messagebox.showinfo(LAUNCHER_NAME, msg, parent=root)

    browse_btn = RoundedButton(
        settings_buttons, "Pilih Folder…", command=_browse_home, kind="secondary"
    )
    browse_btn.grid(row=0, column=0, padx=(0, 10), sticky="ew")
    browse_btn.configure(height=46)
    default_btn = RoundedButton(
        settings_buttons, "Gunakan Default", command=_use_default_home, kind="secondary"
    )
    default_btn.grid(row=0, column=1, padx=(0, 10), sticky="ew")
    default_btn.configure(height=46)
    save_btn = RoundedButton(
        settings_buttons, "Simpan Pengaturan", command=_save_settings, kind="primary"
    )
    save_btn.grid(row=0, column=2, sticky="ew")
    save_btn.configure(height=46)

    tk.Label(
        settings_page,
        text=(
            f"Default: /home/<user>/{DEFAULT_INSTALL_DIRNAME}  •  "
            f"Pengaturan tersimpan di: {settings_path()}"
        ),
        bg="#ffffff", fg=MUTED, font=(FONT, 11), anchor="w", wraplength=820,
    ).grid(row=5, column=0, padx=28, pady=(0, 20), sticky="ew")

    settings_info = tk.Label(
        settings_page, text="", bg="#f8fafc", fg=NAVY,
        font=(FONT, 12), anchor="w", justify="left", wraplength=820,
    )
    settings_info.grid(row=6, column=0, padx=28, sticky="ew")

    def refresh_settings_info():
        settings_info.config(
            text=(
                f"{LAUNCHER_NAME} v{VERSION}\n"
                f"Game: {GAME_TITLE} ({APP_NAME})\n"
                f"Lokasi install aktif: {layout.home}\n"
                f"Repo update: {resolve_update_repo()}"
            )
        )

    refresh_settings_info()

    # ---- Cek Update page -----------------------------------------------------
    tk.Label(
        update_page, text="Cek Update", bg="#ffffff", fg=NAVY,
        font=(FONT, 28, "bold"), anchor="w",
    ).grid(row=0, column=0, padx=28, pady=(26, 4), sticky="ew")
    tk.Label(
        update_page,
        text=(
            f"Versi {LAUNCHER_NAME} saat ini: v{VERSION}\n"
            f"Pembaruan diambil dari rilis terbaru {resolve_update_repo()} di GitHub."
        ),
        bg="#ffffff", fg=MUTED, font=(FONT, 12), anchor="w", justify="left",
    ).grid(row=1, column=0, padx=28, pady=(0, 18), sticky="ew")

    update_buttons = tk.Frame(update_page, bg="#ffffff")
    update_buttons.grid(row=2, column=0, padx=28, pady=(0, 14), sticky="ew")
    update_buttons.columnconfigure(0, weight=3)
    update_buttons.columnconfigure(1, weight=2)

    update_state = {"url": ""}

    def _open_release():
        if update_state["url"]:
            import webbrowser

            webbrowser.open(update_state["url"])

    def _check_update_async():
        check_btn.set_enabled(False)
        check_btn.set_text("Memeriksa…")
        update_result.config(text="Memeriksa rilis terbaru di GitHub…")

        def work():
            try:
                events.append(("update_ok", check_update()))
            except Exception as exc:
                events.append(("update_err", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    check_btn = RoundedButton(
        update_buttons, "↻  Cek Pembaruan Sekarang",
        command=_check_update_async, kind="primary",
    )
    check_btn.grid(row=0, column=0, padx=(0, 12), sticky="ew")
    check_btn.configure(height=54)
    release_btn = RoundedButton(
        update_buttons, "Buka Halaman Rilis", command=_open_release, kind="secondary"
    )
    release_btn.grid(row=0, column=1, sticky="ew")
    release_btn.configure(height=54)
    release_btn.set_enabled(False)

    update_result = tk.Label(
        update_page, text="Belum dicek. Tekan “Cek Pembaruan Sekarang”.",
        bg="#f8fafc", fg=NAVY, font=(FONT, 13), anchor="w", justify="left",
        wraplength=820,
    )
    update_result.grid(row=3, column=0, padx=28, sticky="ew")

    # ---- Login Ely.by page ---------------------------------------------------
    tk.Label(
        login_page, text="Akun Ely.by", bg="#ffffff", fg=NAVY,
        font=(FONT, 28, "bold"), anchor="w",
    ).grid(row=0, column=0, padx=28, pady=(26, 4), sticky="ew")
    tk.Label(
        login_page,
        text="Masuk dengan akun Ely.by (CxW X Thyo) agar nama premium dan skin-mu\n"
             "terbawa ke server online. Password tidak pernah dicatat di log.",
        bg="#ffffff", fg=MUTED, font=(FONT, 12), anchor="w", justify="left",
    ).grid(row=1, column=0, padx=28, pady=(0, 12), sticky="ew")

    login_status = tk.Label(
        login_page, text="", bg="#f8fafc", fg=NAVY,
        font=(FONT, 13, "bold"), anchor="w",
    )
    login_status.grid(row=2, column=0, padx=28, pady=(0, 12), sticky="ew")

    accounts_list = tk.Frame(login_page, bg="#ffffff")
    accounts_list.grid(row=3, column=0, padx=28, pady=(0, 14), sticky="ew")

    tk.Label(
        login_page, text="Tambah Akun", bg="#ffffff", fg=NAVY,
        font=(FONT, 16, "bold"), anchor="w",
    ).grid(row=4, column=0, padx=28, pady=(0, 8), sticky="ew")

    tk.Label(
        login_page, text="Username Ely.by", bg="#ffffff", fg=NAVY,
        font=(FONT, 13, "bold"), anchor="w",
    ).grid(row=5, column=0, padx=28, pady=(0, 4), sticky="ew")
    login_user_var = tk.StringVar()
    tk.Entry(
        login_page, textvariable=login_user_var, font=(FONT, 13),
        bg="#f8fafc", fg=NAVY, relief="flat",
        highlightthickness=1, highlightbackground=BORDER,
    ).grid(row=6, column=0, padx=28, pady=(0, 12), sticky="ew")

    tk.Label(
        login_page, text="Password", bg="#ffffff", fg=NAVY,
        font=(FONT, 13, "bold"), anchor="w",
    ).grid(row=7, column=0, padx=28, pady=(0, 4), sticky="ew")
    login_pass_var = tk.StringVar()
    pass_entry = tk.Entry(
        login_page, textvariable=login_pass_var, font=(FONT, 13), show="●",
        bg="#f8fafc", fg=NAVY, relief="flat",
        highlightthickness=1, highlightbackground=BORDER,
    )
    pass_entry.grid(row=8, column=0, padx=28, pady=(0, 14), sticky="ew")
    pass_entry.bind("<Return>", lambda _e: _login_async())

    login_buttons = tk.Frame(login_page, bg="#ffffff")
    login_buttons.grid(row=9, column=0, padx=28, pady=(0, 12), sticky="ew")
    login_buttons.columnconfigure(0, weight=3)
    login_buttons.columnconfigure(1, weight=2)

    def _login_async():
        username = login_user_var.get()
        password = login_pass_var.get()
        login_pass_var.set("")
        if not username.strip() or not password:
            messagebox.showerror(
                APP_NAME, "Username dan password Ely.by wajib diisi.", parent=root
            )
            return
        login_btn_page.set_enabled(False)
        login_btn_page.set_text("Masuk…")

        def work():
            try:
                account = ely_login(username, password)
                save_session(account)
                events.append(("login_ok", account))
            except Exception as exc:
                events.append(("login_err", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _logout():
        """Forget the active account (other saved accounts stay)."""
        active = get_active_account()
        if active is not None:
            remove_account(str(active["uuid"]))
        refresh_login_labels()
        log_append("Logout dari Ely.by. Akun aktif dihapus dari launcher.")
        messagebox.showinfo(LAUNCHER_NAME, "Kamu sudah logout dari Ely.by.", parent=root)

    def _card_logout():
        _logout()

    login_btn_page = RoundedButton(
        login_buttons, "Tambah Akun Ely.by", command=_login_async, kind="primary"
    )
    login_btn_page.grid(row=0, column=0, padx=(0, 12), sticky="ew")
    login_btn_page.configure(height=52)
    logout_btn = RoundedButton(
        login_buttons, "Logout", command=_logout, kind="secondary"
    )
    logout_btn.grid(row=0, column=1, sticky="ew")
    logout_btn.configure(height=52)

    tk.Label(
        login_page,
        text="Akun dengan 2FA: gunakan format password:token pada kolom password.\n"
             "Sesi tersimpan aman (0600) di folder config dan diperbarui otomatis\n"
             "saat Play bila tokennya kedaluwarsa.",
        bg="#ffffff", fg=MUTED, font=(FONT, 11), anchor="w", justify="left",
    ).grid(row=10, column=0, padx=28, pady=(0, 10), sticky="ew")

    def refresh_accounts_list():
        for child in accounts_list.winfo_children():
            child.destroy()
        accounts = load_accounts()
        active = get_active_account()
        if not accounts:
            tk.Label(
                accounts_list,
                text="Belum ada akun Ely.by. Tambah akun di formulir bawah.",
                bg="#ffffff", fg=MUTED, font=(FONT, 12), anchor="w",
            ).pack(fill="x", pady=(2, 6))
            return
        for account in accounts:
            is_active = active is not None and account.get("uuid") == active.get("uuid")
            row = tk.Frame(
                accounts_list, bg=BLUE_LIGHT if is_active else "#ffffff",
                highlightthickness=1, highlightbackground=BORDER,
            )
            row.pack(fill="x", pady=(0, 6))
            canvas = tk.Canvas(
                row, width=36, height=36,
                bg=BLUE_LIGHT if is_active else "#ffffff", highlightthickness=0,
            )
            canvas.pack(side="left", padx=(10, 8), pady=6)
            draw_avatar(canvas, account.get("username", ""), account.get("uuid"), 36)
            texts = tk.Frame(row, bg=BLUE_LIGHT if is_active else "#ffffff")
            texts.pack(side="left", fill="x", expand=True, pady=6)
            tk.Label(
                texts, text=str(account.get("username", "?")), bg=texts["bg"],
                fg=NAVY, font=(FONT, 13, "bold"), anchor="w",
            ).pack(anchor="w", fill="x")
            tk.Label(
                texts, text=f"Ely.by • CxW X Thyo • {str(account.get('uuid', ''))[:8]}…",
                bg=texts["bg"], fg=MUTED, font=(FONT, 10), anchor="w",
            ).pack(anchor="w", fill="x")
            if is_active:
                tk.Label(
                    row, text="AKTIF", bg=BLUE, fg="white",
                    font=(FONT, 9, "bold"), padx=8, pady=2,
                ).pack(side="right", padx=(0, 10))
            else:
                use_btn = RoundedButton(
                    row, "Pakai",
                    command=lambda u=str(account["uuid"]): (set_active_account(u), refresh_login_labels()),
                    kind="secondary",
                )
                use_btn.pack(side="right", padx=(0, 10))
                use_btn.configure(width=72, height=34)
            out_btn = RoundedButton(
                row, "Logout",
                command=lambda u=str(account["uuid"]): (
                    remove_account(u), refresh_login_labels(),
                    log_append("Akun Ely.by dihapus dari launcher."),
                ),
                kind="secondary",
            )
            out_btn.pack(side="right", padx=(0, 6))
            out_btn.configure(width=78, height=34)

    # ---- Skins page (in the game page's sub-navbar) ------------------------
    # Shows the active Ely.by account's full skin as a 3D-style preview.
    # Changing the skin itself must happen on the Ely.by website; a
    # custom cape can be installed locally from a PNG (the game uses it
    # when the Ely.by profile has no cape of its own).
    tk.Label(
        skins_page, text="Skins", bg="#ffffff", fg=NAVY,
        font=(FONT, 28, "bold"), anchor="w",
    ).grid(row=0, column=0, padx=28, pady=(18, 2), sticky="ew")
    skins_status_label = tk.Label(
        skins_page, text="Login Ely.by dulu di Pengaturan → Akun Ely.by.",
        bg="#ffffff", fg=MUTED, font=(FONT, 12), anchor="w", wraplength=820,
    )
    skins_status_label.grid(row=1, column=0, padx=28, pady=(0, 6), sticky="ew")

    skins_canvas = tk.Canvas(skins_page, bg="#ffffff", highlightthickness=0, height=400)
    skins_canvas.grid(row=2, column=0, padx=28, sticky="ew")
    skins_page.rowconfigure(2, weight=1)

    skins_view_row = tk.Frame(skins_page, bg="#ffffff")
    skins_view_row.grid(row=3, column=0, padx=28, pady=(4, 8), sticky="ew")

    skins_hint_label = tk.Label(
        skins_page,
        text="Model 3D asli (classic/slim + layer jaket): drag kiri = putar, drag kanan = geser, scroll = zoom, klik dua kali = reset, Putar Otomatis, atau Simpan PNG 3D.",
        bg="#ffffff", fg=MUTED, font=(FONT, 10), anchor="w", wraplength=820,
    )
    skins_hint_label.grid(row=4, column=0, padx=28, pady=(0, 4), sticky="ew")

    skins_cape_label = tk.Label(
        skins_page, text="", bg="#ffffff", fg=BLUE_DARK,
        font=(FONT, 11), anchor="w", wraplength=820,
    )
    skins_cape_label.grid(row=5, column=0, padx=28, pady=(0, 6), sticky="ew")

    skins_btn_row = tk.Frame(skins_page, bg="#ffffff")
    skins_btn_row.grid(row=6, column=0, padx=28, pady=(0, 10), sticky="ew")
    for col in range(4):
        skins_btn_row.columnconfigure(col, weight=1)

    skins_state = {"view": "front", "uuid": None, "skin": None, "cape_web": None,
                   "fetching": None, "slim": False,
                   "yaw": -0.42, "pitch": 0.10, "pan": [0.0, 0.0], "zoom": 1.0,
                   "anim_on": False, "anim": "diam", "anim_t": 0.0, "anim_after": None,
                   "spin": False}
    SKINS_DEFAULT_VIEW = (-0.42, 0.10, (0.0, 0.0), 1.0)

    def _custom_cape_bytes():
        return load_custom_cape_png()

    def draw_skins_preview():
        skins_canvas.delete("all")
        w = max(skins_canvas.winfo_width(), 10)
        h = max(skins_canvas.winfo_height(), 10)
        account = load_session()
        if account is None and skins_state["skin"] is None:
            skins_canvas.create_text(
                w // 2, h // 2,
                text="Belum ada akun Ely.by — login dulu untuk melihat skin-mu.",
                fill=MUTED, font=(FONT, 13), anchor="center",
            )
            return
        effective_cape = skins_state["cape_web"] or _custom_cape_bytes()
        img = None
        if skins_state["skin"]:
            pose = (_animation_pose(skins_state["anim"], skins_state["anim_t"])
                    if skins_state["anim_on"] else None)
            try:
                img = render_skin_3d(
                    skins_state["skin"], effective_cape,
                    yaw=skins_state["yaw"], pitch=skins_state["pitch"],
                    pan=tuple(skins_state["pan"]), zoom=skins_state["zoom"],
                    pose=pose, width=w, height=h,
                    slim=bool(skins_state.get("slim")))
            except Exception:
                img = None
            if img is None:  # flat fallback if anything in 3D failed
                img = render_skin_preview(
                    skins_state["skin"], effective_cape,
                    back=skins_state["view"] == "back",
                    slim=bool(skins_state.get("slim")))
        if img is None:
            try:
                import PIL  # noqa: F401
            except Exception:
                text = "Preview 3D butuh Pillow (python3-pil) — skin Ely.by-mu tetap tampil di game."
            else:
                text = "Skin belum terambil dari Ely.by — cek koneksi, lalu buka tab Skins lagi."
            skins_canvas.create_text(
                w // 2, h // 2, text=text,
                fill=MUTED, font=(FONT, 13), anchor="center",
            )
            return
        try:
            buf = io.BytesIO()
            img.save(buf, "PNG")
            # No PIL.ImageTk needed (separate package on Debian/Ubuntu).
            photo = tk.PhotoImage(data=buf.getvalue())
            skins_canvas._skin_photo = photo
            skins_canvas.create_image(w // 2, h // 2, image=photo, anchor="center")
        except Exception:
            skins_canvas.create_text(
                w // 2, h // 2, text="Preview 3D tidak bisa digambar di layar ini.",
                fill=MUTED, font=(FONT, 13), anchor="center",
            )

    def _refresh_skins_cape_label():
        custom = load_settings().get("cape_name") or ""
        if skins_state["cape_web"]:
            text = "Cape: dari Ely.by (website). Custom cape lokal hanya dipakai bila profil Ely.by tidak punya cape."
        elif custom:
            text = f"Cape custom lokal: {custom} — dipakai di game bila profil Ely.by tidak punya cape."
        elif _custom_cape_bytes():
            text = "Cape custom lokal terpasang — dipakai di game bila profil Ely.by tidak punya cape."
        else:
            text = "Belum ada cape. Pasang custom cape dari file PNG, atau atur cape di website Ely.by."
        skins_cape_label.config(text=text)
        cape_remove_btn.set_enabled(bool(_custom_cape_bytes()))

    def refresh_skins():
        account = load_session()
        if account is None:
            skins_state.update({"uuid": None, "skin": None, "cape_web": None, "slim": False})
            skins_status_label.config(
                text="Login Ely.by dulu di Pengaturan → Akun Ely.by untuk melihat skin 3D-mu. "
                     "Custom cape tetap bisa dipasang untuk main offline.")
            _refresh_skins_cape_label()
            draw_skins_preview()
            return
        uuid = str(account["uuid"])
        model = "slim/Alex" if skins_state.get("slim") else "classic/Steve"
        skins_status_label.config(
            text=f"Skin {account.get('username', '?')} (Ely.by • model {model}) "
                 "— ganti skin harus dari website Ely.by.")
        _refresh_skins_cape_label()
        if skins_state["uuid"] == uuid and skins_state["skin"]:
            draw_skins_preview()
            return
        if skins_state["fetching"] == uuid:
            return
        skins_state["fetching"] = uuid

        def _fetch_skin(u=uuid):
            events.append(("skin", (u, fetch_ely_profile_textures(u))))

        threading.Thread(target=_fetch_skin, daemon=True).start()
        draw_skins_preview()

    _VIEW_YAWS = {"front": 0.0, "back": 3.14159, "left": -1.5708, "right": 1.5708}

    def _set_skins_view(view):
        skins_state["view"] = view
        skins_state["yaw"] = _VIEW_YAWS.get(view, 0.0)
        skins_state["pitch"] = 0.08
        view_front_btn.set_active(view == "front")
        view_back_btn.set_active(view == "back")
        view_left_btn.set_active(view == "left")
        view_right_btn.set_active(view == "right")
        draw_skins_preview()

    def _reset_skins_view():
        yaw, pitch, pan, zoom = SKINS_DEFAULT_VIEW
        skins_state["yaw"], skins_state["pitch"] = yaw, pitch
        skins_state["pan"] = [pan[0], pan[1]]
        skins_state["zoom"] = zoom
        skins_state["view"] = "front"
        view_front_btn.set_active(False)
        view_back_btn.set_active(False)
        view_left_btn.set_active(False)
        view_right_btn.set_active(False)
        draw_skins_preview()

    def _anim_tick():
        if not skins_state["anim_on"] and not skins_state.get("spin"):
            skins_state["anim_after"] = None
            return
        if skins_state["anim_on"]:
            skins_state["anim_t"] = (skins_state["anim_t"] + 0.05) % 3600
        if skins_state.get("spin"):
            skins_state["yaw"] = (skins_state["yaw"] + 0.045) % (2 * 3.141592653589793)
        draw_skins_preview()
        skins_state["anim_after"] = skins_page.after(50, _anim_tick)

    def _ensure_anim_loop():
        if skins_state["anim_after"] is None:
            skins_state["anim_after"] = skins_page.after(50, _anim_tick)

    def _set_spin(on):
        skins_state["spin"] = on
        spin_btn.set_text("⟳ Putar: Aktif" if on else "⟳ Putar Otomatis")
        spin_btn.set_active(on)
        if on:
            _ensure_anim_loop()
        draw_skins_preview()

    def _set_anim_on(on):
        skins_state["anim_on"] = on
        anim_toggle_btn.set_text("⏸ Gerakan: Aktif" if on else "▶ Gerakan")
        anim_toggle_btn.set_active(on)
        if on:
            _ensure_anim_loop()
        elif not skins_state.get("spin") and skins_state["anim_after"] is not None:
            try:
                skins_page.after_cancel(skins_state["anim_after"])
            except Exception:
                pass
            skins_state["anim_after"] = None
        draw_skins_preview()

    view_front_btn = RoundedButton(
        skins_view_row, "Depan", command=lambda: _set_skins_view("front"),
        kind="sidebar", align="center")
    view_front_btn.pack(side="left", padx=(0, 8))
    view_front_btn.configure(width=84, height=34)
    view_back_btn = RoundedButton(
        skins_view_row, "Belakang", command=lambda: _set_skins_view("back"),
        kind="sidebar", align="center")
    view_back_btn.pack(side="left", padx=(0, 8))
    view_back_btn.configure(width=96, height=34)
    view_left_btn = RoundedButton(
        skins_view_row, "Kiri", command=lambda: _set_skins_view("left"),
        kind="sidebar", align="center")
    view_left_btn.pack(side="left", padx=(0, 8))
    view_left_btn.configure(width=72, height=34)
    view_right_btn = RoundedButton(
        skins_view_row, "Kanan", command=lambda: _set_skins_view("right"),
        kind="sidebar", align="center")
    view_right_btn.pack(side="left", padx=(0, 8))
    view_right_btn.configure(width=72, height=34)

    anim_var = tk.StringVar(value=SKIN_ANIMATIONS["diam"])
    anim_labels = {label: key for key, label in SKIN_ANIMATIONS.items()}

    def _on_anim_picked(*_args):
        skins_state["anim"] = anim_labels.get(anim_var.get(), "diam")
        if skins_state["anim_on"]:
            draw_skins_preview()

    anim_menu = tk.OptionMenu(
        skins_view_row, anim_var, *SKIN_ANIMATIONS.values(), command=_on_anim_picked)
    anim_menu.configure(font=(FONT, 11), width=13)
    anim_menu.pack(side="left", padx=(0, 8))
    anim_toggle_btn = RoundedButton(
        skins_view_row, "▶ Gerakan",
        command=lambda: _set_anim_on(not skins_state["anim_on"]),
        kind="sidebar", align="center")
    anim_toggle_btn.pack(side="left", padx=(0, 8))
    anim_toggle_btn.configure(width=118, height=34)
    spin_btn = RoundedButton(
        skins_view_row, "⟳ Putar Otomatis",
        command=lambda: _set_spin(not skins_state.get("spin")),
        kind="sidebar", align="center")
    spin_btn.pack(side="left")
    spin_btn.configure(width=150, height=34)

    # Mouse orbit controls on the 3D canvas: left-drag rotates,
    # right/middle-drag pans, wheel zooms, double-click resets.
    skins_drag = {"mode": None, "x": 0, "y": 0}

    def _skins_press(event):
        skins_drag["mode"] = "pan" if event.num in (2, 3) else "rot"
        skins_drag["x"], skins_drag["y"] = event.x, event.y

    def _skins_motion(event):
        dx, dy = event.x - skins_drag["x"], event.y - skins_drag["y"]
        skins_drag["x"], skins_drag["y"] = event.x, event.y
        if skins_drag["mode"] == "pan":
            skins_state["pan"][0] += dx
            skins_state["pan"][1] += dy
        elif skins_drag["mode"] == "rot":
            skins_state["yaw"] += dx * 0.01
            skins_state["pitch"] = max(-1.45, min(1.45, skins_state["pitch"] + dy * 0.01))
            view_front_btn.set_active(False)
            view_back_btn.set_active(False)
            view_left_btn.set_active(False)
            view_right_btn.set_active(False)
        else:
            return
        draw_skins_preview()

    def _skins_wheel(event):
        step = 0.1 if event.num == 4 or getattr(event, "delta", 0) > 0 else -0.1
        skins_state["zoom"] = max(0.5, min(2.5, skins_state["zoom"] + step))
        draw_skins_preview()

    skins_canvas.bind("<ButtonPress-1>", _skins_press)
    skins_canvas.bind("<B1-Motion>", _skins_motion)
    skins_canvas.bind("<ButtonPress-3>", _skins_press)
    skins_canvas.bind("<B3-Motion>", _skins_motion)
    skins_canvas.bind("<ButtonPress-2>", _skins_press)
    skins_canvas.bind("<B2-Motion>", _skins_motion)
    skins_canvas.bind("<Double-Button-1>", lambda _e: _reset_skins_view())
    skins_canvas.bind("<MouseWheel>", _skins_wheel)
    skins_canvas.bind("<Button-4>", _skins_wheel)
    skins_canvas.bind("<Button-5>", _skins_wheel)

    def _open_ely_web():
        import webbrowser

        webbrowser.open("https://ely.by")

    def _pick_custom_cape():
        picked = filedialog.askopenfilename(
            parent=root, title="Pilih file custom cape (PNG)",
            filetypes=[("Gambar cape", "*.png *.jpg *.jpeg"), ("Semua file", "*.*")],
        )
        if not picked:
            return
        src = Path(picked)
        try:
            from PIL import Image

            img = Image.open(src)
            img.verify()
            img = Image.open(src).convert("RGBA")
        except Exception as exc:
            messagebox.showerror(
                APP_NAME, f"File itu bukan gambar yang valid:\n{src}\n\n{exc}", parent=root)
            return
        dest = custom_cape_path()
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest, "PNG")
        save_settings({"cape_file": str(dest), "cape_name": src.name})
        _refresh_skins_cape_label()
        draw_skins_preview()
        log_append(f"Custom cape terpasang dari {src.name} (tersimpan di {dest}).")

    def _remove_custom_cape():
        try:
            custom_cape_path().unlink(missing_ok=True)
        except OSError:
            pass
        save_settings({"cape_file": "", "cape_name": ""})
        _refresh_skins_cape_label()
        draw_skins_preview()
        log_append("Custom cape lokal dihapus.")

    def _export_skin_png():
        if not skins_state.get("skin"):
            messagebox.showinfo(
                LAUNCHER_NAME,
                "Skin belum terambil dari Ely.by — login dulu / cek koneksi, lalu coba lagi.",
                parent=root,
            )
            return
        picked = filedialog.asksaveasfilename(
            parent=root, title="Simpan preview skin 3D (PNG)",
            defaultextension=".png",
            initialfile="skin-3d.png",
            filetypes=[("Gambar PNG", "*.png")],
        )
        if not picked:
            return
        pose = (_animation_pose(skins_state["anim"], skins_state["anim_t"])
                if skins_state["anim_on"] else None)
        img = render_skin_3d(
            skins_state["skin"], skins_state["cape_web"] or _custom_cape_bytes(),
            yaw=skins_state["yaw"], pitch=skins_state["pitch"],
            pan=tuple(skins_state["pan"]), zoom=skins_state["zoom"],
            pose=pose, width=1120, height=800,
            slim=bool(skins_state.get("slim")))
        if img is None:
            messagebox.showerror(
                APP_NAME, "Preview 3D tidak bisa digambar (butuh Pillow).", parent=root)
            return
        img.save(picked, "PNG")
        log_append(f"Preview skin 3D disimpan: {picked}")

    skins_web_btn = RoundedButton(
        skins_btn_row, "Buka Ely.by (ganti skin)",
        command=_open_ely_web, kind="secondary")
    skins_web_btn.grid(row=0, column=0, padx=(0, 10), sticky="ew")
    skins_web_btn.configure(height=44)
    cape_pick_btn = RoundedButton(
        skins_btn_row, "Pasang Custom Cape…",
        command=_pick_custom_cape, kind="primary")
    cape_pick_btn.grid(row=0, column=1, padx=(0, 10), sticky="ew")
    cape_pick_btn.configure(height=44)
    cape_remove_btn = RoundedButton(
        skins_btn_row, "Hapus Cape",
        command=_remove_custom_cape, kind="secondary")
    cape_remove_btn.grid(row=0, column=2, padx=(0, 10), sticky="ew")
    cape_remove_btn.configure(height=44)
    skin_export_btn = RoundedButton(
        skins_btn_row, "Simpan PNG 3D…",
        command=_export_skin_png, kind="secondary")
    skin_export_btn.grid(row=0, column=3, sticky="ew")
    skin_export_btn.configure(height=44)
    skins_canvas.bind("<Configure>", lambda _e: draw_skins_preview())

    def refresh_login_labels():
        account = load_session()
        refresh_accounts_list()
        if account:
            login_status.config(text=f"Masuk sebagai {account['username']} (Ely.by • CxW X Thyo)")
            profile_name_label.config(text=str(account["username"]))
            profile_status_label.config(text="Ely.by • CxW X Thyo")
            logout_btn.set_enabled(True)
            card_logout_btn.set_enabled(True)
            login_btn_page.set_enabled(True)
            login_btn_page.set_text("Tambah Akun Ely.by")
            account_uuid = str(account["uuid"])
            if avatar_state["uuid"] != account_uuid:
                avatar_state["uuid"] = account_uuid
                draw_avatar(profile_avatar, account["username"], account_uuid, 44)
                if account_uuid not in avatar_png_cache:
                    def _fetch_avatar(uuid=account_uuid):
                        events.append(("avatar", (uuid, fetch_ely_skin_png(uuid))))

                    threading.Thread(target=_fetch_avatar, daemon=True).start()
        else:
            login_status.config(text="Belum login Ely.by")
            profile_name_label.config(text="Belum login")
            profile_status_label.config(text="Klik untuk login Ely.by")
            logout_btn.set_enabled(False)
            card_logout_btn.set_enabled(False)
            login_btn_page.set_enabled(True)
            login_btn_page.set_text("Tambah Akun Ely.by")
            if avatar_state["uuid"] is not None:
                avatar_state["uuid"] = None
                draw_avatar(profile_avatar, "", None, 44)
        refresh_skins()

    refresh_login_labels()

    def drain_events():
        while events:
            kind, payload = events.pop(0)
            if kind == "log":
                log_append(payload)
            elif kind == "progress":
                if payload is not None and overlay.winfo_ismapped():
                    overlay_bar.stop()
                    overlay_bar.config(
                        mode="determinate", maximum=100, value=float(payload) * 100
                    )
                    overlay_pct.config(text=f"{float(payload) * 100:.0f}%")
            elif kind == "done":
                set_busy(False)
                payload()
            elif kind == "started":
                state["proc"] = payload
                set_busy(False)
                log_append("Game berjalan — launcher tetap terbuka.")
            elif kind == "error":
                set_busy(False)
                log_append(payload)
                messagebox.showerror(APP_NAME, payload, parent=root)
            elif kind == "update_ok":
                check_btn.set_enabled(True)
                check_btn.set_text("↻  Cek Pembaruan Sekarang")
                update_state["url"] = payload.get("release_url") or ""
                release_btn.set_enabled(bool(update_state["url"]))
                if payload.get("update_available"):
                    update_result.config(
                        text=(
                            f"Update tersedia: v{payload['latest_version']} "
                            f"({payload.get('release_name', payload['tag'])})\n"
                            f"Versi kamu: v{payload['current_version']}  •  "
                            f"Terbit: {payload.get('published_at') or '-'}\n"
                            "Unduh versi terbaru dari halaman rilis."
                        )
                    )
                else:
                    update_result.config(
                        text=(
                            f"Sudah versi terbaru (v{payload['current_version']}).\n"
                            f"Rilis terakhir: {payload['tag']} — "
                            f"{payload.get('release_name', payload['tag'])}"
                        )
                    )
                log_append(
                    f"Cek update: versi terbaru {payload['tag']} "
                    f"(update tersedia: {bool(payload.get('update_available'))})."
                )
            elif kind == "update_err":
                check_btn.set_enabled(True)
                check_btn.set_text("↻  Cek Pembaruan Sekarang")
                release_btn.set_enabled(False)
                update_result.config(text=payload)
                log_append(payload)
            elif kind == "login_ok":
                refresh_login_labels()
                log_append(f"Login Ely.by berhasil sebagai {payload.get('username', '?')}.")
                messagebox.showinfo(
                    LAUNCHER_NAME,
                    f"Masuk sebagai {payload.get('username', '?')} (Ely.by CxW X Thyo).",
                    parent=root,
                )
            elif kind == "login_err":
                refresh_login_labels()
                log_append(payload)
                messagebox.showerror(APP_NAME, payload, parent=root)
            elif kind == "skin":
                skin_uuid, textures = payload
                skins_state["fetching"] = None
                active_now = load_session()
                if active_now and str(active_now.get("uuid")) == skin_uuid:
                    skins_state["uuid"] = skin_uuid
                    skins_state["skin"] = textures.get("skin")
                    skins_state["cape_web"] = textures.get("cape")
                    skins_state["slim"] = bool(textures.get("slim"))
                    if textures.get("skin"):
                        avatar_png_cache[skin_uuid] = textures["skin"]
                        draw_avatar(profile_avatar, str(active_now.get("username", "")),
                                    skin_uuid, 44)
                    else:
                        skins_status_label.config(
                            text="Skin tidak terambil dari Ely.by — periksa koneksi internet, "
                                 "lalu buka tab Skins lagi.")
                    _refresh_skins_cape_label()
                    draw_skins_preview()
            elif kind == "avatar":
                avatar_uuid, skin_png = payload
                avatar_png_cache[avatar_uuid] = skin_png
                active_now = load_session()
                if active_now and str(active_now.get("uuid")) == avatar_uuid:
                    draw_avatar(
                        profile_avatar, active_now.get("username", ""), avatar_uuid, 44
                    )
                refresh_accounts_list()
        proc = state["proc"]
        if proc is not None and proc.poll() is not None:
            code = proc.returncode
            state["proc"] = None
            refresh_main_button()
            log_append(f"Game berhenti (exit code {code}).")
            if code not in (0, None):
                messagebox.showwarning(
                    APP_NAME, f"Game berhenti dengan exit code {code}.\nLihat log di atas.",
                    parent=root,
                )
        root.after(120, drain_events)

    show_page(os.environ.get(ENV_START_PAGE, "game"))
    refresh_main_button()
    log_append(f"{LAUNCHER_NAME} v{VERSION} — {status_text(layout)}")
    root.after(120, drain_events)

    if splash is not None and splash_bar is not None:
        splash_steps = ("Memuat logo…", "Memeriksa instalasi…", "Memuat banner…", "Siap")

        def _splash_tick(value):
            nonlocal splash
            if splash is None or not splash.winfo_exists():
                root.deiconify()
                return
            splash_bar.config(value=value)
            if splash_status is not None:
                idx = min(int(value * len(splash_steps) / 100), len(splash_steps) - 1)
                splash_status.config(text=splash_steps[idx])
            if value >= 100:
                splash.destroy()
                splash = None
                root.deiconify()
                return
            root.after(max(30, splash_ms // 20), _splash_tick, value + 5)

        root.after(40, _splash_tick, 0)
    else:
        root.deiconify()
    root.mainloop()
    return 0


def _headless_install(layout: Layout) -> int:
    try:
        install_all(layout, log=print, progress=lambda f: None)
    except Exception as exc:
        message = str(exc)
        if _is_no_space_error(exc) and "ruang disk" not in message.lower():
            message += "\n\n" + _no_space_message(layout.home)
        print(f"Install gagal:\n{message}", file=sys.stderr)
        return 1
    print(json.dumps(status_dict(layout), ensure_ascii=False))
    return 0


def _headless_play(layout: Layout, extra_args) -> int:
    try:
        proc, _cmd = play_game(
            layout, extra_args=extra_args, log=print, wait=True, account=load_session()
        )
    except Exception as exc:
        print(f"Play gagal:\n{exc}", file=sys.stderr)
        return 1
    return int(proc.returncode or 0)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cxw-x-thyo-launcher", description=f"{LAUNCHER_NAME} v{VERSION}")
    parser.add_argument("--home", help=f"folder instalasi (default: {ENV_HOME} / XDG)")
    parser.add_argument("--version", action="store_true", help="print version and exit")
    parser.add_argument("--check", action="store_true", help="print install state JSON and exit")
    parser.add_argument("--install", action="store_true", help="install without a window")
    parser.add_argument("--play", action="store_true", help="play without a window")
    parser.add_argument(
        "--print-launch-command", action="store_true",
        help="print the Play command JSON without running the game",
    )
    parser.add_argument(
        "--check-update", action="store_true",
        help="print the latest GitHub release info as JSON and exit",
    )
    parser.add_argument("--login-ely", action="store_true", help="log in to Ely.by (password prompted, hidden)")
    parser.add_argument("--username", help="Ely.by username for --login-ely")
    parser.add_argument("--logout", action="store_true", help="forget the Ely.by session and exit")
    parser.add_argument("--whoami", action="store_true", help="print Ely.by login status JSON (no token) and exit")
    parser.add_argument("--game-bin", help=f"same as {ENV_GAME_BIN}")
    parser.add_argument("--prepare-bin", help=f"same as {ENV_PREPARE_BIN}")
    parser.add_argument("--resources", help=f"same as {ENV_RESOURCES}")
    parser.add_argument("game_args", nargs=argparse.REMAINDER, help="args after -- go to the game")
    args = parser.parse_args(argv)

    if args.game_bin:
        os.environ[ENV_GAME_BIN] = args.game_bin
    if args.prepare_bin:
        os.environ[ENV_PREPARE_BIN] = args.prepare_bin
    if args.resources:
        os.environ[ENV_RESOURCES] = args.resources
    if args.home:
        os.environ[ENV_HOME] = args.home

    if args.version:
        print(f"{LAUNCHER_NAME} {VERSION}")
        return 0

    extra = list(args.game_args)
    if extra and extra[0] == "--":
        extra = extra[1:]

    layout = Layout(resolve_install_home())

    if args.check_update:
        try:
            info = check_update()
        except Exception as exc:
            print(f"Cek update gagal:\n{exc}", file=sys.stderr)
            return 1
        print(json.dumps(info, ensure_ascii=False))
        return 0
    if args.whoami:
        account = load_session()
        print(json.dumps({
            "logged_in": account is not None,
            "provider": "elyby" if account else None,
            "username": (account or {}).get("username"),
            "uuid": (account or {}).get("uuid"),
            "brand": APP_NAME,
            "launcher": LAUNCHER_NAME,
        }, ensure_ascii=False))
        return 0
    if args.logout:
        clear_session()
        print("Sesi Ely.by dihapus. Kamu sudah logout.")
        return 0
    if args.login_ely:
        username = args.username or input("Username Ely.by: ")
        password = getpass.getpass("Password Ely.by: ")
        try:
            account = ely_login(username, password)
            save_session(account)
        except Exception as exc:
            print(f"Login Ely.by gagal:\n{exc}", file=sys.stderr)
            return 1
        print(json.dumps({
            "logged_in": True,
            "provider": "elyby",
            "username": account["username"],
            "uuid": account["uuid"],
            "brand": APP_NAME,
            "launcher": LAUNCHER_NAME,
        }, ensure_ascii=False))
        return 0
    if args.check:
        print(json.dumps(status_dict(layout), ensure_ascii=False))
        return 0
    if args.install:
        return _headless_install(layout)
    if args.print_launch_command:
        resources = find_resources(layout)
        if not layout.is_installed():
            print("Game belum terinstall.", file=sys.stderr)
            return 1
        if resources is None:
            print("Resources belum siap (akan disiapkan saat Play).", file=sys.stderr)
            return 1
        session_file = (
            layout.home / "session-handoff.json" if load_session() is not None else None
        )
        print(json.dumps(build_launch_command(layout, resources, extra, session_file=session_file)))
        return 0
    if args.play:
        return _headless_play(layout, extra)

    try:
        return run_gui(layout, extra_args=extra)
    except Exception as exc:  # no display, no tkinter, ...
        print(
            f"{LAUNCHER_NAME} tidak bisa membuka jendela: {exc}\n"
            "Di Linux pastikan python3-tk terinstall (sudo apt install python3-tk python3-pil) "
            "dan DISPLAY tersedia.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
