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

Leave any separate physical Home shortcut disabled when using native overlay handling.
