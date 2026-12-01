'use strict';
// Package complete, clean source with the freshly compiled TV launcher.
// The compiled payload is substituted in memory; tracked prebuilt files are not changed.
const fs = require('fs'), path = require('path'), cp = require('child_process');
const crypto = require('crypto'), vm = require('vm'), assert = require('assert').strict;
const root = path.resolve(__dirname, '..');
const out = path.resolve(process.argv[2] || path.join(root, 'dist', 'home-options'));
const git = args => cp.execFileSync('git', args, {cwd: root, encoding: 'utf8'}).trim();
const revision = git(['rev-parse', 'HEAD']);
assert.match(revision, /^[a-f0-9]{40}$/);
assert.equal(git(['status', '--porcelain', '--untracked-files=normal']), '', 'Build from a clean checkout');
assert.ok(!process.env.VETRO_SOURCE_REVISION, 'Do not override source identity');
assert.ok(!process.env.VETRO_PORT || process.env.VETRO_PORT === '8099', 'This package uses port 8099');
const compiled = path.join(root, 'dock', 'bin', 'Release', 'netcoreapp3.1');
const native = fs.readFileSync(path.join(compiled, 'tvlauncher-dotnet.dll'));
const runtime = fs.readFileSync(path.join(compiled, 'tvlauncher-dotnet.runtimeconfig.json'));
assert.equal(JSON.parse(runtime).runtimeOptions.tfm, 'netcoreapp3.1');
for (const marker of ['HomeKeyHandler', 'HomeCloseGuard', 'HomeGesture', 'DoubleHomeSettings', 'EcoreChildProcess', 'ArmLegacyGuard', 'ArmCompletionGuard']) {
    assert.ok(native.includes(Buffer.from(marker)), 'Fresh launcher is missing ' + marker);
}
assert.ok(!native.includes(Buffer.from('DirectHomeInput')), 'Direct Home interception must not be included');
const helper = fs.readFileSync(path.join(root, 'rooting', 'payload', 'SamsungTvRemoteInputAgent.dll'));
const sha256 = data => crypto.createHash('sha256').update(data).digest('hex');
assert.equal(sha256(helper), '5b91aa63338f305d2778f21b9864f6c33f9faac768cdf1c9ff61e0ff78eadd94', 'Use the official 0.7.3 remote helper');
for (const file of ['app/service/dock.js', 'app/service/dashboard.js', 'app/service/main.js', 'app/service/plugin-launcher.js']) {
    const source = fs.readFileSync(path.join(root, file), 'utf8');
    assert.ok(!/homeAssignment|homeReserved|directHome|DirectHome/.test(source), 'Excluded Home features in ' + file);
}
const files = require('../rooting/build.cjs').collectIntegration();
const byName = new Map(files.map(f => [decodeURIComponent(f.uri), f]));
assert.equal(byName.size, files.length, 'Duplicate package paths');
for (const name of ['config.xml', 'index.html', 'service/root-agent.js', 'service/home-double-press.js',
    'payload/SamsungTvRootAgent.dll', 'native/TvState.dll', 'native/dock/tvlauncher-dotnet.dll']) {
    assert.ok(byName.has(name), 'Missing integration file: ' + name);
}
const config = byName.get('config.xml').data.toString();
assert.ok(config.includes('id="vetrotvapp.app"') && config.includes('package="vetrotvapp"'));
const context = {module: {exports: {}}};
vm.runInNewContext(byName.get('service/build-info.js').data.toString(), context);
const info = context.module.exports;
assert.equal(info.version, '0.7.3');
assert.equal(info.sourceRevision, revision);
assert.equal(info.sourceDirty, false);
info.homeOptions = {baseline: '58970ce1f88a4bc87a4544f7386f692c66c7e2d2',
    prs: [113, 117, 118, 167], features: ['homeShortcut', 'doubleHome', 'closeHomeOnPress', 'homeDuplicateFix', 'homeCloseCompletionFix'], nativeStamp: crypto.createHash('sha1').update(native).digest('hex').slice(0, 12), remoteInputSha256: sha256(helper), nativeSha256: sha256(native)};
byName.get('service/build-info.js').data = Buffer.from("'use strict';\nmodule.exports = " + JSON.stringify(info) + ';\n');
byName.get('payload/SamsungTvRemoteInputAgent.dll').data = helper;
byName.get('native/dock/tvlauncher-dotnet.dll').data = native;
byName.get('native/dock/tvlauncher-dotnet.runtimeconfig.json').data = runtime;
const packageName = 'vetro-home-options-unsigned.wgt';
const bytes = require('../app/build.cjs').zip(files);
const manifest = {format: 'vetro-home-options-v1', version: info.version, sourceRevision: revision,
    sourceDirty: false, baseline: info.homeOptions.baseline, prs: info.homeOptions.prs,
    packageName, packageSha256: sha256(bytes), features: info.homeOptions.features, nativeStamp: info.homeOptions.nativeStamp, remoteInputSha256: sha256(helper), nativeSha256: sha256(native),
    files: Object.fromEntries(files.map(f => [decodeURIComponent(f.uri), sha256(f.data)]))};
fs.mkdirSync(out, {recursive: true});
for (const [name, data] of [[packageName, bytes], ['manifest.json', JSON.stringify(manifest, null, 2) + '\n'],
    ['SOURCE_COMMIT.txt', revision + '\n'], ['SHA256SUMS', sha256(bytes) + '  ' + packageName + '\n']]) {
    fs.writeFileSync(path.join(out, name), data, {flag: 'wx'});
}
console.log('Built selected Home options ' + revision + '; native SHA256 ' + sha256(native));
console.log('Unsigned package: ' + path.join(out, packageName));
