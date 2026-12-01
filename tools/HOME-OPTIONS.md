# Home options test package

This Vetro 0.7.3 package includes a configurable overlay Home tile, optional double-press Home, and an independent Home-press close switch. Two additional switches select the duplicate-event implementation from #113 and the close-completion implementation from #117. Both test switches default to off. Every mode retains native Home claiming. Shared Launcher/Remapper Home assignment and direct physical Home interception are not included.

See [Home options](../app/docs/HOME-DESTINATIONS.md) for the controls. Custom launcher mode keeps the released input and close handling. The remote helper is the unchanged official 0.7.3 binary. The native launcher is compiled from this branch so its selected test modes and double-press logic are present.

## Build

From a clean checkout with Node and .NET 10:

```sh
dotnet build dock/Launcher.csproj -c Release -p:UseAppHost=false
node tools/build-home-options.cjs
```

The build produces a full unsigned WGT, source revision, checksums and manifest. Signing for a target TV is required before installation. The builder checks that the selected features are included and that direct interception and shared Home assignment are absent.

## Install

`install-home-options.py` runs in a Linux terminal. Supply `--project-root`, `--tv`, `--local-ip`, `--revision`, `--ci-run`, and `--report-host`. The project must contain the existing Apps2Samsung CLI locator at `vetro-install/bin/apps2samsung-beta.path` and an existing usable Partner certificate for the TV. The pinned CLI is `3.2.0-beta+48a04324a1981b0712690729b2f3d58755db8395`.

Keep Developer Mode Host PC IP at `127.0.0.1`. Use TV-Store’s available idle relay, or Vetro’s SDB tunnel with **Allow SDB from the local network** enabled. Close competing installers/debug sessions. The script reads connection settings; it does not enable them.

The installer checks the exact successful CI revision, package identity and hashes, and existing certificate. It submits installation once. Unclear CLI results and timeouts proceed to live verification; reruns only verify the recorded attempt. Leave the TV on and open Vetro if needed. A cold boot is not required in advance.

Verification checks the running service revision, connected root, installed native hashes, and the existing launcher launch record against its observed PID and DLL stamp. Only relevant build fields are retained; unrelated preferences and raw signing output are not saved. A switched-off launcher is reported as off rather than as a verified process. Remote-helper verification covers its installed file.

The script never uninstalls Vetro, resets settings, creates certificates or reboots the TV. If verification times out, open Vetro and rerun; a TV restart is a fallback if the new service cannot load or root cannot connect. It prints the report path and a transfer command.

## Compare the test modes

Keep the Vetro overlay on, Samsung Home enabled, **Close idle Samsung Home** off, and **Double-press Home** off while comparing single presses. Use Samsung Home as the overlay Home tile. Disable any separate physical Home remap.

With **Close Samsung Home on Home press** on, compare both test fixes off, only #113 on, only #117 on, and both on. After a switch change, wait for the launcher to report running and allow at least three seconds for earlier close bursts to settle. Open Samsung Home before each trial. Record the first press separately from repeated presses, any overlay disappearing, black-screen transition, and reopening delay.

Then compare the Home-press close switch off with the same fix choices. #117 is inactive while closing is off. Finally enable double-press with a chosen destination and check a single press, two quick presses, and normal navigation. A successful combined test does not by itself establish which race occurred on the TV.
