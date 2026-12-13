import assert from 'node:assert/strict';
import modeFeature from './page_mode.js';
const flush = () => new Promise((resolve) => setImmediate(resolve));
const timers = new Map(); let next = 1;
globalThis.window = { localStorage: { getItem: () => null, removeItem() {} },
  setTimeout(fn) { const id = next++; timers.set(id, fn); return id; }, clearTimeout(id) { timers.delete(id); },
  setInterval() { return 1; }, clearInterval() {} };
const settings = { mode: 'mpw18', defaultMode: 'mpw18' };
const state = { configured: true, mode: 'mpw18', default: 'mpw18', state: 'farming', tone: 'ok', until: null,
  message_t: 'Stage 970 · III', intention: null };
const posts = [];
let setupResponse = null;
// Gear Farming's automatic stage: off here, so a stage edit is a draft only.
const search = { modes: {
  mpw18: { auto: false, search: null, unit: 'L3/h', measures: { 1069: { rate: 12.34, at: 1 } } },
  mpw4: { auto: false, search: null, unit: 'gold/h', measures: { 1095: { rate: 6.2e15, at: 1 } } },
  soul: { auto: false, search: null, unit: 'souls/h', measures: {}, colours: ['red'] } } };
let watchdogIntent = null;
let pressListener = null; let tapListener = null;
const api = { setting: (key) => settings[key] ?? null, addTranslations() {}, refresh() {},
  onPress(listener) { pressListener = listener; return () => { pressListener = null; }; },
  onTap(listener) { tapListener = listener; return () => { tapListener = null; }; },
  tr: (value, args = {}) => {
    const params = typeof value === 'object' ? value.params : args;
    const template = typeof value === 'object' ? value.template : value;
    return String(template).replace(/\{(\w+)\}/g, (_, key) => params[key] ?? key);
  }, adopt(key, value) { settings[key] = value; },
  get: async (path) => {
    if (path === '/mode') return structuredClone(state);
    if (path === '/loadout') return { loadouts: { mpw18: { stage: 970, preset: 'III', soul_weapon: null, revision: 'accepted-revision' } } };
    if (path === '/engravings') return { weapons: [] };
    if (path === '/stages') return { mpw18: [{ number: 970 }], mpw4: [{ number: 1095, colour: 'green' }] };
    if (path === '/farming') return null;
    if (path === '/stage-search') return structuredClone(search);
    throw Error(path);
  }, post(path, body) { posts.push({ path, body });
    if (path === '/mode/setup') return setupResponse;
    if (path === '/stage-search') {
      if ('auto' in body) search.modes[body.mode].auto = body.auto;
      if (body.colours) search.modes[body.mode].colours = body.colours;
      return Promise.resolve({ ok: true, body: structuredClone(search) });
    }
    return Promise.resolve({ ok: true, body: structuredClone(state) }); },
};
const ui = modeFeature(api, { known: () => null, stage: null,
  watchdog: { line: () => '', retry: () => null, intention: () => watchdogIntent } });
await flush();
const modeDialogs = ui.options.filter((option) => option.type === 'dialog');
assert.deepEqual(modeDialogs.map((option) => option.select.value), ['free', 'mpw18', 'mpw4', 'soul', 'mine', 'minigame']);
for (const dialog of modeDialogs) {
  assert.equal(dialog.title, 'Configuration des modes');
  assert.equal(dialog.tabs, modeDialogs[0].tabs, 'all Configure buttons share the exact same tab definition');
  assert.equal(dialog.initialTab, dialog.select.value);
  for (const farming of ['mpw18', 'mpw4', 'soul']) {
    const rates = dialog.tabs.find((tab) => tab.id === farming).options.filter((option) => option.compact);
    assert.equal(rates.length, 6);
    assert.ok(rates.every((row) => row.type === 'status' && row.icon() && row.timestamp));
    assert.ok(!dialog.tabs.find((tab) => tab.id === farming).options.some((option) =>
      ['État', 'Cause du blocage', 'Temps restant', 'Minuteur actif', 'Ajuster (minutes)'].includes(option.label)),
    'configuration tabs contain target settings and rates, never mode status or timer controls');
  }
}
for (const name of ['mpw18', 'mpw4', 'soul']) {
  const index = ui.options.findIndex((option) => option.type === 'dialog' && option.select.value === name);
  const nextDialog = ui.options.findIndex((option, i) => i > index && option.type === 'dialog');
  const following = ui.options.slice(index + 1, nextDialog < 0 ? undefined : nextDialog);
  assert.ok(!following.some((row) => row.compact && row.historyMode === name),
    'configuration history is shown only after opening the mode configuration dialog');
}
assert.ok(!ui.options.find((option) => option.key === 'defaultMode').choices().some((choice) => choice.value === 'agent'));
const intentRow = ui.options.find((option) => option.label === 'Intention');
assert.equal(intentRow.visible(), false);
const overlay = ui.overlay();
assert.equal(overlay.length, 2, 'game overlay remains only mode and timer');
assert.equal(overlay[0].text, 'GEAR FARMING');
assert.equal(overlay[1].text, 'défaut');
state.intention = { kind: 'resource_refresh', destination: 'equipment_weapon',
  purpose_t: { template: 'Actualiser les compteurs de ressources', params: {} }, route: null, route_known: false };
