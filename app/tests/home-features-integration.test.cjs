'use strict';
const assert = require('assert').strict;
const fs = require('fs'), os = require('os'), path = require('path');
const {Dock} = require('../service/dock.js');

(async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'home-features-'));
    try {
        const dock = new Dock({stateFile: path.join(dir, 'dock.json'), dir,
            execute: () => Promise.reject(Error('unexpected TV command'))});
        const scripts = [], applied = [];
        dock.installed = () => true;
        dock.shortcutCheck = async () => ({ok: true});
        dock.status = async () => dock.readState();
        dock.probe = async () => ({running: true, pid: 4242});
        dock.launch = async () => { scripts.push(dock.startScript()); };
        dock.applyDoubleHome = async (value, pid) => {
            assert.equal(pid, 4242);
            applied.push(value);
        };
        dock.refresh = async () => { await dock.launch(); return dock.status(); };
        dock.patchState({enabled: true, nameLabels: true, closeIdleHome: false, clock: '24', sourcesPage: false,
            showOnWake: false, controlCenterHint: false, allAppsHidden: ['app:Hidden.App']});
        const shortcut = {appId: 'Example.Home', label: 'My Home'};
        const double = {enabled: true, mode: 'app', appId: 'Other.Home'};
        await dock.setHomeShortcut(shortcut);
        await dock.setDoubleHome(double);
        await dock.setCloseHomeOnPress(false);
        let state = dock.readState();
        assert.deepEqual(state.homeShortcut, shortcut);
        assert.deepEqual(state.doubleHome, double);
        assert.equal(state.nameLabels, true);
        assert.equal(state.closeIdleHome, false);
        assert.equal(state.closeHomeOnPress, false);
        assert.deepEqual(state.allAppsHidden, ['app:Hidden.App']);
        const settings = require('../service/settings-backup.js');
        const file = settings.build({dock: state});
        assert.deepEqual(file.sections.launcher.homeShortcut, shortcut);
        assert.deepEqual(file.sections.launcher.doubleHome, double);
        assert.equal(file.sections.launcher.closeHomeOnPress, false);
        const choices = require('../service/diagnostic-report.js').projectors.choices(file.sections);
        assert.deepEqual(choices.launcher.homeShortcut, {appId: true, label: true});
        assert.deepEqual(choices.launcher.doubleHome, {enabled: true, mode: 'app', appId: true});
        assert.equal(choices.launcher.closeHomeOnPress, false);
        assert.deepEqual(applied, [double]);
        let script = scripts.at(-1);
        assert.match(script, /--claim-home/);
        assert.match(script, /--clock 24/);
        assert.match(script, /--no-sources/);
        assert.match(script, /--no-cards-hint/);
        assert.doesNotMatch(script, /--show-on-wake/);
        assert.match(script, /--name-labels/);
        assert.match(script, /--double-home-app Other.Home/);
        assert.doesNotMatch(script, /--kill-on-home/);
        await dock.setNameLabels(false);
        await dock.setDoubleHome({enabled: true, mode: 'shortcut', appId: null});
        await dock.setHomeShortcut({appId: 'Third.Home', label: 'Third'});
        state = dock.readState();
        assert.equal(state.nameLabels, false);
        assert.equal(state.closeHomeOnPress, false);
        assert.equal(state.doubleHome.mode, 'shortcut');
        assert.equal(state.homeShortcut.appId, 'Third.Home');
        assert.match(scripts.at(-1), /--double-home-shortcut/);
        assert.doesNotMatch(scripts.at(-1), /--name-labels|--kill-on-home/);
        const before = dock.readState();
        dock.launch = async () => {
            scripts.push(dock.startScript());
            if (dock.readState().closeHomeOnPress) throw Error('restart failed');
        };
        await assert.rejects(dock.setCloseHomeOnPress(true), /restart failed/);
        assert.deepEqual(dock.readState(), before, 'rollback retains all Home and upstream preferences');
        assert.match(scripts.at(-1), /--claim-home.*--double-home-shortcut/);
        assert.doesNotMatch(scripts.at(-1), /--kill-on-home/);
        console.log('PASS combined Home features: independent saves, icon labels, launch arguments and rollback');
    } finally { fs.rmSync(dir, {recursive: true, force: true}); }
})().catch(e => { console.error(e); process.exitCode = 1; });
