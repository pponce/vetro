# Home integration build

This branch combines Home duplicate-delivery handling, supervised close completion,
configurable Home shortcuts and assignments, double-press destinations, and optional
direct Home interception and a configurable native Home close guard on Vetro 0.7.3. Source checks compile the TV launcher and
remote input helper and publish a full unsigned WGT, a
manifest with every packaged file's checksum, and the source commit.

Native Home handling retains its close guard by default. For the overlay,
**Close Samsung Home on Home press** can disable that guard while leaving the
native Home-key claim enabled. Saving restarts the overlay. Direct Home interception uses the
selected Remapper filter to deliver Home directly to the Vetro overlay without
arming that guard. Close idle Samsung Home controls a separate cleanup operation.
Direct interception defaults to off and requires a connected, actively filtered
physical remote. See [Home destinations](../app/docs/HOME-DESTINATIONS.md).

## Package

From a clean checkout with Node and .NET 10 installed:

```sh
dotnet build dock/Launcher.csproj -c Release -p:UseAppHost=false
dotnet build rooting/remote-input-build/RemoteInput.csproj -c Release -p:UseAppHost=false
node tools/build-home-integration.cjs
```

The builder uses the newly compiled launcher and remote helper without changing tracked prebuilt
files. It includes the full root integration and preserves package `vetrotvapp` and
application `vetrotvapp.app`. The package must be signed for the target TV before
installation.

## Install through TV-Store

`install-home-integration.py` runs on Linux in an interactive terminal. It requires an
existing project folder, an Apps2Samsung CLI locator at
`vetro-install/bin/apps2samsung-beta.path`, and an existing usable Partner certificate
covering the target TV. The supported CLI version is
`3.2.0-beta+48a04324a1981b0712690729b2f3d58755db8395`.

Open TV-Store on the TV and close other installer or debugger sessions. The
installer accepts either TV-Store's ready idle relay or Vetro's ready SDB tunnel.
If Vetro owns port 26201, enable **Allow SDB from the local network** in Vetro's
Quick settings → General → Essential settings. TV-Store's relay cannot listen on
that same port at the same time. The installer reads these settings and never
changes them automatically. Keep Developer Mode Host PC IP set to `127.0.0.1`. Run the script with
`--project-root`, `--tv`, `--local-ip`, `--revision`, `--ci-run`, and `--report-host`.
The revision must identify this integration and its successful Source checks run.
`--check-only` prepares and verifies the package and certificate without installing.

The installer downloads the checked artifact when authenticated GitHub CLI access
is available. Otherwise it compiles that same source in an isolated folder inside
the project, downloading a checksum-verified local .NET SDK if needed. It signs and
submits the package once, preserving its original identity. It never uninstalls Vetro,
resets settings, creates signing certificates, or restarts the TV automatically.

After installation, leave the TV on and open Vetro if needed. Verification runs
automatically for up to five minutes; no TV restart is required in advance. It checks
the running service commit, root connection, and installed launcher and remote-helper
checksums. For an active launcher it also checks the build and PID recorded by
launcher supervision against the current process and DLL stamp. An intentionally
disabled launcher is reported as off, rather than as a verified running process.
The helper checksum verifies its installed file; physical input behavior still needs
a remote check. Unrecognized CLI output and command timeouts proceed to this same
verification without resubmitting the installation. If Vetro requires pairing, enter its TV pairing code only in the
terminal. Pairing tokens and certificate contents are not saved in the report.

An attempt record prevents automatic duplicate installations. Rerunning after an
interrupted or uncertain install only verifies it. Retain the resulting report for
review if installation or verification stops. If verification times out, open Vetro and rerun to verify only. Restarting the TV
is a fallback if Vetro cannot load the new service or connect to root. Reports keep
CLI parsing status and verification evidence, not raw signing output. Manual Home
behavior testing follows successful verification.

## Test Home delivery

Enable the Vetro overlay and **Direct Home interception** in Launcher. In Remapper,
select the physical remote and turn **Remote interception** on; no unrelated
shortcut is required. Press Home and reload Launcher settings to read the last
delivery result. A connected filter alone does not confirm direct delivery.

With **Close idle Samsung Home** off, open Samsung Home from the overlay and press
physical Home repeatedly, reopening Samsung Home between presses. Check for a
blink, source-screen transition, or slow reload. Then check the configured double
press, normal remote keys, standby/wake, and recovery after disabling interception.
Idle cleanup can be tested separately with its own switch on. Leave **Disable
Samsung Home** off.

## Test native claiming without the close guard

Choose **Toggle Vetro overlay** as the Home destination. Turn **Direct Home interception**,
**Close Samsung Home on Home press**, and **Close idle Samsung Home** off. Leave
**Disable Samsung Home** off. The Home-close preference restarts the overlay.

Open Samsung Home, press physical Home once, then repeat after reopening Samsung
Home. Record the first press separately from subsequent presses and check whether
Samsung Home remains quick to reopen. This checks native claiming without the
Home-press close guard; it does not promise Samsung Home will stay open during
initial overlay enable or TV startup. Double press and ordinary remote keys should
also be checked. To return to direct interception, switch it on with Remapper's
physical remote selected and interception active. Turn **Close Samsung Home on
Home press** on to restore the default guard for any native fallback presses.
