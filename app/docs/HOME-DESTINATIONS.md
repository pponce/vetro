# Home destinations

Choose **Home destination** in Launcher or Remapper. Both editors show the same saved launcher mode:

- **Samsung Home** turns off Vetro’s overlay or Custom launcher mode and restores Autorun Smart Hub to its saved value.
- **Toggle Vetro overlay** shows or hides the overlay on Home.
- **Open a custom launcher** opens an installed custom launcher on Home without showing Vetro’s overlay.

Samsung Home remains installed and enabled in every mode. The modes are mutually exclusive. A failed change attempts to restore the previous mode and reports if restoration could not be confirmed.

Vetro’s overlay and Custom launcher mode use the native Home-key claim after a physical Home press has been seen. The first press after launcher startup can still expose Samsung Home briefly. Custom launcher mode keeps its close guard. For the Vetro overlay, **Close Samsung Home on Home press** controls that guard and defaults to on.

## Samsung Home close behavior

For the Vetro overlay, turn **Close Samsung Home on Home press** off to skip closing Samsung Home during native Home handling. The native Home-key claim remains enabled. Saving this preference restarts the overlay; a failed change attempts to restore the previous preference and launcher. Samsung Home may still appear before the native claim takes effect, so check the first press separately from later presses.

**Close idle Samsung Home** independently controls cleanup after standby and inactivity. Neither switch disables Samsung Home. Closing Samsung Home when the overlay is first enabled, and the one-time background cleanup after TV startup, are separate operations. Direct Home interception bypasses the Home-press guard regardless of this preference. Custom launcher mode keeps its own native guard.

## Direct Home interception

For the Vetro overlay, **Direct Home interception** offers an optional compatibility path. Enable it in Launcher, then select your physical remote and enable interception in Remapper. The setting defaults to off and does not select or grab a remote by itself. The status reports whether the remote is connected and how the last Home press was delivered.

The existing remote filter consumes Home only when it can write the event to the launcher's private input pipe. It retains the event timestamps and helper session for single and double presses. If the pipe is unavailable at the start of a press, that press passes through ordinary Home handling. Press/release decisions stay together when settings or availability change. Listening and disconnected remotes leave direct delivery inactive.

A directly delivered Home press opens or closes Vetro without starting the Samsung Home close guard. **Close idle Samsung Home** independently controls background cleanup: turn it off to retain Samsung Home, or leave it on to close Samsung Home when idle. Explicitly opening Samsung Home remains supported. This does not disable Samsung Home or prevent Samsung from starting its own services during boot or wake.

Custom launcher mode uses native handling. Selecting Samsung Home as the Home destination also restores native handling. Turning off Direct Home interception restores the default input path without changing the idle-cleanup preference.

Direct delivery is adapted from [tomcraft's Home interception work](https://github.com/andrearicci93/vetro/pull/30), with timestamped gesture delivery by pponce.

Home is reserved for this shared assignment. New enabled physical shortcuts for code 63 are refused; previously saved Home rules remain visible but inactive and can be retained when other shortcuts are edited. The remote bridge forwards physical Home to the native launcher instead of running a second Home shortcut. Volume, Mute, the number pad, other shortcuts, and listening keep their own input handling.

Home sent by name through Vetro uses the running launcher's control pipe while its claim is active; otherwise it follows the system key path. Support for other HDMI-CEC and network remotes depends on the events the TV delivers.

## Double press

With **Toggle Vetro overlay** selected, enable **Double press Home** in Launcher to open the Home shortcut or a separately selected app. The first press immediately shows or hides the overlay. A second press within 350 ms opens the selected destination after the overlay closes.

Double press requires two physical presses, with a release between them, from the same input device. Holding Home, duplicate events, and window echoes do not count as a second press. Other keys, input-device reconnection, or a settings change reset an unfinished pair. Home commands sent by name remain single-press actions.

Changes apply to the running launcher without restarting it. Saving waits for acknowledgement before storing the setting; a failed save attempts to restore the previous runtime setting and reports any recovery failure. When the overlay is off, settings are saved for its next start. Double press does not change Custom launcher mode or the shared Home destination.
