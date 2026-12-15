"""CxW X Thyo Launcher (cxw-x-thyo-launcher/): Install -> Play, resources, packages.

The game binary used here is a stub script that records its arguments;
expectations come from the launcher's documented behaviour, not from the
stub. GUI code is not exercised (no display in CI); the headless paths and
package builders are.
"""

import gzip
import importlib.util
import io
import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAUNCHER_DIR = ROOT / "cxw-x-thyo-launcher"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[name] = mod  # dataclasses look the module up while decorating
    spec.loader.exec_module(mod)
    return mod


launcher = _load("cxw_x_thyo_launcher", LAUNCHER_DIR / "launcher.py")
builder = _load(
    "cxw_x_thyo_build_packages", LAUNCHER_DIR / "packaging" / "build_packages.py"
)

STUB_GAME = (
    "#!/bin/sh\n"
    'echo "game args: $@" > "$(dirname "$0")/stub-args.txt"\n'
    "exit 0\n"
)


class LauncherCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        # Isolate launcher env/settings so the real user config is never read or touched.
        env_keys = [
            launcher.ENV_HOME,
            launcher.ENV_CONFIG,
            launcher.ENV_UPDATE_REPO,
            launcher.ENV_GAME_BIN,
            launcher.ENV_PREPARE_BIN,
            launcher.ENV_RESOURCES,
            launcher.ENV_SESSION,
            launcher.ENV_OFFLINE,
            launcher.ENV_SKIP_RUNTIME,
            launcher.ENV_MINECRAFT_DIR,
            launcher.ENV_VERSION_JSON_URL,
            launcher.ENV_JAVA_HOME,
            launcher.ENV_JAVA_URL,
            launcher.ENV_JAVA_SHA256,
            "JAVA_HOME",
        ]
        saved = {k: os.environ.get(k) for k in env_keys}
        for key in env_keys:
            os.environ.pop(key, None)
        os.environ[launcher.ENV_CONFIG] = str(self.base / "settings.json")
        os.environ[launcher.ENV_SESSION] = str(self.base / "session.json")

        def restore_env(saved=saved, keys=env_keys):
            for key in keys:
                if saved[key] is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = saved[key]

        self.addCleanup(restore_env)
        self.home = self.base / "home"
        self.layout = launcher.Layout(self.home)
        self.stub_dir = self.base / "stage"
        self.stub_dir.mkdir()
        self.stub_game = self.stub_dir / launcher.GAME_BIN_NAME
        self.stub_game.write_text(STUB_GAME)
        self.stub_prepare = self.stub_dir / launcher.PREPARE_BIN_NAME
        self.stub_prepare.write_text("#!/bin/sh\nexit 0\n")
        self.lock = self.stub_dir / "research-lock.json"
        self.lock.write_text('{"version": "26.3"}\n')

    def _install(self):
        self.assertEqual(launcher.status_dict(self.layout)["button"], "Install")
        source = launcher.GameSource(
            game=self.stub_game,
            prepare=self.stub_prepare,
            lock_file=self.lock,
            description="test stub",
        )
        return launcher.install_game(self.layout, source)

    def test_install_flips_button_to_play_and_writes_state(self):
        self.assertFalse(self.layout.is_installed())
        state = self._install()
        self.assertTrue(self.layout.is_installed())
        self.assertTrue(self.layout.game_binary.is_file())
        self.assertTrue(self.layout.prepare_binary.is_file())
        self.assertEqual(state["launcher_version"], launcher.VERSION)
        on_disk = json.loads(self.layout.state_file.read_text())
        self.assertTrue(on_disk["installed_at"])
        status = launcher.status_dict(self.layout)
        self.assertTrue(status["installed"])
        self.assertEqual(status["button"], "Play")

    def test_launch_command_uses_prepared_resources_and_instance(self):
        self._install()
        resources = self.layout.resources
        resources.mkdir(parents=True, exist_ok=True)
        (resources / launcher.RESOURCES_MANIFEST).write_text("{}")
        self.assertEqual(launcher.find_resources(self.layout), resources)
        cmd = launcher.build_launch_command(self.layout, resources, ["--creative"])
        self.assertEqual(cmd[1], "--resources")
        self.assertEqual(cmd[2], str(resources))
        self.assertEqual(cmd[3], "--game-dir")
        self.assertEqual(cmd[4], str(self.layout.instance))
        self.assertEqual(cmd[5], "--creative")

    def test_play_without_resources_and_prepare_explains_what_is_needed(self):
        self._install()
        self.layout.prepare_binary.unlink()
        self.assertIsNone(launcher.find_resources(self.layout))
        with self.assertRaises(RuntimeError) as ctx:
            launcher.ensure_resources(self.layout)
        message = str(ctx.exception)
        self.assertIn("Minecraft Java Edition 26.3", message)
        self.assertIn("Java 25", message)

    def test_play_runs_stub_game_with_resources(self):
        if os.name == "nt":
            self.skipTest("stub game is a POSIX shell script")
        self._install()
        resources = self.layout.resources
        resources.mkdir(parents=True, exist_ok=True)
        (resources / launcher.RESOURCES_MANIFEST).write_text("{}")
        proc, _cmd = launcher.play_game(self.layout, wait=True)
        self.assertEqual(proc.returncode, 0)
        recorded = (self.layout.game_dir / "stub-args.txt").read_text()
        self.assertIn(f"--resources {resources}", recorded)
        self.assertIn(f"--game-dir {self.layout.instance}", recorded)

    def test_default_install_home_is_com_cocoxwho_thyomc(self):
        resolved = launcher.resolve_install_home()
        self.assertEqual(resolved, Path.home() / "com.cocoxwho.thyomc")
        self.assertEqual(resolved.name, "com.cocoxwho.thyomc")

    def test_saved_install_location_wins_over_default_but_not_env(self):
        chosen = self.base / "pilihan-user"
        launcher.save_settings({"install_home": str(chosen)})
        self.assertEqual(launcher.load_settings()["install_home"], str(chosen))
        self.assertEqual(launcher.resolve_install_home(), chosen)
        os.environ[launcher.ENV_HOME] = str(self.base / "env-home")
        self.assertEqual(launcher.resolve_install_home(), self.base / "env-home")

    def test_parse_release_compares_versions(self):
        newer = launcher.parse_release(
            {"tag_name": "v99.0.0", "name": "Rilis 99.0", "html_url": "https://example.invalid/r"}
        )
        self.assertTrue(newer["update_available"])
        self.assertEqual(newer["latest_version"], "99.0.0")
        same = launcher.parse_release({"tag_name": launcher.VERSION})
        self.assertFalse(same["update_available"])
        older = launcher.parse_release({"tag_name": "v0.9.9"})
        self.assertFalse(older["update_available"])
        via_fetch = launcher.check_update(fetch=lambda repo: {"tag_name": "v2.0.0"})
        self.assertTrue(via_fetch["update_available"])
        self.assertEqual(via_fetch["repo"], launcher.DEFAULT_UPDATE_REPO)
        with self.assertRaises(RuntimeError):
            launcher.parse_release({})

    def test_write_log_appends_to_install_log_file(self):
        first = launcher.write_log(self.layout, "baris satu")
        second = launcher.write_log(self.layout, "baris dua")
        self.assertEqual(first, second)
        self.assertEqual(first, self.layout.home / "logs" / "launcher.log")
        text = first.read_text(encoding="utf-8")
        self.assertIn("baris satu", text)
        self.assertIn("baris dua", text)

    def test_banner_source_is_1920x1080(self):
        import struct

        data = (ROOT / "wallp" / "rust.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (1920, 1080))

    def _fake_ely_transport(self, calls, validate_status=204):
        def transport(url, payload):
            calls.append((url, payload))
            if url.endswith("/authenticate"):
                return 200, {
                    "accessToken": "tok-baru",
                    "clientToken": payload.get("clientToken", ""),
                    "selectedProfile": {
                        "id": "069a79f444e94726a5befca90e38aaf5",
                        "name": "PemainThyo",
                    },
                }
            if url.endswith("/validate"):
                return validate_status, {}
            if url.endswith("/refresh"):
                return 200, {
                    "accessToken": "tok-refresh",
                    "selectedProfile": {
                        "id": "069a79f444e94726a5befca90e38aaf5",
                        "name": "PemainThyo",
                    },
                }
            return 404, {}

        return transport

    def test_ely_login_validate_refresh_session_and_handoff(self):
        calls = []
        transport = self._fake_ely_transport(calls)
        account = launcher.ely_login(
            "user@example.com", "rahasia", transport=transport, client_token="ctoken123"
        )
        self.assertEqual(account["username"], "PemainThyo")
        self.assertEqual(account["uuid"], "069a79f444e94726a5befca90e38aaf5")
        self.assertEqual(account["access_token"], "tok-baru")
        self.assertEqual(account["client_token"], "ctoken123")
        auth_url, auth_payload = calls[0]
        self.assertTrue(auth_url.endswith("authserver.ely.by/auth/authenticate"))
        self.assertEqual(auth_payload["username"], "user@example.com")
        self.assertEqual(auth_payload["clientToken"], "ctoken123")
        self.assertTrue(auth_payload["requestUser"])

        self.assertTrue(launcher.ely_validate(account, transport=transport))
        refreshed = launcher.ensure_ely_valid(
            account, transport=self._fake_ely_transport([], validate_status=401)
        )
        self.assertEqual(refreshed["access_token"], "tok-refresh")

        saved_path = launcher.save_session(account)
        stored_text = saved_path.read_text(encoding="utf-8")
        self.assertIn('"brand": "CxW X Thyo"', stored_text)
        self.assertIn('"launcher": "ThyoMC Launcher"', stored_text)
        if os.name == "posix":
            self.assertEqual(saved_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(launcher.load_session()["username"], "PemainThyo")

        game_session = launcher.build_game_session(account)
        self.assertEqual(
            game_session,
            {
                "name": "PemainThyo",
                "uuid": "069a79f444e94726a5befca90e38aaf5",
                "access_token": "tok-baru",
                "user_type": "elyby",
            },
        )
        handoff = launcher.write_session_handoff(self.layout, account)
        written = json.loads(handoff.read_text(encoding="utf-8"))
        self.assertEqual(written, game_session)
        if os.name == "posix":
            self.assertEqual(handoff.stat().st_mode & 0o777, 0o600)
        cmd = launcher.build_launch_command(
            self.layout, self.base / "resources", session_file=handoff
        )
        self.assertEqual(cmd[cmd.index("--session-file") + 1], str(handoff))
        launcher.clear_session()
        self.assertIsNone(launcher.load_session())

    def test_ely_login_failures_are_friendly(self):
        def bad_transport(url, payload):
            return 403, {"errorMessage": "Invalid credentials."}

        with self.assertRaises(launcher.ElyAuthError) as ctx:
            launcher.ely_login("u", "salah", transport=bad_transport)
        self.assertIn("Invalid credentials", str(ctx.exception))

        def twofa_transport(url, payload):
            return 403, {"errorMessage": "Two factor authentication is required."}

        with self.assertRaises(launcher.ElyAuthError) as ctx:
            launcher.ely_login("u", "p", transport=twofa_transport)
        self.assertIn("password:token", str(ctx.exception))

        with self.assertRaises(launcher.ElyAuthError):
            launcher.ely_login("", "p", transport=bad_transport)

    def test_multi_account_add_switch_remove(self):
        def acct(name, uuid_hex):
            return {
                "type": "elyby",
                "username": name,
                "uuid": uuid_hex,
                "access_token": f"tok-{name}",
                "client_token": f"ct-{name}",
            }

        one = acct("Satu", "069a79f444e94726a5befca90e38aaf5")
        two = acct("Dua", "ffc8fdc95824509e8a57c99b940fb996")
        launcher.save_account(one)
        launcher.save_account(two)
        self.assertEqual([a["username"] for a in launcher.load_accounts()], ["Satu", "Dua"])
        self.assertEqual(launcher.load_session()["username"], "Dua")
        self.assertTrue(launcher.set_active_account(one["uuid"]))
        self.assertEqual(launcher.load_session()["username"], "Satu")
        # Re-saving updates in place and reactivates.
        launcher.save_account({**two, "access_token": "tok-baru"})
        self.assertEqual(len(launcher.load_accounts()), 2)
        self.assertEqual(launcher.load_session()["access_token"], "tok-baru")
        # Removing the active account promotes the next one.
        self.assertTrue(launcher.remove_account(two["uuid"]))
        self.assertEqual(launcher.load_session()["username"], "Satu")
        launcher.clear_session()
        self.assertIsNone(launcher.load_session())

    def test_fetch_ely_skin_png_walks_profile_to_texture(self):
        import base64

        profile = {
            "properties": [
                {
                    "name": "textures",
                    "value": base64.b64encode(
                        json.dumps(
                            {"textures": {"SKIN": {"url": "http://textures.ely.by/textures/abc123"}}}
                        ).encode()
                    ).decode(),
                }
            ]
        }
        seen = []

        def fake_get(url):
            seen.append(url)
            if "/session/profile/" in url:
                return 200, json.dumps(profile).encode()
            if url.endswith("/textures/abc123"):
                return 200, b"\x89PNG-fake-skin"
            return 404, b""

        png = launcher.fetch_ely_skin_png(
            "069a79f4-44e9-4726-a5be-fca90e38aaf5", transport_get=fake_get
        )
        self.assertEqual(png, b"\x89PNG-fake-skin")
        self.assertIn("069a79f444e94726a5befca90e38aaf5", seen[0])
        self.assertIsNone(
            launcher.fetch_ely_skin_png("069a79f444e94726a5befca90e38aaf5", transport_get=lambda url: (404, b""))
        )

    def test_env_game_bin_is_found_first(self):
        env = dict(os.environ)
        env[launcher.ENV_GAME_BIN] = str(self.stub_game)
        env[launcher.ENV_PREPARE_BIN] = str(self.stub_prepare)
        old = {k: os.environ.get(k) for k in env if k.startswith("CXW_X_THYO_")}
        os.environ.update({k: env[k] for k in env if k.startswith("CXW_X_THYO_")})
        try:
            source = launcher.locate_game_source(start=self.base / "elsewhere")
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        self.assertEqual(source.game, self.stub_game)
        self.assertEqual(source.prepare, self.stub_prepare)


def _read_ar(path):
    data = path.read_bytes()
    assert data.startswith(b"!<arch>\n")
    members = {}
    pos = 8
    while pos < len(data):
        header = data[pos : pos + 60].decode("ascii")
        name = header[:16].strip()
        size = int(header[48:58])
        members[name] = data[pos + 60 : pos + 60 + size]
        pos += 60 + size + (size % 2)
    return members


def _tar_names(blob):
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(blob))) as tf:
        return {m.name: m for m in tf.getmembers()}


class PackageBuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "dist"
        self.stub_dir = Path(self.tmp.name) / "stage"
        (self.stub_dir / "target" / "release").mkdir(parents=True)
        self.stub_game = self.stub_dir / "target" / "release" / "cxw-x-thyo"
        self.stub_game.write_text(STUB_GAME)  # not ELF: arch check passes through
        # Like a real game checkout: the lock sits three folders above the binary
        # and must be found walking up from --game-bin.
        (self.stub_dir / "research-lock.json").write_text('{"version": "26.3"}\n')

    def test_deb_and_tarball_layout_per_arch(self):
        for arch in ("amd64", "arm64"):
            with self.subTest(arch=arch):
                built = builder.build_all(
                    (arch,), self.stub_game, None, self.out
                )
                deb_path, tar_path = built
                self.assertEqual(deb_path.name, f"cxw-x-thyo-launcher_{builder.VERSION}_{arch}.deb")
                self.assertEqual(
                    tar_path.name, f"cxw-x-thyo-launcher-{builder.VERSION}-linux-{arch}.zip"
                )
                members = _read_ar(deb_path)
                self.assertEqual(set(members), {"debian-binary", "control.tar.gz", "data.tar.gz"})
                self.assertEqual(members["debian-binary"], b"2.0\n")
                with tarfile.open(
                    fileobj=io.BytesIO(gzip.decompress(members["control.tar.gz"]))
                ) as tf:
                    control_text = tf.extractfile("./control").read().decode()
                self.assertIn("Package: cxw-x-thyo-launcher", control_text)
                self.assertIn(f"Version: {builder.VERSION}", control_text)
                self.assertIn(f"Architecture: {arch}", control_text)
                self.assertIn("python3-tk", control_text)
                # Runtime libraries the bundled game links against.
                self.assertIn("libudev1", control_text)
                self.assertIn("libasound2", control_text)
                self.assertIn("libvulkan1", control_text)

                data = _tar_names(members["data.tar.gz"])
                for expected in (
                    "./usr/lib/cxw-x-thyo/launcher.py",
                    "./usr/lib/cxw-x-thyo/assets/logo.png",
                    "./usr/lib/cxw-x-thyo/assets/rust.png",
                    "./usr/bin/cxw-x-thyo-launcher",
                    "./usr/share/applications/cxw-x-thyo-launcher.desktop",
                    "./usr/share/icons/hicolor/256x256/apps/cxw-x-thyo.png",
                    "./usr/lib/cxw-x-thyo/game/cxw-x-thyo",
                ):
                    self.assertIn(expected, data, expected)
                self.assertTrue(data["./usr/bin/cxw-x-thyo-launcher"].mode & 0o111)

                import zipfile

                with zipfile.ZipFile(tar_path) as zf:
                    names = zf.namelist()
                    readme = zf.read(
                        f"cxw-x-thyo-launcher-{builder.VERSION}-linux-{arch}/README.txt"
                    ).decode()
                    banner_blob = zf.read(
                        f"cxw-x-thyo-launcher-{builder.VERSION}-linux-{arch}/assets/rust.png"
                    )
                    sh_info = zf.getinfo(
                        f"cxw-x-thyo-launcher-{builder.VERSION}-linux-{arch}/cxw-x-thyo-launcher.sh"
                    )
                self.assertTrue((sh_info.external_attr >> 16) & 0o111)
                self.assertTrue(
                    any(n.endswith("/cxw-x-thyo-launcher.sh") for n in names), names
                )
                self.assertTrue(any(n.endswith("/game/cxw-x-thyo") for n in names))
                self.assertTrue(any(n.endswith("/research-lock.json") for n in names), names)
                self.assertEqual(banner_blob, (ROOT / "wallp" / "rust.png").read_bytes())
                self.assertIn("CxW X Thyo", readme)
                self.assertIn("ThyoMC Launcher", readme)

    def test_package_bundles_prepare_payload_from_vendored_source(self):
        # The vendored game source in this repo carries the parity
        # exporter sources the prepare tool needs next to the binaries.
        built = builder.build_all(("amd64",), self.stub_game, None, self.out)
        import zipfile

        with zipfile.ZipFile(built[1]) as zf:
            names = zf.namelist()
        self.assertTrue(any(
            n.endswith("mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity/VanillaHeightmapOracle.java")
            for n in names), names[:5])
        self.assertTrue(any(n.endswith("/game/cxw-x-thyo") for n in names), names)

    def test_macos_tarball_layout_and_icon(self):
        import zipfile

        built = builder.build_all(("x86_64",), self.stub_game, None, self.out, os_name="macos")
        tar_path = built[0]
        self.assertEqual(
            tar_path.name, f"cxw-x-thyo-launcher-{builder.VERSION}-macos-x86_64.zip"
        )
        app = f"cxw-x-thyo-launcher-{builder.VERSION}-macos-x86_64/ThyoMC Launcher.app"
        with zipfile.ZipFile(tar_path) as zf:
            names = zf.namelist()
            plist = zf.read(f"{app}/Contents/Info.plist").decode()
            icns = zf.read(f"{app}/Contents/Resources/AppIcon.icns")
            wrapper = zf.getinfo(f"{app}/Contents/MacOS/ThyoMC-Launcher")
        self.assertIn(f"{app}/Contents/Resources/game/cxw-x-thyo", names)
        self.assertIn(f"{app}/Contents/Resources/launcher.py", names)
        self.assertIn("<string>ThyoMC Launcher</string>", plist)
        self.assertIn("<string>AppIcon</string>", plist)
        self.assertTrue((wrapper.external_attr >> 16) & 0o111)
        self.assertTrue(icns.startswith(b"icns"))
        self.assertIn(b"ic10", icns)

    def test_windows_zip_layout(self):
        import zipfile

        win_game = self.stub_dir / "target" / "release" / "cxw-x-thyo.exe"
        win_game.write_text(STUB_GAME)  # text stub: PE arch check passes through
        built = builder.build_all(("x86_64",), win_game, None, self.out, os_name="windows")
        zip_path = built[0]
        self.assertEqual(
            zip_path.name, f"cxw-x-thyo-launcher-{builder.VERSION}-windows-x86_64.zip"
        )
        root = f"cxw-x-thyo-launcher-{builder.VERSION}-windows-x86_64"
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            bat = zf.read(f"{root}/ThyoMC-Launcher.bat").decode()
        self.assertIn(f"{root}/launcher.py", names)
        self.assertIn(f"{root}/game/cxw-x-thyo.exe", names)
        self.assertIn(f"{root}/assets/rust.png", names)
        self.assertIn("pythonw", bat)

    def test_binary_arch_and_icns_helpers(self):
        import struct

        macho = self.stub_dir / "fake-macho"
        macho.write_bytes(
            struct.pack("<II", 0xFEEDFACF, 0x0100000C) + b"\x00" * 12
        )
        self.assertEqual(builder.binary_arch(macho), "arm64")
        elf = self.stub_dir / "fake-elf"
        blob = bytearray(20)
        blob[:4] = b"\x7fELF"
        blob[5] = 1  # EI_DATA: little-endian
        blob[18:20] = struct.pack("<H", 62)
        elf.write_bytes(bytes(blob))
        self.assertEqual(builder.binary_arch(elf), "amd64")
        icns = builder.make_icns((ROOT / "wallp" / "logo.png").read_bytes())
        self.assertTrue(icns.startswith(b"icns"))
        self.assertIn(b"ic10", icns)
        # Minimal PE headers: x86-64 and ARM64 machine types.
        for machine, expected in ((0x8664, "amd64"), (0xAA64, "arm64")):
            pe = bytearray(128)
            pe[0:2] = b"MZ"
            struct.pack_into("<I", pe, 0x3C, 64)
            pe[64:68] = b"PE\x00\x00"
            struct.pack_into("<H", pe, 68, machine)
            fake_pe = self.stub_dir / "fake-pe"
            fake_pe.write_bytes(bytes(pe))
            self.assertEqual(builder.binary_arch(fake_pe), expected)

    def test_rebrand_no_old_names_in_shipped_launcher_files(self):
        # The launcher's name stays ThyoMC Launcher; the game underneath is
        # full-branded CxW X Thyo. The old product name appears nowhere.
        shipped = [
            LAUNCHER_DIR / "launcher.py",
            LAUNCHER_DIR / "cxw-x-thyo-launcher.sh",
            LAUNCHER_DIR / "desktop" / "cxw-x-thyo-launcher.desktop",
            LAUNCHER_DIR / "packaging" / "build_packages.py",
        ]
        for path in shipped:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("CxW Rust System", text, path.name)
            self.assertNotIn("CxW-Rust-System", text, path.name)
            self.assertNotIn("CxW X Thyo Launcher", text, path.name)
        self.assertIn("ThyoMC Launcher", shipped[0].read_text(encoding="utf-8"))
        self.assertIn("Name=ThyoMC Launcher", shipped[2].read_text(encoding="utf-8"))
        self.assertIn("CxW X Thyo", shipped[0].read_text(encoding="utf-8"))


