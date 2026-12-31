# Home features test package

This custom package uses upstream Vetro 0.7.9 plus changes through `e349565`. It includes a configurable overlay Home tile, optional double-press Home, and an independent Home-press close switch. It uses native Home claiming.

In **Vetro UI → Launcher → Home and sources**, use **Home shortcut** to choose the tile’s app and a 1–12 character label. See [Double-press Home](../app/docs/DOUBLE-PRESS-HOME.md) and [Samsung Home closing](../app/docs/HOME-CLOSING.md) for the other controls. Custom launcher mode keeps its standard input and close handling. The remote helper comes from the upstream base. The native launcher is compiled from source.

## Build

From a clean checkout with Node and .NET 10:

```sh
dotnet build dock/Launcher.csproj -c Release -p:UseAppHost=false
node tools/build-home-features.cjs
```

The build produces a full unsigned WGT, source revision, checksums and manifest. Signing for a target TV is required before installation. The builder checks feature metadata and all package file hashes.

## Install

`install-home-features.py` runs in a Linux terminal. Supply `--project-root`, `--tv`, `--local-ip`, `--revision`, `--ci-run`, and `--report-host`. The project must contain the existing Apps2Samsung CLI locator at `vetro-install/bin/apps2samsung-beta.path` and an existing usable Partner certificate for the TV. The pinned CLI is `3.2.0-beta+48a04324a1981b0712690729b2f3d58755db8395`.

Keep Developer Mode Host PC IP at `127.0.0.1`. Use TV-Store’s available idle relay, or Vetro’s SDB tunnel with **Allow SDB from the local network** enabled. Close competing installers/debug sessions. The script reads connection settings; it does not enable them.

The installer uses the GitHub Actions package when GitHub CLI is signed in. If unavailable, it checks out the same revision in the project folder and builds the package with Git, Node and .NET 10. On Linux x64 it can download and check the SDK inside the project if needed. The TV uses the existing Vetro package ID. An official Vetro update can replace the custom features.

The installer checks the exact successful CI revision, package identity and hashes, and existing certificate. It submits installation once. Unclear CLI results and timeouts proceed to live verification; reruns only verify the recorded attempt. Leave the TV on and open Vetro if needed. A cold boot is not required in advance.

Verification checks the running service revision, connected root, installed native hashes, and the existing launcher launch record against its observed PID and DLL stamp. Only relevant build fields are retained; unrelated preferences and raw signing output are not saved. A switched-off launcher is reported as off rather than as a verified process. Remote-helper verification covers its installed file.

The script never uninstalls Vetro, resets settings, creates certificates or reboots the TV. If verification times out, open Vetro and rerun; a TV restart is a fallback if the new service cannot load or root cannot connect. It prints the report path and a transfer command.
