# Vetro three-PR separation — recovery checkpoint

Date: December 1, 2026 (America/Los_Angeles).

## Objective and decisions

Prepare #118, #167 and #380 as independent feature PRs on official Vetro 0.7.3, preserving the feature implementation in the user's installed and tested combined build. #119 shared Launcher/Remapper assignment is not proceeding and must not be included. No PR was closed or merged. No TV installation was performed in this session. PR descriptions and comments are prepared for the user to paste, not posted.

The user confirmed they have tested their installed three-feature build and specifically requested retaining that code so the hardware evidence carries forward. Record testing as the three features tested together on the S95C. Do not claim each standalone PR package was independently installed on the TV or invent individual hardware scenarios.

## Repository, base and published branches

Upstream: https://github.com/andrearicci93/vetro

Fork: https://github.com/pponce/vetro

All features are based on official 0.7.3, `58970ce1f88a4bc87a4544f7386f692c66c7e2d2`, still upstream main at verification.

| PR | Fork branch | Published head | CI |
| --- | --- | --- | --- |
| #118 | `pr/home-shortcut-settings` | `c4ad89c82a512eb8e47862bb22973b5567e04b2a` | https://github.com/pponce/vetro/actions/runs/46826187765 |
| #167 | `pr/home-double-press-0.5.0` | `33d122b7e6d2cd623c033dab070c260f3c818cea` | https://github.com/pponce/vetro/actions/runs/46826208568 |
| #380 | `pr/optional-home-press-close` | `49a16ba9f81077b115972e306a93c4f9e31b6a6a` | https://github.com/pponce/vetro/actions/runs/46826225870 |

#118 and #380 received fast-forward updates. #167 was replaced with one standalone commit directly parented by official 0.7.3, using an expected-head lease against `f8e89efc4f8376500cffb2629014ce47055de744`. Its historical branch name remains unchanged so the existing PR stays attached.

## Recovery and implementation

Recovered project folder: `/workspace/scratch/a561e283de00/vetro`. Continue in that one project folder. Local branch: `work/standalone-double-home`, revision `48408de84178034adef623ab1ae769a25c7919d3`.

The local Git history consists of synthetic source snapshots, not the full remote history. DO NOT push local Git history. Remote updates were constructed from the complete remote base trees, and every published changed blob was verified against its local source. All 557 original tracked source files matched the official remote blob hashes; unchanged binary assets were separately verified against the official tree.

- #167: removed #118's Home editor/catalog changes, #119's shared assignment/API/UI/Remapper changes and their tests. Retained the tested physical gesture, timestamp decoding, native Home path, chosen-app validation, root settings helper, live acknowledgement, rollback and unreadable-preference protection. The stock Home tile works independently. `shortcutCheck` remains an internal installed-app validation callback; it is NOT the #119 shared assignment feature.
- #118: aligned its Home shortcut wording with the tested combined build and removed two additional fallback-aware close-guard cancellations that were absent from that build. Native `Program.cs` is therefore unchanged from 0.7.3 in this PR. Catalog refresh fallback and native tile rendering remain included.
- #380: aligned the save-confirmation message with the tested build. Its old standalone branch inserted the Home-close message into `setKeep` rather than `setDock`; the new branch uses the tested launcher save feedback and leaves app-removal feedback unchanged. Preference behavior and native code are unchanged.
- Tests: fixed an unfinished #167 fixture that checked the stock catalog before creating it. It now creates the stock catalog and verifies that changing double press preserves it. Added/recovered standalone stock-tile and corrupt-state coverage. No new runtime behavior was introduced for testing.

Final diffs from official 0.7.3: #118 has 13 changed files, #167 has 25, #380 has 7. All remote changed-file sets were checked; no #119 controls or implementation are present.

## Source equivalence to the tested build

Reference branch: `integration/home-features-0.7.3`.

Reference revision: `ef61417e0ccf3a2bf6319e349f999651aaf7fdef`. Its predecessor `6e2df2bdc8520d73690468959aff7240ef872379` differs only in the “Use Home shortcut” label update. Earlier handoffs did not independently verify post-install runtime. The present user confirms testing the installed combined features; do not convert that into a new device-side hash verification.

`notes/work/verify_feature_parity.py` reconstructs local feature snapshots, merges #118/#167 and then #380, and compares Git blob hashes for every file under `app/service/` and `dock/src/` against the reference.

Result: **123 runtime source files matched exactly; zero differing or missing files.** This compares source, not compiled package bytes, build IDs or compiler output. Documentation, tests, CI and integration-only build/install tools differ between the branches.

Overlapping production changes in `app/service/dashboard.js` and `app/service/dock.js` require merge resolution. The parity check resolves these using the tested reference: first remove only #380 from that reference for the #118/#167 merge, then include #380. Other production files merge automatically. Test-file conflicts were excluded from this runtime-only integration check by keeping the left side; this temporary combined tree is NOT a combined test delivery. Each standalone branch has its own source checks.

After any upstream merge, rebase the remaining PRs as needed and preserve both sides of those settings/UI additions. Re-run source parity and CI after conflict resolution. Do not claim the PRs are free of conflicts with one another simply because each currently applies to 0.7.3.

Evidence in this folder:

- `notes/work/runtime-parity.json` — comparison and local snapshot revisions.
- `notes/work/verify_feature_parity.py` — reconstruction/comparison script.
- `notes/work/pr118-reference`, `notes/work/pr380-reference` — changed standalone source files.
- `notes/work/combined-reference` — immutable reference source for shared files.
- `notes/work/publish-118.json`, `publish-167.json`, `publish-380.json` — exact remote tree update inputs.
- `notes/PR-HOME-FEATURES-READY.md` — complete main descriptions and optional update comments.

## Testing

- #118: six relevant application suites passed (catalog, relist, dashboard, dock, preference state and plugin routing).
- #167: ten focused application suites passed after the catalog-fixture correction; the changed validation callback, live-save, unreadable-state and dashboard suites were checked again after alignment.
- #380: Home-close behavior, dashboard and plugin routing suites passed.
- Integration fixtures: 23 suites passed. Diagnostic parser: 20 tests passed. Release audit passed.
- Local full application run reached `home-cleanup.test.cjs` and stopped because this environment has no `sqlite3`. Native .NET compilation is also delegated to fork CI. Do not describe the local full suite as passing.
- Verified published file contents: #118's two updated files, all 25 #167 files and #380's updated dashboard match the reviewed local blobs.
- Full CI verification: all three linked runs completed successfully for the exact published heads (`c4ad89c`, `33d122b`, `49a16ba`). #118 and #167 include TV launcher compilation; #167 additionally includes root settings IPC tests. #380 changes no native source and passes the existing native launcher test suite.

## Exact next steps

1. Code and source validation are complete. The user can replace each main description and optionally post its accompanying update from `PR-HOME-FEATURES-READY.md`. Do not post messages without explicit authorization.
2. Hardware validation wording: “I tested the three Home features together on my Samsung S95C in the combined 0.7.3 build. This PR uses the same feature implementation.”
3. If the maintainer merges one feature, update the other branches with the required settings/UI merge resolutions, preserving the tested implementation and excluding #119.

## Durable review notes

The descriptions and this checkpoint are published in `pponce/vetro` on branch `notes/home-pr-separation-0.7.3`, under `notes/home-pr-separation/`. This notes branch is separate from all feature branches. Reconstruct production source from the exact published PR heads and the tested reference revision above if the temporary workspace is no longer available.