const poll = [...timers.values()].find((fn) => fn.name === 'askMode');
await poll();
assert.equal(intentRow.visible(), true);
assert.match(intentRow.value(), /Equipment: Weapon.*Actualiser les compteurs de ressources/);
assert.deepEqual(ui.overlay(), overlay, 'temporary destination does not replace the requested farming mode');
ui.onSetting('stage18', '971');
assert.equal(posts.length, 0, 'draft editing does not execute a new mode or route');
state.intention = null; await poll();
watchdogIntent = { kind: 'park', destination: 'soul_weapon', purpose_t: 'surveiller les âmes' };
assert.match(intentRow.value(), /Soul Weapon.*surveiller les âmes/);
watchdogIntent = null;
assert.equal(intentRow.visible(), false, 'completed/absent intentions do not leave a permanent extra row');
state.state = 'idle'; state.tone = 'error'; state.message_t = null;
state.setup_blocker_t = { template: 'Gravure automatique désactivée · premier passage soumis à supervision', params: {} };
await poll();
const statusRow = ui.options.find((option) => option.label === 'Statut du mode');
assert.match(statusRow.value(), /Gravure automatique désactivée.*supervision/);
assert.equal(ui.overlay().length, 2);
assert.ok(ui.overlay().every((line) => line.colour === '#ff4040'), 'idle proven blocker uses existing red tone');
state.setup_result = { mode: 'mpw18', result: 'failed', at: Date.now() / 1000,
  message_t: { template: 'Échec de la configuration courante', params: {} } };
await poll();
assert.equal(statusRow.value(), 'Échec de la configuration courante');
state.setup_result.at -= 121; await poll();
assert.match(statusRow.value(), /Gravure automatique désactivée.*supervision/, 'stale attempt reason cannot mask actual gate');
state.setup_result = null;
state.hold = { id: 'hold', mode: 'mpw18', left: 5 }; state.tone = 'setup'; await poll();
assert.match(statusRow.value(), /en attente.*tu joues/);
// Explicit setup uses the current accepted receipt, not edited loadout
// drafts, and keeps hold controls ahead of the optional apply action.
state.setup_request = { mode: 'mpw18', if_revision: 'accepted-revision' };
await poll();
assert.deepEqual(statusRow.button().map((button) => button.label), ['Jeu libre', 'Reprendre']);
state.hold = null; state.setup_blocker_t = null; state.setup_result = null;
await poll();
const apply = statusRow.button();
assert.equal(apply.label, 'Réessayer');
assert.equal(apply.disabled(), false);
let resolveSetup;
setupResponse = new Promise((resolve) => { resolveSetup = resolve; });
const beforeSetup = posts.length;
ui.onSetting('stage18', '970'); // Restore the accepted draft before retrying it.
const loadoutStatus = ui.options.find((option) => option.label === 'Gear Farming').tabs.find((tab) => tab.id === 'mpw18').options
  .find((option) => option.label === 'Enregistrement');
assert.equal(loadoutStatus.button(), null, 'configuration only reports saving; execution stays in the main status');
assert.equal(loadoutStatus.value(), 'Cible enregistrée');
const applying = apply.run();
assert.equal(apply.disabled(), true);
assert.equal(statusRow.value(), 'Application demandée…');
await apply.run();
assert.deepEqual(posts.slice(beforeSetup), [{ path: '/mode/setup', body: { mode: 'mpw18', if_revision: 'accepted-revision' } }],
  'a double click cannot start a second application');
state.state = 'moving'; state.setup = true; state.setup_request = null;
state.message_t = 'Application de la configuration mpw18';
resolveSetup({ ok: true, status: 202, body: structuredClone(state) });
await applying;
assert.equal(statusRow.value(), 'Application de la configuration mpw18');
assert.equal(state.setup_result, null, 'an accepted asynchronous request cannot claim verified success');
assert.equal(statusRow.button(), null, 'the apply action disappears while the backend transaction is active');
state.state = 'failed'; state.setup = false;
state.setup_request = { mode: 'mpw18', if_revision: 'current-revision' };
state.setup_result = { mode: 'mpw18', result: 'failed', at: Date.now() / 1000,
  message_t: { template: 'Soul Weapon non équipée', params: {} } };
