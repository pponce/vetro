# Home integration build

This branch combines Home duplicate-delivery handling, supervised close completion,
configurable Home shortcuts and assignments, and double-press destinations on Vetro
0.7.3. Source checks compile the TV launcher and publish a full unsigned WGT, a
manifest with every packaged file's checksum, and the source commit.

The physical Home close guard remains enabled. Close idle Samsung Home controls a
separate cleanup operation. Testing this build establishes how the combined changes
behave; it does not establish the cause of a Samsung Home restart.

## Package

From a clean checkout with Node and .NET 10 installed:

```sh
dotnet build dock/Launcher.csproj -c Release -p:UseAppHost=false
node tools/build-home-integration.cjs
```

The builder uses the newly compiled native launcher without changing tracked prebuilt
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

After installation, follow the terminal prompt to open Vetro and restart the TV.
Verification checks the running service commit, root connection, and installed native
launcher checksum. If Vetro requires pairing, enter its TV pairing code only in the
terminal. Pairing tokens and certificate contents are not saved in the report.

An attempt record prevents automatic duplicate installations. Rerunning after an
interrupted or uncertain install only verifies it. Retain the resulting report for
review if installation or verification stops. Manual Home behavior testing follows
successful verification.
