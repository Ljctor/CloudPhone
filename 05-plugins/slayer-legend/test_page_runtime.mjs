import assert from 'node:assert/strict';
import runtime from './page_runtime.js';
let calls = 0;
const api = {addTranslations() {}, tr: x => typeof x === 'string' ? x : x?.template,
  refresh() {}, get: async path => {
    assert.match(path, /^\/runtime\?client=/); calls++;
    return {modules: [{id: 'navigation', state: 'active', destination: 'soul_weapon',
      route_known: false, at: null}]};
  }};
const part = runtime(api);
const row = part.options.find(x => x.label === 'Navigation');
assert.equal(row.value(), '...');
await new Promise(resolve => setImmediate(resolve));
assert.equal(row.value(), "Actif");
assert.equal(row.singleLine, true);
assert.match(row.title(), /Soul Weapon/);
assert.match(row.title(), /Route inconnue/);
assert.equal(row.timestamp(), '...');
assert.doesNotMatch(row.value(), /Date inconnue/);
for (const item of part.options) item.value?.();
assert.equal(calls, 1, 'all module rows share one passive request');
part.dispose();
console.log('runtime page tests passed');

const posts = [];
const reporting = runtime({...api, post: async (path, body) => { posts.push({path, body}); }},
  {clientSources: {overlay: () => ({state: 'rendered', at: 123})}});
reporting.options.find(x => x.type === 'status').value();
await new Promise(resolve => setImmediate(resolve));
assert.equal(posts[0].path, '/runtime/client');
assert.equal(posts[0].body.module, 'overlay');
assert.equal(posts[0].body.state, 'rendered');
assert.equal(posts[0].body.at, 123);
assert.ok(posts[0].body.client);
assert.deepEqual(reporting.options.filter(x => x.type === 'status').slice(0, 6).map(x => x.label),
  ['Overlay', 'Navigation', 'Sélecteur de mode', 'Mode et paramètres de combat', 'Progression', 'Ressources']);
reporting.dispose();

const requests = [];
const domains = [{id: 'navigation', state: 'idle', route_known: false},
  {id: 'resources', state: 'waiting', due_count: 2, missing: ['gold'],
    quantities: [{field: 'gold', value: '99999999'}], checks: ['resource coverage'],
    controls: ['resource display'], depends_on: ['readers']},
  {id: 'progression', state: 'due', refresh_needed: true, refreshable: false}];
const concise = runtime({...api, get: async () => ({modules: domains}),
  post: async (path, body) => { requests.push({path, body}); return {ok: true}; }});
concise.options.find(x => x.label === 'Navigation').value();
await new Promise(resolve => setImmediate(resolve));
const nav = concise.options.find(x => x.label === 'Navigation');
assert.equal(nav.value(), 'Au repos');
assert.equal(nav.color(), '#fff');
const resources = concise.options.find(x => x.label === 'Ressources');
assert.doesNotMatch(resources.value(), /99999999|coverage|Interactions|Commandes/);
assert.match(resources.title(), /Couverture des ressources/);
assert.match(resources.title(), /Lecteurs/);
assert.match(resources.title(), /Affichage ressources/);
const progression = concise.options.find(x => x.label === 'Progression');
const refreshButtons = concise.options.find(row => row.key === 'runtime-refresh').buttons;
const refreshProgression = refreshButtons.find(button => button.label === 'Actualiser les relevés visibles');
const refreshResources = refreshButtons.find(button => button.label === 'Planifier une collecte');
assert.equal(refreshProgression.disabled(), true, 'unsupported refresh remains disabled');
domains[2].refreshable = true;
progression.value();
await new Promise(resolve => setImmediate(resolve));
assert.equal(refreshProgression.disabled(), false);
await refreshProgression.run();
assert.deepEqual(requests, [{path: '/progression/refresh', body: {}}], 'only allowlisted read-only refresh endpoint is invoked');
domains[1].refreshable = true;
assert.equal(refreshResources.disabled(), false);
await refreshResources.run();
assert.deepEqual(requests[1], {path: '/resource-refresh/request', body: {}}, 'resource refresh only queues the existing guarded actor');
concise.dispose();

const captureHealth = runtime({...api, get: async () => ({modules: [{id: 'capture', state: 'error',
  at: 100, health: {blind_seconds: 16920, reason: 'capture_empty', attempts: 99, successes: 2,
    consecutive_failures: 97, last_success_at: 100,
    in_flight: {stage: 'capture', age_seconds: 4},
    health_transitions: [{at: 101, state: 'error', reason: 'capture_empty'}]}}]})});
const capture = captureHealth.options.find(x => x.label === 'Capture serveur');
capture.value();
await new Promise(resolve => setImmediate(resolve));
assert.equal(capture.value(), 'Erreur · Sans image depuis 282 min');
assert.equal(capture.color(), '#ff6b6b');
assert.match(capture.title(), /Capture vide/);
assert.match(capture.title(), /Tentatives: 99/);
assert.match(capture.title(), /Historique observation/);
assert.match(capture.title(), /En attente depuis 4 s/);
captureHealth.dispose();
