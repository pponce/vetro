#!/usr/bin/env python3
"""Install pinned stock Vetro 0.7.3, or return to the pinned Home options build.

Uses the shipped official native binaries and an existing Partner certificate.
Each direction has its own one-attempt record. Reruns verify, never resubmit.
"""
import argparse
import datetime
import fcntl
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import urllib.error
import xml.etree.ElementTree as ET
import zipfile

CORE_SHA = '02c37b3263bc1eaf3d3dfb2c3621337fc4a7998027f13fde37c858208f33cebb'
CORE_PATH = Path(__file__).with_name('install-home-options.py')
if not CORE_PATH.is_file() or hashlib.sha256(CORE_PATH.read_bytes()).hexdigest() != CORE_SHA:
    raise RuntimeError('The pinned installation helper is missing or has changed.')
spec = importlib.util.spec_from_file_location('home_install_core', CORE_PATH)
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

OFFICIAL = '58970ce1f88a4bc87a4544f7386f692c66c7e2d2'
OFFICIAL_TAG = 'c328d9e26e07771f0490a3da45196ead7170bc3d'
OFFICIAL_REPO = 'https://github.com/andrearicci93/vetro.git'
OFFICIAL_NATIVE = 'b17a9a44644291561aaede17d0e885151292896f1072acd02b27ef40b809073d'
OFFICIAL_STAMP = 'a8dabf9098db'
HOME = '9b299b678ef2b0f68c58a88120329e962aed0bd0'
HOME_RUN = 46580165221
OFFICIAL_FOLDER = 'official-073-retest-58970ce1f88a-r1'
RETURN_FOLDER = 'home-options-return-after-official-073-9b299b678ef2-r1'
OFFICIAL_PACKAGE = 'vetro-official-0.7.3-unsigned.wgt'
require = core.require


def official_tag():
    api = 'https://api.github.com/repos/andrearicci93/vetro'
    ref = core.request_json(api + '/git/ref/tags/v0.7.3')
    require(ref.get('object', {}).get('type') == 'tag'
            and ref.get('object', {}).get('sha') == OFFICIAL_TAG, 'The official release tag changed.')
    tag = core.request_json(api + '/git/tags/' + OFFICIAL_TAG)
    require(tag.get('object', {}).get('type') == 'commit'
            and tag.get('object', {}).get('sha') == OFFICIAL, 'The release tag does not identify the pinned source.')