class RuntimeDownloadTest(unittest.TestCase):
    """Install-time runtime downloads: Minecraft 26.3 + managed JDK 25.

    All network access is faked with in-memory payloads whose hashes
    are computed here, independently of the code under test.
    """

    def setUp(self):
        import hashlib
        import sys

        self.hashlib = hashlib
        self.sys = sys
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.env_keys = [
            launcher.ENV_HOME, launcher.ENV_CONFIG, launcher.ENV_GAME_BIN,
            launcher.ENV_PREPARE_BIN, launcher.ENV_RESOURCES, launcher.ENV_SESSION,
            launcher.ENV_OFFLINE, launcher.ENV_SKIP_RUNTIME,
            launcher.ENV_MINECRAFT_DIR, launcher.ENV_VERSION_JSON_URL,
            launcher.ENV_JAVA_HOME, launcher.ENV_JAVA_URL, launcher.ENV_JAVA_SHA256,
            "JAVA_HOME",
        ]
        saved = {k: os.environ.get(k) for k in self.env_keys}
        for key in self.env_keys:
            os.environ.pop(key, None)
        os.environ[launcher.ENV_CONFIG] = str(self.base / "settings.json")
        os.environ[launcher.ENV_SESSION] = str(self.base / "session.json")

        def restore(saved=saved):
            for key in self.env_keys:
                if saved[key] is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = saved[key]

        self.addCleanup(restore)
        self.layout = launcher.Layout(self.base / "home")
        self.sha1 = lambda b: hashlib.sha1(b).hexdigest()

    def _fake_minecraft(self, corrupt_lib=False):
        sha1 = self.sha1
        client, server = b"client-jar-bytes", b"server-jar-bytes"
        lib_main, lib_other = b"lib-main", b"lib-other-os"
        obj_a, obj_b = b"asset-a", b"asset-b"
        index = {"objects": {
            "a.txt": {"hash": sha1(obj_a), "size": len(obj_a)},
            "b.bin": {"hash": sha1(obj_b), "size": len(obj_b)},
        }}
        index_bytes = json.dumps(index).encode()
        other_os = "osx" if self.sys.platform.startswith("linux") else "linux"
        manifest = {
            "id": "26.3",
            "downloads": {
                "client": {"sha1": sha1(client), "size": len(client),
                           "url": "https://example.invalid/client.jar"},
                "server": {"sha1": sha1(server), "size": len(server),
                           "url": "https://example.invalid/server.jar"},
            },
            "assetIndex": {"id": "34", "sha1": sha1(index_bytes), "size": len(index_bytes),
                           "url": "https://example.invalid/34.json"},
            "libraries": [
                {"name": "com.example:main:1.0",
                 "downloads": {"artifact": {"path": "com/example/main/1.0/main-1.0.jar",
                                             "sha1": sha1(lib_main), "size": len(lib_main),
                                             "url": "https://example.invalid/main.jar"}}},
                {"name": "com.example:other:1.0",
                 "rules": [{"action": "allow", "os": {"name": other_os}}],
                 "downloads": {"artifact": {"path": "com/example/other/1.0/other-1.0.jar",
                                             "sha1": sha1(lib_other), "size": len(lib_other),
                                             "url": "https://example.invalid/other.jar"}}},
            ],
        }
        manifest_bytes = json.dumps(manifest).encode()
        contents = {
            "https://example.invalid/client.jar": client,
            "https://example.invalid/server.jar": server,
            "https://example.invalid/main.jar": b"CORRUPT" if corrupt_lib else lib_main,
            "https://example.invalid/other.jar": lib_other,
            "https://example.invalid/34.json": index_bytes,
            f"https://resources.download.minecraft.net/{sha1(obj_a)[:2]}/{sha1(obj_a)}": obj_a,
            f"https://resources.download.minecraft.net/{sha1(obj_b)[:2]}/{sha1(obj_b)}": obj_b,
        }
        # Whatever URL ensure_minecraft derives for the pinned version
        # JSON, serve the manifest bytes for it.
        lock = {"minecraft": {
            "version": "26.3", "java_major": 25,
            "manifest_sha1": sha1(manifest_bytes),
            "accepted_manifest_sha1": [sha1(manifest_bytes)],
            "client_sha1": sha1(client), "server_sha1": sha1(server),
        }}
        self.layout.game_dir.mkdir(parents=True, exist_ok=True)
        (self.layout.game_dir / "research-lock.json").write_text(json.dumps(lock))
        calls = []

        def fetcher(url):
            calls.append(url)
            if url in contents:
                return contents[url]
            return manifest_bytes

        return fetcher, calls, (client, server, lib_main, obj_a)

    def test_ensure_minecraft_downloads_pinned_layout_and_is_idempotent(self):
        fetcher, calls, (client, server, lib_main, obj_a) = self._fake_minecraft()
        info = launcher.ensure_minecraft(self.layout, fetcher=fetcher)
        mc = self.layout.minecraft_dir
        self.assertEqual((mc / "versions/26.3/26.3.jar").read_bytes(), client)
        self.assertEqual(self.layout.server_jar.read_bytes(), server)
        self.assertEqual(
            (mc / "libraries/com/example/main/1.0/main-1.0.jar").read_bytes(), lib_main)
        self.assertFalse((mc / "libraries/com/example/other").exists())
        self.assertTrue((mc / "assets/indexes/34.json").is_file())
        ha = self.sha1(obj_a)
        self.assertEqual((mc / "assets/objects" / ha[:2] / ha).read_bytes(), obj_a)
        self.assertTrue(launcher.minecraft_ready(self.layout))
        before = list(calls)
        launcher.ensure_minecraft(self.layout, fetcher=fetcher)
        self.assertEqual(calls, before)  # second run touches no network

    def test_ensure_minecraft_rejects_corrupt_library(self):
        fetcher, _calls, _parts = self._fake_minecraft(corrupt_lib=True)
        with self.assertRaises(RuntimeError) as ctx:
            launcher.ensure_minecraft(self.layout, fetcher=fetcher)
        self.assertIn("SHA-1", str(ctx.exception))

    def test_download_many_reports_disk_full_not_network(self):
        dest = self.layout.minecraft_dir / "libraries" / "lwjgl-vulkan.jar"

        def fetcher(url):
            raise OSError(28, "No space left on device")

        item = {"url": "https://example.invalid/lwjgl-vulkan.jar", "dest": dest,
                "size": 1, "label": "org.lwjgl:lwjgl-vulkan:3.4.3"}
        with self.assertRaises(RuntimeError) as ctx:
            launcher._download_many([item], "Minecraft 26.3", lambda n: None,
                                    fetcher=fetcher)
        message = str(ctx.exception)
        self.assertIn("ruang disk penuh", message.lower())
        self.assertNotIn("Periksa koneksi", message)
        self.assertTrue(launcher._is_no_space_error(OSError(28, "x")))

    def test_download_many_preflight_fails_before_fetching_when_disk_would_fill(self):
        dest = self.layout.minecraft_dir / "libraries" / "big.jar"
        calls = []

        def fetcher(url):
            calls.append(url)
            return b"data"

        item = {"url": "https://example.invalid/big.jar", "dest": dest,
                "size": 10 * 1024 * 1024, "label": "big.jar"}
        original = launcher._free_space
        launcher._free_space = lambda path: 1
        try:
            with self.assertRaises(RuntimeError) as ctx:
                launcher._download_many([item], "Minecraft 26.3", lambda n: None,
                                        fetcher=fetcher)
        finally:
            launcher._free_space = original
        self.assertEqual(calls, [])
        self.assertIn("Ruang disk tidak cukup", str(ctx.exception))

    def test_parse_java_major(self):
        self.assertEqual(launcher.parse_java_major('openjdk version "25.0.1" 2025-10-21'), 25)
        self.assertEqual(launcher.parse_java_major("javac 25.0.1"), 25)
        self.assertEqual(launcher.parse_java_major('java version "1.8.0_392"'), 8)
        self.assertEqual(launcher.parse_java_major('openjdk version "21" 2023'), 21)
        self.assertIsNone(launcher.parse_java_major("no version here"))

    def _fake_jdk_tar(self):
        script = b"#!/bin/sh\necho 'openjdk version \"25.0.1\" 2025-10-21' >&2\n"
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w:gz") as tf:
            for name, data in (("jdk-25.0.1/bin/java", script), ("jdk-25.0.1/bin/javac", script)):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o755
                tf.addfile(info, io.BytesIO(data))
        return raw.getvalue()

    def test_ensure_java_installs_managed_jdk25(self):
        if os.name == "nt":
            self.skipTest("fake JDK is a POSIX shell script stub")
        import hashlib
        from unittest import mock

        # A Java 25+ on this machine's PATH would (correctly) be reused
        # instead of downloading — hide it so the download path is tested.
        _which_patch = mock.patch.object(launcher.shutil, "which", return_value=None)
        _which_patch.start()
        self.addCleanup(_which_patch.stop)

        tar_bytes = self._fake_jdk_tar()
        sha256 = hashlib.sha256(tar_bytes).hexdigest()
        api_calls = []

        def json_fetcher(url):
            api_calls.append(url)
            self.assertIn("feature_releases/25/ga", url)
            self.assertIn("image_type=jdk", url)
            return [{"release_name": "jdk-25.0.1+2", "binaries": [{"package": {
                "name": "jdk-25.0.1.tar.gz",
                "link": "https://example.invalid/jdk-25.0.1.tar.gz",
                "checksum": sha256, "size": len(tar_bytes),
            }}]}]

        def fetcher(url):
            self.assertEqual(url, "https://example.invalid/jdk-25.0.1.tar.gz")
            return tar_bytes

        home = launcher.ensure_java(self.layout, fetcher=fetcher, json_fetcher=json_fetcher)
        self.assertEqual(home, self.layout.java_dir)
        self.assertEqual(launcher.java_major_of(home / "bin" / "java"), 25)
        self.assertTrue((home / "bin" / "javac").is_file())
        self.assertTrue(launcher.java_ready(self.layout))

        def forbidden(url):
            raise AssertionError("second ensure_java must not hit the network")

        again = launcher.ensure_java(self.layout, fetcher=forbidden, json_fetcher=forbidden)
        self.assertEqual(again, home)

    def test_adoptium_os_arch_per_os_and_arch(self):
        self.assertEqual(launcher.adoptium_os_arch("Windows", "AMD64"), ("windows", "x64"))
        self.assertEqual(launcher.adoptium_os_arch("Windows", "ARM64"), ("windows", "aarch64"))
        self.assertEqual(launcher.adoptium_os_arch("Linux", "x86_64"), ("linux", "x64"))
        self.assertEqual(launcher.adoptium_os_arch("Linux", "aarch64"), ("linux", "aarch64"))
        self.assertEqual(launcher.adoptium_os_arch("Darwin", "x86_64"), ("mac", "x64"))
        self.assertEqual(launcher.adoptium_os_arch("Darwin", "arm64"), ("mac", "aarch64"))
        with self.assertRaises(RuntimeError):
            launcher.adoptium_os_arch("FreeBSD", "riscv64")

    def test_existing_java25_is_reused_without_download(self):
        from unittest import mock

        fake_home = self.base / "system-jdk-25"
        fake_bin = fake_home / "bin" / ("java.exe" if os.name == "nt" else "java")
        fake_bin.parent.mkdir(parents=True)
        fake_bin.write_text("stub")
        os.environ["JAVA_HOME"] = str(fake_home)

        def fake_major(path):
            return 25 if Path(path) == fake_bin else None

        def forbidden(url):
            raise AssertionError("existing Java 25 must be reused, no download")

        with mock.patch.object(launcher, "java_major_of", fake_major), \
                mock.patch.object(launcher.shutil, "which", return_value=None):
            home = launcher.ensure_java(self.layout, fetcher=forbidden, json_fetcher=forbidden)
            self.assertEqual(home, fake_home)
            self.assertTrue(launcher.java_ready(self.layout))

    def test_extract_jdk_zip_windows_layout(self):
        import zipfile as zipmod

        archive = self.base / "jdk-25.zip"
        with zipmod.ZipFile(archive, "w") as zf:
            zf.writestr("jdk-25.0.1/bin/java.exe", b"MZ-stub")
            zf.writestr("jdk-25.0.1/bin/javac.exe", b"MZ-stub")
            zf.writestr("jdk-25.0.1/lib/release", b"JAVA_VERSION=\"25\"")
        dest = self.base / "extracted-zip"
        home = launcher._extract_jdk(archive, dest)
        self.assertTrue((home / "bin" / "java.exe").is_file())
        self.assertEqual(home.name, "jdk-25.0.1")

    def test_ensure_java_windows_arm64_falls_back_to_x64(self):
        if os.name == "nt":
            self.skipTest("fake JDK is a POSIX shell script stub")
        import hashlib
        import urllib.error
        from unittest import mock

        _which_patch = mock.patch.object(launcher.shutil, "which", return_value=None)
        _which_patch.start()
        self.addCleanup(_which_patch.stop)

        tar_bytes = self._fake_jdk_tar()
        sha256 = hashlib.sha256(tar_bytes).hexdigest()
        seen_arches = []

        def json_fetcher(url):
            seen_arches.append(url)
            if "architecture=aarch64" in url:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            self.assertIn("architecture=x64", url)
            self.assertIn("os=windows", url)
            return [{"release_name": "jdk-25.0.1+2", "binaries": [{"package": {
                "name": "jdk-25.0.1.zip",
                "link": "https://example.invalid/jdk-25.0.1.zip",
                "checksum": sha256, "size": len(tar_bytes),
            }}]}]

        def fetcher(url):
            self.assertEqual(url, "https://example.invalid/jdk-25.0.1.zip")
            return tar_bytes

        with mock.patch.object(
            launcher, "_adoptium_os_arch", return_value=("windows", "aarch64")
        ):
            home = launcher.ensure_java(
                self.layout, fetcher=fetcher, json_fetcher=json_fetcher)
        self.assertEqual(home, self.layout.java_dir)
        self.assertEqual(len(seen_arches), 2)  # ARM64 tried, x64 fallback used

    def test_install_game_copies_prepare_payload(self):
        root = self.base / "src"
        parity = root / "mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity"
        parity.mkdir(parents=True)
        (parity / "VanillaHeightmapOracle.java").write_text("package dev.cxwxthyo.parity;\n")
        bundle = root / "exporters/server/dev/cxwxthyo/parity"
        bundle.mkdir(parents=True)
        (bundle / "Helper.class").write_bytes(b"class")
        stage = self.base / "stage"
        stage.mkdir()
        game = stage / launcher.GAME_BIN_NAME
        game.write_text(STUB_GAME)
        prepare = stage / launcher.PREPARE_BIN_NAME
        prepare.write_text("#!/bin/sh\nexit 0\n")
        source = launcher.GameSource(game=game, prepare=prepare, lock_file=None,
                                     description="test", root=root)
        launcher.install_game(self.layout, source)
        copied = self.layout.game_dir / "mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity/VanillaHeightmapOracle.java"
        self.assertTrue(copied.is_file(), copied)
        self.assertTrue((self.layout.game_dir / "exporters/server/dev/cxwxthyo/parity/Helper.class").is_file())

    def test_ensure_resources_passes_runtime_flags_to_prepare(self):
        if os.name == "nt":
            self.skipTest("stub prepare tool is a POSIX shebang script")
        stage = self.base / "stage"
        stage.mkdir()
        game = stage / launcher.GAME_BIN_NAME
        game.write_text(STUB_GAME)
        # Python stub prepare: record argv, then create the manifest in --output.
        prepare = stage / launcher.PREPARE_BIN_NAME
        prepare.write_text(
            "#!/usr/bin/env python3\n"
            "import json, sys, pathlib\n"
            "args = sys.argv[1:]\n"
            "pathlib.Path(__file__).with_name('prepare-args.json').write_text(json.dumps(args))\n"
            "out = pathlib.Path(args[args.index('--output') + 1])\n"
            "out.mkdir(parents=True, exist_ok=True)\n"
            f"(out / {launcher.RESOURCES_MANIFEST!r}).write_text('{{}}')\n"
            "print(json.dumps({'fraction': 1.0}))\n"
        )
        prepare.chmod(0o755)
        source = launcher.GameSource(game=game, prepare=prepare, lock_file=None,
                                     description="test")
        launcher.install_game(self.layout, source)
        mc_info = {"root": self.base / "mc", "server_jar": self.base / "mc/server.jar"}
        result = launcher.ensure_resources(
            self.layout, runtime=False, mc_info=mc_info, java_home=self.base / "jdk25")
        self.assertEqual(result, self.layout.resources)
        recorded = json.loads((self.layout.game_dir / "prepare-args.json").read_text())
        self.assertIn("--minecraft-dir", recorded)
        self.assertEqual(recorded[recorded.index("--minecraft-dir") + 1], str(self.base / "mc"))
        self.assertIn("--server-jar", recorded)
        self.assertIn("--java-home", recorded)
        self.assertEqual(recorded[recorded.index("--java-home") + 1], str(self.base / "jdk25"))

    def test_find_source_repo_finds_vendored_cxw_x_thyo(self):
        repo = self.base / "repo"
        game_root = repo / "cxw-x-thyo"
        (game_root / "crates/cxw-x-thyo-game").mkdir(parents=True)
        (game_root / "Cargo.toml").write_text("[workspace]\n")
        (game_root / "crates/cxw-x-thyo-game/Cargo.toml").write_text('[package]\nname="x"\n')
        start = repo / "cxw-x-thyo-launcher"
        start.mkdir()
        self.assertEqual(launcher.find_source_repo(start), game_root)

    def test_ely_profile_textures_skin_cape_and_slim(self):
        import base64

        payload = {"textures": {
            "SKIN": {"url": "https://textures.ely.by/textures/skin123",
                     "metadata": {"model": "slim"}},
            "CAPE": {"url": "https://textures.ely.by/textures/cape456"},
        }}
        value = base64.b64encode(json.dumps(payload).encode()).decode()

        def fake_get(url):
            if "/session/profile/" in url:
                return 200, json.dumps(
                    {"properties": [{"name": "textures", "value": value}]}).encode()
            if url.endswith("/skin123"):
                return 200, b"SKIN"
            if url.endswith("/cape456"):
                return 200, b"CAPE"
            return 404, b""

        got = launcher.fetch_ely_profile_textures(
            "069a79f4-44e9-4726-a5be-fca90e38aaf5", transport_get=fake_get)
        self.assertEqual(got, {"skin": b"SKIN", "cape": b"CAPE", "slim": True})
        self.assertEqual(
            launcher.fetch_ely_skin_png("069a79f444e94726a5befca90e38aaf5",
                                        transport_get=fake_get), b"SKIN")

    def test_ely_textures_use_direct_storage_urls(self):
        # Ely.by serves textures from direct storage URLs, not the
        # Mojang-style textures/<hash> host. The launcher must fetch
        # the URL from the profile as-is (like the game does).
        import base64

        payload = {"textures": {
            "SKIN": {"url": "http://ely.by/storage/skins/deadbeefcafe.png"},
            "CAPE": {"url": "http://ely.by/storage/cloaks/beefcafe01.png"},
        }}
        value = base64.b64encode(json.dumps(payload).encode()).decode()
        seen = []

        def fake_get(url):
            seen.append(url)
            if "/session/profile/" in url:
                return 200, json.dumps(
                    {"properties": [{"name": "textures", "value": value}]}).encode()
            if url == "http://ely.by/storage/skins/deadbeefcafe.png":
                return 200, b"SKIN"
            if url == "http://ely.by/storage/cloaks/beefcafe01.png":
                return 200, b"CAPE"
            return 404, b""

        got = launcher.fetch_ely_profile_textures(
            "069a79f444e94726a5befca90e38aaf5", transport_get=fake_get)
        self.assertEqual(got["skin"], b"SKIN")
        self.assertEqual(got["cape"], b"CAPE")
        self.assertIn("http://ely.by/storage/skins/deadbeefcafe.png", seen)
        self.assertFalse(any("textures.ely.by" in u for u in seen), seen)

    def test_locate_game_source_hint_needs_no_url(self):
        saved = os.environ.get(launcher.ENV_GAME_URL)
        os.environ.pop(launcher.ENV_GAME_URL, None)
        try:
            with self.assertRaises(RuntimeError) as ctx:
                launcher.locate_game_source(
                    start=self.base / "nowhere", allow_download=False, allow_build=False)
        finally:
            if saved is not None:
                os.environ[launcher.ENV_GAME_URL] = saved
        message = str(ctx.exception)
        self.assertIn("tidak butuh URL", message)
        self.assertNotIn("CXW_X_THYO_GAME_URL", message)
        self.assertIn("cxw-x-thyo", message)

    def test_skin_preview_renders_front_back_and_cape(self):
        from PIL import Image

        skin = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        paints = {"head": (200, 0, 0, 255), "torso": (0, 200, 0, 255),
                  "right_arm": (0, 0, 200, 255), "left_arm": (200, 200, 0, 255)}
        for name, color in paints.items():
            ox, oy, w, h, d = launcher._SKIN_PARTS[name]
            ww = 16 if name == "head" else 2 * d + 2 * w
            hh = 16 if name == "head" else h + d
            skin.paste(Image.new("RGBA", (ww, hh), color), (ox, oy))
        buf = io.BytesIO()
        skin.save(buf, "PNG")
        png = buf.getvalue()

        front = launcher.render_skin_preview(png, None, back=False)
        self.assertIsNotNone(front)
        # Viewer-left arm in front view is the character's right arm (blue).
        self.assertEqual(front.getpixel((2 * 7 + 3, 17 * 7 + 3)), (0, 0, 200, 255))
        back = launcher.render_skin_preview(png, None, back=True)
        self.assertNotEqual(front.tobytes(), back.tobytes())

        cape = Image.new("RGBA", (64, 32), (255, 0, 255, 255))
        cbuf = io.BytesIO()
        cape.save(cbuf, "PNG")
        back_cape = launcher.render_skin_preview(png, cbuf.getvalue(), back=True)
        self.assertEqual(back_cape.getpixel((8 * 7 + 3, 17 * 7 + 3)), (255, 0, 255, 255))

    def test_skin_3d_renders_views_poses_and_cape(self):
        from PIL import Image

        skin = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        colors = {"head": (200, 0, 0, 255), "torso": (0, 200, 0, 255),
                  "right_arm": (0, 0, 200, 255), "left_arm": (200, 200, 0, 255),
                  "right_leg": (200, 0, 200, 255), "left_leg": (0, 200, 200, 255)}
        for name, (_piv, _mn, _mx, (ox, oy), w, h, d) in launcher._PART_BOXES.items():
            skin.paste(Image.new("RGBA", (2 * d + 2 * w, h + d), colors[name]), (ox, oy))
        buf = io.BytesIO()
        skin.save(buf, "PNG")
        png = buf.getvalue()

        def opaque(img):
            return sum(1 for p in img.getdata() if p[3] > 0)

        front = launcher.render_skin_3d(png, None, yaw=0.0, width=400, height=400)
        self.assertIsNotNone(front)
        self.assertGreater(opaque(front), 5000)
        back = launcher.render_skin_3d(png, None, yaw=3.14159, width=400, height=400)
        side = launcher.render_skin_3d(png, None, yaw=1.5708, width=400, height=400)
        self.assertNotEqual(front.tobytes(), back.tobytes())
        self.assertNotEqual(front.tobytes(), side.tobytes())
        # Pan/zoom change the picture.
        panned = launcher.render_skin_3d(png, None, yaw=0.0, pan=(40, 0),
                                        width=400, height=400)
        self.assertNotEqual(front.tobytes(), panned.tobytes())
        # Walk cycle advances; sneak is shorter than standing.
        w1 = launcher.render_skin_3d(png, None, pose=launcher._animation_pose("jalan", 0.0),
                                    width=400, height=400)
        w2 = launcher.render_skin_3d(png, None, pose=launcher._animation_pose("jalan", 0.25),
                                    width=400, height=400)
        self.assertNotEqual(w1.tobytes(), w2.tobytes())
        sneak = launcher.render_skin_3d(png, None, pose=launcher._animation_pose("jongkok", 0.0),
                                       width=400, height=400)
        fh = front.split()[3].getbbox()
        sh = sneak.split()[3].getbbox()
        self.assertLess(sh[3] - sh[1], fh[3] - fh[1])
        # Every animation renders something.
        for name in launcher.SKIN_ANIMATIONS:
            img = launcher.render_skin_3d(
                png, None, yaw=-0.4, pose=launcher._animation_pose(name, 0.7),
                width=300, height=300)
            self.assertIsNotNone(img, name)
            self.assertGreater(opaque(img), 1000, name)
        # Cape shows in back view.
        cape = Image.new("RGBA", (64, 32), (255, 0, 255, 255))
        cbuf = io.BytesIO()
        cape.save(cbuf, "PNG")
        with_cape = launcher.render_skin_3d(png, cbuf.getvalue(), yaw=3.14159,
                                            width=400, height=400)
        magenta = sum(1 for p in with_cape.getdata()
                      if p[0] > 90 and p[2] > 90 and p[1] < 70 and p[3] > 200)
        self.assertGreater(magenta, 1000)

    def test_skin_3d_slim_model_and_overlay_layers(self):
        from PIL import Image

        skin = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        # Classic base parts (same painting helper as the 3D test above).
        colors = {"head": (200, 0, 0, 255), "torso": (0, 200, 0, 255),
                  "right_arm": (0, 0, 200, 255), "left_arm": (200, 200, 0, 255),
                  "right_leg": (200, 0, 200, 255), "left_leg": (0, 200, 200, 255)}
        for name, (_piv, _mn, _mx, (ox, oy), w, h, d) in launcher._PART_BOXES.items():
            skin.paste(Image.new("RGBA", (2 * d + 2 * w, h + d), colors[name]), (ox, oy))
        # Jacket overlay (torso second layer at (20,32)) in magenta: it must
        # render over the green base torso in a front 3D view.
        ox, oy = launcher._OVERLAY_ORIGINS["torso"]
        skin.paste(Image.new("RGBA", (24, 16), (255, 0, 255, 255)), (ox, oy))
        buf = io.BytesIO()
        skin.save(buf, "PNG")
        png = buf.getvalue()

        def opaque(img):
            return sum(1 for p in img.getdata() if p[3] > 0)

        front = launcher.render_skin_3d(png, None, yaw=0.0, width=400, height=400)
        self.assertIsNotNone(front)
        magenta = sum(1 for p in front.getdata()
                      if p[0] > 90 and p[2] > 90 and p[1] < 70 and p[3] > 200)
        self.assertGreater(magenta, 500)

        # Slim (Alex) arms render with the slim geometry and differ from classic.
        slim = launcher.render_skin_3d(png, None, yaw=0.0, width=400, height=400, slim=True)
        self.assertIsNotNone(slim)
        self.assertGreater(opaque(slim), 3000)
        self.assertNotEqual(front.tobytes(), slim.tobytes())
        flat_slim = launcher.render_skin_preview(png, None, back=False, slim=True)
        self.assertIsNotNone(flat_slim)

    def test_game_env_wires_custom_cape_only_when_present(self):
        os.environ.pop("CXW_X_THYO_OFFLINE_CAPE", None)
        self.assertNotIn("CXW_X_THYO_OFFLINE_CAPE", launcher.game_env())
        cape = self.base / "mycape.png"
        cape.write_bytes(b"png")
        launcher.save_settings({"cape_file": str(cape)})
        self.assertEqual(launcher.game_env()["CXW_X_THYO_OFFLINE_CAPE"], str(cape))
        cape.unlink()
        self.assertNotIn("CXW_X_THYO_OFFLINE_CAPE", launcher.game_env())

    def test_minecraft_ready_detects_missing_asset_object(self):
        fetcher, calls, (_c, _s, _l, obj_a) = self._fake_minecraft()
        launcher.ensure_minecraft(self.layout, fetcher=fetcher)
        self.assertTrue(launcher.minecraft_ready(self.layout))
        ha = self.sha1(obj_a)
        victim = self.layout.minecraft_dir / "assets/objects" / ha[:2] / ha
        victim.unlink()
        self.assertFalse(launcher.minecraft_ready(self.layout))
        before = list(calls)
        launcher.ensure_minecraft(self.layout, fetcher=fetcher)
        self.assertTrue(launcher.minecraft_ready(self.layout))
        self.assertIn(f"https://resources.download.minecraft.net/{ha[:2]}/{ha}",
                      calls[len(before):])

    def test_locate_builds_from_vendored_source_with_fake_cargo(self):
        if os.name == "nt":
            self.skipTest("fake cargo is a POSIX shell script stub")
        repo = self.base / "repo"
        game_root = repo / "cxw-x-thyo"
        (game_root / "crates/cxw-x-thyo-game").mkdir(parents=True)
        (game_root / "crates/cxw-x-thyo-prepare").mkdir(parents=True)
        (game_root / "Cargo.toml").write_text("[workspace]\n")
        (game_root / "crates/cxw-x-thyo-game/Cargo.toml").write_text('[package]\nname="x"\n')
        (game_root / "research-lock.json").write_text('{"minecraft":{"version":"26.3"}}\n')
        launcher_dir = repo / "cxw-x-thyo-launcher"
        launcher_dir.mkdir()
        bindir = self.base / "bin"
        bindir.mkdir()
        cargo = bindir / "cargo"
        cargo.write_text(
            "#!/bin/sh\n"
            "mkdir -p target/release\n"
            "printf '#!/bin/sh\\nexit 0\\n' > target/release/cxw-x-thyo\n"
            "printf '#!/bin/sh\\nexit 0\\n' > target/release/cxw-x-thyo-prepare\n"
            "chmod +x target/release/cxw-x-thyo target/release/cxw-x-thyo-prepare\n"
        )
        cargo.chmod(0o755)
        saved_path = os.environ.get("PATH", "")
        os.environ["PATH"] = str(bindir) + os.pathsep + saved_path
        try:
            source = launcher.locate_game_source(start=launcher_dir, allow_download=False)
        finally:
            os.environ["PATH"] = saved_path
        self.assertEqual(source.root, game_root)
        self.assertEqual(source.game, game_root / "target/release/cxw-x-thyo")
        self.assertTrue(source.prepare.is_file())

    def test_locate_downloads_release_package_as_fallback(self):
        import zipfile as zipmod
        from unittest import mock

        def fake_urlretrieve(url, dest):
            self.assertIn("releases/latest/download", url)
            with zipmod.ZipFile(dest, "w") as zf:
                zf.writestr(f"bundle/game/{launcher.GAME_BIN_NAME}", "#!/bin/sh\nexit 0\n")
                zf.writestr(f"bundle/game/{launcher.PREPARE_BIN_NAME}", "#!/bin/sh\nexit 0\n")
                zf.writestr("bundle/research-lock.json", "{}")
                zf.writestr("bundle/mods/cxw-x-thyo/keep.txt", "x")

        saved = {k: os.environ.pop(k, None) for k in
                 (launcher.ENV_GAME_URL, launcher.ENV_GAME_BIN, launcher.ENV_OFFLINE)}
        try:
            with mock.patch.object(launcher.urllib.request, "urlretrieve", fake_urlretrieve):
                source = launcher.locate_game_source(
                    start=self.base / "nowhere", allow_build=False)
        finally:
            for key, value in saved.items():
                if value is not None:
                    os.environ[key] = value
        self.assertEqual(source.game.name, launcher.GAME_BIN_NAME)
        self.assertIsNotNone(source.prepare)
        self.assertEqual(source.root.name, "bundle")
        self.assertTrue((source.root / "research-lock.json").is_file())

    def test_vendored_tree_is_cxw_x_thyo(self):
        game_cargo = (ROOT / "cxw-x-thyo/crates/cxw-x-thyo-game/Cargo.toml").read_text()
        prepare_cargo = (ROOT / "cxw-x-thyo/crates/cxw-x-thyo-prepare/Cargo.toml").read_text()
        self.assertIn('name = "cxw-x-thyo-game"', game_cargo)
        self.assertIn('name = "cxw-x-thyo"', game_cargo)
        self.assertIn('name = "cxw-x-thyo-prepare"', prepare_cargo)
        for text in (game_cargo, prepare_cargo):
            self.assertNotIn("CxW Rust", text)
            self.assertNotIn("cxw-rust", text)
        parity = ROOT / "cxw-x-thyo/mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity"
        self.assertTrue(parity.is_dir())
        self.assertTrue((ROOT / "cxw-x-thyo/research-lock.json").is_file())


if __name__ == "__main__":
    unittest.main()
