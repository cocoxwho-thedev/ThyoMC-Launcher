#!/usr/bin/env python3
"""ThyoMC Launcher — CxW X Thyo: Minecraft: Rust Edition (Linux, Python).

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
4. a download from ``CXW_X_THYO_GAME_URL`` (a ``{arch}``/``{deb_arch}``/
   ``{version}`` template pointing at one of the release archives);
5. ``cargo build`` from a source checkout, when cargo is available.

Play passes the prepared resources the game needs. Those resources are
built by the game's own prepare tool from the player's own Minecraft
Java Edition 26.3 install, so nothing of Mojang's ships in the package.
When no prepared resources are found yet, Play runs the prepare tool
first (with its JSON progress) and shows its instructions if the
player's Minecraft/Java is missing.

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
import getpass
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

APP_NAME = "CxW X Thyo"
LAUNCHER_NAME = "ThyoMC Launcher"
GAME_TITLE = "Minecraft: Rust Edition"
VERSION = "1.0.0"
# The launcher's GitHub home: Cek Update reads its latest release. The
# game itself is CxW X Thyo underneath ThyoMC Launcher's name.
DEFAULT_UPDATE_REPO = "cocoxwho-thedev/ThyoMC-Launcher"
DEFAULT_INSTALL_DIRNAME = "com.cocoxwho.thyomc"

# Internal file names of the compiled game. The player-facing brand of
# this launcher is CxW X Thyo; the binaries keep the names the game
# workspace builds them under, and an install additionally links a
# ``cxw-x-thyo`` name next to them.
GAME_BIN_NAME = "cxw-rust-system"
PREPARE_BIN_NAME = "cxw-rust-prepare"
DISPLAY_GAME_NAME = "cxw-x-thyo"
RESOURCES_MANIFEST = "cxw-rust-resources.json"
STATE_FILE = "state.json"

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
    """Where Pengaturan choices live (overridable for tests)."""
    override = os.environ.get(ENV_CONFIG)
    if override:
        return Path(override).expanduser()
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


def fetch_ely_skin_png(account_uuid: str, transport_get=None) -> bytes | None:
    """The account's skin texture PNG from Ely.by, or None when unavailable.

    Mirrors how the game resolves an Ely profile: session profile ->
    textures property -> SKIN url -> texture bytes. The GUI crops the
    face (8,8)-(16,16) out of this for the profile avatar.
    """
    get = transport_get or _get_default
    undashed = str(account_uuid).replace("-", "")
    status, body = get(f"https://authserver.ely.by/session/profile/{undashed}?unsigned=true")
    if status != 200 or not body:
        return None
    try:
        profile = json.loads(body.decode("utf-8", "replace"))
        import base64

        value = ""
        for prop in profile.get("properties") or []:
            if prop.get("name") == "textures":
                value = str(prop.get("value") or "")
                break
        textures = json.loads(base64.b64decode(value).decode("utf-8", "replace")) if value else {}
        skin_url = str((((textures.get("textures") or {}).get("SKIN") or {}).get("url") or ""))
        skin_hash = skin_url.rstrip("/").rsplit("/", 1)[-1]
    except Exception:
        return None
    if not skin_hash:
        return None
    status, png = get(f"https://textures.ely.by/textures/{skin_hash}")
    return png if status == 200 and png else None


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

    def is_installed(self) -> bool:
        return _is_executable(self.game_binary)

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
    """The checkout root holding crates/cxw-rust-game, walking up."""
    start = (start or launcher_dir()).resolve()
    for folder in (start, *start.parents):
        if (folder / "crates" / "cxw-rust-game" / "Cargo.toml").is_file() and (
            folder / "Cargo.toml"
        ).is_file():
            return folder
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


def _bundled_candidates(base: Path) -> list[Path]:
    return [
        base / "game" / GAME_BIN_NAME,
        base / "bin" / GAME_BIN_NAME,
        base / "games" / GAME_BIN_NAME,
        base / GAME_BIN_NAME,
    ]


def _sibling(path: Path, src: Path) -> Path | None:
    cand = src.parent / path.name
    return cand if cand.is_file() else None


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
        raise RuntimeError(f"Arsip unduhan tidak berisi {GAME_BIN_NAME}: {url}")
    game = games[0]
    return GameSource(
        game=game,
        prepare=_sibling(game, Path(PREPARE_BIN_NAME)),
        lock_file=next((p for p in extract.rglob("research-lock.json") if p.is_file()), None),
        description=f"unduhan {url}",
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
        "cxw-rust-game",
        "--bin",
        GAME_BIN_NAME,
        "-p",
        "cxw-rust-prepare",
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
    if proc.wait() != 0:
        raise RuntimeError(
            "cargo build gagal:\n" + "\n".join(tail[-15:])
        )
    game = repo / "target" / "release" / GAME_BIN_NAME
    if not game.is_file():
        raise RuntimeError(f"Build selesai tetapi {GAME_BIN_NAME} tidak ditemukan di target/release")
    return GameSource(
        game=game,
        prepare=_sibling(game, Path(PREPARE_BIN_NAME)),
        lock_file=find_lock_file(repo),
        description="build dari source checkout",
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
        prepare = Path(env_prepare).expanduser() if env_prepare else _sibling(game, Path(PREPARE_BIN_NAME))
        return GameSource(game, prepare, find_lock_file(start), f"{ENV_GAME_BIN}")

    for base in (start, *start.parents[:1]):
        for cand in _bundled_candidates(base):
            if cand.is_file():
                return GameSource(
                    cand,
                    _sibling(cand, Path(PREPARE_BIN_NAME)),
                    find_lock_file(cand.parent),
                    f"bundel di {cand.parent}",
                )

    repo = find_source_repo(start)
    if repo is not None:
        for profile in ("release", "fast"):
            game = repo / "target" / profile / GAME_BIN_NAME
            if game.is_file():
                return GameSource(
                    game,
                    _sibling(game, Path(PREPARE_BIN_NAME)),
                    find_lock_file(repo),
                    f"build lokal {profile} di checkout",
                )

    errors: list[str] = []
    url = os.environ.get(ENV_GAME_URL)
    if allow_download and url:
        try:
            return _download_source(url, log)
        except Exception as exc:  # keep trying the next source
            errors.append(str(exc))

    if allow_build and repo is not None:
        try:
            return _cargo_build_source(repo, log)
        except Exception as exc:
            errors.append(str(exc))

    release_arch, deb_arch = machine_arches()
    hint = (
        f"Binary game {GAME_BIN_NAME} ({deb_arch}) tidak ditemukan.\n"
        "Pasang salah satu:\n"
        "• pakai paket portable/.deb yang sudah berisi binary game, atau\n"
        f"• taruh binary di samping launcher (game/{GAME_BIN_NAME}), atau\n"
        f"• set {ENV_GAME_BIN}=/path/{GAME_BIN_NAME}, atau\n"
        f"• set {ENV_GAME_URL} ke URL arsip rilis (arch {release_arch}), atau\n"
        "• jalankan launcher dari source checkout (akan di-build dengan cargo)."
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

    # Rebranded entry point next to the binary the workspace builds.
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
        local = base / ".local" / "cxw-rust-system"
        if local.is_dir():
            candidates.extend(sorted(p for p in local.glob("*") if p.is_dir()))
    for cand in candidates:
        if (cand / RESOURCES_MANIFEST).is_file():
            return cand
    return None


PREPARE_HELP = (
    "Resources game belum siap.\n\n"
    "Game ini menyiapkan asset-nya dari Minecraft Java Edition 26.3 "
    "milikmu sendiri (paket ini tidak membawa file Mojang).\n"
    "1) Mainkan Minecraft Java Edition 26.3 sekali dari launcher resmi.\n"
    "2) Pastikan Java 25 terinstall.\n"
    "3) Tekan Play lagi — launcher akan menyiapkan resources otomatis."
)


def ensure_resources(layout: Layout, log=_noop, progress=_noop, start: Path | None = None) -> Path:
    """Return prepared resources, running the prepare tool first if needed."""
    found = find_resources(layout, start)
    if found is not None:
        return found
    prepare = layout.prepare_binary
    if not _is_executable(prepare):
        raise RuntimeError(PREPARE_HELP)
    layout.resources.mkdir(parents=True, exist_ok=True)
    log("Menyiapkan resources game dari Minecraft Java Edition 26.3 milikmu…")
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
                progress(float(payload["fraction"]) * 0.95)
            except (TypeError, ValueError):
                pass
        elif "error" in payload:
            errors.append(str(payload["error"]))
    if proc.wait() != 0 or not (layout.resources / RESOURCES_MANIFEST).is_file():
        detail = "\n".join(errors[-3:]) if errors else "prepare tool berhenti tanpa pesan error."
        raise RuntimeError(f"{PREPARE_HELP}\n\nDetail: {detail}")
    progress(1.0)
    log(f"Resources siap: {layout.resources}")
    return layout.resources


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
    proc = subprocess.Popen(cmd, cwd=layout.instance)
    progress(1.0)
    if wait:
        return proc, cmd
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
    if layout.is_installed():
        return f"Terinstall • {GAME_TITLE} v{VERSION} • siap dimainkan"
    return "Belum terinstall — tekan Install untuk memasang game"


def status_dict(layout: Layout) -> dict:
    return {
        "app": LAUNCHER_NAME,
        "brand": APP_NAME,
        "version": VERSION,
        "update_repo": resolve_update_repo(),
        "game": GAME_TITLE,
        "installed": layout.is_installed(),
        "button": "Play" if layout.is_installed() else "Install",
        "home": str(layout.home),
        "binary": str(layout.game_binary) if layout.game_binary.is_file() else None,
        "resources": str(r) if (r := find_resources(layout)) else None,
        "elyby_logged_in": load_session() is not None,
        "elyby_username": (load_session() or {}).get("username"),
    }


# --------------------------------------------------------------------------
# GUI (Tkinter). Imported lazily so the core above works headless.


def run_gui(layout: Layout, extra_args=()) -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    NAVY = "#0b3d66"
    BLUE = "#1289dc"
    BLUE_DARK = "#0b6fc4"
    BLUE_LIGHT = "#e8f3fb"
    SIDEBAR_BG = "#eef6fd"
    FONT = "DejaVu Sans"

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
                    fill = "#8fb8d8"
                self.create_polygon(pts, smooth=True, fill=fill, outline="")
                # lighter top whose rounded corners sit inside the body
                top = rounded_points(3, 3, w - 4, h // 2 + 6, max(r - 3, 4))
                self.create_polygon(top, smooth=True, fill="#2ea3ee" if self._enabled else "#a9c8df", outline="")
                fg = "white"
            elif self._kind == "sidebar":
                if self._active:
                    fill = BLUE
                    fg = "white"
                else:
                    fill = "#dceefb" if not self._hover else "#cfe7fa"
                    fg = NAVY
                self.create_polygon(pts, smooth=True, fill=fill, outline="")
                if not self._active:
                    self.create_polygon(pts, smooth=True, fill="", outline="#bfd9ee", width=1)
            else:  # secondary, white pill
                fill = "#f4f9fd" if not self._hover else "#e6f1fa"
                if not self._enabled:
                    fill = "#eef3f8"
                self.create_polygon(pts, smooth=True, fill=fill, outline="#bfd9ee", width=2)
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
                splash, text=APP_NAME, bg="#ffffff", fg="#1289dc",
                font=(FONT, 34, "bold"),
            ).pack(expand=True, pady=(110, 2))
            tk.Label(
                splash, text="By CoCo X Who?", bg="#ffffff", fg="#5b7d99",
                font=(FONT, 15),
            ).pack(pady=(0, 26))
            splash_bar = ttk.Progressbar(
                splash, mode="determinate", maximum=100, value=0, length=320
            )
            splash_bar.pack(pady=(0, 8))
            splash_status = tk.Label(
                splash, text="Memuat…", bg="#ffffff", fg="#7fa3c0",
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
                from PIL import Image, ImageTk

                skin = Image.open(io.BytesIO(png)).convert("RGBA")
                face = skin.crop((8, 8, 16, 16)).resize((size, size), Image.NEAREST)
                photo = ImageTk.PhotoImage(face)
                canvas._photo = photo
                canvas.create_image(size // 2, size // 2, image=photo, anchor="center")
                return
            except Exception:
                pass
        canvas.create_oval(2, 2, size - 2, size - 2, fill="#1289dc", outline="")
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
        sidebar, bg="#ffffff", highlightthickness=1, highlightbackground="#bfd9ee"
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
        profile_texts, text="Klik untuk login Ely.by", bg="#ffffff", fg="#7fa3c0",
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

    logo_canvas = tk.Canvas(sidebar, bg=SIDEBAR_BG, highlightthickness=0, height=158)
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
            from PIL import Image, ImageDraw, ImageTk

            img = Image.open(path).convert("RGBA")
            img.thumbnail((148, 148))
            mask = Image.new("L", img.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                [0, 0, img.size[0] - 1, img.size[1] - 1], radius=22, fill=255
            )
            img.putalpha(mask)
            photo = ImageTk.PhotoImage(img)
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
        sidebar, text="Launcher", bg=SIDEBAR_BG, fg="#5b7d99",
        font=(FONT, 14),
    ).grid(row=3, column=0, pady=(0, 2))
    tk.Label(
        sidebar, text=f"v{VERSION}", bg=SIDEBAR_BG, fg="#7fa3c0",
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

    game_btn = _sidebar_button(6, "game", f"▸  {GAME_TITLE}", "game")
    settings_btn = _sidebar_button(7, "settings", "⚙  Pengaturan", "settings")
    update_btn = _sidebar_button(8, "update", "↻  Cek Update", "update")
    login_btn = _sidebar_button(9, "login", "Akun Ely.by", "login")

    sidebar_bottom = tk.Frame(sidebar, bg=SIDEBAR_BG)
    sidebar_bottom.grid(row=10, column=0, padx=26, pady=(0, 22), sticky="sw")
    tk.Label(
        sidebar_bottom, text=APP_NAME, bg=SIDEBAR_BG, fg=NAVY,
        font=(FONT, 16, "bold"), anchor="w",
    ).pack(anchor="w")
    tk.Label(
        sidebar_bottom, text=f"{GAME_TITLE} v{VERSION}\nby CoCo X Who?", bg=SIDEBAR_BG,
        fg="#5b7d99", font=(FONT, 11), anchor="w", justify="left",
    ).pack(anchor="w", pady=(2, 0))
    login_side_label = tk.Label(
        sidebar_bottom, text="Ely.by: belum login", bg=SIDEBAR_BG,
        fg="#3d7cae", font=(FONT, 11, "bold"), anchor="w",
    )
    login_side_label.pack(anchor="w", pady=(6, 0))
    sidebar.rowconfigure(10, weight=1)

    # ---- main pages (game / settings / update share one cell) ----------
    main = tk.Frame(root, bg="#ffffff")
    main.grid(row=0, column=1, sticky="nsew")
    main.columnconfigure(0, weight=1)
    main.rowconfigure(0, weight=1)

    game_page = tk.Frame(main, bg="#ffffff")
    settings_page = tk.Frame(main, bg="#ffffff")
    update_page = tk.Frame(main, bg="#ffffff")
    login_page = tk.Frame(main, bg="#ffffff")
    for page in (game_page, settings_page, update_page, login_page):
        page.grid(row=0, column=0, sticky="nsew")
        page.columnconfigure(0, weight=1)
    pages = {
        "game": game_page,
        "settings": settings_page,
        "update": update_page,
        "login": login_page,
    }

    def show_page(name):
        page = pages.get(name, game_page)
        page.tkraise()
        for key, btn in side_btns.items():
            btn.set_active(key == name)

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
            from PIL import Image, ImageDraw, ImageTk

            # The banner source is 1920x1080 (16:9) and the canvas keeps
            # that ratio (see on_banner_resize), so show it full-frame.
            img = Image.open(path).convert("RGB")
            img = img.resize((w, h), Image.LANCZOS).convert("RGBA")
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=22, fill=255)
            img.putalpha(mask)
            photo = ImageTk.PhotoImage(img)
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
                bphoto = ImageTk.PhotoImage(badge)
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
        fg="#3d7cae", font=(FONT, 14), anchor="w",
    ).grid(row=2, column=0, padx=28, pady=(2, 10), sticky="ew")

    status_label = tk.Label(
        game_page, text=status_text(layout), bg="#ffffff", fg="#5b7d99",
        font=(FONT, 12), anchor="w",
    )
    status_label.grid(row=3, column=0, padx=28, pady=(0, 10), sticky="ew")

    buttons = tk.Frame(game_page, bg="#ffffff")
    buttons.grid(row=4, column=0, padx=28, pady=(0, 12), sticky="ew")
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
            if load_session() is None and os.environ.get(ENV_OFFLINE) != "1":
                choice = ask_login_first()
                if choice == "login":
                    show_page("login")
                    return
                if choice == "cancel":
                    return
            _play_async()
        else:
            _install_async()

    def _install_async():
        set_busy(True, "Menginstall…")
        status_label.config(text="Sedang menginstall game…")

        def work():
            try:
                source = locate_game_source(log=log)
                install_game(layout, source, log=log, progress=progress)
                events.append(("done", lambda: log_append("Siap — sekarang tekan Play.")))
            except Exception as exc:
                events.append(("error", f"Install gagal.\n\n{exc}"))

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
        game_page, bg="#f7fbfe", highlightthickness=1, highlightbackground="#bfd9ee"
    )
    overlay_title = tk.Label(
        overlay, text="Memproses…", bg="#f7fbfe", fg=NAVY,
        font=(FONT, 17, "bold"), anchor="w",
    )
    overlay_title.pack(fill="x", padx=22, pady=(18, 2))
    overlay_msg = tk.Label(
        overlay, text="", bg="#f7fbfe", fg="#5b7d99",
        font=(FONT, 11), anchor="w", justify="left", wraplength=460,
    )
    overlay_msg.pack(fill="x", padx=22, pady=(0, 12))
    overlay_bar = ttk.Progressbar(overlay, mode="indeterminate", maximum=100)
    overlay_bar.pack(fill="x", padx=22, pady=(0, 4))
    overlay_pct = tk.Label(
        overlay, text="", bg="#f7fbfe", fg="#3d7cae",
        font=(FONT, 11, "bold"), anchor="e",
    )
    overlay_pct.pack(fill="x", padx=22, pady=(0, 4))
    tk.Label(
        overlay,
        text="Tetap di jendela ini — selesai otomatis tanpa perlu klik lagi.\nDetail proses tersimpan di folder install: logs/launcher.log",
        bg="#f7fbfe", fg="#7fa3c0", font=(FONT, 10), anchor="w", justify="left",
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
        bg="#ffffff", fg="#5b7d99", font=(FONT, 12), anchor="w", justify="left",
    ).grid(row=1, column=0, padx=28, pady=(0, 18), sticky="ew")

    tk.Label(
        settings_page, text="Lokasi Install", bg="#ffffff", fg=NAVY,
        font=(FONT, 14, "bold"), anchor="w",
    ).grid(row=2, column=0, padx=28, pady=(0, 6), sticky="ew")

    home_var = tk.StringVar(value=str(layout.home))
    tk.Entry(
        settings_page, textvariable=home_var, font=(FONT, 12),
        bg="#f2f8fd", fg=NAVY, relief="flat",
        highlightthickness=1, highlightbackground="#bfd9ee",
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
        bg="#ffffff", fg="#7fa3c0", font=(FONT, 11), anchor="w", wraplength=820,
    ).grid(row=5, column=0, padx=28, pady=(0, 20), sticky="ew")

    settings_info = tk.Label(
        settings_page, text="", bg="#f2f8fd", fg="#274b66",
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
        bg="#ffffff", fg="#5b7d99", font=(FONT, 12), anchor="w", justify="left",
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
        bg="#f2f8fd", fg="#274b66", font=(FONT, 13), anchor="w", justify="left",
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
        bg="#ffffff", fg="#5b7d99", font=(FONT, 12), anchor="w", justify="left",
    ).grid(row=1, column=0, padx=28, pady=(0, 12), sticky="ew")

    login_status = tk.Label(
        login_page, text="", bg="#f2f8fd", fg="#274b66",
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
        bg="#f2f8fd", fg=NAVY, relief="flat",
        highlightthickness=1, highlightbackground="#bfd9ee",
    ).grid(row=6, column=0, padx=28, pady=(0, 12), sticky="ew")

    tk.Label(
        login_page, text="Password", bg="#ffffff", fg=NAVY,
        font=(FONT, 13, "bold"), anchor="w",
    ).grid(row=7, column=0, padx=28, pady=(0, 4), sticky="ew")
    login_pass_var = tk.StringVar()
    pass_entry = tk.Entry(
        login_page, textvariable=login_pass_var, font=(FONT, 13), show="●",
        bg="#f2f8fd", fg=NAVY, relief="flat",
        highlightthickness=1, highlightbackground="#bfd9ee",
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
        bg="#ffffff", fg="#7fa3c0", font=(FONT, 11), anchor="w", justify="left",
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
                bg="#ffffff", fg="#7fa3c0", font=(FONT, 12), anchor="w",
            ).pack(fill="x", pady=(2, 6))
            return
        for account in accounts:
            is_active = active is not None and account.get("uuid") == active.get("uuid")
            row = tk.Frame(
                accounts_list, bg="#e8f3fb" if is_active else "#ffffff",
                highlightthickness=1, highlightbackground="#bfd9ee",
            )
            row.pack(fill="x", pady=(0, 6))
            canvas = tk.Canvas(
                row, width=36, height=36,
                bg="#e8f3fb" if is_active else "#ffffff", highlightthickness=0,
            )
            canvas.pack(side="left", padx=(10, 8), pady=6)
            draw_avatar(canvas, account.get("username", ""), account.get("uuid"), 36)
            texts = tk.Frame(row, bg="#e8f3fb" if is_active else "#ffffff")
            texts.pack(side="left", fill="x", expand=True, pady=6)
            tk.Label(
                texts, text=str(account.get("username", "?")), bg=texts["bg"],
                fg=NAVY, font=(FONT, 13, "bold"), anchor="w",
            ).pack(anchor="w", fill="x")
            tk.Label(
                texts, text=f"Ely.by • CxW X Thyo • {str(account.get('uuid', ''))[:8]}…",
                bg=texts["bg"], fg="#7fa3c0", font=(FONT, 10), anchor="w",
            ).pack(anchor="w", fill="x")
            if is_active:
                tk.Label(
                    row, text="AKTIF", bg="#1289dc", fg="white",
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

    def refresh_login_labels():
        account = load_session()
        refresh_accounts_list()
        if account:
            login_status.config(text=f"Masuk sebagai {account['username']} (Ely.by • CxW X Thyo)")
            login_side_label.config(text=f"Ely.by: {account['username']}")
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
            login_side_label.config(text="Ely.by: belum login")
            profile_name_label.config(text="Belum login")
            profile_status_label.config(text="Klik untuk login Ely.by")
            logout_btn.set_enabled(False)
            card_logout_btn.set_enabled(False)
            login_btn_page.set_enabled(True)
            login_btn_page.set_text("Tambah Akun Ely.by")
            if avatar_state["uuid"] is not None:
                avatar_state["uuid"] = None
                draw_avatar(profile_avatar, "", None, 44)

    def ask_login_first():
        """Modal choice shown by Play when there is no Ely.by session."""
        result = {"value": "cancel"}
        dlg = tk.Toplevel(root)
        dlg.title(LAUNCHER_NAME)
        dlg.configure(bg="#ffffff")
        dlg.resizable(False, False)
        tk.Label(
            dlg, text="Login Ely.by dulu?", bg="#ffffff", fg=NAVY,
            font=(FONT, 18, "bold"),
        ).pack(padx=28, pady=(22, 6), anchor="w")
        tk.Label(
            dlg,
            text="Main online butuh sesi Ely.by CxW X Thyo.\nKamu juga bisa langsung main offline tanpa login.",
            bg="#ffffff", fg="#5b7d99", font=(FONT, 12), anchor="w", justify="left",
        ).pack(padx=28, pady=(0, 18), anchor="w")
        row = tk.Frame(dlg, bg="#ffffff")
        row.pack(padx=28, pady=(0, 22), fill="x")

        def choose(value):
            result["value"] = value
            dlg.destroy()

        for label, value, kind in (
            ("Login Ely.by", "login", "primary"),
            ("Main Offline", "offline", "secondary"),
            ("Batal", "cancel", "secondary"),
        ):
            btn = RoundedButton(row, label, command=lambda v=value: choose(v), kind=kind)
            btn.pack(side="left", fill="x", expand=True, padx=(0 if label == "Login Ely.by" else 6, 0))
            btn.configure(height=46, width=150)
        dlg.update_idletasks()
        dlg.geometry(
            f"+{root.winfo_rootx() + max(0, (root.winfo_width() - dlg.winfo_reqwidth()) // 2)}"
            f"+{root.winfo_rooty() + max(0, (root.winfo_height() - dlg.winfo_reqheight()) // 2)}"
        )
        dlg.transient(root)
        dlg.grab_set()
        dlg.wait_window()
        return result["value"]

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
        source = locate_game_source(log=print)
        install_game(layout, source, log=print, progress=lambda f: None)
    except Exception as exc:
        print(f"Install gagal:\n{exc}", file=sys.stderr)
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
