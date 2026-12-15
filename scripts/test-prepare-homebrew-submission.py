import copy
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request

spec = importlib.util.spec_from_file_location("prepare_submission", Path(__file__).with_name("prepare-homebrew-submission.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
SOURCE_CASK = module.ROOT / "Casks/maccurrent.rb"


def frozen_fixture_root(parent, source_cask):
    # Retain the full current definition and its safeguards, but freeze release
    # authority so mocked .104 manifests never compare with real release bytes.
    cask, versions = re.subn(r'^  version "[^\"]+"$', '  version "1.2.0.68"', source_cask, flags=re.M)
    cask, checksums = re.subn(r'^  sha256 "[^\"]+"$', '  sha256 "' + "b" * 64 + '"', cask, flags=re.M)
    if versions != 1 or checksums != 1:
        raise AssertionError("The full fixture needs one version and checksum")
    root = (Path(parent) / "fixture-tap").resolve()
    path = root / "Casks/maccurrent.rb"
    path.parent.mkdir(parents=True)
    path.write_text(cask)
    return root


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        self.source_cask = SOURCE_CASK.read_bytes()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        fixture = frozen_fixture_root(temporary.name, self.source_cask.decode())
        root_patch = patch.object(module, "ROOT", fixture)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        public_patch = patch.object(module, "open_public", side_effect=AssertionError("Tests must mock network access"))
        public_patch.start()
        self.addCleanup(public_patch.stop)
        self.addCleanup(lambda: self.assertEqual(SOURCE_CASK.read_bytes(), self.source_cask))

    def manifest(self):
        return {"channel": "direct", "version": "1.2.0.104", "betaExpiresAt": None,
                "artifacts": {"dmg": {"url": "https://downloads.maccurrent.com/releases/direct/1.2.0.104/macCurrent-1.2.0.104.dmg", "sha256": "a" * 64}}}

    def official(self):
        return {"token": "maccurrent", "full_token": "maccurrent", "tap": "homebrew/cask",
                "version": "1.2.0.104", **self.manifest()["artifacts"]["dmg"], "variations": {}}

    def test_public_release_requires_both_manifests_and_actual_matching_bytes(self):
        with patch.object(module, "fetch_json", return_value=self.manifest()) as fetch, patch.object(module, "hash_public_artifact", return_value=("a" * 64, 123)):
            result = module.verify_public_release(self.manifest(), "1.2.0.104")
        self.assertEqual(result["sizeBytes"], 123)
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [f"{module.PUBLIC_ROOT}/latest.json", f"{module.PUBLIC_ROOT}/1.2.0.104/latest.json"])

    def test_unpublished_wrong_version_changed_checksum_and_empty_artifact_fail_closed(self):
        for change in ["unpublished", "version", "checksum", "empty"]:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                manifest = self.manifest()
                published = copy.deepcopy(manifest)
                if change == "version":
                    published["version"] = "1.2.0.105"
                output = Path(temporary) / "staged"
                with patch.object(module, "fetch_json", side_effect=ValueError("404") if change == "unpublished" else None, return_value=published), patch.object(module, "hash_public_artifact", return_value=("b" * 64 if change == "checksum" else "a" * 64, 0 if change == "empty" else 123)):
                    with self.assertRaises(ValueError):
                        module.prepare(manifest, "1.2.0.104", output)
                self.assertFalse(output.exists())

    def test_official_candidate_is_staged_outside_the_checkout_without_editing_live_cask(self):
        original = (module.ROOT / "Casks/maccurrent.rb").read_bytes()
        with tempfile.TemporaryDirectory() as temporary, patch.object(module, "fetch_json", return_value=self.manifest()), patch.object(module, "hash_public_artifact", return_value=("a" * 64, 123)):
            output = Path(temporary) / "staged"
            plan = module.prepare(self.manifest(), "1.2.0.104", output)
            self.assertIn('version "1.2.0.104"', (output / "Casks/m/maccurrent.rb").read_text())
            self.assertFalse((output / "tap_migrations.json").exists())
            self.assertFalse(plan["submitted"])
        self.assertEqual((module.ROOT / "Casks/maccurrent.rb").read_bytes(), original)

    def test_staging_fixture_is_independent_of_current_or_later_source_releases(self):
        for source_version in ["1.2.0.104", "1.2.0.105"]:
            with self.subTest(source_version=source_version), tempfile.TemporaryDirectory() as temporary:
                source_checkout = Path(temporary) / "source-tap"
                source_path = source_checkout / "Casks/maccurrent.rb"
                source_path.parent.mkdir(parents=True)
                source_cask = re.sub(r'^  version "[^\"]+"$', f'  version "{source_version}"', self.source_cask.decode(), flags=re.M)
                source_cask = re.sub(r'^  sha256 "[^\"]+"$', '  sha256 "' + "c" * 64 + '"', source_cask, flags=re.M)
                source_path.write_text(source_cask)
                original = source_path.read_bytes()
                fixture = frozen_fixture_root(Path(temporary) / "execution", source_path.read_text())
                with patch.object(module, "ROOT", fixture), patch.object(module, "fetch_json", return_value=self.manifest()), patch.object(module, "hash_public_artifact", return_value=("a" * 64, 123)):
                    output = Path(temporary) / "staged"
                    module.prepare(self.manifest(), "1.2.0.104", output)
                    self.assertIn('version "1.2.0.104"', (output / "Casks/m/maccurrent.rb").read_text())
                self.assertEqual(source_path.read_bytes(), original)

    def test_migration_is_prepared_only_for_the_matching_live_official_cask(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(module, "fetch_json", side_effect=[self.manifest(), self.manifest(), self.official()]), patch.object(module, "hash_public_artifact", return_value=("a" * 64, 123)):
            output = Path(temporary) / "staged"
            plan = module.prepare(self.manifest(), "1.2.0.104", output, True)
            self.assertEqual(json.loads((output / "tap_migrations.json").read_text()), {"maccurrent": "homebrew/cask/maccurrent"})
            self.assertFalse(plan["migration"]["liveTapDeleted"])
            self.assertTrue((module.ROOT / "Casks/maccurrent.rb").exists())

    def test_official_identity_payload_and_variant_drift_prevent_migration(self):
        for field, value in [("token", "other"), ("tap", "vendor/tap"), ("full_token", "vendor/tap/maccurrent"),
                             ("version", "1.2.0.68"), ("disabled", True), ("sha256", "b" * 64), ("url", "https://example.com/app.dmg"),
                             ("variations", {"arm64": {"sha256": "b" * 64}})]:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                official = self.official()
                official[field] = value
                output = Path(temporary) / "staged"
                with patch.object(module, "fetch_json", side_effect=[self.manifest(), self.manifest(), official]), patch.object(module, "hash_public_artifact", return_value=("a" * 64, 123)):
                    with self.assertRaises(ValueError):
                        module.prepare(self.manifest(), "1.2.0.104", output, True)
                self.assertFalse(output.exists())

    def test_staging_cannot_overwrite_checkout_or_prior_evidence(self):
        for output in [module.ROOT, module.ROOT / "staging"]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                module.prepare(self.manifest(), "1.2.0.104", output)
        with tempfile.TemporaryDirectory() as temporary, self.assertRaises(ValueError):
            module.prepare(self.manifest(), "1.2.0.104", Path(temporary))

    def test_json_response_is_bounded_without_content_length(self):
        self.assertEqual(module.read_limited(io.BytesIO(b"abc"), 3), b"abc")
        with self.assertRaises(ValueError):
            module.read_limited(io.BytesIO(b"abcd"), 3)

    def test_foreign_or_non_https_redirect_is_rejected_before_following_it(self):
        redirect = module.SameHostHTTPSRedirects()
        request = Request("https://downloads.maccurrent.com/releases/direct/latest.json")
        for url in ["https://example.com/latest.json", "http://downloads.maccurrent.com/latest.json"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                redirect.redirect_request(request, None, 302, "Found", {}, url)

    def test_artifact_hashing_has_a_stream_size_limit(self):
        with patch.object(module, "open_public", return_value=io.BytesIO(b"abcd")), patch.object(module, "MAX_DMG_BYTES", 3):
            with self.assertRaises(ValueError):
                module.hash_public_artifact(self.manifest()["artifacts"]["dmg"]["url"])


if __name__ == "__main__":
    unittest.main()
