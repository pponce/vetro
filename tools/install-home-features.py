#!/usr/bin/env python3
"""Install one pinned Home features build through TV-Store or Vetro's SDB tunnel.

Reuses the existing Partner signing profile and original Vetro package ID.
An install attempt is recorded before submission; reruns verify that attempt.
No uninstall, settings reset, automatic TV reboot, or backup is performed.
"""
import argparse
import datetime
import fcntl
import getpass
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

REPO = 'pponce/vetro'
API = 'https://api.github.com/repos/' + REPO
BRANCH = 'integration/home-features-0.7.9'
BASELINE = 'e3495650af81b78299958c871633047aeb6daf36'
CLI_VERSION = '3.2.0-beta+48a04324a1981b0712690729b2f3d58755db8395'
ARTIFACT = 'vetro-home-features-unsigned'
SDK_VERSION = '10.0.404'
SDK_URL = 'https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.404/dotnet-sdk-10.0.404-linux-x64.tar.gz'
SDK_SHA512 = '577d0eb17fec33d029104c5c63a1ab0accc3e28776274abef2218dbac5af18d2109b5406d26b31d76f5c245215e3ba0926a94c20246c672c41847c9e1eb1dc50'
PACKAGE = ARTIFACT + '.wgt'
PR_NUMBERS = [118, 167, 380]
FEATURES = ['homeShortcut', 'doubleHome', 'closeHomeOnPress']
STOCK_REMOTE_SHA256 = '74ff7551f5104e209c24f1e50cd437c74d653f06430417a1d77d043d0d9968ec'
_verification_token = None


class Stop(RuntimeError):
    pass


