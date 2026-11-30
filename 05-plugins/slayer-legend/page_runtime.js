// Runtime inspection only. Requests never capture pixels or trigger gameplay.
import { observationTimestamp } from './page_freshness.js';
const PRIMARY = [
  ['overlay', 'Overlay', 'Overlay'], ['navigation', 'Navigation', 'Navigation'],
  ['mode_selector', 'Sélecteur de mode', 'Mode selector'],
  ['mode_battle_settings', 'Mode et paramètres de combat', 'Mode and battle settings'],
  ['progression', 'Progression', 'Progression'], ['resources', 'Ressources', 'Resources'],
];
const TECHNICAL = [
  ['capture', 'Capture serveur', 'Server capture'], ['screen', 'Détection écran', 'Screen detection'],
  ['readers', 'Lecteurs', 'Readers'], ['rates', 'Débits horaires', 'Hourly rates'],
  ['watchdog', 'Surveillance', 'Watchdog'], ['launch', 'Lancement', 'Launch'],
  ['mine', 'Mine', 'Mine'], ['engraving', 'Gravure', 'Engraving'],
];
const MODULES = [...PRIMARY, ...TECHNICAL];
const MODES = {soul: 'Soul Farming', mpw18: 'Gear Farming', mpw4: 'Gold Farming',
  free: 'Jeu libre', agent: 'Agent mode', mine: 'Mine fermée', minigame: 'Mini-jeu'};
const STATES = {
  active: 'Actif', healthy: 'Observé', waiting: 'En attente', idle: 'Au repos', unknown: 'Non vérifié',
  error: 'Erreur', failed: 'Échec', blocked: 'Bloqué', selected: 'Mode sélectionné',
  rendered: 'Affiché', hidden: 'Masqué', observing: 'Observation', observed: 'Observé',
  running: 'En cours', queued: 'En file', pending: 'À vérifier', off: 'Désactivé',
  read: 'Lu', unread: 'Non lu', tracking: 'Mesure en cours', done: 'Terminé',
  checked: 'Vérifié', stale: 'Périmé', due: 'À actualiser', skipped: 'Ignoré',
  farming: 'Farming', free: 'Jeu libre', held: 'En pause', cancelled: 'Annulé',
  pending_supervision: 'Circuit non vérifié', deferred: 'Différé', interrupted: 'Interrompu',
  partial: 'Incomplet', verifying: 'Vérification en cours', launching: 'Lancement en cours',
  starting: 'Démarrage', stopping: 'Arrêt en cours', stopped: 'Arrêté', relaunching: 'Relance en cours',
};
const DESTINATIONS = {battle: 'Combat', soul_weapon: 'Soul Weapon', select_region: 'Select Region', stage_select: 'Select Region',
  battle_settings: 'Paramètres de combat', equipment_weapon: 'Armes',
  equipment_accessories: 'Accessoires', weapon_detail: 'Détail de l’arme', engraving: 'Gravure'};
const HEALTH_REASONS = {capture_empty: 'Capture vide', capture_error: 'Erreur de capture',
  probe_error: 'Sonde processus en erreur', publish_error: 'Publication en erreur',
  process_probe_error: 'Sonde processus en erreur', focus_probe_error: 'Sonde premier plan en erreur',
  capture: 'Capture', process_probe: 'Sonde processus', focus_probe: 'Sonde premier plan'};
const duration = seconds => seconds < 60 ? `${Math.floor(seconds)} s` : `${Math.floor(seconds / 60)} min`;

