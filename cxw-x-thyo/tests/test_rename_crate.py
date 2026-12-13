"""Crate renames must not rename player data paths or the separate registry repo."""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("rename_crate", Path(__file__).resolve().parents[1] / "tools/rename_crate.py")
rename = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rename)


class RenameCrateTests(unittest.TestCase):
    def test_manifest_and_crate_paths_change_without_touching_player_paths(self):
        source = '''[package]
name = "cxw-x-thyo-mods"
[dependencies]
cxw-x-thyo-mods = { path = "../cxw-x-thyo-mods" }
[dev-dependencies.cxw-x-thyo-mods]
path = "../crates/cxw-x-thyo-mods"
# Put files in cxw-x-thyo-mods/ and enable them in cxw-x-thyo-mods.txt.
'''
        expected = '''[package]
name = "cxw-x-thyo-mod-package"
[dependencies]
cxw-x-thyo-mod-package = { path = "../cxw-x-thyo-mod-package" }
[dev-dependencies.cxw-x-thyo-mod-package]
path = "../crates/cxw-x-thyo-mod-package"
# Put files in cxw-x-thyo-mods/ and enable them in cxw-x-thyo-mods.txt.
'''
        self.assertEqual(rename.rewrite("crates/cxw-x-thyo-mods/Cargo.toml", source), expected)
        self.assertEqual(rename.destination("crates/cxw-x-thyo-mods/tests/file.hmod"),
                         "crates/cxw-x-thyo-mod-package/tests/file.hmod")
        self.assertEqual(rename.destination("crates/cxw-x-thyo-mods-other/src/lib.rs"),
                         "crates/cxw-x-thyo-mods-other/src/lib.rs")
        self.assertEqual(rename.rewrite("crates/cxw-x-thyo-mod-registry/tests/submit.rs", '../cxw-x-thyo-mods/tests/index'),
                         '../cxw-x-thyo-mod-package/tests/index')

    def test_rust_library_identifiers_and_link_arguments_change(self):
        source = '''use cxw_x_thyo_mods::{Content, Side};
mod cxw_x_thyo_mods { fn fixture() {} }
let link = "cxw_x_thyo_mods={}";
let module = cxw_x_thyo_mods::Package;
fn cxw_x_thyo_mods_test_name() {}
let folder = "cxw-x-thyo-mods";
let registry = "https://github.com/cocoxwho-thedev/ThyoMC-Launcher";
'''
        expected = '''use cxw_x_thyo_mod_package::{Content, Side};
mod cxw_x_thyo_mod_package { fn fixture() {} }
let link = "cxw_x_thyo_mod_package={}";
let module = cxw_x_thyo_mod_package::Package;
fn cxw_x_thyo_mods_test_name() {}
let folder = "cxw-x-thyo-mods";
let registry = "https://github.com/cocoxwho-thedev/ThyoMC-Launcher";
'''
        self.assertEqual(rename.rewrite("launcher/src/native_mods/prebuilt.rs", source), expected)

    def test_generated_manifest_packages_do_not_rename_player_or_negative_strings(self):
        source = '''for name in [
    "cxw-x-thyo-mods",
] { let dependency = path_dep(&format!("../{name}")); }
let folder = "cxw-x-thyo-mods";
assert!(!dependencies.contains_key("cxw-x-thyo-mods"));
'''
        expected = '''for name in [
    "cxw-x-thyo-mod-package",
] { let dependency = path_dep(&format!("../{name}")); }
let folder = "cxw-x-thyo-mods";
assert!(!dependencies.contains_key("cxw-x-thyo-mods"));
'''
        self.assertEqual(rename.rewrite("launcher/src/native_mods/api.rs", source), expected)
        self.assertEqual(rename.rewrite("launcher/src/export.rs", source), source)

    @unittest.skipUnless(shutil.which("rustfmt"), "requires rustfmt")
    def test_verify_rejects_an_unchanged_file_that_still_needs_the_mapping(self):
        with TemporaryDirectory() as directory, patch.object(rename, "ROOT", Path(directory)):
            crate = rename.ROOT / rename.OLD_PATH
            crate.mkdir(parents=True)
            (crate / "Cargo.toml").write_text('[package]\nname = "cxw-x-thyo-mods"\n')
            consumer = rename.ROOT / "consumer.rs"
            consumer.write_text("use cxw_x_thyo_mods::Manifest;\n")
            rename.run("git", "init", "-q")
            rename.run("git", "add", "--", rename.OLD_PATH, "consumer.rs")
            rename.run("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                       "commit", "-qm", "Baseline")
            rename.run("git", "mv", rename.OLD_PATH, rename.NEW_PATH)
            (rename.ROOT / rename.NEW_PATH / "Cargo.toml").write_text(
                '[package]\nname = "cxw-x-thyo-mod-package"\n', newline="\n")
            with self.assertRaisesRegex(AssertionError, "unexpected content change: consumer.rs"):
                rename.verify("HEAD")
            consumer.write_text("use cxw_x_thyo_mod_package::Manifest;\n", newline="\n")
            with redirect_stdout(io.StringIO()):
                rename.verify("HEAD")

    def test_book_filters_and_translations_obey_the_boundary(self):
        source = '{{#include ../../crates/cxw-x-thyo-mods/src/lib.rs}}\n(crates/cxw-x-thyo-mods)\ncrates/cxw-x-thyo-mods/**\n'
        expected = '{{#include ../../crates/cxw-x-thyo-mod-package/src/lib.rs}}\n(crates/cxw-x-thyo-mod-package)\ncrates/cxw-x-thyo-mod-package/**\n'
        self.assertEqual(rename.rewrite("docs/modding/src/reference.md", source), expected)
        translation = '{"native.mods": "In cxw-x-thyo-mods; internal type cxw_x_thyo_mods::Package"}'
        self.assertEqual(rename.rewrite("crates/cxw-x-thyo-client/assets/cxw/lang/en_us.json", translation), translation)
        self.assertEqual(rename.rewrite("roadmap/roadmap.toml", 'dev = "cxw-x-thyo-mods/native/"'),
                         'dev = "cxw-x-thyo-mods/native/"')


if __name__ == "__main__":
    unittest.main()
