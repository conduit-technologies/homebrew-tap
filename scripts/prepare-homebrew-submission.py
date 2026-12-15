"""Stage an official Homebrew cask only after verifying the actual public release.

This is a separate, manually invoked post-publication step. It never submits a
PR, modifies the live cask, installs software, or publishes desktop artifacts.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("update_cask", Path(__file__).with_name("update-maccurrent-cask.py"))
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)
PUBLIC_ROOT = "https://downloads.maccurrent.com/releases/direct"
OFFICIAL_API = "https://formulae.brew.sh/api/cask/maccurrent.json"
MAX_JSON_BYTES = 256 * 1024
MAX_DMG_BYTES = 2 * 1024 * 1024 * 1024


class SameHostHTTPSRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        old = urlsplit(request.full_url)
        new = urlsplit(new_url)
        if new.scheme != "https" or new.hostname != old.hostname or new.username or new.password:
            raise ValueError("Public verification cannot follow a foreign or non-HTTPS redirect")
        return super().redirect_request(request, response, code, message, headers, new_url)


def open_public(url):
    if urlsplit(url).scheme != "https":
        raise ValueError("Public verification requires HTTPS")
    return build_opener(SameHostHTTPSRedirects()).open(Request(url, headers={"User-Agent": "macCurrent-Homebrew-Preparation/1"}), timeout=45)


def read_limited(response, maximum):
    data = response.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("Public metadata exceeds the response size limit")
    return data


def fetch_json(url):
    with open_public(url) as response:
        return json.loads(read_limited(response, MAX_JSON_BYTES))


def hash_public_artifact(url):
    digest = hashlib.sha256()
    total = 0
    with open_public(url) as response:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_DMG_BYTES:
                raise ValueError("The public DMG exceeds the download size limit")
            digest.update(chunk)
    return digest.hexdigest(), total


def verify_public_release(manifest, expected_version):
    identity = updater.validate_manifest(manifest, expected_version)
    for url in [f"{PUBLIC_ROOT}/latest.json", f"{PUBLIC_ROOT}/{expected_version}/latest.json"]:
        published = fetch_json(url)
        if updater.validate_manifest(published, expected_version) != identity:
            raise ValueError("The saved manifest differs from the current and versioned public release")
    actual_checksum, size = hash_public_artifact(identity[1])
    if size <= 0 or actual_checksum != identity[2]:
        raise ValueError("Public DMG bytes do not match the published checksum")
    return {"version": identity[0], "url": identity[1], "sha256": actual_checksum, "sizeBytes": size}


def validate_official_cask(api, release):
    if not isinstance(api, dict):
        raise ValueError("Expected the official Homebrew cask API object")
    if (api.get("token") != "maccurrent" or api.get("tap") != "homebrew/cask"
            or api.get("full_token") not in ["maccurrent", "homebrew/cask/maccurrent"]):
        raise ValueError("The official Homebrew catalog must contain the expected cask identity")
    for key in ["version", "url", "sha256"]:
        if api.get(key) != release[key]:
            raise ValueError(f"The official Homebrew cask {key} does not match the verified public release")
    if api.get("disabled") is True:
        raise ValueError("A disabled official cask cannot authorize migration")
    variations = api.get("variations", {})
    if not isinstance(variations, dict):
        raise ValueError("Unexpected Homebrew platform variations")
    for variation in variations.values():
        if not isinstance(variation, dict):
            raise ValueError("Unexpected Homebrew platform variation")
        for key in ["version", "url", "sha256"]:
            if key in variation and variation[key] != release[key]:
                raise ValueError("Homebrew platform variants must retain the same universal release")


def prepare(manifest, expected_version, output_directory, prepare_migration=False):
    output = Path(output_directory).resolve()
    if output == ROOT or output.is_relative_to(ROOT):
        raise ValueError("Stage files outside the tap checkout; the live tap must remain untouched")
    if output.exists():
        raise ValueError("The staging directory must be new; existing evidence is never overwritten")
    cask = (ROOT / "Casks/maccurrent.rb").read_text()
    candidate = updater.update(manifest, cask, expected_version)
    release = verify_public_release(manifest, expected_version)
    plan = {"release": release, "officialCaskPath": "Casks/m/maccurrent.rb", "submitted": False,
            "requiredBeforeSubmission": ["accepted signed release proof for these bytes", "current Homebrew style and new-cask online audit", "isolated native Apple Silicon and Intel lifecycle proof"]}
    migration = None
    if prepare_migration:
        validate_official_cask(fetch_json(OFFICIAL_API), release)
        migration_path = ROOT / "tap_migrations.json"
        migration = json.loads(migration_path.read_text()) if migration_path.exists() else {}
        if not isinstance(migration, dict) or migration.get("maccurrent", "homebrew/cask/maccurrent") != "homebrew/cask/maccurrent":
            raise ValueError("An existing migration mapping conflicts with the official target")
        migration["maccurrent"] = "homebrew/cask/maccurrent"
        plan["migration"] = {"officialAPI": OFFICIAL_API, "deleteInReviewedPR": "Casks/maccurrent.rb",
                             "requiredBeforeMerge": ["same-token receipt changes from conduit-technologies/tap to homebrew/cask", "installed app version, signature and bytes stay unchanged", "fixture inventory, history and preferences stay unchanged", "repeat update is idempotent and foreign-tap receipt remains unchanged"],
                             "liveTapDeleted": False}
    output.mkdir(parents=True)
    staged_cask = output / plan["officialCaskPath"]
    staged_cask.parent.mkdir(parents=True)
    staged_cask.write_text(candidate)
    if migration is not None:
        (output / "tap_migrations.json").write_text(json.dumps(migration, indent=2) + "\n")
    (output / "preparation.json").write_text(json.dumps(plan, indent=2) + "\n")
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--prepare-migration", action="store_true", help="Also require a matching live official Homebrew cask before staging the mapping")
    args = parser.parse_args()
    print(json.dumps(prepare(json.loads(args.manifest.read_text()), args.expected_version,
                             args.output_directory, args.prepare_migration), indent=2))


if __name__ == "__main__":
    main()