def stock_package(package, manifest=None):
    require(package.is_file() and package.stat().st_size <= 128 * 1024 * 1024, 'Official package missing or too large.')
    with zipfile.ZipFile(package) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and len(names) > 10, 'Unexpected official package entries.')
        require(sum(i.file_size for i in archive.infolist()) <= 256 * 1024 * 1024, 'Expanded official package is too large.')
        require(all(not n.startswith('/') and '..' not in Path(n).parts for n in names), 'Unsafe package path.')
        hashes = {n: hashlib.sha256(archive.read(n)).hexdigest() for n in names}
        config = ET.fromstring(archive.read('config.xml'))
        applications = config.findall('{http://tizen.org/ns/widgets}application')
        require(config.get('version') == '0.7.3' and len(applications) == 1
                and applications[0].get('id') == 'vetrotvapp.app'
                and applications[0].get('package') == 'vetrotvapp', 'Unexpected stock package identity.')
        require(hashes.get('native/dock/tvlauncher-dotnet.dll') == OFFICIAL_NATIVE
                and hashes.get('payload/SamsungTvRemoteInputAgent.dll') == core.STOCK_REMOTE_SHA256,
                'The official shipped native binaries do not match.')
        require(hashlib.sha1(archive.read('native/dock/tvlauncher-dotnet.dll')).hexdigest()[:12] == OFFICIAL_STAMP,
                'Official launcher stamp mismatch.')
        for name in ['service/root-agent.js', 'service/platform.js', 'payload/SamsungTvRootAgent.dll',
                     'service/dock.js', 'service/dashboard.js']:
            require(name in hashes, 'The full root integration is missing.')
        require('service/home-double-press.js' not in hashes, 'Custom double press is present in the stock package.')
        code = archive.read('service/build-info.js').decode()
        match = re.fullmatch(r"'use strict';\s*module\.exports = (\{.*\});\s*", code, re.S)
        require(match is not None, 'Unexpected official metadata format.')
        info = json.loads(match.group(1))
        require(info.get('version') == '0.7.3' and info.get('sourceRevision') == OFFICIAL
                and info.get('sourceDirty') is False and not info.get('homeOptions'),
                'The package is not clean official 0.7.3.')
        for name in ['service/dock.js', 'service/dashboard.js']:
            require(not any(marker in archive.read(name) for marker in
                    [b'homeDuplicateFix', b'homeCloseCompletionFix', b'closeHomeOnPress', b'directHome', b'doubleHome']),
                    'Custom Home options are present in the stock package.')
    actual = {'format': 'vetro-official-073-v1', 'sourceRevision': OFFICIAL, 'sourceDirty': False,
              'version': '0.7.3', 'packageName': OFFICIAL_PACKAGE, 'packageSha256': core.file_hash(package),
              'nativeSha256': OFFICIAL_NATIVE, 'nativeStamp': OFFICIAL_STAMP,
              'remoteInputSha256': core.STOCK_REMOTE_SHA256, 'files': hashes}
    if manifest is not None:
        require(manifest == actual, 'Cached official package differs from its manifest.')
    return actual


