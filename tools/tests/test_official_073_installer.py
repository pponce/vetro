import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

ROOT = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location('official_installer', ROOT / 'tools/install-official-073.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class OfficialInstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        m.core._verification_token = None

    def package(self, changes=None):
        info = {'version': '0.7.3', 'sourceRevision': m.OFFICIAL, 'sourceDirty': False}
        files = {'config.xml': b'<widget version="0.7.3" xmlns:tizen="http://tizen.org/ns/widgets"><tizen:application id="vetrotvapp.app" package="vetrotvapp"/></widget>',
                 'service/build-info.js': ("'use strict';\nmodule.exports = " + json.dumps(info) + ';\n').encode(),
                 'native/dock/tvlauncher-dotnet.dll': (ROOT / 'app/native/dock/tvlauncher-dotnet.dll').read_bytes(),
                 'payload/SamsungTvRemoteInputAgent.dll': (ROOT / 'rooting/payload/SamsungTvRemoteInputAgent.dll').read_bytes(),
                 'service/root-agent.js': b'root', 'service/platform.js': b'platform',
                 'payload/SamsungTvRootAgent.dll': b'root agent', 'service/dock.js': b'official dock',
                 'service/dashboard.js': b'official dashboard', 'LICENSE': b'license', 'resource': b'fixture'}
        if changes:
            changes(files)
        path = self.root / m.OFFICIAL_PACKAGE
        with zipfile.ZipFile(path, 'w') as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        return path

    def manifest(self):
        return m.stock_package(self.package())

    def test_shipped_native_binaries_and_clean_metadata_accepted(self):
        package = self.package()
        manifest = m.stock_package(package)
        self.assertEqual(manifest['nativeSha256'], m.OFFICIAL_NATIVE)
        self.assertEqual(manifest['nativeStamp'], m.OFFICIAL_STAMP)
        self.assertEqual(m.stock_package(package, manifest), manifest)

    def test_wrong_native_and_custom_features_rejected(self):
        for change in [lambda f: f.__setitem__('native/dock/tvlauncher-dotnet.dll', b'custom'),
                       lambda f: f.__setitem__('payload/SamsungTvRemoteInputAgent.dll', b'custom'),
                       lambda f: f.__setitem__('service/home-double-press.js', b'custom'),
                       lambda f: f.__setitem__('service/dock.js', b'homeDuplicateFix'),
                       lambda f: f.__setitem__('service/dashboard.js', b'closeHomeOnPress'),
                       lambda f: f.__setitem__('config.xml', b'<widget/>'),
                       lambda f: f.__setitem__('../outside', b'unsafe'),
                       lambda f: f.pop('service/root-agent.js')]:
            with self.subTest(change=change), self.assertRaises((m.core.Stop, KeyError)):
                m.stock_package(self.package(change))

    def test_dirty_or_wrong_revision_and_cached_tampering_rejected(self):
        for info in [{'version': '0.7.3', 'sourceRevision': m.HOME, 'sourceDirty': False},
                     {'version': '0.7.3', 'sourceRevision': m.OFFICIAL, 'sourceDirty': True},
                     {'version': '0.7.3', 'sourceRevision': m.OFFICIAL},
                     {'version': '0.7.3', 'sourceRevision': m.OFFICIAL, 'sourceDirty': False, 'homeOptions': {'x': 1}}]:
            with self.subTest(info=info), self.assertRaises(m.core.Stop):
                m.stock_package(self.package(lambda f: f.__setitem__('service/build-info.js',
                    ("'use strict'; module.exports = " + json.dumps(info) + ';').encode())))
        package = self.package()
        manifest = m.stock_package(package)
        with package.open('ab') as out:
            out.write(b'changed')
        with self.assertRaises(m.core.Stop):
            m.stock_package(package, manifest)

    def test_tag_is_pinned_to_annotated_tag_and_exact_commit(self):
        ref = {'object': {'type': 'tag', 'sha': m.OFFICIAL_TAG}}
        tag = {'object': {'type': 'commit', 'sha': m.OFFICIAL}}
        with patch.object(m.core, 'request_json', side_effect=[ref, tag]):
            m.official_tag()
        for pair in [[{'object': {'type': 'commit', 'sha': m.OFFICIAL}}, tag],
                     [ref, {'object': {'type': 'commit', 'sha': m.HOME}}]]:
            with self.subTest(pair=pair), patch.object(m.core, 'request_json', side_effect=pair), self.assertRaises(m.core.Stop):
                m.official_tag()

    def test_cached_official_package_is_verified_without_rebuilding(self):
        package = self.package()
        manifest = m.stock_package(package)
        (self.root / 'package-manifest.json').write_text(json.dumps(manifest))
        with patch.object(m, 'official_tag'), patch.object(m.core, 'checked') as checked:
            self.assertEqual(m.prepare_official(self.root), (package, manifest))
            checked.assert_not_called()

    def test_existing_return_package_is_reused_without_mutating_old_ledger(self):
        old = self.root / 'vetro-install' / ('home-options-073-' + m.HOME[:12])
        cache = old / 'ci-package'
        cache.mkdir(parents=True)
        (cache / 'manifest.json').write_text('{}')
        ledger = old / 'install-attempt.json'
        ledger.write_text('old record unchanged')
        report = {}
        with patch.object(m.core, 'verify_package', return_value=(cache / 'build.wgt', {'packageSha256': 'a' * 64})), \
                patch.object(m.core, 'prepare_package') as build:
            m.prepare_return(self.root, report)
            build.assert_not_called()
        self.assertTrue(report['returnPackageReady'])
        self.assertEqual(ledger.read_text(), 'old record unchanged')

    def runtime(self, manifest, saved=None, dock=None):
        status = {'app': {'version': '0.7.3', 'sourceRevision': m.OFFICIAL, 'sourceDirty': False}, 'agent': {'connected': True}}
        dock = dock or {'mode': 'vetro', 'running': True, 'pid': 123, 'enabled': True, 'closeIdleHome': False}
        saved = saved or {'build': '0.7.3+' + m.OFFICIAL, 'buildPid': 123, 'dllStamp': m.OFFICIAL_STAMP}
        def respond(tv, path, body=None, timeout=None):
            if path == '/status': return status
            if path == '/dock': return dock
            if body['cmd'].startswith('cat '):
                return {'ok': True, 'exit_code': 0, 'output': json.dumps(saved)}
            relative = body['cmd'].split('/res/wgt/', 1)[1].split(' ', 1)[0]
            return {'ok': True, 'exit_code': 0, 'output': manifest['files'][relative] + '  /installed/' + relative + '\n'}
        return respond

    def test_runtime_requires_installed_stock_files_and_current_pid_stamp(self):
        manifest = self.manifest()
        report = {}
        with patch.object(m.core, 'vetro_json', side_effect=self.runtime(manifest)):
            m.verify_official('192.0.2.10', manifest, report)
        self.assertTrue(report['installationConfirmed'])
        self.assertTrue(report['runningNativeBuildVerified'])
        for saved in [{'build': '0.7.3+' + m.HOME, 'buildPid': 123, 'dllStamp': m.OFFICIAL_STAMP},
                      {'build': '0.7.3+' + m.OFFICIAL, 'buildPid': 999, 'dllStamp': m.OFFICIAL_STAMP},
                      {'build': '0.7.3+' + m.OFFICIAL, 'buildPid': 123, 'dllStamp': 'bad'}]:
            with self.subTest(saved=saved), patch.object(m.core, 'vetro_json', side_effect=self.runtime(manifest, saved)), \
                    patch.object(m.time, 'monotonic', side_effect=[0, 1, 301]), patch.object(m.time, 'sleep'), \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(m.core.Stop):
                m.verify_official('192.0.2.10', manifest, {})

    def test_runtime_rejects_custom_status_and_wrong_installed_binary(self):
        manifest = self.manifest()
        responder = self.runtime(manifest, dock={'mode': 'vetro', 'running': True, 'doubleHome': {}})
        with patch.object(m.core, 'vetro_json', side_effect=responder), self.assertRaises(m.core.Stop):
            m.verify_official('192.0.2.10', manifest, {})
        def wrong_hash(tv, path, body=None, timeout=None):
            if path == '/exec': return {'ok': True, 'exit_code': 0, 'output': '0' * 64 + '  /wrong\n'}
            return responder(tv, path, body, timeout)
        with patch.object(m.core, 'vetro_json', side_effect=wrong_hash), self.assertRaises(m.core.Stop):
            m.verify_official('192.0.2.10', manifest, {})

    def test_explicitly_off_launcher_is_reported_separately(self):
        manifest = self.manifest()
        report = {}
        with patch.object(m.core, 'vetro_json', side_effect=self.runtime(manifest,
                dock={'mode': 'off', 'enabled': False, 'running': False, 'customApp': None})):
            m.verify_official('192.0.2.10', manifest, report)
        self.assertTrue(report['launcherIntentionallyOff'])
        self.assertFalse(report['runningNativeBuildVerified'])

    def test_unsupported_current_revision_stops_without_install(self):
        with patch.object(m.core, 'vetro_json', side_effect=[{'app': {'sourceRevision': 'b' * 40}, 'agent': {'connected': True}}, {}]), \
                self.assertRaises(m.core.Stop):
            m.capture_current('192.0.2.10', {})

    def main_fixture(self, mode):
        args = ['installer', '--project-root', str(self.root), '--tv', '192.0.2.10', '--local-ip', '192.0.2.2',
                '--report-host', 'tester@192.0.2.2', '--mode', mode]
        locator = self.root / 'vetro-install/bin/apps2samsung-beta.path'
        locator.parent.mkdir(parents=True, exist_ok=True)
        cli = self.root / 'cli'
        cli.write_text('fixture')
        cli.chmod(0o700)
        locator.write_text(str(cli))
        package = self.package()
        manifest = m.stock_package(package)
        if mode != 'official': manifest['sourceRevision'] = m.HOME
        return args, package, manifest

    def test_each_direction_submits_once_then_only_verifies_inconclusive_install(self):
        for mode in ['official', 'return-home-options']:
            args, package, manifest = self.main_fixture(mode)
            def transport(tv, report): report['installationTransport'] = 'vetro-sdb-tunnel'
            def submit(cmd, report): report.update(cliIdentityMismatch=False, cliInstallConfirmed=False, cliTimedOut=True)
            def verify(mode, tv, manifest, report): report['installationConfirmed'] = True
            with self.subTest(mode=mode), patch.object(m.sys, 'argv', args), \
                    patch.object(m, 'capture_current', return_value=m.HOME if mode == 'official' else m.OFFICIAL), \
                    patch.object(m, 'prepare_return', return_value=(package, manifest)), \
                    patch.object(m, 'prepare_official', return_value=(package, manifest)), \
                    patch.object(m.core, 'installation_transport', side_effect=transport), \
                    patch.object(m.core, 'checked', side_effect=[m.core.CLI_VERSION, '{}']), \
                    patch.object(m.core, 'partner_profile', return_value=('DUIDEXAMPLE12345', self.root)), \
                    patch.object(m.core, 'certificate_files', return_value={'author': 'unchanged'}), \
                    patch.object(m.core, 'submit_install', side_effect=submit) as install, \
                    patch.object(m, 'verify_target', side_effect=verify) as live, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(), 0)
                install.assert_called_once()
                live.assert_called_once()
                install.reset_mock()
                live.reset_mock()
                self.assertEqual(m.main(), 0)
                install.assert_not_called()
                live.assert_called_once()

    def test_failed_verification_never_reinstalls_on_rerun(self):
        args, package, manifest = self.main_fixture('official')
        folder = self.root / 'vetro-install' / m.OFFICIAL_FOLDER
        folder.mkdir()
        m.core.write_json(folder / 'install-attempt.json', {'revision': m.OFFICIAL,
            'target': m.hashlib.sha256(b'192.0.2.10').hexdigest(), 'manifest': manifest})
        with patch.object(m.sys, 'argv', args), patch.object(m.core, 'submit_install') as install, \
                patch.object(m, 'verify_target', side_effect=m.core.Stop('not ready')), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(m.main(), 1)
            self.assertEqual(m.main(), 1)
            install.assert_not_called()
        self.assertIn('END: stopped', output.getvalue())
        self.assertIn('rsync -P tester@192.0.2.2:', output.getvalue())

    def test_check_only_never_submits_install(self):
        args, package, manifest = self.main_fixture('official')
        with patch.object(m.sys, 'argv', args + ['--check-only']), \
                patch.object(m, 'capture_current', return_value=m.HOME), \
                patch.object(m, 'prepare_return', return_value=(package, manifest)), \
                patch.object(m, 'prepare_official', return_value=(package, manifest)), \
                patch.object(m.core, 'submit_install') as install, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(), 0)
            install.assert_not_called()
        self.assertFalse((self.root / 'vetro-install' / m.OFFICIAL_FOLDER / 'install-attempt.json').exists())


if __name__ == '__main__':
    unittest.main()
