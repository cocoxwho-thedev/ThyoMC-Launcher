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
        self.assertEqual(state["launcher_version"], "1.0.0")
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
            {"tag_name": "v1.1.0", "name": "Rilis 1.1", "html_url": "https://example.invalid/r"}
        )
        self.assertTrue(newer["update_available"])
        self.assertEqual(newer["latest_version"], "1.1.0")
        same = launcher.parse_release({"tag_name": "1.0.0"})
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
        self.stub_game = self.stub_dir / "target" / "release" / "cxw-rust-system"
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
                self.assertEqual(deb_path.name, f"cxw-x-thyo-launcher_1.0.0_{arch}.deb")
                self.assertEqual(
                    tar_path.name, f"cxw-x-thyo-launcher-1.0.0-linux-{arch}.zip"
                )
                members = _read_ar(deb_path)
                self.assertEqual(set(members), {"debian-binary", "control.tar.gz", "data.tar.gz"})
                self.assertEqual(members["debian-binary"], b"2.0\n")
                with tarfile.open(
                    fileobj=io.BytesIO(gzip.decompress(members["control.tar.gz"]))
                ) as tf:
                    control_text = tf.extractfile("./control").read().decode()
                self.assertIn("Package: cxw-x-thyo-launcher", control_text)
                self.assertIn("Version: 1.0.0", control_text)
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
                    "./usr/lib/cxw-x-thyo/game/cxw-rust-system",
                ):
                    self.assertIn(expected, data, expected)
                self.assertTrue(data["./usr/bin/cxw-x-thyo-launcher"].mode & 0o111)

                import zipfile

                with zipfile.ZipFile(tar_path) as zf:
                    names = zf.namelist()
                    readme = zf.read(
                        f"cxw-x-thyo-launcher-1.0.0-linux-{arch}/README.txt"
                    ).decode()
                    banner_blob = zf.read(
                        f"cxw-x-thyo-launcher-1.0.0-linux-{arch}/assets/rust.png"
                    )
                    sh_info = zf.getinfo(
                        f"cxw-x-thyo-launcher-1.0.0-linux-{arch}/cxw-x-thyo-launcher.sh"
                    )
                self.assertTrue((sh_info.external_attr >> 16) & 0o111)
                self.assertTrue(
                    any(n.endswith("/cxw-x-thyo-launcher.sh") for n in names), names
                )
                self.assertTrue(any(n.endswith("/game/cxw-rust-system") for n in names))
                self.assertTrue(any(n.endswith("/research-lock.json") for n in names), names)
                self.assertEqual(banner_blob, (ROOT / "wallp" / "rust.png").read_bytes())
                self.assertIn("CxW X Thyo", readme)
                self.assertIn("ThyoMC Launcher", readme)

    def test_macos_tarball_layout_and_icon(self):
        import zipfile

        built = builder.build_all(("x86_64",), self.stub_game, None, self.out, os_name="macos")
        tar_path = built[0]
        self.assertEqual(
            tar_path.name, "cxw-x-thyo-launcher-1.0.0-macos-x86_64.zip"
        )
        app = "cxw-x-thyo-launcher-1.0.0-macos-x86_64/ThyoMC Launcher.app"
        with zipfile.ZipFile(tar_path) as zf:
            names = zf.namelist()
            plist = zf.read(f"{app}/Contents/Info.plist").decode()
            icns = zf.read(f"{app}/Contents/Resources/AppIcon.icns")
            wrapper = zf.getinfo(f"{app}/Contents/MacOS/ThyoMC-Launcher")
        self.assertIn(f"{app}/Contents/Resources/game/cxw-rust-system", names)
        self.assertIn(f"{app}/Contents/Resources/launcher.py", names)
        self.assertIn("<string>ThyoMC Launcher</string>", plist)
        self.assertIn("<string>AppIcon</string>", plist)
        self.assertTrue((wrapper.external_attr >> 16) & 0o111)
        self.assertTrue(icns.startswith(b"icns"))
        self.assertIn(b"ic10", icns)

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


if __name__ == "__main__":
    unittest.main()
