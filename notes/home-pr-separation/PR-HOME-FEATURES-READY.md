# Three independent Vetro Home feature PRs

Prepared December 1, 2026. Replace each PR's main description with the corresponding text below. The short update messages are optional conversation comments. Code has been pushed; these descriptions and comments have not been posted.

All three PRs build independently on Vetro 0.7.3 (`58970ce`). Reassembling their application-service and native-launcher source, resolving the overlapping settings/UI edits against the tested build, matches all 123 runtime source files in `integration/home-features-0.7.3` at `ef61417` exactly. Tests, documentation and CI configuration differ. Hardware validation is the user's testing of the features together in that combined build, not separate installations of each standalone PR.

## #118 — Home shortcut app and label

PR: https://github.com/andrearicci93/vetro/pull/118

Branch: `pponce:pr/home-shortcut-settings` · Head: `c4ad89c82a512eb8e47862bb22973b5567e04b2a`

### Replace the main description

```markdown
This lets the Home tile inside Vetro's overlay open a chosen installed app with a custom label of 1–12 characters. Samsung Home is the default and can be restored in settings.

The selected app is validated before saving. If it becomes unavailable, a refreshed launcher list uses Samsung Home while retaining the saved preference. The tile retains Samsung Home as its launch fallback. Row edits and package refreshes apply the selected shortcut consistently, and unreadable preference files are preserved.

This is an independent feature on Vetro 0.7.3. It configures the onscreen Home tile while the remote's Home button continues to use Vetro's native Home handling. Double press (#167) and the Home-press closing preference (#380) are separate, optional features; neither is a prerequisite. Shared Launcher/Remapper assignment (#119) is not included.

### Validation

- [Source checks passed](https://github.com/pponce/vetro/actions/runs/46826187765): application tests, integration fixtures, native launcher tests, TV launcher compilation, diagnostic parser checks and release audit.
- I tested the three Home features together on my Samsung S95C in the combined 0.7.3 build. This PR uses the same Home-shortcut implementation. Reassembling the three PRs matches that build's application and launcher runtime source.
- Automated coverage includes destination/label validation, save recovery, unreadable preferences, row edits and catalog fallback.

AI-assisted implementation; source and validation results reviewed.
```

### Optional update message

```markdown
Updated this PR on 0.7.3 at `c4ad89c`. It contains only the overlay Home tile's app/label setting, with the same implementation as the combined build I tested on my S95C. #167 and #380 are independent, and #119 is not part of this proposal.

The main description now reflects the current scope and combined-build hardware testing. [Current source checks passed](https://github.com/pponce/vetro/actions/runs/46826187765).
```

## #167 — Optional double-press Home

PR: https://github.com/andrearicci93/vetro/pull/167

Branch: `pponce:pr/home-double-press-0.5.0` · Head: `33d122b7e6d2cd623c033dab070c260f3c818cea`

### Replace the main description

```markdown
This adds optional double-press Home in Vetro overlay mode. The first press immediately shows or hides the overlay; a distinct second press within 350 ms opens the Home tile's destination or a separately selected installed app. Double press is off by default and inactive in Custom launcher mode.

This is independent on Vetro 0.7.3. It works with the stock Samsung Home tile and does not require #118, #119 or #380. If Home-shortcut customization is also present, “Use Home shortcut” follows that tile's destination. Native Home claiming and Remapper behavior are preserved.

The gesture requires physical down/up/down events from the same input device. Repeats and window echoes cannot complete it. Other keys, input reconnection, catalog reloads and settings changes reset unfinished gestures; named Home commands remain single-press actions.

“Save double-press action” applies settings to the running launcher without restarting it and waits for acknowledgement before saving. Failed changes attempt to restore the previous runtime setting and report recovery failures. Unreadable preferences are preserved. With the overlay off, settings are saved for its next start.

### Validation

- [Source checks passed](https://github.com/pponce/vetro/actions/runs/46826208568): application and integration tests, root settings IPC tests, native gesture/settings tests, TV launcher compilation, diagnostic parser checks and release audit.
- I tested the three Home features together on my Samsung S95C in the combined 0.7.3 build. This PR retains that double-press implementation. Reassembling the three PRs matches that build's application and launcher runtime source.
- Tests also verify operation with the stock Home tile, preservation of the catalog, independent destinations, live-save recovery and unreadable preferences.

AI-assisted implementation; source and validation results reviewed.
```

### Optional update message

```markdown
This is now a standalone double-press feature directly on 0.7.3 at `33d122b`. The #118 Home-tile editor and #119 shared assignment have been removed from this PR; neither is required. It works with the stock Samsung Home tile or a separately selected app.

The gesture and live-save implementation match the combined build I tested on my S95C. The main description has been updated accordingly. [Current source checks passed](https://github.com/pponce/vetro/actions/runs/46826208568).
```

## #380 — Optional Samsung Home closing on Home press

PR: https://github.com/andrearicci93/vetro/pull/380

Branch: `pponce:pr/optional-home-press-close` · Head: `49a16ba9f81077b115972e306a93c4f9e31b6a6a`

### Replace the main description

```markdown
Pressing Home with the Vetro overlay enabled closes Samsung Home, which can make returning to it slower. Add “Close Samsung Home on Home press”, on by default, so users can keep Samsung Home running while retaining native Home claiming.

The preference is independent of “Close idle Samsung Home”. Saving restarts an enabled overlay; failure restores the previous setting and launcher. Custom launcher handling, native code, initial enable cleanup and one-time post-boot cleanup are unchanged.

This is an independent behavior preference on Vetro 0.7.3. It does not require the Home-tile feature (#118), double press (#167) or shared Launcher/Remapper assignment (#119). Related discussion: #282.

### Validation

- [Source checks passed](https://github.com/pponce/vetro/actions/runs/46826225870): application tests, integration fixtures, native launcher tests, diagnostic parser checks and release audit.
- I tested the three Home features together on my Samsung S95C in the combined 0.7.3 build. This PR uses the same Home-close preference and UI implementation. Reassembling the three PRs matches that build's application and launcher runtime source.
- Tests cover defaults, native claiming with Home-press closing disabled, idle-setting independence, custom/disabled modes, corrupt settings and rollback.

AI-assisted implementation; source and validation results reviewed.
```

### Optional update message

```markdown
Updated at `49a16ba`, keeping this as a standalone preference on 0.7.3. The launcher save feedback now matches the combined build I tested on my S95C, along with the preference implementation. Native Home claiming remains enabled, and “Close idle Samsung Home” stays independent.

The main description now records that hardware testing and the separate scope. [Current source checks passed](https://github.com/pponce/vetro/actions/runs/46826225870).
```

## Final check status

All three full CI runs completed successfully on the exact published revisions above. Each PR remains independently based on official 0.7.3. The two overlapping runtime files must retain both features when the PRs are merged; the source-parity check used the tested build to verify those resolutions.
