import ctypes
import errno
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("distribution_guards", Path(__file__).with_name("qualification") / "distribution-guards.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class DistributionGuardTests(unittest.TestCase):
    def manifest(self):
        return {"channel": "direct", "version": "1.2.0.104", "betaExpiresAt": None,
                "artifacts": {"dmg": {"url": "https://downloads.maccurrent.com/releases/direct/1.2.0.104/macCurrent-1.2.0.104.dmg", "sha256": "a" * 64}}}

    def metadata(self):
        return {"casks": [{"token": "maccurrent", "full_token": "conduit-technologies/tap/maccurrent", "tap": "conduit-technologies/tap",
                           "version": "1.2.0.104", **self.manifest()["artifacts"]["dmg"], "installed": []}]}

    def test_interpreted_metadata_binds_exact_identity_version_url_and_checksum(self):
        self.assertEqual(module.validate_cask_metadata(self.metadata(), self.manifest(), "1.2.0.104")["full_token"], "conduit-technologies/tap/maccurrent")
        for field, value in [("token", "other"), ("full_token", "other/tap/maccurrent"), ("tap", "other/tap"),
                             ("version", "1.2.0.68"), ("url", "https://example.com/app.dmg"), ("sha256", "b" * 64)]:
            with self.subTest(field=field):
                metadata = self.metadata()
                metadata["casks"][0][field] = value
                with self.assertRaises(ValueError):
                    module.validate_cask_metadata(metadata, self.manifest(), "1.2.0.104")

    def test_comments_and_unrelated_entries_cannot_satisfy_interpreted_release_authority(self):
        metadata = self.metadata()
        metadata["casks"][0]["version"] = "1.2.0.68"
        metadata["casks"][0]["sha256"] = "b" * 64
        metadata["casks"][0]["caveats"] = '  version "1.2.0.104"; sha256 "' + "a" * 64 + '"'
        with self.assertRaises(ValueError):
            module.validate_cask_metadata(metadata, self.manifest(), "1.2.0.104")
        for document in [{}, {"casks": []}, {"casks": [self.metadata()["casks"][0]] * 2}]:
            with self.subTest(document=document), self.assertRaises(ValueError):
                module.validate_cask_metadata(document, self.manifest(), "1.2.0.104")

    def test_expected_version_is_independent_of_interpreted_or_downloaded_data(self):
        with self.assertRaises(ValueError):
            module.validate_cask_metadata(self.metadata(), self.manifest(), "1.2.0.105")

    def test_metadata_cli_rejects_misleading_comment_without_running_brew_or_installing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path = root / "manifest.json"
            metadata_path = root / "metadata.json"
            manifest_path.write_text(json.dumps(self.manifest()))
            for valid in [True, False]:
                metadata = self.metadata()
                if not valid:
                    metadata["casks"][0]["version"] = "1.2.0.68"
                    metadata["comment"] = 'version "1.2.0.104" ' + "a" * 64
                metadata_path.write_text(json.dumps(metadata))
                result = subprocess.run([sys.executable, module.__file__, "--metadata", str(metadata_path),
                                         "--manifest", str(manifest_path), "--expected-version", "1.2.0.104"],
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode == 0, valid, result.stderr)

    def native_fixture(self, directory):
        tool = Path(directory) / "sparkle"
        tool.write_text("native-tool-fixture")
        tool.chmod(0o755)
        return tool

    def fake_commands(self, lipo_status=0):
        calls = []
        def run(argv, check=True, timeout=None):
            calls.append((argv, timeout))
            if argv[0] == "/usr/bin/lipo":
                return subprocess.CompletedProcess(argv, lipo_status, "", "missing native slice" if lipo_status else "")
            raise AssertionError("The guard must not execute the tool, shell sysctl, or any installer")
        return run, calls

    def test_native_tool_requires_host_slice_and_explicit_arch_launch_on_both_cpus(self):
        for architecture in ["arm64", "x86_64"]:
            with self.subTest(architecture=architecture), tempfile.TemporaryDirectory() as temporary:
                tool = self.native_fixture(temporary)
                run, calls = self.fake_commands()
                result = module.verify_native_sparkle(architecture, tool, run, lambda: 0)
                self.assertEqual(result["command"], ["/usr/bin/arch", f"-{architecture}", str(tool.resolve())])
                self.assertEqual(calls[0][0], ["/usr/bin/lipo", str(tool.resolve()), "-verify_arch", architecture])
                self.assertTrue(all(timeout == 30 for _, timeout in calls))

    def test_rosetta_and_missing_native_tool_slice_fail_before_any_upgrade(self):
        with tempfile.TemporaryDirectory() as temporary:
            tool = self.native_fixture(temporary)
            for translated, lipo_status in [(1, 0), (0, 1)]:
                with self.subTest(translated=translated, lipo_status=lipo_status):
                    run, calls = self.fake_commands(lipo_status)
                    with self.assertRaises(ValueError):
                        module.verify_native_sparkle("x86_64", tool, run, lambda: translated)
                    self.assertLessEqual(len(calls), 1)

    def test_enoent_is_accepted_only_for_intel_and_other_errno_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            tool = self.native_fixture(temporary)
            for architecture, error_number, accepted in [("x86_64", errno.ENOENT, True), ("arm64", errno.ENOENT, False),
                                                           ("x86_64", errno.EPERM, False), ("arm64", errno.EIO, False)]:
                with self.subTest(architecture=architecture, error_number=error_number):
                    def probe():
                        raise OSError(error_number, "injected errno")
                    run, calls = self.fake_commands()
                    if accepted:
                        result = module.verify_native_sparkle(architecture, tool, run, probe)
                        self.assertTrue(result["translationKeyAbsent"])
                    else:
                        with self.assertRaises(ValueError):
                            module.verify_native_sparkle(architecture, tool, run, probe)
                        self.assertEqual(calls, [])

    def test_legacy_sysctl_i_success_with_empty_output_is_not_native_evidence(self):
        # This is the real CLI missing-key result shape: exit 0, empty stdout.
        legacy_result = subprocess.CompletedProcess(["sysctl", "-in", "missing.key"], 0, "", "")
        with tempfile.TemporaryDirectory() as temporary:
            tool = self.native_fixture(temporary)
            for value in [legacy_result.stdout, None, 2, "0"]:
                with self.subTest(value=value):
                    run, calls = self.fake_commands()
                    with self.assertRaises(ValueError):
                        module.verify_native_sparkle("x86_64", tool, run, lambda: value)
                    self.assertEqual(calls, [])

    def test_missing_nonexecutable_or_unsupported_tool_fails_without_commands(self):
        with tempfile.TemporaryDirectory() as temporary:
            tool = self.native_fixture(temporary)
            tool.chmod(0o644)
            for architecture, path in [("arm64", tool), ("arm64", tool.with_name("absent")), ("riscv64", tool)]:
                run, calls = self.fake_commands()
                with self.subTest(architecture=architecture, path=path), self.assertRaises(ValueError):
                    module.verify_native_sparkle(architecture, path, run, lambda: 0)
                self.assertEqual(calls, [])

    def test_production_default_probe_rejects_rosetta_and_probe_errors_before_lipo(self):
        with tempfile.TemporaryDirectory() as temporary:
            tool = self.native_fixture(temporary)
            for architecture in ["arm64", "x86_64"]:
                for failure in ["translated", "probe-error"]:
                    with self.subTest(architecture=architecture, failure=failure):
                        run, calls = self.fake_commands()
                        probe_result = {"return_value": 1} if failure == "translated" else {
                            "side_effect": OSError(errno.EPERM, "injected probe error")}
                        with patch.object(module, "probe_translation", **probe_result):
                            with self.assertRaises(ValueError):
                                module.verify_native_sparkle(architecture, tool, run)
                        self.assertEqual(calls, [])

    def test_ctypes_probe_preserves_errno_and_rejects_invalid_value_size(self):
        class FakeSysctl:
            def __init__(self, status=0, number=0, value=0, size=None):
                self.status, self.number, self.value, self.size = status, number, value, size
            def __call__(self, name, value, size, new_value, new_size):
                self.name = name
                ctypes.cast(value, ctypes.POINTER(ctypes.c_int)).contents.value = self.value
                if self.size is not None:
                    ctypes.cast(size, ctypes.POINTER(ctypes.c_size_t)).contents.value = self.size
                ctypes.set_errno(self.number)
                return self.status
        for fake, expected in [(FakeSysctl(value=0), 0), (FakeSysctl(value=1), 1)]:
            with self.subTest(value=expected), patch.object(module.sys, "platform", "darwin"), patch.object(module.ctypes, "CDLL") as library:
                library.return_value.sysctlbyname = fake
                self.assertEqual(module.probe_translation(), expected)
                self.assertEqual(fake.name, b"sysctl.proc_translated")
        for fake, number in [(FakeSysctl(-1, errno.ENOENT), errno.ENOENT), (FakeSysctl(-1, errno.EPERM), errno.EPERM),
                             (FakeSysctl(-1, 0), errno.EIO), (FakeSysctl(size=0), errno.EIO)]:
            with self.subTest(number=number), patch.object(module.sys, "platform", "darwin"), patch.object(module.ctypes, "CDLL") as library:
                library.return_value.sysctlbyname = fake
                with self.assertRaises(OSError) as error:
                    module.probe_translation()
                self.assertEqual(error.exception.errno, number)


if __name__ == "__main__":
    unittest.main()
