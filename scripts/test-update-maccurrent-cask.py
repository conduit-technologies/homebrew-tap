import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("update_cask", Path(__file__).with_name("update-maccurrent-cask.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ManifestTests(unittest.TestCase):
    def manifest(self, version="1.2.0.104"):
        return {"channel": "direct", "version": version, "betaExpiresAt": None,
                "artifacts": {"dmg": {"url": f"https://downloads.maccurrent.com/releases/direct/{version}/macCurrent-{version}.dmg",
                                      "sha256": "a" * 64}}}

    def cask(self, version="1.2.0.68", checksum="b" * 64):
        return f'cask "maccurrent" do\n  version "{version}"\n  sha256 "{checksum}"\n  auto_updates true\nend\n'

    def test_exact_published_version_and_checksum_preserves_other_content(self):
        result = module.update(self.manifest(), self.cask(), "1.2.0.104")
        self.assertEqual(result, self.cask("1.2.0.104", "a" * 64))

    def test_identical_manifest_is_an_idempotent_noop(self):
        original = self.cask("1.2.0.104", "a" * 64)
        self.assertEqual(module.update(self.manifest(), original, "1.2.0.104"), original)

    def test_explicit_expected_version_cannot_follow_a_later_release(self):
        for expected in ["1.2.0.103", "1.2.0.105", "", "../latest", None]:
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                module.update(self.manifest(), self.cask(), expected)

    def test_rejects_mutable_url_foreign_host_and_invalid_checksum(self):
        for field, value in [("url", "https://downloads.maccurrent.com/releases/direct/latest/macCurrent.dmg"),
                             ("url", "https://example.com/app.dmg"), ("sha256", ":no_check"), ("sha256", None)]:
            with self.subTest(field=field, value=value):
                manifest = self.manifest()
                manifest["artifacts"]["dmg"][field] = value
                with self.assertRaises(ValueError):
                    module.update(manifest, self.cask(), "1.2.0.104")

    def test_rejects_expiring_or_unpublished_channels(self):
        for field, value in [("channel", "beta"), ("releaseChannel", "private"),
                             ("betaExpiresAt", "2026-12-01"), ("version", "../latest")]:
            with self.subTest(field=field):
                manifest = self.manifest()
                manifest[field] = value
                with self.assertRaises(ValueError):
                    module.update(manifest, self.cask(), "1.2.0.104")

    def test_rejects_stale_manifest_changed_bytes_and_equivalent_version_alias(self):
        for previous, checksum in [("1.2.0.105", "b" * 64), ("1.2.0.104", "b" * 64),
                                    ("1.2.0.104.0", "a" * 64)]:
            with self.subTest(previous=previous), self.assertRaises(ValueError):
                module.update(self.manifest(), self.cask(previous, checksum), "1.2.0.104")

    def test_rejects_missing_duplicate_or_invalid_existing_authority(self):
        for cask in ["", self.cask() + '  version "1.2.0.69"\n',
                     self.cask() + '  sha256 "' + "c" * 64 + '"\n',
                     self.cask() + '  version "invalid"\n', self.cask(checksum="invalid")]:
            with self.subTest(cask=cask), self.assertRaises(ValueError):
                module.update(self.manifest(), cask, "1.2.0.104")

    def check_cli_in_frozen_fixture(self, source_script):
        # The script derives its cask path from __file__. Run a copied script in
        # a frozen checkout so future real releases never become test inputs.
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary)
            script = fixture / "scripts/update-maccurrent-cask.py"
            script.parent.mkdir()
            script.write_bytes(source_script.read_bytes())
            cask_path = fixture / "Casks/maccurrent.rb"
            cask_path.parent.mkdir()
            cask_path.write_text(self.cask())
            original = cask_path.read_bytes()
            manifest_path = fixture / "manifest.json"
            manifest_path.write_text(json.dumps(self.manifest()))
            result = subprocess.run([sys.executable, str(script), str(manifest_path), "--expected-version", "1.2.0.104", "--check"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {"version": "1.2.0.104", "changed": True, "written": False})
            self.assertEqual(cask_path.read_bytes(), original)

    def test_check_cli_cannot_write_a_new_version(self):
        source_script = Path(module.__file__)
        source_cask = source_script.parents[1] / "Casks/maccurrent.rb"
        original = source_cask.read_bytes()
        self.check_cli_in_frozen_fixture(source_script)
        self.assertEqual(source_cask.read_bytes(), original)

    def test_check_cli_fixture_is_independent_of_current_or_later_source_releases(self):
        for source_version in ["1.2.0.104", "1.2.0.105"]:
            with self.subTest(source_version=source_version), tempfile.TemporaryDirectory() as temporary:
                source_checkout = Path(temporary)
                source_script = source_checkout / "scripts/update-maccurrent-cask.py"
                source_script.parent.mkdir()
                source_script.write_bytes(Path(module.__file__).read_bytes())
                source_cask = source_checkout / "Casks/maccurrent.rb"
                source_cask.parent.mkdir()
                source_cask.write_text(self.cask(source_version, "c" * 64))
                original = source_cask.read_bytes()
                self.check_cli_in_frozen_fixture(source_script)
                self.assertEqual(source_cask.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
