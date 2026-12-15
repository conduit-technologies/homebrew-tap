# Draft official Homebrew submission body

This is a preparation template, not evidence that .104 is public or registered.
Do not submit it with unresolved fields or unchecked human review. Replace each
`PENDING` field with observed public-release evidence; do not invent a checksum,
maintainer decision, popularity statistic or test result.

Suggested title after public verification: `maccurrent 1.2.0.104 (new cask)`

---

Add macCurrent, a macOS app for finding, installing and tracking supported
application updates. I represent Conduit Technologies, the app's publisher, and
confirm that the official Homebrew cask is wanted. The cask installs our already
published universal Developer ID signed/notarized app for Apple Silicon and
Intel Macs on macOS 15 or later. Its existing Sparkle updater remains enabled.

- Publisher homepage: https://maccurrent.com/
- Published version: **PENDING actual public 1.2.0.104 verification**
- Versioned public manifest: **PENDING verified public .104 manifest link**
- Immutable DMG and SHA-256: **PENDING actual .104 artifact URL and checksum**
- Publisher signature/notarization and native CPU evidence: **PENDING retained .104 proof**
- Cask style and new-cask online audit: **PENDING exact-source results**
- Native Apple Silicon and Intel install/upgrade/uninstall proof: **PENDING exact .104 results**
- Existing upstream submissions/closed decisions checked: **PENDING search date and result**
Supporting public mentions (directory/product listings, not claimed as independent
hands-on coverage or proof that the acceptance threshold is met):

- [iTechGuides listing](https://www.itechguides.com/best/software-update-tools/maccurrent/)
- [Specifiction listing](https://specifiction.org/tools/maccurrent/)
- [TechYorker product listing](https://techyorker.com/products/maccurrent/) — its page reports no user reviews; do not imply reviews or ratings.

Each candidate reference still requires the submitting human to verify its live
content and relevance. Stronger independently sourced usage/editorial evidence,
if available at submission time, should be documented accurately.

The cask retains protection against adopting a different app version with a
newer Homebrew receipt, symbolic-link adoption and an invalid publisher
signature. Ordinary uninstall preserves saved data; opt-in `zap` is an
intentional reset. The Conduit tap remains available until official merge and
matching Homebrew API publication, followed by a separately qualified same-token
receipt migration.

AI assistance was used to prepare this cask, metadata tooling, documentation and
tests. A human publisher/maintainer must review the complete generated changes
and their actual verification evidence before this submission is made ready.

- [ ] I have personally reviewed the complete AI-assisted changes and understand them.
- [ ] I have checked current Homebrew acceptance/contribution requirements and existing submissions.
- [ ] The .104 URL and checksum above refer to actual verified public immutable bytes.
- [ ] The recorded tests actually ran on the exact submitted revision and native platforms claimed.
- [ ] I have opened and checked each supporting public reference, and described weak directory evidence accurately.