def require(value, message):
    if not value:
        raise Stop(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Stop('Unexpected HTTP redirect; stopped.')


def request_json(url, body=None, token=None, timeout=20):
    headers = {'Accept': 'application/json', 'User-Agent': 'vetro-home-features-installer'}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as response:
        data = response.read(8 * 1024 * 1024 + 1)
    require(len(data) <= 8 * 1024 * 1024, 'Response exceeded its size limit.')
    return json.loads(data)


def run(command, timeout=120, cwd=None, env=None):
    return subprocess.run([str(v) for v in command], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=timeout, cwd=cwd, env=env)


def checked(command, **kwargs):
    result = run(command, **kwargs)
    require(result.returncode == 0, Path(str(command[0])).name + ' failed (exit ' + str(result.returncode) + ').')
    return result.stdout


def write_json(path, value):
    with path.open('x', encoding='utf-8') as output:
        json.dump(value, output, indent=2)
        output.write('\n')
        output.flush()
        os.fsync(output.fileno())


def file_hash(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def verify_ci(revision, ci_run):
    result = request_json(API + '/actions/runs/' + str(ci_run))
    require(result.get('head_sha') == revision and result.get('head_branch') == BRANCH
            and result.get('event') == 'push' and result.get('status') == 'completed'
            and result.get('conclusion') == 'success', 'The pinned integration build has not passed CI.')
    jobs = request_json(API + '/actions/runs/' + str(ci_run) + '/jobs?per_page=100').get('jobs', [])
    check = [j for j in jobs if j.get('name') == 'check' and j.get('conclusion') == 'success']
    require(len(check) == 1, 'The integration check job is not successful.')
    passed = {s.get('name') for s in check[0].get('steps', []) if s.get('conclusion') == 'success'}
    require({'Application tests', 'Integration fixtures', 'Native launcher checks', 'Compile TV launcher from source',
             'Root Companion source checks', 'Tuner checks', 'Diagnostic parser tests', 'Verify built Home features package',
             'Installer safety tests', 'Root launcher settings IPC tests', 'Release hygiene and architecture',
             'Build selected Home features package'}.issubset(passed), 'Required Home features build checks are missing.')


def vetro_json(tv, path, body=None, timeout=20):
    global _verification_token
    token = _verification_token or os.environ.get('VETRO_TOKEN') or None
    require(token is None or re.fullmatch(r'[a-fA-F0-9]{64}', token), 'VETRO_TOKEN has an unexpected format.')
    base = 'http://' + tv + ':8099'
    try:
        return request_json(base + path, body, token=token, timeout=timeout)
    except urllib.error.HTTPError as error:
        if error.code != 401:
            raise
    pair = request_json(base + '/auth/pair', {'name': 'Home features verifier'})
    require(isinstance(pair.get('id'), str), 'Pairing request was not accepted.')
    print('Vetro requires pairing. Enter the code from Vetro on the TV here, not in chat.', flush=True)
    code = getpass.getpass('TV pairing code: ')
    answer = request_json(base + '/auth/confirm', {'id': pair['id'], 'code': code})
    token = answer.get('token')
    require(answer.get('ok') is True and isinstance(token, str) and re.fullmatch(r'[a-f0-9]{64}', token), 'Pairing was not confirmed.')
    _verification_token = token
    return request_json(base + path, body, token=token, timeout=timeout)


def installation_transport(tv, report):
    """Read documented status only; never change relay or LAN access settings."""
    deadline = time.monotonic() + 15
    relay = {}
    while True:
        try:
            relay = request_json('http://' + tv + ':8077/relay', timeout=5).get('relay') or {}
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
            break
        report['tvStoreRelay'] = {k: relay.get(k) for k in ['enabled', 'listening', 'port', 'sessions']}
        report['tvStoreRelay']['bindErrorPresent'] = bool(relay.get('error'))
        if not (relay.get('enabled') is True and relay.get('listening') is True
                and not relay.get('error') and relay.get('port') == 26201):
            break
        if type(relay.get('sessions')) is int and relay['sessions'] == 0:
            report['installationTransport'] = 'tv-store-relay'
            return
        require(time.monotonic() < deadline, 'Another relay session is open. Close other TV installers/debug windows.')
        time.sleep(1)
    # TV-Store documents that Vetro can own 26201, preventing its own relay
    # from listening. Vetro's authenticated read API reports LAN admission.
    try:
        status = vetro_json(tv, '/status', timeout=10)
        access = vetro_json(tv, '/sdb-access', timeout=10)
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
        raise Stop('Neither TV-Store nor Vetro provided a ready SDB path. Open TV-Store Settings and check Connect from Apps2Samsung (sdb relay). If port 26201 is in use, open Vetro and wait for root to connect.') from None
    tunnel = status.get('sdbTunnel') or {}
    report['vetroSdbAccess'] = {k: access.get(k) for k in ['available', 'enabled', 'active', 'port']}
    report['vetroSdbTunnel'] = {k: tunnel.get(k) for k in ['listening', 'port']}
    report['vetroSdbTunnel']['addressInUse'] = 'EADDRINUSE' in str(tunnel.get('error') or '')
    if access.get('enabled') and not access.get('active'):
        print('Vetro LAN access is saved on, but its tunnel is unavailable.' +
              (' Port 26201 is already in use.' if report['vetroSdbTunnel']['addressInUse'] else ''), flush=True)
    require(bool((status.get('app') or {}).get('sourceRevision'))
            and tunnel.get('listening') is True and tunnel.get('port') == 26201
            and access.get('available') is True and access.get('port') == 26201,
            'Vetro does not have a ready SDB tunnel. Open Vetro and wait for root to connect, or enable the TV-Store relay if its port is free.')
    require(access.get('enabled') is True and access.get('active') is True,
            'Vetro owns the SDB port, but LAN access is off. In Vetro, open Quick settings > General > Essential settings and turn on Allow SDB from the local network. Then rerun this script.')
    require((status.get('agent') or {}).get('connected') is True,
            'Vetro SDB access is available; wait for Vetro root to connect, then rerun.')
    report['installationTransport'] = 'vetro-sdb-tunnel'


def partner_profile(result):
    duid = result.get('tvDuid')
    require(result.get('ok') is True and isinstance(duid, str) and re.fullmatch(r'[A-Za-z0-9]{10,64}', duid),
            'Could not verify the TV through the existing relay.')
    profiles = [p for p in result.get('profiles', []) if p.get('level') == 'Partner'
                and p.get('exists') is True and p.get('usable') is True
                and duid.lower() in [str(v).lower() for v in p.get('duids', [])]]
    require(len(profiles) == 1 and profiles[0].get('path'),
            'No unique usable existing Partner certificate covers this TV. No certificate was created.')
    return duid, Path(profiles[0]['path'])


def certificate_files(profile):
    result = {}
    for name in ['author.p12', 'distributor.p12', 'password.txt']:
        path = profile / name
        require(path.is_file() and path.stat().st_size > 0, 'An existing signing-profile file is missing.')
        result[name] = file_hash(path)
    return result


def verify_package(folder, revision):
    manifest = json.loads((folder / 'manifest.json').read_text())
    require(manifest.get('format') == 'vetro-home-features-v1'
            and manifest.get('sourceRevision') == revision and manifest.get('sourceDirty') is False
            and manifest.get('version') == '0.7.9' and manifest.get('baseline') == BASELINE
            and manifest.get('prs') == PR_NUMBERS and manifest.get('packageName') == PACKAGE,
            'Package manifest does not match the requested integration.')
    package = folder / PACKAGE
    require(package.is_file() and package.stat().st_size <= 128 * 1024 * 1024, 'Package missing or too large.')
    require(file_hash(package) == manifest.get('packageSha256'), 'Package checksum does not match its manifest.')
    hashes = manifest.get('files')
    require(isinstance(hashes, dict) and len(hashes) > 10, 'Package file manifest is invalid.')
    require(isinstance(manifest.get('nativeSha256'), str) and re.fullmatch(r'[a-f0-9]{64}', manifest['nativeSha256']),
            'Native payload identity is invalid.')
    require(manifest.get('features') == FEATURES and isinstance(manifest.get('remoteInputSha256'), str)
            and re.fullmatch(r'[a-f0-9]{64}', manifest['remoteInputSha256']), 'Remote helper identity is invalid.')
    require(manifest['remoteInputSha256'] == STOCK_REMOTE_SHA256, 'This build requires the official remote helper.')
    with zipfile.ZipFile(package) as archive:
        names = archive.namelist()
        require(len(set(names)) == len(names) and set(names) == set(hashes), 'Package entries do not match the manifest.')
        require(sum(i.file_size for i in archive.infolist()) <= 256 * 1024 * 1024, 'Expanded package is too large.')
        for name in names:
            require(not name.startswith('/') and '..' not in Path(name).parts, 'Unsafe package path.')
            require(hashlib.sha256(archive.read(name)).hexdigest() == hashes[name], 'Package entry checksum mismatch.')
        config = ET.fromstring(archive.read('config.xml'))
        apps = config.findall('{http://tizen.org/ns/widgets}application')
        require(config.get('version') == manifest['version'], 'Unexpected widget version.')
        require(not any(re.search(r'(?:^|/)(?:author-signature|signature[0-9]+)\.xml$|\.(?:cs|p12|pem|key|pfx|cer)$', name, re.I)
                        for name in names), 'Expected an unsigned package without signing material or source files.')
        require(len(apps) == 1 and apps[0].get('id') == 'vetrotvapp.app'
                and apps[0].get('package') == 'vetrotvapp', 'Unexpected Vetro package identity.')
        require(hashes.get('native/dock/tvlauncher-dotnet.dll') == manifest.get('nativeSha256'), 'Native payload checksum mismatch.')
        require(hashes.get('payload/SamsungTvRemoteInputAgent.dll') == manifest['remoteInputSha256'], 'Remote helper checksum mismatch.')
        for name in ['native/dashboard.html.gz', 'service/dotnet.js', 'service/home-double-press.js', 'service/root-agent.js', 'payload/SamsungTvRootAgent.dll']:
            require(name in hashes, 'Full root integration is missing.')
        require(hashlib.sha1(archive.read('native/dock/tvlauncher-dotnet.dll')).hexdigest()[:12] == manifest.get('nativeStamp'), 'Launcher runtime stamp mismatch.')
        code = archive.read('service/build-info.js').decode()
        match = re.fullmatch(r"'use strict';\s*module\.exports = (\{.*\});\s*", code, re.S)
        require(match is not None, 'Unexpected build metadata format.')
        info = json.loads(match.group(1))
        require(info.get('version') == '0.7.9' and info.get('sourceRevision') == revision and info.get('sourceDirty') is False
                and info.get('homeFeatures', {}).get('prs') == PR_NUMBERS
                and info.get('homeFeatures', {}).get('baseline') == BASELINE
                and info.get('homeFeatures', {}).get('nativeSha256') == manifest['nativeSha256']
                and info.get('homeFeatures', {}).get('features') == FEATURES
                and info.get('homeFeatures', {}).get('nativeStamp') == manifest['nativeStamp']
                and info.get('homeFeatures', {}).get('remoteInputSha256') == manifest['remoteInputSha256'],
                'Package build identity is not verified.')
    return package, manifest


def build_environment(project):
    env = {k: v for k, v in os.environ.items() if not k.startswith('VETRO_')}
    env.update({'DOTNET_CLI_TELEMETRY_OPTOUT': '1', 'DOTNET_SKIP_FIRST_TIME_EXPERIENCE': '1',
                'DOTNET_NOLOGO': '1', 'DOTNET_CLI_HOME': str(project / 'vetro-install/build-tools/cli-home')})
    return env


def dotnet_tool(project, env):
    for candidate in [shutil.which('dotnet'), str(Path.home() / '.dotnet/dotnet')]:
        if candidate and Path(candidate).is_file():
            result = run([candidate, '--list-sdks'], timeout=30, env=env)
            if result.returncode == 0 and re.search(r'^10\.0\.', result.stdout, re.M):
                return candidate
    require(platform.system() == 'Linux' and platform.machine() in ['x86_64', 'amd64'],
            'Local source build requires a .NET 10 SDK on this platform.')
    folder = project / 'vetro-install/build-tools' / ('dotnet-' + SDK_VERSION)
    executable = folder / 'dotnet'
    if executable.is_file():
        require(checked([executable, '--version'], timeout=30, env=env).strip() == SDK_VERSION, 'Cached SDK identity differs.')
        return executable
    require(not folder.exists() or not any(folder.iterdir()), 'An incomplete SDK folder exists; retain it for review.')
    folder.parent.mkdir(parents=True, exist_ok=True)
    archive = folder.parent / ('dotnet-' + SDK_VERSION + '-linux-x64.tar.gz')
    if not archive.exists():
        print('Downloading the verified .NET build tools into the project folder (once)...', flush=True)
        part = archive.with_suffix('.part')
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
            with opener.open(SDK_URL, timeout=60) as response, part.open('wb') as output:
                total = 0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    require(total <= 700 * 1024 * 1024, 'SDK download exceeds its limit.')
                    output.write(chunk)
                    if total % (32 * 1024 * 1024) == 0:
                        print('Build tools downloaded: ' + str(total // (1024 * 1024)) + ' MiB', flush=True)
            require(file_hash(part, 'sha512') == SDK_SHA512, 'Official SDK checksum verification failed.')
            part.replace(archive)
        finally:
            part.unlink(missing_ok=True)
    require(file_hash(archive, 'sha512') == SDK_SHA512, 'Cached SDK checksum verification failed.')
    require(hasattr(tarfile, 'data_filter'), 'This source-build fallback requires a Python with safe tar extraction support.')
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as bundle:
        bundle.extractall(folder, filter='data')
    require(checked([executable, '--version'], timeout=30, env=env).strip() == SDK_VERSION, 'Extracted SDK identity differs.')
    return executable


def checkout(folder, revision):
    source = folder / 'source'
    if not source.exists():
        checked(['git', 'clone', '--depth', '1', '--single-branch', '--branch', BRANCH,
                 'https://github.com/' + REPO + '.git', source], timeout=600)
    require(not checked(['git', '-C', source, 'status', '--porcelain'], timeout=30).strip(), 'Source folder has local edits; nothing overwritten.')
    require(checked(['git', '-C', source, 'remote', 'get-url', 'origin'], timeout=30).strip()
            == 'https://github.com/' + REPO + '.git', 'Unexpected source repository.')
    actual = checked(['git', '-C', source, 'rev-parse', 'HEAD'], timeout=30).strip()
    if actual != revision:
        checked(['git', '-C', source, 'fetch', '--depth', '1', 'origin', revision], timeout=300)
        checked(['git', '-C', source, 'checkout', '--detach', revision], timeout=30)
    require(checked(['git', '-C', source, 'rev-parse', 'HEAD'], timeout=30).strip() == revision, 'Unexpected source revision.')
    return source


def prepare_package(project, folder, revision, ci_run, report):
    artifact = folder / 'ci-package'
    local = folder / 'local-package'
    for candidate in [artifact, local]:
        if (candidate / 'manifest.json').exists():
            package, manifest = verify_package(candidate, revision)
            report['packageOrigin'] = 'github-actions' if candidate == artifact else 'local-source-build'
            return package, manifest
    gh = shutil.which('gh')
    if gh and run([gh, 'auth', 'status'], timeout=30).returncode == 0:
        artifact.mkdir(exist_ok=True)
        print('Downloading the checked integration package...', flush=True)
        result = run([gh, 'run', 'download', str(ci_run), '--repo', REPO, '--name', ARTIFACT, '--dir', artifact], timeout=300)
        if result.returncode == 0:
            package, manifest = verify_package(artifact, revision)
            report['packageOrigin'] = 'github-actions'
            return package, manifest
        print('Artifact download unavailable; building the same pinned source locally.', flush=True)
    else:
        print('Preparing the pinned source for one local build...', flush=True)
    require(shutil.which('git') and shutil.which('node'), 'Existing git and node tools are required for the source-build fallback.')
    source = checkout(folder, revision)
    env = build_environment(project)
    dotnet = dotnet_tool(project, env)
    report['sdkVersion'] = checked([dotnet, '--version'], env=env, timeout=30).strip()
    print('Compiling the TV launcher from the integrated source...', flush=True)
    result = run([dotnet, 'build', 'dock/Launcher.csproj', '-c', 'Release', '-p:UseAppHost=false'], cwd=source, env=env, timeout=600)
    (folder / 'native-build.log').write_text(result.stdout + result.stderr)
    require(result.returncode == 0, 'Native compilation failed; see native-build.log in this build folder.')
    checked(['node', 'tools/build-home-features.cjs', local], cwd=source, env=env, timeout=120)
    package, manifest = verify_package(local, revision)
    report['packageOrigin'] = 'local-source-build'
    return package, manifest


def install_command(cli, package, tv, local_ip, duid):
    return [str(cli), 'install', str(package), '--partner', '--duids', duid, '--own-id',
            '--tv', tv, '--local-ip', local_ip, '--launch', '--yes', '--json', '--no-browser']


def attempt_mode(attempt, revision, tv):
    if not attempt.exists():
        return 'install'
    saved = json.loads(attempt.read_text())
    require(saved.get('revision') == revision and saved.get('target') == hashlib.sha256(tv.encode()).hexdigest(),
            'The install record belongs to a different build or TV.')
    return 'verify'


def parse_install_result(output):
    """CLI JSON may follow the SDB engine's console log. Never persist raw output."""
    if isinstance(output, bytes):
        output = output.decode('utf-8', errors='replace')
    text = (output or '').lstrip('\ufeff')
    if len(text) > 1024 * 1024:
        return {}, 'oversized'
    try:
        value = json.loads(text)
        if isinstance(value, dict) and isinstance(value.get('ok'), bool):
            return value, 'json'
    except ValueError:
        pass
    candidates = []
    decoder = json.JSONDecoder()
    for match in re.finditer(r'(?m)^\s*\{', text):
        try:
            value, _ = decoder.raw_decode(text, text.index('{', match.start()))
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get('ok'), bool):
            candidates.append(value)
    return (candidates[0], 'json-after-log') if len(candidates) == 1 else ({}, 'unresolved')


def submit_install(command, report):
    try:
        result = run(command, timeout=360)
        output = result.stdout
        report['cliExitCode'] = result.returncode
        report['cliTimedOut'] = False
    except subprocess.TimeoutExpired as error:
        output = error.stdout
        report['cliExitCode'] = None
        report['cliTimedOut'] = True
    answer, kind = parse_install_result(output)
    report['cliResultFormat'] = kind
    report['cliOutputLength'] = len(output or '')
    # Fixed fields only: stdout can contain signing details, TV IDs, or addresses.
    report['cliReportedOk'] = answer.get('ok') if isinstance(answer.get('ok'), bool) else None
    mismatch = any(answer.get(k) not in (None, wanted) for k, wanted in
                   [('appId', 'vetrotvapp.app'), ('packageId', 'vetrotvapp')])
    report['cliIdentityMismatch'] = mismatch
    report['cliInstallConfirmed'] = (report['cliExitCode'] == 0 and answer.get('ok') is True
                                     and answer.get('appId') == 'vetrotvapp.app'
                                     and answer.get('packageId') == 'vetrotvapp')
    report['launchConfirmed'] = report['cliInstallConfirmed'] and answer.get('launched') is True


def verify_running(tv, revision, native_sha, report):
    remote_sha = report.get('remoteInputSha256')
    native_stamp = report.get('nativeStamp')
    require(isinstance(native_stamp, str) and re.fullmatch(r'[a-f0-9]{12}', native_stamp), 'Expected launcher runtime stamp is missing.')
    require(isinstance(remote_sha, str) and re.fullmatch(r'[a-f0-9]{64}', remote_sha), 'Expected remote helper checksum is missing.')
    deadline = time.monotonic() + 300
    progress = None
    while time.monotonic() < deadline:
        try:
            status = vetro_json(tv, '/status', timeout=10)
            info = status.get('app') or {}
            report['runningRevision'] = info.get('sourceRevision')
            report['rootConnected'] = (status.get('agent') or {}).get('connected') is True
            report['staleServiceRevision'] = bool(info.get('sourceRevision') and info.get('sourceRevision') != revision)
            current = str(info.get('sourceRevision') or 'unknown')[:12]
            stage = ('Service ' + current + '; expected ' + revision[:12] +
                     '; root ' + ('connected' if report['rootConnected'] else 'not connected') + '.')
            if report['staleServiceRevision']:
                stage += ' Waiting for the updated service. If this persists, fully restart the TV and rerun; installation will not repeat.'
            elif not report['rootConnected']:
                stage += ' Open Vetro and wait for root to connect.'
            if info.get('sourceRevision') == revision and report['rootConnected']:
                require(info.get('sourceDirty') is False and info.get('homeFeatures', {}).get('nativeSha256') == native_sha
                        and info.get('homeFeatures', {}).get('features') == FEATURES
                        and info.get('homeFeatures', {}).get('remoteInputSha256') == remote_sha
                        and info.get('homeFeatures', {}).get('nativeStamp') == native_stamp,
                        'Running package metadata does not match the prepared integration.')
                for key, relative, expected in [
                        ('installedNativeHashVerified', 'native/dock/tvlauncher-dotnet.dll', native_sha),
                        ('installedRemoteInputHashVerified', 'payload/SamsungTvRemoteInputAgent.dll', remote_sha)]:
                    if report.get(key):
                        continue
                    command = ('for p in /opt/usr/home/owner/apps_rw/vetrotvapp/res/wgt/' + relative +
                               ' /opt/usr/apps/vetrotvapp/res/wgt/' + relative +
                               '; do if [ -f "$p" ]; then sha256sum "$p"; fi; done')
                    result = vetro_json(tv, '/exec', {'cmd': command}, timeout=30)
                    hashes = re.findall(r'(?m)^([a-f0-9]{64})\s+/', result.get('output') or result.get('stdout') or '')
                    require(result.get('ok') is True and result.get('exit_code') == 0 and not result.get('timed_out')
                            and bool(hashes) and set(hashes) == {expected},
                            'Running service matches, but the installed native payload hash was not confirmed: ' + relative)
                    report[key] = True
                dock = vetro_json(tv, '/dock', timeout=20)
                report['launcherMode'] = dock.get('mode')
                report['launcherRunning'] = dock.get('running')
                require(all(key in dock for key in FEATURES), 'The running launcher does not report all three Home settings.')
                require('directHome' not in dock, 'The running launcher still exposes direct Home interception.')
                off = (dock.get('mode') == 'off' and dock.get('enabled') is False
                       and not dock.get('customApp') and dock.get('running') is False)
                saved = {}
                if not off:
                    # Read the existing launch record without exposing unrelated preferences.
                    result = vetro_json(tv, '/exec', {'cmd': 'cat /opt/usr/home/owner/share/vetro-dock.json'}, timeout=15)
                    if result.get('ok') is True and result.get('exit_code') == 0 and not result.get('timed_out'):
                        saved = json.loads(result.get('output') or result.get('stdout') or '{}')
                    require(isinstance(saved, dict), 'Unexpected launcher state format.')
                report['launcherRuntimeBuild'] = saved.get('build')
                report['launcherRuntimePid'] = saved.get('buildPid')
                report['closeHomeOnPress'] = dock.get('closeHomeOnPress')
                report['closeIdleHome'] = dock.get('closeIdleHome')
                active = (dock.get('mode') in ('vetro', 'custom') and dock.get('running') is True and not dock.get('busy')
                          and saved.get('build') == info.get('version', '') + '+' + revision
                          and type(dock.get('pid')) is int and dock['pid'] > 0
                          and saved.get('buildPid') == dock['pid'] and saved.get('dllStamp') == native_stamp)
                report['runningNativeBuildVerified'] = active
                report['launcherIntentionallyOff'] = off
                if active or off:
                    report['runningServiceVerified'] = True
                    report['installationConfirmed'] = True
                    return
                stage = 'New service and installed files verified. Waiting for launcher supervision to start the matching build.'
            if stage != progress:
                print(stage, flush=True)
                progress = stage
        except urllib.error.HTTPError as error:
            if error.code not in (408, 429, 500, 502, 503, 504):
                raise Stop('Vetro verification access was refused; no reinstallation was attempted.') from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            pass  # A service reload can interrupt any verification request.
        time.sleep(5)
    if report.get('staleServiceRevision'):
        raise Stop('The service is still running revision ' + str(report.get('runningRevision'))[:12] + '. Fully restart the TV, open Vetro, then rerun this same script to verify. No repeat installation will be submitted.')
    raise Stop('The running build was not fully confirmed. Open Vetro and rerun to verify without reinstalling. A TV restart is a fallback only if Vetro cannot load the new service or connect to root.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', required=True)
    parser.add_argument('--tv', required=True)
    parser.add_argument('--local-ip', required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--ci-run', required=True, type=int)
    parser.add_argument('--report-host', required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    print('=== Vetro Home features START ===', flush=True)
    report = {'targetRevision': args.revision, 'ciRun': args.ci_run, 'prs': PR_NUMBERS,
              'installAttemptedThisRun': False, 'installationConfirmed': False,
              'runningServiceVerified': False, 'installedNativeHashVerified': False,
              'hardwareAcceptancePending': True, 'errors': []}
    report_path = None
    lock = None
    success = False
    try:
        os.umask(0o077)
        require(re.fullmatch(r'[a-f0-9]{40}', args.revision), 'Invalid pinned revision.')
        for address in [args.tv, args.local_ip]:
            ipaddress.IPv4Address(address)
        require(re.fullmatch(r'[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+', args.report_host), 'Invalid report host.')
        project = Path(args.project_root).expanduser().resolve()
        require(project.is_dir() and ' ' not in str(project), 'Use the existing project folder without spaces.')
        folder = project / 'vetro-install' / ('home-features-079-' + args.revision[:12])
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        report_path = folder / ('report-' + stamp + '.json')
        lock = (folder / 'install.lock').open('a')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop('Another integration installer is running.') from None
        attempt = folder / 'install-attempt.json'
        mode = attempt_mode(attempt, args.revision, args.tv)
        if mode == 'verify':
            saved = json.loads(attempt.read_text())
            native_sha = saved['nativeSha256']
            report['remoteInputSha256'] = saved['remoteInputSha256']
            report['nativeStamp'] = saved['nativeStamp']
            require(isinstance(native_sha, str) and re.fullmatch(r'[a-f0-9]{64}', native_sha), 'Invalid recorded launcher identity.')
            report['nativeSha256'] = native_sha
            report['packageSha256'] = saved.get('packageSha256')
            report['priorInstallAttemptFound'] = True
            require(not args.check_only, 'An install is already recorded. Rerun without --check-only to verify it.')
            print('An installation was already submitted. This run only verifies it.', flush=True)
            print('Keep the TV on. Open Vetro if needed; verification starts now without a required TV restart.', flush=True)
        else:
            print('Checking the exact integration revision and successful build...', flush=True)
            verify_ci(args.revision, args.ci_run)
            package, manifest = prepare_package(project, folder, args.revision, args.ci_run, report)
            native_sha = manifest['nativeSha256']
            report['remoteInputSha256'] = manifest['remoteInputSha256']
            report['nativeStamp'] = manifest['nativeStamp']
            report['packageSha256'] = manifest['packageSha256']
            report['nativeSha256'] = native_sha
            print('Package, rebuilt launcher and official remote helper verified. Checking the TV installation connection...', flush=True)
            locator = project / 'vetro-install/bin/apps2samsung-beta.path'
            require(locator.is_file(), 'The saved Apps2Samsung CLI locator was not found.')
            cli = Path(locator.read_text().strip()).expanduser().resolve()
            require(cli.is_file() and os.access(cli, os.X_OK), 'The saved Apps2Samsung CLI is unavailable.')
            require(CLI_VERSION in checked([cli, '--version'], timeout=20), 'The saved CLI differs from the verified relay version.')
            installation_transport(args.tv, report)
            print('Connection: ' + report['installationTransport'], flush=True)
            certificate = json.loads(checked([cli, 'cert', '--partner', '--tv', args.tv,
                                              '--local-ip', args.local_ip, '--json'], timeout=90))
            duid, profile = partner_profile(certificate)
            certificate_before = certificate_files(profile)
            report['existingPartnerCertificateVerified'] = True
            if args.check_only:
                report['preparationComplete'] = True
                success = True
                print('PREPARED: package and existing certificate verified; no install submitted.', flush=True)
                return 0
            installation_transport(args.tv, report)
            require(certificate_files(profile) == certificate_before, 'Signing profile changed during preparation.')
            write_json(attempt, {'revision': args.revision, 'nativeSha256': native_sha, 'nativeStamp': report['nativeStamp'], 'remoteInputSha256': report['remoteInputSha256'],
                                'target': hashlib.sha256(args.tv.encode()).hexdigest(),
                                'packageSha256': manifest['packageSha256'], 'startedAt': stamp})
            report['installAttemptedThisRun'] = True
            print('Signing and installing once through ' + report['installationTransport'] + '. Keep the TV on...', flush=True)
            submit_install(install_command(cli, package, args.tv, args.local_ip, duid), report)
            report['signingProfileUnchanged'] = certificate_files(profile) == certificate_before
            require(report['signingProfileUnchanged'], 'Signing profile changed unexpectedly. Retain this report.')
            require(not report['cliIdentityMismatch'], 'CLI reported an unexpected application identity. Retain this report.')
            if report['cliInstallConfirmed']:
                print('CLI accepted the installation. Checking the running build while the TV stays on...', flush=True)
            else:
                print('CLI result is inconclusive. Checking what is running; the installation will not be submitted again.', flush=True)
        print('Keep the TV on. Open Vetro if needed. Verifying service, root, installed files and active launcher...', flush=True)
        verify_running(args.tv, args.revision, native_sha, report)
        success = True
        print('VERIFIED: the requested service is running, root is connected, both native files match, and the launcher is ' + ('running the matching build.' if report.get('runningNativeBuildVerified') else 'switched off.') + ' Home behavior still needs your TV check.', flush=True)
    except (Exception, KeyboardInterrupt) as error:
        message = str(error) if isinstance(error, Stop) else type(error).__name__
        report['errors'].append(message)
        print('STOPPED: ' + message, flush=True)
        if report['installAttemptedThisRun'] or report.get('priorInstallAttemptFound'):
            print('The recorded install will not be repeated. Open Vetro and rerun to verify; do not uninstall or repeat the install manually.', flush=True)
    finally:
        if report_path is not None:
            try:
                write_json(report_path, report)
                print('Report: ' + str(report_path), flush=True)
                print('On your Mac, retrieve it with:', flush=True)
                print('rsync -P ' + args.report_host + ':' + str(report_path) + ' ~/Downloads/', flush=True)
            except OSError:
                print('Could not save the report. Retain the terminal output.', flush=True)
        if lock is not None:
            lock.close()
        print('=== Vetro Home features END: ' + ('completed' if success else 'stopped') + ' ===', flush=True)
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
