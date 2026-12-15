# Homebrew Tap for Conduit Technologies

Homebrew formulae and casks for Conduit Technologies apps and tools.

## Install

```bash
brew tap conduit-technologies/tap
brew install conduitai
```

## Usage

```bash
# Authenticate
conduitai auth login

# Search the catalog
conduitai search "code review"

# Install an MCP server into Claude Code
conduitai install mcp-server-github

# Install a skill
conduitai install commit-skill

# List installed assets
conduitai list

# Sync with your conduitAI account
conduitai sync

# Update an installed asset
conduitai update mcp-server-github

# Uninstall
conduitai uninstall mcp-server-github
```

## Update

```bash
brew upgrade conduitai
```

## Available Formulae

| Formula | Description | Version |
|---------|-------------|---------|
| `conduitai` | CLI for searching, installing, and managing AI tools | 0.6.0 |

## Alternative Install (npm)

```bash
npm install -g @conduitai-app/cli
```

## Links

- [conduitAI](https://conduitai.app) - AI tool marketplace
- [CLI Documentation](https://conduitai.app/docs/cli)
- [GitHub](https://github.com/akbaraziz/conduitai-bolt/tree/main/packages/cli)

## macCurrent

Install the currently published cask from this tap:

```sh
brew install --cask conduit-technologies/tap/maccurrent
```

This installs the official Universal macCurrent app for Apple Silicon and Intel
Macs on macOS 15 or later. It adds no dependency on the conduitAI formula.
The pilot currently tracks the published release, including its published RC
labeling; it does not turn an RC into a production release.

macCurrent keeps its Sparkle self-updater. The cask declares `auto_updates true`.
Since Homebrew 6.0, normal upgrades compare the installed app version for
self-updating casks; users can also request `brew upgrade --cask maccurrent`.
`version :latest` casks have different handling. Do not use `--greedy` as a
substitute for verifying the installed version, and never force an older cask
over an app that Sparkle has already updated. See the
[Homebrew FAQ](https://docs.brew.sh/FAQ#how-does-brew-upgrade-handle-apps-that-update-themselves).

To adopt an existing direct installation, first update that copy to the release
listed by the cask, then use `brew install --cask --adopt
conduit-technologies/tap/maccurrent`. The cask rejects different versions,
symbolic links, and copies that fail the macCurrent publisher signature check.
This prevents a current Brew receipt from hiding an older app. A normal
Homebrew-owned installation uses `brew upgrade --cask maccurrent`.

Current Homebrew trusts the explicitly named cask when running the fully
qualified installation command above. For read-only checks before installation,
use `brew trust --cask conduit-technologies/tap/maccurrent` when Homebrew requests
trust; granting trust to the entire tap is unnecessary.

Ordinary `brew uninstall --cask maccurrent` removes the application and preserves
its saved data. `--zap` additionally removes the listed preferences, cache and
application support, including inventory/history; use it only for an intentional
reset. It does not delete custom backup folders or shared third-party files.

After a successful official release has been publicly verified, save its manifest
with `curl --fail --output release.json
https://downloads.maccurrent.com/releases/direct/latest.json`, run
`python3 scripts/update-maccurrent-cask.py release.json --expected-version <published-version>`,
inspect the version and checksum diff, and submit it through the cask checks. Do not commit release.json.
The updater rejects mutable download aliases, foreign hosts and expiring builds.
Sparkle livecheck provides release discovery. No credentials or signing keys are
needed in this tap.

This public tap has no PR-triggered jobs or persistent self-hosted runner path.
Run deterministic checks locally before publishing a draft PR; its existence
does not claim native qualification. The only CI compute is explicitly dispatched
native hosted Intel installation and cross-version qualification, with the target
version and exact workflow source SHA supplied together. The default older
release is 1.2.0.68; the target has no default. Qualification uses isolated
application and Brew trust directories and never opens a customer database.
Apple Silicon qualification is operator-run in the approved isolated local QA
environment, outside this public repository's workflow admission. Retain results
for at least seven days separately from signed candidate release qualification.

See [Homebrew publication and official registration](docs/homebrew-publication.md)
for the post-publication handoff, official cask staging and guarded tap migration.
