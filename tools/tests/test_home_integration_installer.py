import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location('installer', Path(__file__).parents[1] / 'install-home-integration.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
REV = 'a' * 40
NATIVE = hashlib.sha256(b'compiled launcher').hexdigest()


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def package(self, change_files=None, change_manifest=None):
        info = {'version': '0.7.3', 'sourceRevision': REV, 'sourceDirty': False,
                'homeIntegration': {'nativeSha256': NATIVE, 'baseline': m.BASELINE, 'prs': m.PR_NUMBERS}}
        files = {'config.xml': b'<widget xmlns:tizen="http://tizen.org/ns/widgets"><tizen:application id="vetrotvapp.app" package="vetrotvapp"/></widget>',
                 'service/build-info.js': ("'use strict';\nmodule.exports = " + json.dumps(info) + ';\n').encode(),
                 'native/dock/tvlauncher-dotnet.dll': b'compiled launcher',
                 'service/home-double-press.js': b'fixture', 'service/root-agent.js': b'fixture',
                 'payload/SamsungTvRootAgent.dll': b'fixture'}
        files.update({'resource/' + str(i): b'fixture' for i in range(6)})
        if change_files:
            change_files(files)
        package = self.root / m.PACKAGE
        with zipfile.ZipFile(package, 'w') as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        manifest = {'format': 'vetro-home-integration-v1', 'version': '0.7.3',
                    'sourceRevision': REV, 'sourceDirty': False, 'baseline': m.BASELINE,
                    'prs': m.PR_NUMBERS, 'packageName': m.PACKAGE, 'packageSha256': m.file_hash(package),
                    'nativeSha256': NATIVE, 'files': {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}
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

    def test_identity_native_full_payload_and_metadata_are_checked(self):
        changes = [lambda f: f.__setitem__('config.xml', b'<widget/>'),
                   lambda f: f.__setitem__('native/dock/tvlauncher-dotnet.dll', b'stale launcher'),
                   lambda f: f.pop('payload/SamsungTvRootAgent.dll'),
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
        run = {'head_sha': REV, 'status': 'completed', 'conclusion': 'success'}
        names = ['Ecore child completion tests', 'Native launcher checks', 'Compile TV launcher from source',
                 'Installer safety tests', 'Build full unsigned Home integration package']
        job = {'name': 'check', 'conclusion': 'success', 'steps': [{'name': n, 'conclusion': 'success'} for n in names]}
        with patch.object(m, 'request_json', side_effect=[run, {'jobs': [job]}]):
            m.verify_ci(REV, 123)
        with patch.object(m, 'request_json', return_value=dict(run, head_sha='b' * 40)), self.assertRaises(m.Stop):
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
        folder = self.root / 'vetro-install' / ('home-integration-073-' + REV[:12])
        folder.mkdir(parents=True)
        m.write_json(folder / 'install-attempt.json', {'revision': REV, 'nativeSha256': NATIVE,
                     'target': hashlib.sha256(b'192.0.2.10').hexdigest()})
        args = ['installer', '--project-root', str(self.root), '--tv', '192.0.2.10', '--local-ip', '192.0.2.2',
                '--revision', REV, '--ci-run', '123', '--report-host', 'tester@192.0.2.2']
        with patch.object(m.sys, 'argv', args), patch.object(m, 'wait_for_enter'), \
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

    def test_verify_requires_running_revision_root_and_installed_hash(self):
        status = {'app': {'sourceRevision': REV, 'sourceDirty': False,
                         'homeIntegration': {'nativeSha256': NATIVE}}, 'agent': {'connected': True}}
        result = {'ok': True, 'exit_code': 0, 'timed_out': False,
                  'output': NATIVE + '  /opt/usr/apps/vetrotvapp/res/wgt/native/dock/tvlauncher-dotnet.dll\n'}
        report = {}
        with patch.dict(m.os.environ, {}, clear=True), patch.object(m, 'request_json', side_effect=[status, result]) as request:
            m.verify_running('192.0.2.10', REV, NATIVE, report)
        self.assertTrue(report['runningServiceVerified'])
        self.assertTrue(report['installedNativeHashVerified'])
        command = request.call_args_list[1].args[1]['cmd']
        self.assertIn('sha256sum', command)
        self.assertNotIn('kill', command)
        for bad in [dict(status, agent={'connected': False}),
                    dict(status, app={'sourceRevision': 'b' * 40})]:
            with patch.object(m.time, 'monotonic', side_effect=[0, 1, 301]), patch.object(m.time, 'sleep'), \
                    patch.dict(m.os.environ, {}, clear=True), patch.object(m, 'request_json', return_value=bad) as request, \
                    self.assertRaises(m.Stop):
                m.verify_running('192.0.2.10', REV, NATIVE, {})
            self.assertEqual(request.call_count, 1)
        with patch.dict(m.os.environ, {}, clear=True), patch.object(m, 'request_json', side_effect=[status, dict(result, output='')]), self.assertRaises(m.Stop):
            m.verify_running('192.0.2.10', REV, NATIVE, {})


if __name__ == '__main__':
    unittest.main()