await poll();
assert.equal(statusRow.value(), 'Soul Weapon non équipée', 'actual application failure remains visible');
setupResponse = Promise.resolve({ ok: false, status: 409,
  body: { error_t: { template: 'Configuration modifiée ailleurs', params: {} } } });
await statusRow.button().run();
assert.equal(statusRow.value(), 'Configuration modifiée ailleurs', 'server rejection is visible even after reconciliation');
await poll();
assert.equal(statusRow.value(), 'Configuration modifiée ailleurs', 'polling cannot erase a rejected request');
setupResponse = Promise.reject(Error('connection lost'));
await statusRow.button().run();
assert.equal(statusRow.value(), 'Application non confirmée · vérification en cours',
  'a failed connection cannot claim that the request was applied');
assert.equal(statusRow.button().disabled(), false, 'a failed request releases the UI action');
let finishLate;
setupResponse = new Promise((resolve) => { finishLate = resolve; });
const existingTimers = new Set(timers.keys());
const beforeDeadlinePosts = posts.length;
const stalled = statusRow.button().run();
const deadline = [...timers].find(([id]) => !existingTimers.has(id));
assert.ok(deadline, 'an application request has a finite UI deadline');
deadline[1]();
await stalled;
assert.equal(statusRow.value(), 'Application non confirmée · vérification en cours');
assert.equal(statusRow.button().disabled(), false, 'deadline releases the action without claiming server cancellation');
finishLate({ ok: true, status: 202, body: structuredClone(state) });
await flush();
assert.equal(posts.length, beforeDeadlinePosts + 1, 'late reconciliation does not automatically retry a mutation');
state.mode = 'agent'; state.default = 'mpw18'; state.until = Date.now() / 1000 + 1800;
await poll();
const timeRow = ui.options.find((option) => option.label === 'Temps restant');
assert.equal(timeRow.visible(), true);
assert.match(timeRow.value(), /reste 30 min/);
assert.match(ui.overlay()[1].text, /^30:00$/);
state.until = Date.now() / 1000 - 1; await poll();
assert.equal(timeRow.value(), '00:00', 'an elapsed timer cannot display an unlimited mode');
assert.equal(ui.overlay()[1].text, '00:00');
state.until = null; await poll();
assert.equal(timeRow.value(), '…', 'missing backend timer is unknown, never unlimited');
assert.equal(ui.overlay()[1].text, '…', 'a nondefault mode cannot masquerade as default when its timer is missing');
state.mode = 'mpw18'; await poll();
assert.equal(timeRow.visible(), false);
assert.equal(timeRow.value(), 'défaut');
assert.equal(ui.overlay()[1].text, 'défaut');
assert.ok(ui.options.find((option) => option.label === 'Ajuster (minutes)').buttons.every((button) => button.disabled()));
// The user (2026-11-28): 15 min by default, the adjust buttons too.
assert.deepEqual(ui.options.find((option) => option.label === 'Ajuster (minutes)').buttons.map((button) => button.label),
  ['+15', '+5', '+1', '−1', '−5', '−15']);
const causeRow = ui.options.find((option) => option.label === 'Cause du blocage');
state.tone = 'error'; state.status_t = 'Bloqué'; state.reason_t = 'Écran non reconnu'; await poll();
assert.equal(statusRow.value(), 'Bloqué');
assert.equal(causeRow.visible(), true);
assert.equal(causeRow.value(), 'Écran non reconnu');
state.tone = 'setup'; state.status_t = 'Retour en cours'; state.reason_t = null;
state.state = 'failed'; state.message_t = 'Ancien échec de lecture';
state.intention = { destination: 'soul_weapon', purpose_t: 'vérifier la gravure' }; await poll();
assert.equal(statusRow.value(), 'Retour en cours', 'active return overrides stale failed attempt text');
assert.equal(causeRow.visible(), false);
assert.match(intentRow.value(), /Soul Weapon.*vérifier la gravure/);
assert.equal(ui.overlay()[0].colour, '#ffa31a');
state.setup_checklist = {done: 3, total: 9, current: 'engraving', items: [
  {id: 'engraving', label_t: 'Gravure et meilleures pièces', state: 'running', expected: 'Gold-maxed', observed: 'Relax', checked_at: Date.now()/1000},
]};
await poll();
assert.match(statusRow.value(), /3\/9.*Gravure/);
const engravingCheck = ui.options.find(option => option.key === 'setup-check-engraving');
assert.equal(engravingCheck.visible(), true);
assert.match(engravingCheck.value(), /Relax.*Cible Gold-maxed/);
assert.ok(engravingCheck.timestamp());
assert.equal(ui.options.find(option => option.key === 'setup-check-stage').visible(), false);
assert.equal(ui.runtime().state, 'selected', 'selection can be healthy while setup is still returning');
// A held press is input for its whole length: blue from the finger going
// down, blue while held well past 8 s, then 8 s after it lifts.
state.tone = 'ok'; await poll();
const blue = '#409cff';
pressListener(true);
assert.ok(ui.overlay().every((line) => line.colour === blue), 'blue as soon as the finger is down');
const realNow = Date.now;
Date.now = () => realNow() + 60000;
assert.ok(ui.overlay().every((line) => line.colour === blue), 'still blue while held 60 s');
pressListener(false);
assert.ok(ui.overlay().every((line) => line.colour === blue), 'blue just after release');
Date.now = () => realNow() + 60000 + 7900;
assert.ok(ui.overlay().every((line) => line.colour === blue), 'blue up to 8 s after release');
Date.now = () => realNow() + 60000 + 8100;
assert.ok(ui.overlay().every((line) => line.colour !== blue), 'the pause ends 8 s after release');
Date.now = realNow;
ui.dispose();
console.log('Requested mode, compact execution status and temporary destination/purpose: OK');

