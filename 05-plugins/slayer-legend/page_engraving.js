import { observationTimestamp } from './page_freshness.js';
// Persist each complete field change; the gateway applies an active mode’s target.
// Accepted configuration and observed in-game equipment are separate facts.

import { withDeadline } from './page_request_deadline.js';
import { shortNumber } from './page_numbers.js';
import { RESOURCE_ICONS } from './page_resources.js';
import { EQUIPMENT_L3_ICONS } from './page_equipment_icons.js';
const PRESETS = ['I', 'II', 'III', 'IV', 'V'];
const FIELDS = ['Stage', 'Preset', 'Bond', 'Weapon', 'Variant'];
// Bond of Friendship (companions), 1 to 5: kept and shown, not applied in game yet.
const BONDS = ['1', '2', '3', '4', '5'];
const FARMING_MODES = ['mpw18', 'mpw4', 'soul'];
// The sheet's piece colours as CSS colours; the gold variants' pieces
// have none and take these in turn.
const FILLS = { red: '#e0453a', blue: '#3b82f6', purple: '#9b5de5', green: '#3fb950', yellow: '#f2c230' };
const TURN = ['#e0453a', '#3b82f6', '#9b5de5', '#3fb950', '#f2c230', '#f08c2e', '#8b5a2b'];
// The weapons' soul colours.
const DOTS = { green: '🟢', blue: '🔵', red: '🔴' };

const ENGLISH = {
  'Enregistrement': 'Saving',
  'Cible enregistrée': 'Target saved',
  'Historique de cette configuration': 'History for this configuration',
  'Avec parchemin doré · taux divisé par 2': 'With Gold Scroll · rate divided by 2',
  'Sans parchemin doré': 'Without Gold Scroll',
  'Taux observé': 'Observed rate',
  'Ancienne mesure sans état du parchemin · à remesurer': 'Old measurement without scroll state · needs remeasurement',
  'Équipement L3/h': 'Gear L3/h',
  'Armes L3/h': 'Weapons L3/h',
  'Accessoires L3/h': 'Accessories L3/h',
  'Âmes vertes/h': 'Green souls/h',
  'Âmes bleues/h': 'Blue souls/h',
  'Âmes rouges/h': 'Red souls/h',
  'Réessayer cette configuration': 'Retry this configuration',
  'Recharger et réessayer': 'Reload and retry',
  'Soul Weapon et gravure vérifiées · huit cartes verrouillées': 'Soul Weapon and engraving verified · eight cards locked',
  'Configuration vérifiée': 'Configuration verified',
  "Configuration demandée non vérifiée": "Requested configuration unverified",
  "Cible": "Target",
  "Acceptée": "Accepted",
  "Dernière tentative : {weapon} · arme et gravure à vérifier": "Last attempt: {weapon} · weapon and engraving need checking",
  "Aucune preuve enregistrée pour cette cible": "No recorded evidence for this target",
  "Cible différente sur le serveur · vérifier avant d’appliquer": "Server target differs \u00b7 review before applying",
  "Configuration modifiée ailleurs : recharge la cible avant d’appliquer": "Configuration changed elsewhere: reload the target before applying",
  "Dernier contrôle : autre arme ou gravure · cible acceptée à vérifier": "Last observation: another target \u00b7 accepted target unverified",
  "Gravure automatique désactivée · premier passage soumis à supervision": "Automatic engraving disabled · first execution requires supervision",
  "Gravure et verrouillage des huit cartes vérifiés le {time} · contrôle actuel à refaire": "Grid and locks verified at {time} \u00b7 historical evidence, current equipment unconfirmed",
  "Gravure à reprendre : configuration demandée non vérifiée": "Engraving recovery required \u00b7 requested setup unverified",
  "Réparation d’une autre configuration en attente · cette cible reste à vérifier": "Recovery pending for another configuration · this target remains unverified",
  "Changement automatique de Soul Weapon désactivé": "Automatic Soul Weapon changes disabled",
  "Tentative enregistrée le {time} · arme et gravure à vérifier": "Attempt recorded at {time} \u00b7 target unverified",
  "Huit cartes revérifiées verrouillées le {time} · gravure demandée non vérifiée": "Locks rechecked at {time} \u00b7 complete grid unverified",

  'Préréglage de combat': 'Battle settings preset',
  'Non demandé': 'Not requested',
  'Enregistré · pas encore appliqué en jeu (écran à capturer)': 'Saved · not applied in game yet (screen to capture)',
  'Soul Weapon': 'Soul Weapon',
  'Gravure': 'Engraving',
  'Grille': 'Grid',
  'Attention': 'Warning',
  'Grille à vérifier en jeu avant la pose': 'Grid to check in game before placing',
  'gateway injoignable': 'gateway unreachable',
  "Sans Soul Weapon demandée": "No Soul Weapon requested",
  "Cible acceptée indisponible": "Accepted target unavailable",
  "Configuration du serveur indisponible": "Server configuration unavailable",
  "Choisir un stage valide": "Choose a valid stage",
  "Choisir un préréglage de combat": "Choose a battle preset",
  "Choisir une gravure valide pour cette arme": "Choose a valid engraving for this weapon",
  "Enregistrement de la cible…": "Submitting target\u2026",
  "Application non confirmée": "Application unconfirmed",
  "Cible acceptée · équipement en jeu à vérifier": "Target accepted \u00b7 in-game equipment awaiting verification",
  "Enregistrement automatique en attente": "Automatic save pending",
  "Réessayer l’enregistrement": "Retry saving",
  "Données de gravure indisponibles": "Engraving data unavailable",
  "Compatibilité non vérifiée": "Compatibility unverified",
  "Pièces nécessaires": "Required pieces",
  "Placement automatique": "Automatic placement",
  "Disponibilité à vérifier en jeu": "Availability to check in game",
  "Même disposition que {variant}": "Same layout as {variant}",
  "Structure prise en charge · inventaire et équipement non vérifiés": "Structure supported · inventory and equipment unverified",
  "Exécution non prise en charge": "Execution unsupported",
  "Cible acceptée · exécution bloquée": "Target accepted · execution blocked",

};

