import importlib.util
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

    def test_check_cli_cannot_write_a_new_version(self):
        script = Path(module.__file__)
        cask_path = script.parents[1] / "Casks/maccurrent.rb"
        original = cask_path.read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            import json
            manifest_path = Path(temporary) / "manifest.json"
            manifest_path.write_text(json.dumps(self.manifest()))
            result = subprocess.run([sys.executable, str(script), str(manifest_path), "--expected-version", "1.2.0.104", "--check"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('"written": false', result.stdout)
        self.assertEqual(cask_path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