// The stage list: « auto » first for Gear Farming, the last L3/h measured
// next to a stage's number (the user, 2026-12-11).
{
  search.modes.mpw18.auto = true;
  stateFor: {
    const gear = ui.options.find((option) => option.type === 'dialog' && option.select.value === 'mpw18')
      .tabs.find((tab) => tab.id === 'mpw18').options.find((option) => option.key === 'stage18');
    const before = posts.length;
    await ui.onSetting('stage18', 'auto');
    await flush();
    assert.deepEqual(posts.slice(before).map((post) => [post.path, post.body]), [['/stage-search', { mode: 'mpw18', auto: true }]]);
    const choices = gear.choices();
    assert.equal(choices[0].value, 'auto');
    assert.match(choices[0].label, /^Auto \(meilleur L3\/h\)/);
    assert.equal(gear.value(), 'auto');
    break stateFor;
  }
}

// Gold and Souls too (the user, 2026-12-13): « auto » first, gold/h next
// to a measured stage, a stage chosen turns that mode's auto off.
{
  const tab = (mode) => ui.options.find((option) => option.type === 'dialog' && option.select.value === mode)
    .tabs.find((entry) => entry.id === mode);
  const goldStage = tab('mpw4').options.find((option) => option.key === 'stage4');
  const soulStage = tab('soul').options.find((option) => option.key === 'stageSoul');
  assert.equal(goldStage.choices()[0].value, 'auto');
  assert.match(goldStage.choices()[0].label, /^Auto \(meilleur gold\/h\)/);
  assert.equal(soulStage.choices()[0].value, 'auto');
  const before = posts.length;
  await ui.onSetting('stage4', 'auto');
  await ui.onSetting('stageSoul', 'auto');
  await flush();
  assert.deepEqual(posts.slice(before).map((post) => [post.path, post.body]),
    [['/stage-search', { mode: 'mpw4', auto: true }], ['/stage-search', { mode: 'soul', auto: true }]]);
  assert.equal(goldStage.value(), 'auto');
  assert.match(goldStage.choices().find((choice) => choice.value === '1095').label, /· 1095 · 6\.20E gold\/h$/);
  // The wanted soul colours (the user, 2026-12-13): a choice per mode,
  // posted for that mode alone; the running measure shows its progress.
  const colours = tab('soul').options.find((option) => option.key === 'soulColours');
  assert.ok(colours, 'a colours choice per farming mode');
  assert.equal(colours.choices()[0].label, '🔴 Rouge');
  const beforeColours = posts.length;
  await ui.onSetting('soulColours', 'red,green');
  await flush();
  assert.deepEqual(posts.slice(beforeColours).map((post) => [post.path, post.body]),
    [['/stage-search', { mode: 'soul', colours: ['red', 'green'] }]]);
  search.modes.soul.colours = ['red', 'green'];
  assert.equal(colours.value(), 'red,green');
  const running = tab('mpw18').options.find((option) => option.label === 'Mesure en cours');
  assert.equal(running.visible(), false, 'nothing counted yet');
  search.modes.mpw18.counted = 3720;
  search.modes.mpw18.measure = 7200;
  search.modes.mpw18.stage = 1112;
  await ui.onSetting('stage18', 'auto'); // the answer carries the fresh search
  await flush();
  assert.equal(running.visible(), true);
  assert.equal(running.value(), '62 min / 120 min');
  console.log('Automatic stage for Gold and Souls: OK');
}