export default function loadoutFeature(api, { onApplied = () => {}, execution = () => null, onExecute = null } = {}) {
  api.addTranslations(ENGLISH);
  const data = { list: null, weapons: {}, asking: new Set(), failed: new Set(), saved: null, disposed: false, writes: 0, readAfterWrite: false, farming: null, rateHistory: null };
  const edits = Object.fromEntries(FARMING_MODES.map((mode) => [mode, {}]));
  const state = Object.fromEntries(FARMING_MODES.map((mode) => [mode,
    { busy: false, dirty: false, queued: false, error: null, uncertain: false, submitted: null }]));
  const keyOf = (mode, field) => field === "Stage"
    ? ({ mpw18: 'stage18', mpw4: 'stage4', soul: 'stageSoul' }[mode]) : `${mode}${field}`;
  const loadList = async () => {
    const answer = await withDeadline(api.get('/engravings')).catch(() => null);
    if (data.disposed) return;
    data.list = answer;
    api.refresh();
    for (const mode of FARMING_MODES) scheduleSave(mode);
  };
  const pendingDraft = () => Object.values(state).some((part) =>
    part.busy || part.dirty || part.queued || part.conflict || part.uncertain);
  const loadSaved = async ({ passive = false } = {}) => {
    if (passive && pendingDraft()) return false;
    if (Object.values(state).some((part) => part.busy)) { data.readAfterWrite = true; return; }
    const writes = data.writes;
    const answer = await withDeadline(api.get('/loadout')).catch(() => null);
    if (data.disposed || writes !== data.writes || passive && pendingDraft()) return;
    if (answer?.loadouts) {
      data.saved = answer.loadouts;
      for (const mode of FARMING_MODES) if (state[mode].uncertain) {
        state[mode].uncertain = false;
        state[mode].error = same(answer.loadouts[mode], state[mode].submitted)
          ? null : 'Cible différente sur le serveur · vérifier avant d’appliquer';
      }
    }
    api.refresh();
    for (const mode of FARMING_MODES) scheduleSave(mode);
    return Boolean(answer?.loadouts);
  };
  const loadRates = async () => {
    const answer = await withDeadline(api.get('/rate-history')).catch(() => null);
    if (data.disposed) return;
    data.rateHistory = answer;
    api.refresh();
  };
  loadList();
  loadSaved();
  loadRates();
  const loadFarming = async () => {
    const answer = await withDeadline(api.get('/farming')).catch(() => null);
    if (data.disposed) return;
    if (answer) data.farming = answer;
    api.refresh();
  };
  loadFarming();
  const farmingTimer = globalThis.window?.setInterval?.(() => { loadSaved({ passive: true }); loadFarming(); loadRates(); }, 10000);


  // Only an explicit edit in this session is a draft. Old viewer preferences
  // cannot override a currently accepted target from another browser or API.
  // Preferences remain a loading fallback until the accepted target arrives.
  const touched = (mode, field) => api.setting(keyOf(mode, field)) != null;
  const fromServer = (mode, field) => {
    const part = data.saved?.[mode];
    if (field === 'Stage') return part?.stage == null ? '' : String(part.stage);
    if (field === 'Preset') return part?.preset ?? '';
    if (field === 'Bond') return part?.bond == null ? '' : String(part.bond);
    if (field === 'Weapon') return part?.soul_weapon ? String(part.soul_weapon.id) : '';
    // The saved variant only goes with the saved weapon.
    return part?.soul_weapon && value(mode, 'Weapon') === String(part.soul_weapon.id) ? part.soul_weapon.variant : '';
  };
  const value = (mode, field) => edits[mode][field] ?? (data.saved?.[mode] ? fromServer(mode, field)
    : touched(mode, field) ? api.setting(keyOf(mode, field)) : '');
  // A choice shows its first entry while untouched: the server's value goes first.
  const firstSaved = (mode, field, choices) => {
    const saved = touched(mode, field) ? '' : fromServer(mode, field);
    const index = saved ? choices.findIndex((choice) => choice.value === saved) : -1;
    return index > 0 ? [choices[index], ...choices.slice(0, index), ...choices.slice(index + 1)] : choices;
  };

  // The chosen weapon's pattern and variants, asked once.
  const weapon = (mode) => {
    const id = Number(value(mode, 'Weapon')) || null;
    if (!id) return null;
    if (!(id in data.weapons) && !data.asking.has(id) && !data.failed.has(id)) {
      data.asking.add(id);
      withDeadline(api.get(`/engraving?id=${id}`)).catch(() => null).then((answer) => {
        if (data.disposed) return;
        if (answer) data.weapons[id] = answer;
        data.asking.delete(id);
        if (!answer) data.failed.add(id);
        api.refresh();
        for (const mode of FARMING_MODES) scheduleSave(mode);
      });
    }
    return data.weapons[id] ?? null;
  };
  const variant = (mode) => {
    const name = value(mode, 'Variant');
    return weapon(mode)?.variants.find((v) => v.name === name) ?? null;
  };

  const presetChoices = (mode) => firstSaved(mode, 'Preset', [
    { value: '', label: api.tr('— choisir —') }, ...PRESETS.map((p) => ({ value: p, label: p })),
  ]);
  const bondChoices = (mode) => firstSaved(mode, 'Bond', [
    { value: '', label: api.tr('Non demandé') }, ...BONDS.map((b) => ({ value: b, label: b })),
  ]);
  const weaponChoices = (mode) => firstSaved(mode, 'Weapon', [
    { value: '', label: api.tr('Sans Soul Weapon demandée') },
    ...(data.list?.weapons ?? []).filter((w) => w.grid).map((w) => ({
      value: String(w.id), label: `${DOTS[w.colour] ?? ''} ${w.stage} · ${w.name}`.trim(),
    })),
  ]);
  const variantChoices = (mode) => firstSaved(mode, 'Variant', [
    { value: '', label: api.tr('— choisir —') },
    ...(weapon(mode)?.variants ?? []).map((v) => ({
      value: v.name, label: v.name,
    })),
  ]);
  // The grid's rows: the pieces' colours, 'empty' for an empty cell,
  // null for a cell that is not part of the grid.
  const gridRows = (mode) => {
    const entry = weapon(mode);
    const chosen = variant(mode);
    if (!entry || !chosen) return [];
    const colour = {};
    chosen.pieces.forEach((piece, index) => {
      for (const [r, c] of piece.cells) colour[`${r},${c}`] = FILLS[piece.colour] ?? TURN[index % TURN.length];
    });
    const active = new Set(entry.cells.map(([r, c]) => `${r},${c}`));
    return Array.from({ length: entry.grid }, (_, row) => Array.from({ length: entry.grid }, (__, col) => {
      const key = `${row},${col}`;
      return colour[key] ?? (active.has(key) ? 'empty' : null);
    }));
  };
  // Only what must be done before placing (Content and Echo, whose
  // grids the wiki's players disagree on): the confidence of the data
  // stays in engravings.json and the README.
  const warned = (mode) => Boolean(variant(mode)) && weapon(mode)?.wiki_check === 'community-differs';
  const requirements = (mode) => {
    const chosen = variant(mode);
    const needed = chosen?.needed ?? (chosen?.pieces ?? []).reduce((out, piece) => {
      if (piece.shape) out[piece.shape] = (out[piece.shape] ?? 0) + 1;
      return out;
    }, {});
    const pieces = Object.entries(needed).sort(([a], [b]) => a.localeCompare(b))
      .map(([shape, count]) => `${count} × ${shape}`).join(' · ');
    return pieces || '—';
  };
  // Names, sheet colours and objective labels do not make two layouts different.
  const layoutKey = (entry) => {
    // API recipes contain cells for every piece. Missing/malformed data must
    // not crash the dialog or turn two unknown layouts into an equivalence.
    if (!Array.isArray(entry?.pieces) || !entry.pieces.length
        || entry.pieces.some((piece) => !Array.isArray(piece?.cells) || !piece.cells.length
          || piece.cells.some((cell) => !Array.isArray(cell) || cell.length !== 2
            || !cell.every(Number.isInteger)))) return null;
    return JSON.stringify(entry.pieces.map((piece) => JSON.stringify([piece.shape ?? null,
      [...piece.cells].map(([r, c]) => [r, c]).sort(([ar, ac], [br, bc]) => ar - br || ac - bc)])).sort());
  };
  const equivalentVariant = (mode) => {
    const chosen = variant(mode);
    const key = layoutKey(chosen);
    if (!key) return null;
    const previous = (weapon(mode)?.variants ?? []).slice(0, weapon(mode).variants.indexOf(chosen));
    return previous.find((candidate) => layoutKey(candidate) === key) ?? null;
  };
  const applicability = (mode) => variant(mode)?.automation ?? weapon(mode)?.automation;
  const applicabilityText = (mode) => {
    const support = applicability(mode);
    if (!support) return api.tr('Compatibilité non vérifiée');
    return support.supported ? api.tr('Structure prise en charge · inventaire et équipement non vérifiés')
      : api.tr(support.reason_t ?? 'Exécution non prise en charge');
  };
  const acceptedState = (mode) => {
    const support = data.saved?.[mode]?.automation;
    return support && !support.supported && data.saved?.[mode]?.soul_weapon
      ? `${api.tr('Cible acceptée · exécution bloquée')} : ${api.tr(support.reason_t ?? 'Exécution non prise en charge')}`
      : api.tr('Cible acceptée · équipement en jeu à vérifier');
  };

  const currentResult = (mode) => {
    const observed = execution();
    const result = observed?.setup_result;
    const accepted = data.saved?.[mode];
    const age = Date.now() / 1000 - Number(result?.at);
    if (observed?.mode !== mode || result?.mode !== mode
        || !accepted?.revision || result.revision !== accepted.revision
        || !Number.isFinite(age) || age < 0 || age > 120
        || !same(result.target, { stage: accepted.stage ?? null, preset: accepted.preset ?? null,
          soul_weapon: accepted.soul_weapon ?? null })) return null;
    return result;
  };

  const evidence = (mode) => {
    const part = data.saved?.[mode];
    const target = part?.soul_weapon;
    if (!target) return api.tr('Sans Soul Weapon demandée');
    const result = currentResult(mode);
    if (result?.result === 'failed' && result.message_t) return api.tr(result.message_t);
    const observed = execution();
    if (observed?.mode === mode && observed.setup_blocker_t) return api.tr(observed.setup_blocker_t);
    if (result?.result === 'done') return api.tr(part?.automation?.engraving_required === true
      ? 'Soul Weapon et gravure vérifiées · huit cartes verrouillées' : 'Configuration vérifiée');
    const soul = data.farming?.soul_weapon;
    if (!soul) return api.tr('Cible acceptée · équipement en jeu à vérifier');
    const gate = soul.switch === 'off' ? api.tr('Changement automatique de Soul Weapon désactivé')
      : soul.engraving === 'off' ? api.tr('Gravure automatique désactivée · premier passage soumis à supervision') : '';
    const recovery = soul.recovery;
    let proof;
    if (recovery?.required) proof = api.tr(recovery.weapon_id === target.id && recovery.variant === target.variant
      ? 'Gravure à reprendre : configuration demandée non vérifiée'
      : 'Réparation d’une autre configuration en attente · cette cible reste à vérifier');
    else if (recovery && recovery.weapon_id === target.id && recovery.variant === target.variant
        && Number.isFinite(recovery.at) && recovery.at > 0) {
      const time = observationTimestamp(recovery.at);
      if (recovery.verified && recovery.completion_verified && recovery.locks_verified
          && ['verified', 'recovered'].includes(recovery.phase)) {
        proof = api.tr('Gravure et verrouillage des huit cartes vérifiés le {time} · contrôle actuel à refaire', { time });
      } else if (recovery.locks_verified) {
        proof = api.tr('Huit cartes revérifiées verrouillées le {time} · gravure demandée non vérifiée', { time });
      } else {
        proof = api.tr('Tentative enregistrée le {time} · arme et gravure à vérifier', { time });
      }
    } else if (recovery?.weapon_id) proof = api.tr('Dernier contrôle : autre arme ou gravure · cible acceptée à vérifier');
    else if (soul.last) proof = api.tr('Dernière tentative : {weapon} · arme et gravure à vérifier',
      { weapon: soul.last.weapon ?? '—' });
    else proof = api.tr('Aucune preuve enregistrée pour cette cible');
    return gate ? `${gate} · ${proof}` : proof;
  };

  const target = (mode) => ({
    stage: Number(value(mode, 'Stage')) || null,
    preset: value(mode, 'Preset') || null,
    bond: Number(value(mode, 'Bond')) || null,
    soul_weapon: value(mode, 'Weapon') && variant(mode)
      ? { id: Number(value(mode, 'Weapon')), variant: variant(mode).name } : null,
  });
  const invalid = (mode) => {
    if (!data.saved || !data.list) return 'Configuration du serveur indisponible';
    const stage = Number(value(mode, 'Stage'));
    if (!Number.isInteger(stage) || stage < 1 || stage > 99999) return 'Choisir un stage valide';
    if (!PRESETS.includes(value(mode, 'Preset'))) return 'Choisir un préréglage de combat';
    if (data.failed.has(Number(value(mode, 'Weapon')))) return 'Données de gravure indisponibles';
    if (value(mode, 'Weapon') && !variant(mode)) return 'Choisir une gravure valide pour cette arme';
    return null;
  };
  const canonical = (part) => ({ stage: part?.stage ?? null, preset: part?.preset ?? null, bond: part?.bond ?? null,
    soul_weapon: part?.soul_weapon ? { id: part.soul_weapon.id, variant: part.soul_weapon.variant } : null });
  const same = (left, right) => JSON.stringify(canonical(left)) === JSON.stringify(canonical(right));
  const accepted = (mode) => {
    const part = data.saved?.[mode];
    if (!part) return api.tr('Cible acceptée indisponible');
    const weapon = part.soul_weapon;
    return `Stage ${part.stage ?? '—'} · ${part.preset ?? '—'} · ${weapon
      ? `${part.weapon ?? weapon.id} / ${weapon.variant}` : api.tr('Sans Soul Weapon demandée')}`;
  };
  const save = async (mode) => {
    if (data.disposed || state[mode].busy || state[mode].conflict || state[mode].uncertain || invalid(mode)) return;
    if (same(data.saved?.[mode], target(mode))) { state[mode].dirty = false; return; }
    state[mode].dirty = false;
    const submitted = target(mode);
    const revision = data.saved?.[mode]?.revision;
    data.writes += 1;
    state[mode].submitted = submitted;
    state[mode].busy = true; state[mode].error = null; state[mode].conflict = false; state[mode].uncertain = false; api.refresh();
    try {
      let timedOut = false;
      const result = await withDeadline(api.post('/loadout', { mode, ...submitted,
        ...(revision ? { if_revision: revision } : {}) }), { onLate: loadSaved })
        .catch((error) => { timedOut = error?.code === 'deadline'; return null; });
      if (data.disposed) return;
      const direct = result?.ok ? result.body?.loadouts : null;
      // A lost response does not prove that the write failed. Read back the
      // accepted target before reporting its outcome, without retrying a write.
      const confirmed = direct ?? (await withDeadline(api.get('/loadout')).catch(() => null))?.loadouts;
      if (data.disposed) return;
      if (confirmed?.[mode]) data.saved = { ...data.saved, [mode]: confirmed[mode] };
      if (result?.status === 409) {
        state[mode].conflict = true;
        state[mode].error = result.body?.error_t ?? 'Configuration modifiée ailleurs : recharge la cible avant d’appliquer';
      } else if (!confirmed?.[mode] || !same(confirmed[mode], submitted)) {
        state[mode].uncertain = timedOut || !confirmed?.[mode];
        state[mode].error = timedOut ? 'Délai dépassé · résultat non confirmé' : result?.body?.error_t ?? result?.body?.error
          ?? (result ? `HTTP ${result.status}` : 'gateway injoignable');
      } else {
        // Release only the acknowledged draft fields. Edits made while this
        // CAS was in flight keep their own values and subsequent queued save.
        const confirmedFields = { Stage: String(submitted.stage ?? ''), Preset: submitted.preset ?? '',
          Bond: submitted.bond == null ? '' : String(submitted.bond),
          Weapon: submitted.soul_weapon ? String(submitted.soul_weapon.id) : '',
          Variant: submitted.soul_weapon?.variant ?? '' };
        for (const field of FIELDS) if (edits[mode][field] === confirmedFields[field]) delete edits[mode][field];
        onApplied(mode);
        // Keep later edits; queue their latest complete target after this acknowledgement.
      }
    } catch { state[mode].error = 'gateway injoignable'; }
    finally {
      state[mode].busy = false;
      if (!data.disposed) {
        api.refresh();
        if (data.readAfterWrite) { data.readAfterWrite = false; loadSaved(); }
        scheduleSave(mode);
      }
    }
  };
  // Coalesce edits from one event turn and serialize a mode's writes. An
  // ambiguous result or conflict is reconciled before another target is sent.
  const scheduleSave = (mode) => {
    const part = state[mode];
    if (data.disposed || !part.dirty || part.busy || part.queued || part.conflict || part.uncertain) return;
    part.queued = true;
    Promise.resolve().then(() => {
      part.queued = false;
      if (!data.disposed && part.dirty) return save(mode);
    });
  };
  const retrySave = (mode) => {
    state[mode].error = null;
    state[mode].dirty = true;
    scheduleSave(mode);
  };
  const changed = (key, next) => {
    for (const mode of FARMING_MODES) {
      const field = FIELDS.find((name) => key === keyOf(mode, name));
      if (!field) continue;
      edits[mode][field] = next ?? api.setting(key) ?? '';
      if (field === 'Weapon') {
        edits[mode].Variant = '';
        api.adopt?.(`${mode}Variant`, '');
      }
      state[mode].error = null;
      state[mode].conflict = false;
      state[mode].dirty = true;
      api.refresh();
      scheduleSave(mode);
    }
  };
  const retry = () => {
    data.failed.clear();
    loadSaved(); loadList();
  };
  const reloadTarget = async (mode) => {
    if (await loadSaved()) {
      state[mode].conflict = false;
      state[mode].error = null;
      state[mode].dirty = true;
      api.refresh();
      scheduleSave(mode);
    }
  };
  const setupRequest = (mode) => {
    const request = execution()?.setup_request;
    return onExecute && !execution()?.hold && !state[mode].busy && !state[mode].executing && !invalid(mode)
      && same(data.saved?.[mode], target(mode)) && request?.mode === mode
      && Boolean(data.saved?.[mode]?.revision)
      && request.if_revision === data.saved?.[mode]?.revision ? request : null;
  };
  const execute = async (mode) => {
    const request = setupRequest(mode);
    if (!request) return;
    state[mode].executing = true; api.refresh();
    try { await onExecute(request); }
    finally { state[mode].executing = false; api.refresh(); }
  };

  const historyItems = (mode) => {
    const accepted = data.saved?.[mode];
    const wanted = FARMING_MODES.includes(mode) ? target(mode) : null;
    const current = data.rateHistory?.configs?.[mode];
    // Historical identity is the complete target plus mode, not the latest
    // acceptance revision. Returning A → B → A must recover A's measurements.
    const historical = Object.values(data.rateHistory?.history ?? {})
      .filter((record) => record.mode === mode && same(record.target, wanted))
      .sort((a, b) => Math.max(0, ...(b.fields ?? []).map((row) => row.measured_at ?? 0))
        - Math.max(0, ...(a.fields ?? []).map((row) => row.measured_at ?? 0)))[0];
    const currentMatches = current?.target ? same(current.target, wanted)
      : accepted?.revision && current?.revision === accepted.revision && same(accepted, wanted);
    const recorded = historical ?? (currentMatches ? current : null);
    const fields = FARMING_MODES.includes(mode) ? recorded?.fields ?? [] : [];
    const gear = fields.find((row) => ['weapon_l3', 'accessory_l3', 'gear_l3'].includes(row.field));
    const gearField = gear?.field ?? 'gear_l3';
    const labels = { gold: 'Gold/h', cubes: 'Cubes/h', weapon_l3: 'Armes L3/h',
      accessory_l3: 'Accessoires L3/h', gear_l3: 'Équipement L3/h',
      soul_green: 'Âmes vertes/h', soul_blue: 'Âmes bleues/h', soul_red: 'Âmes rouges/h' };
    return ['gold', 'cubes', gearField, 'soul_green', 'soul_blue', 'soul_red'].map((field) => {
      const row = fields.find((entry) => entry.field === field);
      const goldNormalized = field !== 'gold'
        || row?.normalization === 'gold_scroll_half_v1' && typeof row?.scroll_active === 'boolean';
      const measured = row?.source === 'observed_window' && goldNormalized && Number.isFinite(row.rate_per_hour)
        && row.rate_per_hour >= 0 && Number.isFinite(row.measured_at) && row.measured_at > 0;
      const previouslyMeasured = row?.source === 'observed_window'
        && Number.isFinite(row.measured_at) && row.measured_at > 0;
      const detail = measured ? `${observationTimestamp(row.measured_at)} · ${field === 'gold'
        ? row.scroll_active ? api.tr('Avec parchemin doré · taux divisé par 2')
          : api.tr('Sans parchemin doré') : api.tr('Taux observé')}`
        : previouslyMeasured && field === 'gold'
          ? api.tr('Ancienne mesure sans état du parchemin · à remesurer') : '...';
      return { key: field, label: labels[field],
        icon: RESOURCE_ICONS[field] ?? EQUIPMENT_L3_ICONS[field === 'accessory_l3' ? 'accessory' : 'weapon'],
        value: measured ? shortNumber(row.rate_per_hour) : '...',
        detail,
        measuredAt: previouslyMeasured ? row.measured_at : null,
      };
    });
  };

  const historyBriefOptions = (mode) => FARMING_MODES.includes(mode)
      ? [{ type: 'status', label: 'Derniers taux mesurés',
          value: () => api.tr('Historique de cette configuration'), historyMode: mode },
        ...['Gold/h', 'Cubes/h', 'Équipement L3/h', 'Âmes vertes/h', 'Âmes bleues/h', 'Âmes rouges/h']
        .map((label, index) => ({ type: 'status', label, compact: true,
          historyMode: mode,
          icon: () => historyItems(mode)[index].icon,
          value: () => { const row = historyItems(mode)[index];
            return row.value; },
          timestamp: () => { const row = historyItems(mode)[index];
            return row.measuredAt ? observationTimestamp(row.measuredAt) : ''; },
          title: () => historyItems(mode)[index].detail,
        }))] : [];

  return {
    historyItems,
    rateOptions: historyBriefOptions,
    historyBriefOptions,
    // The options of a mode's dialog, in page_mode.js.
    options: (mode, stageChoices = () => [], { configurationOnly = false } = {}) => [
      { type: 'choice', key: keyOf(mode, 'Stage'), label: { mpw18: 'Stage Gear Farming', mpw4: 'Stage Gold Farming', soul: 'Stage Soul Farming' }[mode],
        value: () => String(value(mode, 'Stage')), choices: stageChoices },
      {
        type: 'choice', key: `${mode}Preset`, label: 'Préréglage de combat', value: () => value(mode, 'Preset'), choices: () => presetChoices(mode),
      },
      { type: 'choice', key: `${mode}Bond`, label: 'Bond of Friendship', value: () => value(mode, 'Bond'), choices: () => bondChoices(mode) },
      { type: 'status', label: 'Bond of Friendship', visible: () => Boolean(value(mode, 'Bond')),
        value: () => api.tr('Enregistré · pas encore appliqué en jeu (écran à capturer)') },
      { type: 'choice', key: `${mode}Weapon`, label: 'Soul Weapon', value: () => value(mode, 'Weapon'), choices: () => weaponChoices(mode) },
      {
        type: 'choice', key: `${mode}Variant`, label: 'Gravure',
        value: () => value(mode, 'Variant'), visible: () => Boolean(value(mode, 'Weapon')), choices: () => variantChoices(mode),
      },
      { type: 'grid', label: 'Grille', visible: () => Boolean(variant(mode)), rows: () => gridRows(mode) },
      { type: 'status', label: 'Pièces nécessaires', visible: () => Boolean(variant(mode)), value: () => requirements(mode) },
      { type: 'status', label: 'Placement automatique',
        visible: () => Boolean(variant(mode)) && applicability(mode)?.supported !== true, value: () => applicabilityText(mode) },
      { type: 'status', label: 'Attention', visible: () => Boolean(equivalentVariant(mode)),
        value: () => api.tr('Même disposition que {variant}', { variant: equivalentVariant(mode)?.name ?? '' }) },
      {
        type: 'status', label: 'Attention', visible: () => warned(mode),
        value: () => api.tr('Grille à vérifier en jeu avant la pose'),
      },
      { type: 'status', label: 'Cible',
        visible: () => Boolean(state[mode].busy || state[mode].error || state[mode].conflict || state[mode].uncertain
          || !same(data.saved?.[mode], target(mode))),
        value: () => `${api.tr('Acceptée')} : ${accepted(mode)}` },
      { type: 'status', label: configurationOnly ? 'Enregistrement' : 'État', value: () => {
        if (state[mode].busy) return api.tr('Enregistrement de la cible…');
        if (state[mode].executing) return api.tr('Application demandée…');
        if (state[mode].error) return `${api.tr('Application non confirmée')} : ${api.tr(state[mode].error)}`;
        const problem = invalid(mode);
        if (problem) return api.tr(problem);
        if (!same(data.saved?.[mode], target(mode))) {
          const support = applicability(mode);
          return `${api.tr('Enregistrement automatique en attente')}${support && !support.supported ? ` · ${applicabilityText(mode)}` : ''}`;
        }
        if (configurationOnly) return api.tr('Cible enregistrée');
        if (data.saved?.[mode]?.automation?.supported === false && data.saved?.[mode]?.soul_weapon) return acceptedState(mode);
        return evidence(mode);
      }, button: () => !data.saved || !data.list || data.failed.size ? { label: 'Réessayer', run: retry }
        : state[mode].conflict ? { label: 'Recharger et réessayer', run: () => reloadTarget(mode) }
          : state[mode].uncertain ? { label: 'Vérifier', run: loadSaved }
            : state[mode].error ? { label: 'Réessayer l’enregistrement', run: () => retrySave(mode) }
              : !configurationOnly && setupRequest(mode) ? { label: 'Réessayer cette configuration', run: () => execute(mode) } : null },
    ],
    stage: (mode) => data.saved?.[mode]?.stage ?? null,
    onSetting: changed,
    dispose: () => { data.disposed = true; globalThis.window?.clearInterval?.(farmingTimer); },
  };
}