const DETAILS = {
  'overlay rendering': 'Rendu overlay', 'visible values': 'Valeurs affichées', 'mode annotation': 'Annotation du mode',
  'recognized origin': 'Écran de départ', 'actual destination': 'Destination', 'known route': 'Parcours connu',
  'guarded execution': 'Exécution contrôlée', 'selected mode': 'Mode sélectionné', timer: 'Minuteur',
  'pending mode change': 'Changement de mode en attente', stage: 'Stage', 'battle preset': 'Preset de combat',
  'soul weapon': 'Soul Weapon', engraving: 'Gravure', parking: 'Stationnement',
  'last checked values': 'Derniers relevés', 'stale or unread values': 'Valeurs anciennes ou non lues',
  'refresh scheduling': 'Planification des relevés', 'resource coverage': 'Couverture des ressources',
  'last completed visit': 'Dernier circuit terminé', 'foreground process': 'Jeu au premier plan',
  'capture age': 'Âge de capture', 'screen identity': 'Écran identifié', overlays: 'Panneaux',
  'recognition age': 'Âge de détection', 'queued readers': 'Lecteurs en file',
  'last reader outcomes': 'Derniers résultats de lecture', 'comparable readings': 'Relevés comparables',
  blockers: 'Blocages', 'repair intention': 'Réparation prévue', 'launch result': 'Résultat du lancement',
  'mine entry': 'Entrée dans la mine', floor: 'Étage', 'pending recovery': 'Récupération en attente',
  'last weapon result': 'Dernier résultat de l’arme',
  goldOverlay: 'Affichage Gold', stonesOverlay: 'Affichage des ressources', navigationDebug: 'Zones de navigation',
  screenIdentification: 'Identification écran', navigationFeedback: 'Outils signalement', mode: 'Mode',
  defaultMode: 'Mode par défaut', 'mode timer': 'Minuteur du mode', 'mode loadout': 'Configuration du mode',
  'setup retry': 'Réessayer la configuration', 'progression display': 'Affichage progression',
  'visible readings refresh': 'Actualiser les relevés visibles', 'resource display': 'Affichage ressources',
  'resource refresh circuit': 'Circuit des ressources',
  'no browser render report': 'Aucun relevé du navigateur',
  'browser selector rendering unverified': 'Sélecteur non vérifié dans le navigateur',
  'browser render report; game values verified separately': 'Rendu navigateur observé',
  'status unavailable': 'Statut indisponible', 'route unknown': 'Route inconnue',
  'rendering and displayed values unverified': 'Rendu et valeurs non vérifiés',
  'foreground capture': 'Capture active', 'game not confirmed in foreground': 'Jeu non confirmé au premier plan',
  'scheduled circuit': 'Circuit planifié', 'resource visit active': 'Collecte en cours',
  'first supervised circuit unverified': 'Circuit non vérifié',
  'rates require comparable completed readings': 'En attente de mesures comparables',
};

