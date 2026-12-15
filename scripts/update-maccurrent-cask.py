"""Update only cask metadata from a verified, published direct-release manifest.

An explicit expected version binds a delayed release task to its reviewed release.
This helper never builds or republishes an artifact. Publication verification is
performed separately before calling it; use prepare-homebrew-submission.py for
standalone live public verification and official-submission staging.
"""
import argparse
import json
from pathlib import Path
import re

VERSION_PATTERN = r"[0-9]+(?:\.[0-9]+){2,3}"


def validate_manifest(manifest, expected_version):
    if not isinstance(expected_version, str) or not re.fullmatch(VERSION_PATTERN, expected_version):
        raise ValueError("An explicit numeric expected version is required")
    if not isinstance(manifest, dict):
        raise ValueError("Expected a direct-release manifest object")
    version = manifest.get("version")
    if (manifest.get("channel") != "direct" or version != expected_version
            or manifest.get("releaseChannel", "direct") != "direct"):
        raise ValueError("The published direct release must match the expected version")
    artifacts = manifest.get("artifacts")
    artifact = artifacts.get("dmg") if isinstance(artifacts, dict) else None
    if not isinstance(artifact, dict):
        raise ValueError("Expected a direct-release DMG artifact")
    expected_url = f"https://downloads.maccurrent.com/releases/direct/{version}/macCurrent-{version}.dmg"
    checksum = artifact.get("sha256")
    if (artifact.get("url") != expected_url or not isinstance(checksum, str)
            or not re.fullmatch(r"[a-f0-9]{64}", checksum)):
        raise ValueError("Expected a versioned official artifact and exact SHA-256")
    if manifest.get("betaExpiresAt") is not None:
        raise ValueError("Expiring releases require manual review")
    return version, expected_url, checksum


def update(manifest, cask, expected_version):
    version, _, checksum = validate_manifest(manifest, expected_version)
    versions = re.findall(r'^  version "([^"]+)"$', cask, re.M)
    checksums = re.findall(r'^  sha256 "([^"]+)"$', cask, re.M)
    if (len(versions) != 1 or len(checksums) != 1 or not re.fullmatch(VERSION_PATTERN, versions[0])
            or not re.fullmatch(r"[a-f0-9]{64}", checksums[0])):
        raise ValueError("Expected one existing numeric cask version and SHA-256")
    previous = versions[0]
    parts = lambda value: tuple(int(part) for part in value.split(".")) + (0,) * (4 - len(value.split(".")))
    if parts(version) < parts(previous):
        raise ValueError("A stale manifest cannot downgrade the cask")
    if parts(version) == parts(previous) and (version != previous or checksum != checksums[0]):
        raise ValueError("Published versioned artifacts are immutable; version or checksum changed")
    text = re.sub(r'^  version "[^"]+"$', f'  version "{version}"', cask, count=1, flags=re.M)
    return re.sub(r'^  sha256 "[^"]+"$', f'  sha256 "{checksum}"', text, count=1, flags=re.M)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--check", action="store_true", help="Validate and report without writing the cask")
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[1] / "Casks/maccurrent.rb"
    original = path.read_text()
    result = update(json.loads(args.manifest.read_text()), original, args.expected_version)
    changed = result != original
    if changed and not args.check:
        path.write_text(result)
    print(json.dumps({"version": args.expected_version, "changed": changed, "written": changed and not args.check}))


if __name__ == "__main__":
    main()