def prepare_official(folder):
    official_tag()
    package = folder / OFFICIAL_PACKAGE
    manifest_path = folder / 'package-manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        stock_package(package, manifest)
        return package, manifest
    require(shutil.which('git') and shutil.which('node'), 'Existing git and node tools are required.')
    source = folder / 'official-source'
    if not source.exists():
        print('Downloading the pinned official 0.7.3 source and its shipped native binaries...', flush=True)
        core.checked(['git', 'clone', '--depth', '1', '--single-branch', '--branch', 'v0.7.3',
                      OFFICIAL_REPO, source], timeout=300)
    require(core.checked(['git', '-C', source, 'remote', 'get-url', 'origin']).strip() == OFFICIAL_REPO,
            'Unexpected source repository; nothing overwritten.')
    require(core.checked(['git', '-C', source, 'rev-parse', 'HEAD']).strip() == OFFICIAL,
            'The checkout does not match official 0.7.3.')
    require(not core.checked(['git', '-C', source, 'status', '--porcelain', '--untracked-files=all', '--ignored']).strip(),
            'The official source folder has extra files or edits; nothing overwritten.')
    require(core.file_hash(source / 'app/native/dock/tvlauncher-dotnet.dll') == OFFICIAL_NATIVE,
            'The shipped official launcher does not match.')
    require(not package.exists(), 'An incomplete package already exists. Retain it for review.')
    # The unmodified official collectors produce the full package; Apps2Samsung signs it later.
    build = """const fs=require('fs');
const files=require('./rooting/build.cjs').collectIntegration();
fs.writeFileSync(process.argv[1],require('./app/build.cjs').zip(files),{flag:'wx'});
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith('VETRO_') and k not in ('NODE_OPTIONS', 'NODE_PATH')}
    print('Packaging stock 0.7.3 with its original native binaries...', flush=True)
    core.checked(['node', '-e', build, package], cwd=source, env=env, timeout=120)
    require(not core.checked(['git', '-C', source, 'status', '--porcelain', '--untracked-files=all', '--ignored']).strip(),
            'Official source changed while packaging.')
    manifest = stock_package(package)
    core.write_json(manifest_path, manifest)
    return package, manifest


def prepare_return(project, report):
    # Retain the previously prepared package; this is not a backup of TV data.
    old = project / 'vetro-install' / ('home-options-073-' + HOME[:12])
    for name in ['ci-package', 'local-package']:
        folder = old / name
        if (folder / 'manifest.json').is_file():
            package, manifest = core.verify_package(folder, HOME)
            report['returnPackageReady'] = True
            report['returnPackageSha256'] = manifest['packageSha256']
            return package, manifest
    folder = project / 'vetro-install' / RETURN_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    core.verify_ci(HOME, HOME_RUN)
    package, manifest = core.prepare_package(project, folder, HOME, HOME_RUN, report)
    report['returnPackageReady'] = True
    report['returnPackageSha256'] = manifest['packageSha256']
    return package, manifest


def capture_current(tv, report):
    status = core.vetro_json(tv, '/status', timeout=10)
    dock = core.vetro_json(tv, '/dock', timeout=20)
    info = status.get('app') or {}
    report['before'] = {'version': info.get('version'), 'sourceRevision': info.get('sourceRevision'),
                       'rootConnected': (status.get('agent') or {}).get('connected') is True,
                       'launcher': {k: dock.get(k) for k in ['mode', 'running', 'closeIdleHome',
                           'closeHomeOnPress', 'homeDuplicateFix', 'homeCloseCompletionFix', 'doubleHome', 'homeShortcut']}}
    require(info.get('sourceRevision') in [HOME, OFFICIAL],
            'The current revision is different from this planned comparison. No install submitted.')
    require((status.get('agent') or {}).get('connected') is True, 'Wait for root to connect before installing.')
    return info.get('sourceRevision')


def verify_official(tv, manifest, report):
    deadline = time.monotonic() + 300
    progress = None
    while time.monotonic() < deadline:
        try:
            status = core.vetro_json(tv, '/status', timeout=10)
            info = status.get('app') or {}
            report['runningRevision'] = info.get('sourceRevision')
            report['rootConnected'] = (status.get('agent') or {}).get('connected') is True
            stage = 'Waiting for official Vetro and root. Open Vetro on the TV if needed.'
            if info.get('sourceRevision') == OFFICIAL and report['rootConnected']:
                require(info.get('version') == '0.7.3' and info.get('sourceDirty') is False and not info.get('homeOptions'),
                        'The running service does not identify clean official 0.7.3.')
                for relative in ['native/dock/tvlauncher-dotnet.dll', 'payload/SamsungTvRemoteInputAgent.dll',
                                 'service/dock.js', 'service/dashboard.js']:
                    expected = manifest['files'][relative]
                    command = ('for p in /opt/usr/home/owner/apps_rw/vetrotvapp/res/wgt/' + relative +
                               ' /opt/usr/apps/vetrotvapp/res/wgt/' + relative +
                               '; do if [ -f "$p" ]; then sha256sum "$p"; fi; done')
                    result = core.vetro_json(tv, '/exec', {'cmd': command}, timeout=30)
                    hashes = re.findall(r'(?m)^([a-f0-9]{64})\s+/', result.get('output') or result.get('stdout') or '')
                    require(result.get('ok') is True and result.get('exit_code') == 0 and not result.get('timed_out')
                            and bool(hashes) and set(hashes) == {expected}, 'Installed stock file not confirmed: ' + relative)
                report['installedOfficialFilesVerified'] = True
                dock = core.vetro_json(tv, '/dock', timeout=20)
                require(not any(k in dock for k in ['doubleHome', 'directHome', 'homeDuplicateFix', 'homeCloseCompletionFix', 'closeHomeOnPress']),
                        'The running dashboard still exposes custom Home controls.')
                off = dock.get('mode') == 'off' and dock.get('enabled') is False and not dock.get('customApp') and dock.get('running') is False
                saved = {}
                if not off:
                    result = core.vetro_json(tv, '/exec', {'cmd': 'cat /opt/usr/home/owner/share/vetro-dock.json'}, timeout=15)
                    if result.get('ok') is True and result.get('exit_code') == 0 and not result.get('timed_out'):
                        saved = json.loads(result.get('output') or result.get('stdout') or '{}')
                    require(isinstance(saved, dict), 'Unexpected launcher state format.')
                active = (dock.get('mode') in ('vetro', 'custom') and dock.get('running') is True and not dock.get('busy')
                          and saved.get('build') == '0.7.3+' + OFFICIAL and type(dock.get('pid')) is int
                          and dock['pid'] > 0 and saved.get('buildPid') == dock['pid']
                          and saved.get('dllStamp') == OFFICIAL_STAMP)
                report.update(launcherMode=dock.get('mode'), launcherRunning=dock.get('running'),
                              closeIdleHome=dock.get('closeIdleHome'), launcherRuntimeBuild=saved.get('build'),
                              runningNativeBuildVerified=active, launcherIntentionallyOff=off)
                if active or off:
                    report.update(runningServiceVerified=True, installationConfirmed=True)
                    return
                stage = 'Official files verified. Waiting for the launcher to run the official binary.'
            if stage != progress:
                print(stage, flush=True)
                progress = stage
        except urllib.error.HTTPError as error:
            if error.code not in (408, 429, 500, 502, 503, 504):
                raise core.Stop('Verification access was refused. No repeat install was submitted.') from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            pass
        time.sleep(5)
    raise core.Stop('Official runtime not fully confirmed. Open Vetro and rerun this script to verify. Restart the TV only if Vetro cannot load or connect to root.')


def verify_target(mode, tv, manifest, report):
    if mode == 'official':
        verify_official(tv, manifest, report)
    else:
        core.verify_running(tv, HOME, manifest['nativeSha256'], report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', required=True)
    parser.add_argument('--tv', required=True)
    parser.add_argument('--local-ip', required=True)
    parser.add_argument('--report-host', required=True)
    parser.add_argument('--mode', choices=['official', 'return-home-options'], default='official')
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    title = 'Vetro official 0.7.3' if args.mode == 'official' else 'Vetro Home options return'
    target = OFFICIAL if args.mode == 'official' else HOME
    print('=== ' + title + ' START ===', flush=True)
    report = {'mode': args.mode, 'targetRevision': target, 'installAttemptedThisRun': False,
              'installationConfirmed': False, 'hardwareAcceptancePending': True, 'errors': []}
    report_path = None
    locks = []
    success = False
    try:
        os.umask(0o077)
        for address in [args.tv, args.local_ip]:
            ipaddress.IPv4Address(address)
        require(re.fullmatch(r'[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+', args.report_host), 'Invalid report host.')
        project = Path(args.project_root).expanduser().resolve()
        require(project.is_dir() and ' ' not in str(project), 'Use the existing project folder without spaces.')
        install_root = project / 'vetro-install'
        folder = install_root / (OFFICIAL_FOLDER if args.mode == 'official' else RETURN_FOLDER)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        report_path = folder / ('report-' + stamp + '.json')
        # Both directions share this lock; also respect the existing Home options installer.
        paths = [install_root / 'official-073-comparison.lock',
                 install_root / ('home-options-073-' + HOME[:12]) / 'install.lock']
        for lock_path in paths:
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            lock = lock_path.open('a')
            locks.append(lock)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise core.Stop('Another comparison or Home options installer is running.') from None
        attempt = folder / 'install-attempt.json'
        verify_only = core.attempt_mode(attempt, target, args.tv) == 'verify'
        if verify_only:
            saved = json.loads(attempt.read_text())
            manifest = saved['manifest']
            require(manifest.get('sourceRevision') == target, 'Recorded package identity differs.')
            report['priorInstallAttemptFound'] = True
            print('An installation was already submitted. This run only verifies it.', flush=True)
        else:
            print('Checking the current build and retaining the verified return package...', flush=True)
            before = capture_current(args.tv, report)
            return_package, return_manifest = prepare_return(project, report)
            if args.mode == 'official':
                package, manifest = prepare_official(folder)
            else:
                package, manifest = return_package, return_manifest
            require(manifest['sourceRevision'] == target, 'Prepared package has the wrong revision.')
            if before == target:
                print('The requested revision is already running; verifying it without reinstalling.', flush=True)
                verify_only = True
            elif args.check_only:
                report['preparationComplete'] = True
                success = True
                print('PREPARED: package and return path ready; no install submitted.', flush=True)
                return 0
            else:
                locator = install_root / 'bin/apps2samsung-beta.path'
                require(locator.is_file(), 'The existing Apps2Samsung CLI locator was not found.')
                cli = Path(locator.read_text().strip()).expanduser().resolve()
                require(cli.is_file() and os.access(cli, os.X_OK), 'The saved Apps2Samsung CLI is unavailable.')
                require(core.CLI_VERSION in core.checked([cli, '--version'], timeout=20), 'The CLI differs from the verified relay version.')
                core.installation_transport(args.tv, report)
                certificate = json.loads(core.checked([cli, 'cert', '--partner', '--tv', args.tv,
                                         '--local-ip', args.local_ip, '--json'], timeout=90))
                duid, profile = core.partner_profile(certificate)
                before_cert = core.certificate_files(profile)
                report['existingPartnerCertificateVerified'] = True
                core.installation_transport(args.tv, report)
                require(core.certificate_files(profile) == before_cert, 'Signing profile changed during preparation.')
                require(core.file_hash(package) == manifest['packageSha256'], 'Package changed before installation.')
                core.write_json(attempt, {'revision': target, 'target': hashlib.sha256(args.tv.encode()).hexdigest(),
                                         'manifest': manifest, 'startedAt': stamp})
                report['installAttemptedThisRun'] = True
                print('Signing and installing once through ' + report['installationTransport'] + '. Keep the TV on...', flush=True)
                core.submit_install(core.install_command(cli, package, args.tv, args.local_ip, duid), report)
                report['signingProfileUnchanged'] = core.certificate_files(profile) == before_cert
                require(report['signingProfileUnchanged'], 'The signing profile changed unexpectedly.')
                require(not report['cliIdentityMismatch'], 'The CLI reported an unexpected package identity.')
                print('Checking the installed build while the TV stays on. Open Vetro if needed.', flush=True)
        for key in ['nativeSha256', 'nativeStamp', 'remoteInputSha256', 'packageSha256']:
            report[key] = manifest[key]
        verify_target(args.mode, args.tv, manifest, report)
        success = True
        print('VERIFIED: requested service, root connection, installed files and launcher state match.', flush=True)
        if args.mode == 'official':
            print('Stock comparison: Vetro overlay ON; Custom launcher OFF; Disable Samsung Home OFF; Close idle Samsung Home OFF.', flush=True)
            print('Test single Home presses and reopening Samsung Home from its tile. Note the first press separately.', flush=True)
        else:
            print('The working Home options build is restored. Check your saved settings in Launcher.', flush=True)
    except (Exception, KeyboardInterrupt) as error:
        message = str(error) if isinstance(error, core.Stop) else type(error).__name__
        report['errors'].append(message)
        print('STOPPED: ' + message, flush=True)
        if report['installAttemptedThisRun'] or report.get('priorInstallAttemptFound'):
            print('No repeat install will be submitted. Open Vetro and rerun this same script to verify.', flush=True)
    finally:
        if report_path is not None:
            try:
                core.write_json(report_path, report)
                print('Report: ' + str(report_path), flush=True)
                print('On your Mac, retrieve it with:', flush=True)
                print('rsync -P ' + args.report_host + ':' + str(report_path) + ' ~/Downloads/', flush=True)
            except OSError:
                print('Could not save the report. Retain the terminal output.', flush=True)
        for lock in reversed(locks):
            lock.close()
        print('=== ' + title + ' END: ' + ('completed' if success else 'stopped') + ' ===', flush=True)
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
