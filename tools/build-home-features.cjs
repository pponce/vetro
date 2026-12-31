'use strict';
// Package complete, clean source with the freshly compiled TV launcher.
// The compiled payload is substituted in memory; tracked prebuilt files are not changed.
const fs = require('fs'), path = require('path'), cp = require('child_process');
const crypto = require('crypto'), vm = require('vm'), assert = require('assert').strict;
const root = path.resolve(__dirname, '..');
const out = path.resolve(process.argv[2] || path.join(root, 'dist', 'home-features'));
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
for (const marker of ['HomeGesture', 'DoubleHomeSettings', 'DrawShortcutPill']) {
    assert.ok(native.includes(Buffer.from(marker)), 'Fresh launcher is missing ' + marker);
}
for (const marker of ['DirectHomeInput', 'HomeKeyHandler', 'HomeCloseGuard', 'EcoreChildProcess']) {
    assert.ok(!native.includes(Buffer.from(marker)), 'Excluded native feature: ' + marker);
}
const helper = fs.readFileSync(path.join(root, 'rooting', 'payload', 'SamsungTvRemoteInputAgent.dll'));
const sha256 = data => crypto.createHash('sha256').update(data).digest('hex');
assert.equal(sha256(helper), '74ff7551f5104e209c24f1e50cd437c74d653f06430417a1d77d043d0d9968ec', 'Use the official 0.7.9 remote helper');
for (const file of ['app/service/dock.js', 'app/service/dashboard.js', 'app/service/main.js', 'app/service/plugin-launcher.js']) {
    const source = fs.readFileSync(path.join(root, file), 'utf8');
    assert.ok(!/homeAssignment|homeReserved|directHome|DirectHome|homeDuplicateFix|homeCloseCompletionFix/.test(source), 'Excluded Home features in ' + file);
}
const files = require('../rooting/build.cjs').collectIntegration();
const byName = new Map(files.map(f => [decodeURIComponent(f.uri), f]));
assert.equal(byName.size, files.length, 'Duplicate package paths');
for (const name of ['config.xml', 'index.html', 'service/root-agent.js', 'service/home-double-press.js',
    'payload/SamsungTvRootAgent.dll', 'native/TvState.dll', 'native/dock/tvlauncher-dotnet.dll']) {
    assert.ok(byName.has(name), 'Missing integration file: ' + name);
}
const dashboard = require('zlib').gunzipSync(byName.get('native/dashboard.html.gz').data).toString('utf8');
for (const control of ['data-dock-home-save', 'data-double-home-save', 'data-dock-close-home-on-press',
    'data-dock-wake', 'data-dock-sources-page', 'data-dock-tab="row"']) {
    assert.ok(dashboard.includes(control), 'Packaged launcher control missing: ' + control);
}
for (const name of byName.keys()) {
    assert.ok(!/(?:^|\/)(?:author-signature|signature[0-9]+)\.xml$|\.(?:cs|p12|pem|key|pfx|cer)$/i.test(name), 'Unexpected package entry: ' + name);
}
const config = byName.get('config.xml').data.toString();
assert.ok(config.includes('id="vetrotvapp.app"') && config.includes('package="vetrotvapp"'));
const context = {module: {exports: {}}};
vm.runInNewContext(byName.get('service/build-info.js').data.toString(), context);
const info = context.module.exports;
assert.equal(info.version, '0.7.9');
assert.equal(require('../app/package.json').version, info.version);
assert.ok(config.includes('version="' + info.version + '"'));
assert.equal(info.sourceRevision, revision);
assert.equal(info.sourceDirty, false);
info.homeFeatures = {baseline: 'e3495650af81b78299958c871633047aeb6daf36',
    prs: [118, 167, 380], features: ['homeShortcut', 'doubleHome', 'closeHomeOnPress'], nativeStamp: crypto.createHash('sha1').update(native).digest('hex').slice(0, 12), remoteInputSha256: sha256(helper), nativeSha256: sha256(native)};
byName.get('service/build-info.js').data = Buffer.from("'use strict';\nmodule.exports = " + JSON.stringify(info) + ';\n');
byName.get('payload/SamsungTvRemoteInputAgent.dll').data = helper;
byName.get('native/dock/tvlauncher-dotnet.dll').data = native;
byName.get('native/dock/tvlauncher-dotnet.runtimeconfig.json').data = runtime;
const packageName = 'vetro-home-features-unsigned.wgt';
const bytes = require('../app/build.cjs').zip(files);
const manifest = {format: 'vetro-home-features-v1', version: info.version, sourceRevision: revision,
    sourceDirty: false, baseline: info.homeFeatures.baseline, prs: info.homeFeatures.prs,
    packageName, packageSha256: sha256(bytes), features: info.homeFeatures.features, nativeStamp: info.homeFeatures.nativeStamp, remoteInputSha256: sha256(helper), nativeSha256: sha256(native),
    files: Object.fromEntries(files.map(f => [decodeURIComponent(f.uri), sha256(f.data)]))};
fs.mkdirSync(out, {recursive: true});
for (const [name, data] of [[packageName, bytes], ['manifest.json', JSON.stringify(manifest, null, 2) + '\n'],
    ['SOURCE_COMMIT.txt', revision + '\n'], ['SHA256SUMS', sha256(bytes) + '  ' + packageName + '\n']]) {
    fs.writeFileSync(path.join(out, name), data, {flag: 'wx'});
}
console.log('Built selected Home features ' + revision + '; native SHA256 ' + sha256(native));
console.log('Unsigned package: ' + path.join(out, packageName));
