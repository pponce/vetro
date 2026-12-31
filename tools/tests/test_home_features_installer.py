import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

spec = importlib.util.spec_from_file_location('installer', Path(__file__).parents[1] / 'install-home-features.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
REV = 'a' * 40
NATIVE = hashlib.sha256(b'compiled launcher').hexdigest()
REMOTE_BYTES = (Path(__file__).parents[2] / 'rooting/payload/SamsungTvRemoteInputAgent.dll').read_bytes()
REMOTE = hashlib.sha256(REMOTE_BYTES).hexdigest()
STAMP = hashlib.sha1(b'compiled launcher').hexdigest()[:12]


class InstallerTests(unittest.TestCase):
    def setUp(self):
        m._verification_token = None
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def package(self, change_files=None, change_manifest=None):
        info = {'version': '0.7.9', 'sourceRevision': REV, 'sourceDirty': False,
                'homeFeatures': {'features': m.FEATURES, 'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'nativeSha256': NATIVE, 'baseline': m.BASELINE, 'prs': m.PR_NUMBERS}}
        files = {'config.xml': b'<widget version="0.7.9" xmlns:tizen="http://tizen.org/ns/widgets"><tizen:application id="vetrotvapp.app" package="vetrotvapp"/></widget>',
                 'service/build-info.js': ("'use strict';\nmodule.exports = " + json.dumps(info) + ';\n').encode(),
                 'native/dock/tvlauncher-dotnet.dll': b'compiled launcher',
                 'native/dashboard.html.gz': b'fixture', 'service/dotnet.js': b'fixture',
                 'service/home-double-press.js': b'fixture', 'service/root-agent.js': b'fixture',
                 'payload/SamsungTvRemoteInputAgent.dll': REMOTE_BYTES, 'payload/SamsungTvRootAgent.dll': b'fixture'}
        files.update({'resource/' + str(i): b'fixture' for i in range(6)})
        if change_files:
            change_files(files)
        package = self.root / m.PACKAGE
        with zipfile.ZipFile(package, 'w') as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        manifest = {'format': 'vetro-home-features-v1', 'version': '0.7.9',
                    'sourceRevision': REV, 'sourceDirty': False, 'baseline': m.BASELINE,
                    'prs': m.PR_NUMBERS, 'packageName': m.PACKAGE, 'packageSha256': m.file_hash(package),
                    'features': m.FEATURES, 'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'nativeSha256': NATIVE, 'files': {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}
        if change_manifest:
            change_manifest(manifest)
        (self.root / 'manifest.json').write_text(json.dumps(manifest))
        return package

    def test_full_package_accepts_only_matching_revision(self):
        package = self.package()
        self.assertEqual(m.verify_package(self.root, REV)[0], package)
        with self.assertRaises(m.Stop):
            m.verify_package(self.root, 'b' * 40)

    def test_package_tampering_is_rejected(self):
        package = self.package()
        with package.open('ab') as output:
            output.write(b'changed')
        with self.assertRaises(m.Stop):
            m.verify_package(self.root, REV)

    def test_previous_version_or_incomplete_pr_set_is_rejected(self):
        changes = [lambda manifest: manifest.update(version='0.7.3'),
                   lambda manifest: manifest.update(baseline='b' * 40),
                   lambda manifest: manifest.update(prs=[118, 167])]
        for change in changes:
            with self.subTest(change=change):
                self.package(change_manifest=change)
                with self.assertRaises(m.Stop):
                    m.verify_package(self.root, REV)

    def test_identity_native_full_payload_and_metadata_are_checked(self):
        changes = [lambda f: f.__setitem__('config.xml', b'<widget/>'),
                   lambda f: f.__setitem__('native/dock/tvlauncher-dotnet.dll', b'stale launcher'),
                   lambda f: f.pop('native/dashboard.html.gz'),
                   lambda f: f.pop('service/dotnet.js'),
                   lambda f: f.__setitem__('author-signature.xml', b'unexpected'),
                   lambda f: f.__setitem__('payload/unexpected.cs', b'unexpected'),
                   lambda f: f.pop('payload/SamsungTvRootAgent.dll'),
                   lambda f: f.__setitem__('payload/SamsungTvRemoteInputAgent.dll', b'stale remote helper'),
                   lambda f: f.__setitem__('../outside', b'unsafe'),
                   lambda f: f.__setitem__('service/build-info.js', b"'use strict'; module.exports = {};\n")]
        for change in changes:
            with self.subTest(change=change):
                self.package(change_files=change)
                with self.assertRaises(m.Stop):
                    m.verify_package(self.root, REV)

    def test_certificate_requires_unique_matching_existing_partner(self):
        profile = {'level': 'Partner', 'exists': True, 'usable': True, 'duids': ['1234567890ABCDEF'], 'path': str(self.root)}
        result = {'ok': True, 'tvDuid': '1234567890abcdef', 'profiles': [profile]}
        self.assertEqual(m.partner_profile(result)[1], self.root)
        for profiles in [[], [profile, profile], [dict(profile, usable=False)], [dict(profile, duids=['OTHER123456'])]]:
            with self.subTest(profiles=profiles), self.assertRaises(m.Stop):
                m.partner_profile(dict(result, profiles=profiles))
        with self.assertRaises(m.Stop):
            m.certificate_files(self.root)

    def test_ci_checks_exact_revision_and_required_steps(self):
        run = {'head_sha': REV, 'head_branch': m.BRANCH, 'event': 'push', 'status': 'completed', 'conclusion': 'success'}
        names = ['Application tests', 'Integration fixtures', 'Native launcher checks', 'Compile TV launcher from source',
                 'Root Companion source checks', 'Tuner checks', 'Diagnostic parser tests', 'Verify built Home features package',
             'Installer safety tests', 'Root launcher settings IPC tests', 'Release hygiene and architecture', 'Build selected Home features package']
        job = {'name': 'check', 'conclusion': 'success', 'steps': [{'name': n, 'conclusion': 'success'} for n in names]}
        with patch.object(m, 'request_json', side_effect=[run, {'jobs': [job]}]):
            m.verify_ci(REV, 123)
        with patch.object(m, 'request_json', return_value=dict(run, head_sha='b' * 40)), self.assertRaises(m.Stop):
            m.verify_ci(REV, 123)
        with patch.object(m, 'request_json', return_value=dict(run, head_branch='main')), self.assertRaises(m.Stop):
            m.verify_ci(REV, 123)
        job['steps'].pop()
        with patch.object(m, 'request_json', side_effect=[run, {'jobs': [job]}]), self.assertRaises(m.Stop):
            m.verify_ci(REV, 123)

    def test_attempt_record_never_selects_install_again(self):
        record = self.root / 'attempt.json'
        self.assertEqual(m.attempt_mode(record, REV, '192.0.2.10'), 'install')
        m.write_json(record, {'revision': REV, 'target': hashlib.sha256(b'192.0.2.10').hexdigest()})
        self.assertEqual(m.attempt_mode(record, REV, '192.0.2.10'), 'verify')
        with self.assertRaises(m.Stop):
            m.attempt_mode(record, REV, '192.0.2.11')

    def test_rerun_main_verifies_without_preparation_or_install(self):
        folder = self.root / 'vetro-install' / ('home-features-079-' + REV[:12])
        folder.mkdir(parents=True)
        m.write_json(folder / 'install-attempt.json', {'revision': REV, 'nativeSha256': NATIVE, 'nativeStamp': STAMP, 'remoteInputSha256': REMOTE,
                     'target': hashlib.sha256(b'192.0.2.10').hexdigest()})
        args = ['installer', '--project-root', str(self.root), '--tv', '192.0.2.10', '--local-ip', '192.0.2.2',
                '--revision', REV, '--ci-run', '123', '--report-host', 'tester@192.0.2.2']
        with patch.object(m.sys, 'argv', args), \
                patch.object(m, 'verify_running') as verify, patch.object(m, 'run') as command, \
                patch.object(m, 'prepare_package') as prepare, patch.object(m, 'verify_ci') as ci, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(), 0)
        verify.assert_called_once()
        command.assert_not_called()
        prepare.assert_not_called()
        ci.assert_not_called()

    def test_installer_reuses_own_identity_and_does_not_prepare_certificates(self):
        command = m.install_command('/cli', '/package.wgt', '192.0.2.10', '192.0.2.2', 'TESTDUID123456')
        self.assertIn('--own-id', command)
        self.assertIn('--partner', command)
        self.assertNotIn('--prepare', command)
        self.assertNotIn('uninstall', command)

    def transport_status(self):
        return {'app': {'sourceRevision': m.BASELINE}, 'agent': {'connected': True},
                'sdbTunnel': {'listening': True, 'port': 26201}}

    def transport_access(self):
        return {'available': True, 'enabled': True, 'active': True, 'port': 26201}

    def test_tv_store_ready_uses_relay_without_querying_vetro(self):
        report = {}
        relay = {'relay': {'enabled': True, 'listening': True, 'port': 26201, 'sessions': 0, 'error': None}}
        with patch.object(m, 'request_json', return_value=relay), patch.object(m, 'vetro_json') as vetro:
            m.installation_transport('192.0.2.10', report)
        vetro.assert_not_called()
        self.assertEqual(report['installationTransport'], 'tv-store-relay')

    def test_tv_store_port_in_use_accepts_verified_vetro_tunnel(self):
        report = {}
        relay = {'relay': {'enabled': True, 'listening': False, 'port': None, 'sessions': 0, 'error': 'EADDRINUSE'}}
        with patch.object(m, 'request_json', return_value=relay), \
                patch.object(m, 'vetro_json', side_effect=[self.transport_status(), self.transport_access()]) as vetro:
            m.installation_transport('192.0.2.10', report)
        self.assertEqual(report['installationTransport'], 'vetro-sdb-tunnel')
        self.assertTrue(report['tvStoreRelay']['bindErrorPresent'])
        self.assertEqual([c.args[1] for c in vetro.call_args_list], ['/status', '/sdb-access'])
        self.assertTrue(all(len(c.args) == 2 for c in vetro.call_args_list), 'preflight performs GET only')

    def test_vetro_transport_works_when_tv_store_http_is_unavailable(self):
        report = {}
        with patch.object(m, 'request_json', side_effect=urllib.error.URLError('unavailable')), \
                patch.object(m, 'vetro_json', side_effect=[self.transport_status(), self.transport_access()]):
            m.installation_transport('192.0.2.10', report)
        self.assertEqual(report['installationTransport'], 'vetro-sdb-tunnel')

    def test_disabled_vetro_lan_is_actionable_and_not_changed(self):
        access = dict(self.transport_access(), enabled=False, active=False)
        with patch.object(m, 'request_json', return_value={'relay': {}}), \
                patch.object(m, 'vetro_json', side_effect=[self.transport_status(), access]) as vetro, \
                self.assertRaisesRegex(m.Stop, 'Allow SDB from the local network'):
            m.installation_transport('192.0.2.10', {})
        self.assertTrue(all(len(c.args) == 2 for c in vetro.call_args_list))

    def test_vetro_missing_tunnel_or_root_or_wrong_port_is_rejected(self):
        for status, access in [
                (dict(self.transport_status(), sdbTunnel={'listening': False}), self.transport_access()),
                (dict(self.transport_status(), agent={'connected': False}), self.transport_access()),
                (self.transport_status(), dict(self.transport_access(), port=12345)),
                (dict(self.transport_status(), app={}), self.transport_access())]:
            with self.subTest(status=status, access=access), patch.object(m, 'request_json', return_value={'relay': {}}), \
                    patch.object(m, 'vetro_json', side_effect=[status, access]), self.assertRaises(m.Stop):
                m.installation_transport('192.0.2.10', {})

    def test_busy_tv_store_is_not_bypassed(self):
        relay = {'relay': {'enabled': True, 'listening': True, 'port': 26201, 'sessions': 1}}
        with patch.object(m, 'request_json', return_value=relay), patch.object(m.time, 'monotonic', side_effect=[0, 16]), \
                patch.object(m, 'vetro_json') as vetro, self.assertRaisesRegex(m.Stop, 'Another relay session'):
            m.installation_transport('192.0.2.10', {})
        vetro.assert_not_called()

    def test_pairing_is_reused_in_memory_and_cannot_bypass_unauthorized_response(self):
        denied = urllib.error.HTTPError('http://192.0.2.10:8099/status', 401, 'pair', {}, None)
        token = 'c' * 64
        with patch.dict(m.os.environ, {}, clear=True), patch.object(m.getpass, 'getpass', return_value='123456'), \
                patch.object(m, 'request_json', side_effect=[denied, {'id': 'test-pair'}, {'ok': True, 'token': token},
                              {'ok': True}, {'ok': True}]) as request, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.vetro_json('192.0.2.10', '/status'), {'ok': True})
            m.vetro_json('192.0.2.10', '/sdb-access')
        self.assertEqual(request.call_count, 5)
        self.assertEqual(request.call_args.kwargs['token'], token)
        m._verification_token = None

    def runtime_record(self, dock):
        return {'ok': True, 'exit_code': 0, 'output': json.dumps({
            'build': dock.get('runtimeBuild'), 'buildPid': dock.get('runtimeBuildPid'),
            'dllStamp': STAMP if dock.get('runtimeBuildMatches') else 'badstamp'})}

    def test_verify_requires_running_revision_root_and_installed_hash(self):
        status = {'app': {'version': '0.7.9', 'sourceRevision': REV, 'sourceDirty': False,
                         'homeFeatures': {'features': m.FEATURES, 'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'nativeSha256': NATIVE}}, 'agent': {'connected': True}}
        result = {'ok': True, 'exit_code': 0, 'timed_out': False,
                  'output': NATIVE + '  /opt/usr/apps/vetrotvapp/res/wgt/native/dock/tvlauncher-dotnet.dll\n'}
        helper = dict(result, output=REMOTE + '  /opt/usr/apps/vetrotvapp/res/wgt/payload/SamsungTvRemoteInputAgent.dll\n')
        dock = {'homeShortcut': None, 'doubleHome': {'enabled': False}, 'closeHomeOnPress': True, 'mode': 'vetro', 'running': True, 'runtimeBuildMatches': True, 'runtimeBuild': '0.7.9+' + REV, 'runtimeBuildPid': 123, 'pid': 123}
        report = {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE}
        with patch.dict(m.os.environ, {}, clear=True), patch.object(m, 'request_json', side_effect=[status, result, helper, dock, self.runtime_record(dock)]) as request:
            m.verify_running('192.0.2.10', REV, NATIVE, report)
        self.assertTrue(report['runningServiceVerified'])
        self.assertTrue(report['installedNativeHashVerified'])
        self.assertTrue(report['installedRemoteInputHashVerified'])
        self.assertTrue(report['runningNativeBuildVerified'])
        self.assertTrue(report['installationConfirmed'])
        for invalid in [dict(helper, output=''), dict(helper, output=NATIVE + '  /wrong-helper.dll\n')]:
            with patch.object(m, 'request_json', side_effect=[status, result, invalid]), self.assertRaises(m.Stop):
                m.verify_running('192.0.2.10', REV, NATIVE, {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE})
        command = request.call_args_list[1].args[1]['cmd']
        self.assertIn('sha256sum', command)
        self.assertNotIn('kill', command)
        for bad in [dict(status, agent={'connected': False}),
                    dict(status, app={'sourceRevision': 'b' * 40})]:
            with patch.object(m.time, 'monotonic', side_effect=[0, 1, 301]), patch.object(m.time, 'sleep'), \
                    patch.dict(m.os.environ, {}, clear=True), patch.object(m, 'request_json', return_value=bad) as request, \
                    self.assertRaises(m.Stop):
                m.verify_running('192.0.2.10', REV, NATIVE, {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE})
            self.assertEqual(request.call_count, 1)
        with patch.dict(m.os.environ, {}, clear=True), patch.object(m, 'request_json', side_effect=[status, dict(result, output='')]), self.assertRaises(m.Stop):
            m.verify_running('192.0.2.10', REV, NATIVE, {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE})


    def test_old_service_reports_revision_and_restart_without_exec(self):
        report = {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE}
        output = io.StringIO()
        status = {'app': {'sourceRevision': 'b' * 40}, 'agent': {'connected': True}}
        with patch.object(m.time, 'monotonic', side_effect=[0, 1, 301]), patch.object(m.time, 'sleep'), \
                patch.object(m, 'vetro_json', return_value=status) as read, contextlib.redirect_stdout(output), \
                self.assertRaisesRegex(m.Stop, 'Fully restart the TV'):
            m.verify_running('192.0.2.10', REV, NATIVE, report)
        self.assertTrue(report['staleServiceRevision'])
        self.assertIn('root connected', output.getvalue())
        self.assertIn('bbbbbbbbbbbb', output.getvalue())
        self.assertEqual(read.call_count, 1)
        self.assertEqual(read.call_args.args[1], '/status')
        self.assertNotIn('installationConfirmed', report)

    def test_cli_accepts_one_result_after_device_log_without_saving_log(self):
        answer = {'ok': True, 'appId': 'vetrotvapp.app', 'packageId': 'vetrotvapp', 'launched': True}
        raw = json.dumps(answer, indent=2)
        for output, kind in [(raw, 'json'), ('\ufeff' + raw, 'json'), ('installing[100]\nTV-ID-PRIVATE\n' + raw + '\n', 'json-after-log')]:
            with self.subTest(kind=kind):
                self.assertEqual(m.parse_install_result(output), (answer, kind))
                report = {}
                with patch.object(m, 'run', return_value=subprocess.CompletedProcess([], 0, output, 'secret')):
                    m.submit_install(['/cli'], report)
                self.assertTrue(report['cliInstallConfirmed'])
                self.assertNotIn('PRIVATE', json.dumps(report))
                self.assertNotIn('secret', json.dumps(report))
        for raw in ['', 'not json', '[]', 'null', raw + '\n' + raw]:
            self.assertEqual(m.parse_install_result(raw)[0], {})

    def test_unknown_timeout_failure_and_wrong_identity_do_not_count_as_cli_confirmation(self):
        for code, raw in [(0, 'installing[100]'), (1, '{"ok":false}'),
                          (0, '{"ok":true,"appId":"another.app","packageId":"another"}')]:
            report = {}
            with patch.object(m, 'run', return_value=subprocess.CompletedProcess([], code, raw, '')):
                m.submit_install(['/cli'], report)
            self.assertFalse(report['cliInstallConfirmed'])
        self.assertTrue(report['cliIdentityMismatch'])
        report = {}
        with patch.object(m, 'run', side_effect=subprocess.TimeoutExpired(['/cli'], 360, output=b'partial')):
            m.submit_install(['/cli'], report)
        self.assertTrue(report['cliTimedOut'])
        self.assertFalse(report['cliInstallConfirmed'])

    def test_native_runtime_must_match_or_be_explicitly_off(self):
        status = {'app': {'version': '0.7.9', 'sourceRevision': REV, 'sourceDirty': False,
                         'homeFeatures': {'features': m.FEATURES, 'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'nativeSha256': NATIVE}}, 'agent': {'connected': True}}
        valid = {'homeShortcut': None, 'doubleHome': {'enabled': False}, 'closeHomeOnPress': True, 'mode': 'vetro', 'running': True, 'pid': 123, 'runtimeBuildPid': 123,
                 'runtimeBuildMatches': True, 'runtimeBuild': '0.7.9+' + REV}
        off = {'homeShortcut': None, 'doubleHome': {'enabled': False}, 'closeHomeOnPress': True, 'mode': 'off', 'enabled': False, 'running': False, 'customApp': None}
        for dock in [dict(valid, runtimeBuild='0.7.9+old'), dict(valid, runtimeBuildMatches=False),
                     dict(valid, runtimeBuildPid=999), dict(valid, running=False), dict(off, running=True), {}]:
            report = {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'installedNativeHashVerified': True, 'installedRemoteInputHashVerified': True}
            with self.subTest(dock=dock), patch.object(m.time, 'monotonic', side_effect=[0, 1, 301]), \
                    patch.object(m.time, 'sleep'), patch.object(m, 'vetro_json', side_effect=[status, dock, self.runtime_record(dock)]), \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(m.Stop):
                m.verify_running('192.0.2.10', REV, NATIVE, report)
            self.assertFalse(report.get('installationConfirmed', False))
        report = {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'installedNativeHashVerified': True, 'installedRemoteInputHashVerified': True}
        with patch.object(m, 'vetro_json', side_effect=[status, off]):
            m.verify_running('192.0.2.10', REV, NATIVE, report)
        self.assertTrue(report['launcherIntentionallyOff'])
        self.assertFalse(report['runningNativeBuildVerified'])

    def test_verification_retries_service_reload_then_accepts_current_runtime(self):
        status = {'app': {'version': '0.7.9', 'sourceRevision': REV, 'sourceDirty': False,
                         'homeFeatures': {'features': m.FEATURES, 'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'nativeSha256': NATIVE}}, 'agent': {'connected': True}}
        dock = {'homeShortcut': None, 'doubleHome': {'enabled': False}, 'closeHomeOnPress': True, 'mode': 'vetro', 'running': True, 'pid': 123, 'runtimeBuildPid': 123,
                'runtimeBuildMatches': True, 'runtimeBuild': '0.7.9+' + REV}
        report = {'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'installedNativeHashVerified': True, 'installedRemoteInputHashVerified': True}
        unavailable = urllib.error.HTTPError('http://192.0.2.10', 503, 'restart', {}, None)
        with patch.object(m.time, 'sleep'), patch.object(m, 'vetro_json', side_effect=[unavailable, status, dock, self.runtime_record(dock)]):
            m.verify_running('192.0.2.10', REV, NATIVE, report)
        self.assertTrue(report['installationConfirmed'])

    def test_main_checks_live_runtime_after_unknown_cli_result_or_timeout(self):
        args = ['installer', '--project-root', str(self.root), '--tv', '192.0.2.10', '--local-ip', '192.0.2.2',
                '--revision', REV, '--ci-run', '123', '--report-host', 'tester@192.0.2.2']
        locator = self.root / 'vetro-install/bin/apps2samsung-beta.path'
        locator.parent.mkdir(parents=True)
        cli = self.root / 'cli'; cli.write_text('fixture'); cli.chmod(0o700)
        locator.write_text(str(cli))
        manifest = {'nativeSha256': NATIVE, 'nativeStamp': STAMP, 'remoteInputSha256': REMOTE, 'packageSha256': 'c' * 64}
        def transport(tv, report): report['installationTransport'] = 'tv-store-relay'
        def verify(tv, rev, sha, report): report.update(installationConfirmed=True, runningNativeBuildVerified=True)
        for timeout in [False, True]:
            with self.subTest(timeout=timeout), patch.object(m.sys, 'argv', args), \
                    patch.object(m, 'verify_ci'), patch.object(m, 'prepare_package', return_value=(self.root / 'app.wgt', manifest)), \
                    patch.object(m, 'installation_transport', side_effect=transport), \
                    patch.object(m, 'checked', side_effect=[m.CLI_VERSION, '{}']), \
                    patch.object(m, 'partner_profile', return_value=('TESTDUID12345', self.root)), \
                    patch.object(m, 'certificate_files', return_value={'author': 'hash'}), \
                    patch.object(m, 'run') as run, patch.object(m, 'verify_running', side_effect=verify) as live, \
                    contextlib.redirect_stdout(io.StringIO()):
                if timeout: run.side_effect = subprocess.TimeoutExpired(['/cli'], 360)
                else: run.return_value = subprocess.CompletedProcess([], 0, 'installing[100]', '')
                self.assertEqual(m.main(), 0)
                run.assert_called_once(); live.assert_called_once()
                # A subsequent invocation uses the ledger and performs no CLI command.
                run.reset_mock(); live.reset_mock()
                self.assertEqual(m.main(), 0)
                run.assert_not_called(); live.assert_called_once()
            (locator.parents[1] / ('home-features-079-' + REV[:12]) / 'install-attempt.json').unlink()


if __name__ == '__main__':
    unittest.main()
