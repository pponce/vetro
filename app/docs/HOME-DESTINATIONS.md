# Home options

Turn on **Vetro launcher** in Vetro UI → Launcher to show or hide the overlay with the remote’s Home button. The launcher uses Samsung’s native Home-key claim. The first physical Home press after startup can still expose Samsung Home before the claim takes effect. Custom launcher mode has its own controls.

## Overlay Home tile

**Home shortcut** selects the app and a label of 1–12 characters for the Home tile inside the overlay. Samsung Home is the default. Selecting an unavailable app is refused; if a saved app later becomes unavailable, refreshing the launcher list restores Samsung Home as the tile’s fallback. This changes the tile, not the remote’s Home mapping.

## Double-press Home

**Double-press Home** is an independent switch, off by default. In Vetro overlay mode, the first press immediately shows or hides the overlay. A second distinct press within 350 ms opens either the Home tile’s destination or a separately selected app. Holds, repeats and window echoes do not complete a pair. Other keys and reconnections reset unfinished gestures. Named Home commands remain single-press actions.

Saving applies the double-press setting to the running launcher and waits for acknowledgement before persisting it. A failed change attempts to restore the previous runtime setting. Custom launcher mode does not use double press.

## Samsung Home closing

**Close Samsung Home on Home press** is independent of double press and defaults to on. Turning it off removes the Home-press close guard while retaining native Home claiming. Saving restarts the overlay.

**Close idle Samsung Home** separately controls background cleanup after standby and inactivity. Initial overlay enable and the one-time post-boot cleanup are separate operations. Neither close option disables Samsung Home.

## Test switches

These two switches default to off and apply independently to the Vetro overlay:

- **Duplicate Home event fix (#113)** shares duplicate suppression between the raw remote input reader and window events while retaining the 1.5-second echo window.
- **Home close timing fix (#117)** cancels scheduled closes and waits for an already-running Home close command to actually finish before opening a requested Home destination. It has no effect while **Close Samsung Home on Home press** is off.

Each test switch restarts the overlay when saved. Wait for the launcher to report running, allow at least three seconds for earlier close bursts to settle, then reopen Samsung Home before comparing behavior. A failed change attempts to restore the saved preference and previous launcher configuration. The native launcher log records the two selected test modes at startup.

Remapper retains its standard shortcut editor. Leave any separate physical Home shortcut disabled when testing native overlay handling.
