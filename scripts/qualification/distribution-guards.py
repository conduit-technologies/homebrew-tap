"""Interpreted Homebrew authority and native-tool gates for live qualification."""
import argparse
import ctypes
import errno
import importlib.util
import json
import os
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("update_cask", Path(__file__).resolve().parents[1] / "update-maccurrent-cask.py")
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)
TOKEN = "conduit-technologies/tap/maccurrent"


def validate_cask_metadata(document, manifest, expected_version):
    version, url, checksum = updater.validate_manifest(manifest, expected_version)
    casks = document.get("casks") if isinstance(document, dict) else None
    if not isinstance(casks, list) or len(casks) != 1 or not isinstance(casks[0], dict):
        raise ValueError("Expected exactly one interpreted macCurrent cask")
    cask = casks[0]
    expected = {"token": "maccurrent", "full_token": TOKEN, "tap": "conduit-technologies/tap",
                "version": version, "url": url, "sha256": checksum}
    for key, value in expected.items():
        if cask.get(key) != value:
            raise ValueError(f"Interpreted Homebrew cask {key} differs from the requested published release")
    return cask


def probe_translation():
    # The sysctl CLI's -i flag can return success with no value for a missing
    # key. Use the Darwin API's errno instead of inferring absence from output.
    if sys.platform != "darwin":
        raise OSError(errno.ENOTSUP, "Native qualification requires Darwin sysctlbyname")
    try:
        sysctl = ctypes.CDLL(None, use_errno=True).sysctlbyname
    except AttributeError as error:
        raise OSError(errno.ENOSYS, "sysctlbyname is unavailable") from error
    sysctl.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t]
    sysctl.restype = ctypes.c_int
    value = ctypes.c_int()
    size = ctypes.c_size_t(ctypes.sizeof(value))
    ctypes.set_errno(0)
    status = sysctl(b"sysctl.proc_translated", ctypes.byref(value), ctypes.byref(size), None, 0)
    if status != 0:
        raise OSError(ctypes.get_errno() or errno.EIO, "Unable to read sysctl.proc_translated")
    if size.value != ctypes.sizeof(value):
        raise OSError(errno.EIO, "Unexpected sysctl.proc_translated value size")
    return value.value


def verify_native_sparkle(host_architecture, sparkle, run_command, translation_probe=None):
    if host_architecture not in ["arm64", "x86_64"]:
        raise ValueError("Qualification requires a supported native Mac architecture")
    tool = Path(sparkle).resolve()
    if not tool.is_file() or not os.access(tool, os.X_OK):
        raise ValueError("The Sparkle qualification tool must be an executable file")
    probe = probe_translation if translation_probe is None else translation_probe
    key_absent = False
    try:
        translated = probe()
    except OSError as error:
        if error.errno == errno.ENOENT and host_architecture == "x86_64":
            translated = 0
            key_absent = True
        else:
            raise ValueError("Unable to determine whether the qualification process is translated") from error
    if type(translated) is not int or translated not in [0, 1]:
        raise ValueError("The translation probe returned no reliable native evidence")
    if translated == 1:
        raise ValueError("Rosetta qualification cannot count as native execution")
    inspected = run_command(["/usr/bin/lipo", str(tool), "-verify_arch", host_architecture], check=False, timeout=30)
    if inspected.returncode != 0:
        raise ValueError("The Sparkle qualification tool lacks the native host slice")
    return {"architecture": host_architecture, "tool": str(tool), "rosettaTranslated": False,
            "translationProbe": "sysctlbyname", "translationKeyAbsent": key_absent,
            "nativeSliceVerified": True, "command": ["/usr/bin/arch", f"-{host_architecture}", str(tool)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, required=True, help="Saved brew info --cask --json=v2 output")
    parser.add_argument("--manifest", type=Path, required=True, help="Downloaded version-specific published manifest")
    parser.add_argument("--expected-version", required=True)
    args = parser.parse_args()
    cask = validate_cask_metadata(json.loads(args.metadata.read_text()), json.loads(args.manifest.read_text()), args.expected_version)
    print(json.dumps({"token": TOKEN, "version": cask["version"], "url": cask["url"], "sha256": cask["sha256"]}))


if __name__ == "__main__":
    main()
