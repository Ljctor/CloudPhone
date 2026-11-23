// Bond of Friendship per mode: a choice saved with the loadout, shown as
// not applied in game yet (its screen has not been captured).
import assert from 'node:assert/strict';
import loadout from './page_engraving.js';
const flush = () => new Promise((resolve) => setImmediate(resolve));
const settle = async () => { await flush(); await flush(); };
const accepted = { mpw18: { stage: 1009, preset: 'III', bond: null, soul_weapon: null, revision: 'r1' },
  mpw4: { stage: 1061, preset: 'IV', bond: 4, soul_weapon: null, revision: 'r2' },
  soul: { stage: 1061, preset: 'IV', bond: null, soul_weapon: null, revision: 'r3' } };
const settings = {};
const posts = [];
const api = { addTranslations() {}, tr: (value) => typeof value === 'object' ? value.template : value,
  setting: (key) => settings[key] ?? null, refresh() {},
  async get(path) {
    if (path === '/loadout') return { loadouts: structuredClone(accepted) };
    if (path === '/engravings') return { weapons: [] };
    return null;
  },
  async post(path, body) {
    posts.push({ path, body });
    const { mode, if_revision, ...part } = body;
    accepted[mode] = { ...accepted[mode], ...part, revision: `${if_revision}+` };
    return { ok: true, body: { loadouts: structuredClone(accepted) } };
  } };
const ui = loadout(api, { onApplied() {} });
const options = (mode) => ui.options(mode, () => [{ value: String(accepted[mode].stage), label: '' }]);
const bond = (mode) => options(mode).find((o) => o.type === 'choice' && o.label === 'Bond of Friendship');
const note = (mode) => options(mode).find((o) => o.type === 'status' && o.label === 'Bond of Friendship');
await settle(); options('mpw18').forEach((o) => o.value?.()); await settle();

assert.deepEqual(bond('mpw18').choices().map((c) => c.value), ['', '1', '2', '3', '4', '5']);
assert.equal(bond('mpw18').value(), '', 'no bond requested by default');
assert.equal(note('mpw18').visible(), false);
assert.equal(bond('mpw4').value(), '4', 'the accepted bond is shown');
assert.equal(bond('mpw4').choices()[0].value, '4', 'the accepted bond comes first');
assert.match(note('mpw4').value(), /pas encore appliqué/);
assert.equal(posts.length, 0, 'opening the dialog writes nothing');

settings.mpw18Bond = '3'; ui.onSetting('mpw18Bond', '3'); await settle(); await settle();
assert.equal(posts.length, 1);
assert.equal(posts[0].path, '/loadout');
assert.deepEqual({ mode: posts[0].body.mode, bond: posts[0].body.bond, preset: posts[0].body.preset },
  { mode: 'mpw18', bond: 3, preset: 'III' }, 'the bond is saved for its own mode, the rest unchanged');
assert.equal(accepted.mpw18.bond, 3);
assert.equal(bond('mpw18').value(), '3');
ui.dispose?.();
console.log('Bond of Friendship per mode: chosen, saved with the loadout, shown as not applied: OK');