export default function runtime(api, {clientSources = {}} = {}) {
  const client = globalThis.crypto?.randomUUID?.() ?? `view-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  api.addTranslations(Object.fromEntries([
    ['État des modules', 'Module runtime status'], ['Statut indisponible', 'Status unavailable'],
    ['Date inconnue', 'Timestamp unknown'], ['Périmé', 'Stale'], ['Route inconnue', 'Route unknown'],
    ['Modules techniques', 'Technical modules'], ['Contrôles', 'Checks'], ['Interactions', 'Interactions'],
    ['Actualisation nécessaire', 'Refresh needed'], ['Manquant', 'Missing'],
    ['Actualiser les relevés visibles', 'Refresh visible readings'], ['Actualisation en cours', 'Refreshing'],
    ['Planifier une collecte', 'Schedule collection'], ['Actualiser', 'Refresh'],
    ['Commandes existantes', 'Existing controls'], ['À actualiser', 'Due'], ['Au repos', 'Idle'],
    ['Actif', 'Active'], ['En attente', 'Waiting'], ['Non vérifié', 'Unverified'],
    ['Erreur', 'Error'], ['Échec', 'Failed'], ['Bloqué', 'Blocked'], ['Mode sélectionné', 'Mode selected'],
    ['Affiché', 'Rendered'], ['Masqué', 'Hidden'], ['Observation', 'Observing'], ['Observé', 'Observed'],
    ['En cours', 'Running'], ['En file', 'Queued'], ['À vérifier', 'Pending'], ['Désactivé', 'Off'],
    ['Lu', 'Read'], ['Non lu', 'Unread'], ['Mesure en cours', 'Tracking'], ['Terminé', 'Done'],
    ['Vérifié', 'Checked'], ['Ignoré', 'Skipped'], ['En pause', 'Paused'], ['Annulé', 'Cancelled'],
    ['Combat', 'Battle'], ['Paramètres de combat', 'Battle settings'], ['Armes', 'Weapons'],
    ['Circuit non vérifié', 'Circuit not verified'], ['Différé', 'Deferred'], ['Interrompu', 'Interrupted'],
    ['Incomplet', 'Incomplete'], ['Vérification en cours', 'Checking'], ['Lancement en cours', 'Launching'],
    ['Démarrage', 'Starting'], ['Arrêt en cours', 'Stopping'], ['Arrêté', 'Stopped'], ['Relance en cours', 'Relaunching'],
    ['Accessoires', 'Accessories'], ['Détail de l’arme', 'Weapon details'],
    ['Sans image depuis', 'No image for'], ['Dernière capture', 'Last capture'],
    ['Tentatives', 'Attempts'], ['Réussites', 'Successes'], ['Échecs consécutifs', 'Consecutive failures'],
    ['Historique observation', 'Observation history'], ['En attente depuis', 'In flight for'],
    ['Sonde du processus', 'Process probe'], ['Présent', 'Running'], ['Absent', 'Absent'],
    ...Object.entries(HEALTH_REASONS).map(([key, fr]) => [fr, key.replaceAll('_', ' ')]),
    ['{count} en cours', '{count} running'], ['{count} en file', '{count} queued'],
    ['{count} à actualiser', '{count} due'], ['{count} manquants', '{count} missing'],
    ...Object.entries(DETAILS).map(([en, fr]) => [fr, en]),
    ...MODULES.map(([, fr, en]) => [fr, en]),
  ]));
  let answer = null, requested = 0, busy = false, failed = false, disposed = false;
  function poll() {
    if (disposed || busy || Date.now() - requested < 2000) return;
    busy = true;
    requested = Date.now();
    for (const [module, getter] of Object.entries(clientSources)) {
      if (typeof getter !== 'function' || typeof api.post !== 'function') continue;
      try {
        const report = getter();
        if (report?.at != null) api.post('/runtime/client', {module, state: report.state, at: report.at, client}).catch(() => {});
      } catch { /* Missing browser evidence remains unknown. */ }
    }
    api.get(`/runtime?client=${encodeURIComponent(client)}`).then((data) => {
      if (!data || !Array.isArray(data.modules)) throw new Error('runtime unavailable');
      answer = data; failed = false;
    }).catch(() => { failed = true; }).finally(() => {
      busy = false;
      if (!disposed) api.refresh();
    });
  }
  const text = (value) => value ? api.tr(value) : '';
  const detail = (value) => api.tr(DETAILS[value] || value);
  const rowFor = (id) => answer?.modules.find((item) => item.id === id);
  const stateText = (code) => api.tr(STATES[code] || 'Non vérifié');
  let refreshing = null, refreshFailed = false;
  const requests = {progression: ['/progression/refresh', 'Actualiser les relevés visibles'],
    resources: ['/resource-refresh/request', 'Planifier une collecte']};
  function summary(id) {
    poll();
    if (failed) return api.tr('Statut indisponible');
    const row = rowFor(id);
    if (!row) return '...';
    if (refreshing === id) return api.tr('Actualisation en cours');
    const parts = [text(row.status_t) || stateText(row.state || row.result || (row.active ? 'active' : 'waiting'))];
    if (id === 'mode_selector' && row.mode) parts.push(api.tr(MODES[row.mode] || row.mode));
    if (row.destination) parts.push(`→ ${api.tr(DESTINATIONS[row.destination] || row.destination)}`);
    if (id === 'navigation' && row.state !== 'idle' && !row.route_known) parts.push(api.tr('Route inconnue'));
    if (row.completed != null && row.total != null) parts.push(`${row.completed}/${row.total}`);
    const due = row.due_count ?? (Array.isArray(row.due) ? row.due.length : null);
    if (due) parts.push(api.tr('{count} à actualiser', {count: due}));
    const missing = Array.isArray(row.missing) ? row.missing.length : 0;
    if (missing) parts.push(api.tr('{count} manquants', {count: missing}));
    if (row.refresh_needed && !due && !missing) parts.push(api.tr('Actualisation nécessaire'));
    if (id === 'readers' && row.readers) {
      parts.push(api.tr('{count} en cours', {count: row.readers.filter(item => item.state === 'running').length}));
      parts.push(api.tr('{count} en file', {count: row.readers.filter(item => item.state === 'queued').length}));
    }
    if (id === 'screen' && row.activity) parts.push(detail(row.activity));
    if (row.stale) parts.push(api.tr('Périmé'));
    if (row.reason_t && (id === 'progression' || ['error', 'blocked', 'unknown'].includes(row.state))) parts.push(text(row.reason_t));
    if (id === 'progression' && refreshFailed) parts.push(api.tr('Statut indisponible'));
    return [...new Set(parts.filter(Boolean))].join(' · ');
  }
  function value(id) {
    poll();
    if (failed) return api.tr('Statut indisponible');
    const row = rowFor(id);
    if (!row) return '...';
    if (refreshing === id) return api.tr('Actualisation en cours');
    const parts = [text(row.status_t) || stateText(row.state || row.result || (row.active ? 'active' : 'waiting'))];
    if (id === 'capture' && row.health?.blind_seconds >= 10)
      parts.push(`${api.tr('Sans image depuis')} ${duration(row.health.blind_seconds)}`);
    return parts.join(' · ');
  }
  function colour(id) {
    if (failed) return '#ff6b6b';
    const row = rowFor(id);
    if (!row) return '#8a919c';
    const state = row.state || row.result;
    if (state === 'idle') return '#fff';
    if (row.tone === 'error' || ['error', 'failed', 'blocked'].includes(state)) return '#ff6b6b';
    if (['done', 'checked', 'rendered', 'read', 'selected', 'observed'].includes(state)) return '#71d18a';
    if (refreshing === id || ['active', 'running', 'observing', 'tracking', 'farming', 'held',
      'verifying', 'launching', 'starting', 'relaunching'].includes(state)) return '#7dcfff';
    if (['waiting', 'queued', 'pending', 'due', 'stale', 'partial', 'deferred',
      'interrupted', 'pending_supervision', 'unread'].includes(state)) return '#f6ad55';
    return '#8a919c';
  }
  function title(id) {
    const row = rowFor(id);
    if (!row) return '';
    const parts = [summary(id), text(row.reason_t || row.message_t) || (row.reason ? detail(row.reason) : '')];
    if (row.activity) parts.push(detail(row.activity));
    if (row.health) {
      const health = row.health;
      if (health.reason && HEALTH_REASONS[health.reason]) parts.push(api.tr(HEALTH_REASONS[health.reason]));
      if (health.transport_code) parts.push(`gRPC: ${health.transport_code}`);
      if (health.last_success_at) parts.push(`${api.tr('Dernière capture')}: ${observationTimestamp(health.last_success_at, {seconds: true})}`);
      if (health.attempts != null) parts.push(`${api.tr('Tentatives')}: ${health.attempts} · ${api.tr('Réussites')}: ${health.successes ?? health.captures ?? 0} · ${api.tr('Échecs consécutifs')}: ${health.consecutive_failures ?? 0}`);
      if (health.in_flight) parts.push(`${api.tr(HEALTH_REASONS[health.in_flight.stage] || 'Capture')}: ${api.tr('En attente depuis')} ${duration(health.in_flight.age_seconds)}`);
      if (health.health_transitions?.length) parts.push(`${api.tr('Historique observation')}:\n${health.health_transitions.map(event =>
        `${observationTimestamp(event.at, {seconds: true})} · ${stateText(event.state)}${HEALTH_REASONS[event.reason] ? ` · ${api.tr(HEALTH_REASONS[event.reason])}` : ''}`).join('\n')}`);
    }
    if (row.observation) {
      const observation = row.observation;
      if (observation.blind_seconds >= 10) parts.push(`${api.tr('Sans image depuis')} ${duration(observation.blind_seconds)}`);
      if (observation.process_probe_at) parts.push(`${api.tr('Sonde du processus')}: ${observationTimestamp(observation.process_probe_at, {seconds: true})} · ${api.tr(observation.process_running === true ? 'Présent' : observation.process_running === false ? 'Absent' : 'Non vérifié')}`);
    }
    if (row.checks?.length) parts.push(`${api.tr('Contrôles')}: ${row.checks.map(detail).join(', ')}`);
    if (row.depends_on?.length) parts.push(`${api.tr('Interactions')}: ${row.depends_on.map(key =>
      api.tr(MODULES.find(([id]) => id === key)?.[1] || key)).join(', ')}`);
    if (row.controls?.length) parts.push(`${api.tr('Commandes existantes')}: ${row.controls.map(detail).join(', ')}`);
    return parts.filter(Boolean).join('\n');
  }
  function timestamp(id) {
    const at = rowFor(id)?.at;
    return observationTimestamp(at, {seconds: true});
  }
  async function refresh(id) {
    if (refreshing || rowFor(id)?.refreshable !== true) return;
    refreshing = id; refreshFailed = false; api.refresh();
    try {
      const result = await api.post(requests[id][0], {});
      refreshFailed = result?.ok === false;
    } catch { refreshFailed = true; }
    finally { refreshing = null; requested = 0; poll(); api.refresh(); }
  }
  function option([id, label]) {
    return {type: 'status', label, singleLine: true, color: () => colour(id), value: () => value(id),
      timestamp: () => timestamp(id), title: () => title(id)};
  }
  return {options: [
    {type: 'section', key: 'runtime', label: 'État des modules', folded: true},
    ...PRIMARY.map(option),
    {type: 'buttons', key: 'runtime-refresh', label: 'Actualiser',
      visible: () => Object.keys(requests).some(id => rowFor(id)?.refreshable === true),
      buttons: Object.keys(requests).map(id => ({label: requests[id][1],
        disabled: () => Boolean(refreshing) || rowFor(id)?.refreshable !== true,
        run: () => refresh(id)})),
    },
    {type: 'section', key: 'runtime-technical', label: 'Modules techniques', depth: 1, folded: true},
    ...TECHNICAL.map(option),
  ], dispose: () => { disposed = true; }};
}
