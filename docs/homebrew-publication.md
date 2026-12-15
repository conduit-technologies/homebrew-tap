# Homebrew publication and official registration

The Conduit tap already publishes `conduit-technologies/tap/maccurrent`. Official
registration means submitting the app to `Homebrew/homebrew-cask`, then waiting
for maintainer acceptance and the public Homebrew API. A submitted PR is not a
published listing. Keep the existing tap available throughout that review.

## The .104 handoff

Prepare tooling and draft source PRs independently of the other chat's .104
release. Do not edit its checkout, borrow its runner approval pin, dispatch its
release, manufacture a .104 checksum, or change public aliases in this task.
The current tap cask remains at its existing published version until a verified
public desktop release supplies the real immutable DMG and checksum.

Only after the official desktop workflow has accepted and publicly verified
1.2.0.104, pass its retained public manifest to the updater:

```sh
python3 scripts/update-maccurrent-cask.py release.json --expected-version 1.2.0.104 --check
python3 scripts/update-maccurrent-cask.py release.json --expected-version 1.2.0.104
```

The required expected version prevents a delayed task from silently following a
later `latest.json`. Exact repeats are no-ops; downgrades and changed bytes under
an existing version fail. This helper trusts its caller's retained publication
verification. It updates metadata only and never rebuilds or uploads binaries.
Keep `release.json` and staging output outside Git. The desktop listener's tap PR
must remain draft until the exact-source cask checks and lifecycle proof pass.
The paired listener is implemented in the private app repository: the
[post-publication workflow](https://github.com/conduit-technologies/macCurrent/blob/codex/homebrew-release-metadata/.github/workflows/homebrew-release-metadata.yml),
[post-publication controller](https://github.com/conduit-technologies/macCurrent/blob/codex/homebrew-release-metadata/scripts/release/homebrew-release-metadata.mjs),
[public-byte verifier](https://github.com/conduit-technologies/macCurrent/blob/codex/homebrew-release-metadata/scripts/release/homebrew-publication.mjs),
[draft tap PR writer](https://github.com/conduit-technologies/macCurrent/blob/codex/homebrew-release-metadata/scripts/release/homebrew-tap-pr.mjs)
and [release runbook](https://github.com/conduit-technologies/macCurrent/blob/codex/homebrew-release-metadata/docs/release/homebrew-distribution.md).
This paired implementation is prepared on `codex/homebrew-release-metadata`
(initial commit `248c87230009e4a84eba5b04500e7ac3019d280d`, manual review fixes pending).
Paired source PR: pending creation; record its final reviewed head and PR link
before activation. This tap does not duplicate that cross-repository listener.
A Homebrew failure is retried separately; it does not restart desktop publication.

## Stage the official submission

Run the standalone preparation helper with a new output directory outside this
checkout, using that same verified manifest:

```sh
python3 scripts/prepare-homebrew-submission.py /private/tmp/release.json \
  --expected-version 1.2.0.104 \
  --output-directory /private/tmp/maccurrent-homebrew-1.2.0.104
```

The helper requires the current and version-specific public manifests to match
the requested release, downloads the public versioned DMG through a bounded
stream, and checks its SHA-256. It rejects foreign/non-HTTPS redirects and caps
metadata responses. Unpublished or mismatched .104 metadata produces no staging
output. It stages `Casks/m/maccurrent.rb` and a preparation receipt only; it never
submits a PR or changes the live tap.

Retain the existing publisher/signature and direct-adoption protections in the
staged cask. Its structured `preflight_steps` and `postflight_steps` use the
current [Cask Cookbook](https://docs.brew.sh/Cask-Cookbook) interface. Before
submission, use the accepted signed candidate proof for the exact public bytes,
check existing open and closed Homebrew submissions, and run the current
Homebrew style and new-cask online audit against the staged file in an isolated
upstream checkout. Address upstream review feedback without silently dropping
adoption, ownership or publisher safeguards. Homebrew's maintainers decide
acceptance under [Acceptable Casks](https://docs.brew.sh/Acceptable-Casks). Use the
[draft official PR body](homebrew-upstream-pr.md), replacing every pending
evidence field with actual public .104 results before submitting for review.

## Validation and cost controls

The public tap workflow has no PR event and no persistent/self-hosted runner
path. A YAML condition inside a public PR cannot establish runner trust because
the PR can rewrite that same condition. Do not grant this repository access to
shared local runners or borrow the app's approval pin. Deterministic checks are
operator-run locally before opening a draft PR:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 scripts/test-update-maccurrent-cask.py
PYTHONDONTWRITEBYTECODE=1 python3 scripts/test-prepare-homebrew-submission.py
PYTHONDONTWRITEBYTECODE=1 python3 scripts/test-workflow-policy.py
ruby -c Casks/maccurrent.rb
actionlint -color .github/workflows/maccurrent-cask-pilot.yml
```

The only workflow compute is explicit manual native hosted Intel qualification:
supply the exact `approved_sha`, public `target_version`, and `native_intel=true`.
The first job checks the SHA before checkout and runs these static checks before
installation. `qualify_distribution=true` adds real Brew/Sparkle/adoption phases
and depends on successful native validation, with explicit `older_version`
(default 1.2.0.68) and required target. Xcode is selected from
`/Applications/Xcode.app`. The explicit disposable native job checks for
`actionlint` and installs it with Homebrew only when absent. This adds no
persistent-runner installation path. Do not raise paid-overage budgets or
automatically retry hosted jobs. Exhausted
allowance leaves qualification pending. A draft with no workflow run remains
unvalidated until the operator records actual checks and native proof.

On isolated native Apple Silicon and Intel environments, qualify Brew .68-to-.104
and Sparkle .74-to-.104. The current helper uses one baseline for every route, so
run the complete matrix twice with separate output directories and retain both
results. After building the pinned Sparkle tool and preferences helper as the
workflow does, use these exact version arguments on each native host:

```sh
python3 scripts/qualification/qualify-distribution.py \
  --brew "$(command -v brew)" --sparkle "$SPARKLE_TOOL" \
  --preferences-helper "$PREFERENCES_HELPER" \
  --older-version 1.2.0.68 --target-version 1.2.0.104 \
  --output /private/tmp/maccurrent-brew-68-to-104
python3 scripts/qualification/qualify-distribution.py \
  --brew "$(command -v brew)" --sparkle "$SPARKLE_TOOL" \
  --preferences-helper "$PREFERENCES_HELPER" \
  --older-version 1.2.0.74 --target-version 1.2.0.104 \
  --output /private/tmp/maccurrent-sparkle-74-to-104
```

For hosted Intel, dispatch the reviewed exact workflow source twice with
`native_intel=true`, `qualify_distribution=true`, `target_version=1.2.0.104` and
`older_version=1.2.0.68` / `1.2.0.74` respectively. These commands are future
post-publication steps; do not run them merely to prepare this change.

Retain install, reinstall, ordinary uninstall, Brew upgrade, Sparkle upgrade,
no-downgrade, Brew-after-Sparkle, older/tampered direct-copy rejection, and matching
signed-copy adoption results. Confirm version, native slice, publisher,
signature/Gatekeeper and macOS minimum at checkpoints. The app is universal;
inspecting both Mach-O slices is not execution on both CPUs. Retain command exit
status and proof for at least seven days. These Homebrew checks do not replace
the desktop release's complete regression or signed-update publication gates.
Ordinary uninstall must preserve fixture saved data; never use `--zap` for an
upgrade or migration, and never run these tests against a customer's active store.

## Migrate only after official publication

After the official cask is merged **and the live Homebrew API contains the
intended public version, URL and checksum**, stage the migration in a new
directory:

```sh
python3 scripts/prepare-homebrew-submission.py /private/tmp/release.json \
  --expected-version 1.2.0.104 --prepare-migration \
  --output-directory /private/tmp/maccurrent-homebrew-migration-1.2.0.104
```

In addition to public artifact verification, this requires the official API's
`maccurrent` identity, `homebrew/cask` tap, version and all universal artifact
bindings to match. It only stages this root mapping and a reviewed deletion plan:

```json
{"maccurrent": "homebrew/cask/maccurrent"}
```

Do not remove the live tap cask merely because a submission exists. First test
the deletion/mapping commit in an isolated environment with an existing tap
receipt. A normal Homebrew update must change only the same-token receipt's tap
to `homebrew/cask`, preserve installed app version/signature/bytes and fixture
inventory/history/preferences, be idempotent on a repeat update, and leave a
foreign-tap receipt untouched. Current Homebrew's
[cask migration implementation](https://github.com/Homebrew/brew/blob/main/Library/Homebrew/cmd/update_report/reporter.rb)
updates the matching receipt without reinstalling the unchanged token. Retain
actual proof against the Homebrew version used; source inspection alone is not
migration qualification.

Then submit one tap PR deleting its old `Casks/maccurrent.rb`, adding the staged
root mapping and updating installation guidance to `brew install --cask
maccurrent`. Keep unrelated formulae intact; users may still need this tap for
`conduitai`. Do not keep permanently diverging casks with the same token.
