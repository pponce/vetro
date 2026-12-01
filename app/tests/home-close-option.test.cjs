'use strict';
const assert = require('assert').strict, fs = require('fs'), os = require('os'), path = require('path');
const {Dock} = require('../service/dock.js');
(async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'home-close-option-'));
    try {
        const stateFile = path.join(dir, 'dock.json');
        const dock = new Dock({stateFile, dir, build: '0.7.3+test', execute: () => Promise.reject(Error('unexpected command'))});
        dock.status = () => Promise.resolve(dock.readState());
        assert.equal(dock.readState().closeHomeOnPress, true, 'existing installations retain the guard');
        dock.patchState({enabled: true, closeIdleHome: false});
        let starts = [];
        dock.launch = async () => { starts.push(dock.startScript()); };
        assert.match(dock.startScript(), /--kill-on-home/);
        await dock.setCloseHomeOnPress(false);
        assert.equal(starts.length, 1);
        assert.match(starts[0], /--claim-home/);
        assert.doesNotMatch(starts[0], /--kill-on-home/);
        assert.equal(dock.readState().closeIdleHome, false);
        await dock.setCloseIdleHome(true);
        assert.equal(dock.readState().closeHomeOnPress, false, 'idle cleanup remains independent');
        await dock.setCloseHomeOnPress(false);
        assert.equal(starts.length, 1, 'unchanged preference does not restart');
        await assert.rejects(dock.setCloseHomeOnPress('false'), /Invalid/);
        dock.busy = true;
        await assert.rejects(dock.setCloseHomeOnPress(true), /in progress/);
        dock.busy = false;
        dock.launch = async () => { starts.push(dock.startScript()); if (dock.readState().closeHomeOnPress) throw Error('start failed'); };
        await assert.rejects(dock.setCloseHomeOnPress(true), /start failed/);
        assert.equal(dock.readState().closeHomeOnPress, false);
        assert.doesNotMatch(starts.at(-1), /--kill-on-home/, 'failure restores previous runtime arguments');
        assert.equal(dock.busy, false);
        dock.patchState({enabled: false});
        dock.launch = async () => { throw Error('disabled launcher must not start'); };
        await dock.setCloseHomeOnPress(true);
        dock.patchState({customApp: 'org.example.Home'});
        await dock.setCloseHomeOnPress(false);
        assert.match(dock.startScript(), /--claim-home/);
        assert.match(dock.startScript(), /--kill-on-home/, 'custom launcher guard remains unchanged');
        // Exercise all four combinations through the real saved-state -> start-command path.
        dock.patchState({customApp: null, enabled: true, closeHomeOnPress: true});
        dock.launch = async () => { starts.push(dock.startScript()); };
        assert.equal(dock.readState().homeDuplicateFix, false);
        assert.equal(dock.readState().homeCloseCompletionFix, false);
        for (const duplicate of [false, true]) for (const completion of [false, true]) {
            await dock.setHomeTestOption('homeDuplicateFix', duplicate);
            await dock.setHomeTestOption('homeCloseCompletionFix', completion);
            const script = dock.startScript();
            assert.equal(script.includes('--deduplicate-home'), duplicate);
            assert.equal(script.includes('--wait-home-close'), completion);
            assert.match(script, /--claim-home/);
            assert.match(script, /--kill-on-home/);
        }
        await dock.setCloseHomeOnPress(false);
        assert.equal(dock.readState().homeCloseCompletionFix, true, 'turning closing off preserves completion preference');
        assert.doesNotMatch(dock.startScript(), /--kill-on-home/);
        await assert.rejects(dock.setHomeTestOption('homeAssignment', true), /Invalid/);
        assert.equal(typeof dock.setHomeAssignment, 'undefined', 'no shared assignment API');
        await dock.setHomeTestOption('homeDuplicateFix', false);
        dock.launch = async () => { if (dock.readState().homeDuplicateFix) throw Error('test mode restart failed'); };
        await assert.rejects(dock.setHomeTestOption('homeDuplicateFix', true), /test mode restart failed/);
        assert.equal(dock.readState().homeDuplicateFix, false);
        assert.equal(dock.readState().homeCloseCompletionFix, true, 'failed independent change preserves other switch');
        fs.writeFileSync(stateFile, '{broken');
        await assert.rejects(dock.setCloseHomeOnPress(false), /Cannot read launcher preferences/);
        assert.equal(fs.readFileSync(stateFile, 'utf8'), '{broken');
        console.log('PASS Home close option: native claim retained, independent preferences, restart/rollback and all independent fix combinations');
    } finally { fs.rmSync(dir, {recursive: true, force: true}); }
})().catch(e => { console.error(e); process.exitCode = 1; });
