import { observationTimestamp } from './page_freshness.js';
// Hourly gains at the right edge, below the top bar. Gold and souls are
// measured by the gateway per second, then converted here. Legacy gateways
// fall back to two verified resource snapshots. Gold changes from blue to
// white while its measurement window fills.
import { drawText } from './gold_text.js';
import { GOLD_COUNTER_FONT } from './page_gold_counter_font.js';
import { freshnessColour, observeResponse, responseTime } from './page_freshness.js';
import { getScreen, screenObservationAge } from './page_screen_scan.js';
import { GOLD, SOULS, RATES } from './page_icons.js';
import { RESOURCE_ICONS } from './page_resources.js';
import { EQUIPMENT_L3_ICONS } from './page_equipment_icons.js';
import { shortNumber } from './page_numbers.js';

// Keep the measured rates against the right edge, below Scroll (its label
// ends around 17% of the screen). Each row keeps its own icon beside its value.
const RATE_TOP = 18.5;
const RATE_STEP = 1.65;
// Mean start of Gold's number on reviewed 720×1560 Battle captures. Its
// centred balance moves as its width changes; our Cube column stays fixed.
const CUBE_NUMBER_LEFT = 298 / 720;
const RATE_FIELDS = [
  ['gold', GOLD], ['cubes', RESOURCE_ICONS.cubes],
  ['soul_green', SOULS.green], ['soul_blue', SOULS.blue], ['soul_red', SOULS.red],
  ['weapon_l3', EQUIPMENT_L3_ICONS.weapon],
  ['accessory_l3', EQUIPMENT_L3_ICONS.accessory],
];
const RATE_NAMES = {
  weapon_l3: 'Arme L3', accessory_l3: 'Accessoire L3',
};
const RATE_LABELS = {
  gold: 'Gold/h', cubes: 'Cubes/h', soul_green: 'Âmes vertes/h',
  soul_blue: 'Âmes bleues/h', soul_red: 'Âmes rouges/h',
  weapon_l3: 'Armes L3/h', accessory_l3: 'Accessoires L3/h',
};

function resourceNumber(value) {
  const raw = typeof value === 'object' && value !== null ? (value.value ?? value.text) : value;
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null;
  const text = String(raw ?? '').replaceAll(',', '');
  return /^\d+(?:\.\d+)?$/.test(text) ? Number(text) : null;
}

// Snapshots are sparse: a rate exists only after two distinct scans of the
// same counter. Spending resets the window instead of producing a fake loss.
export function measureResourceRate(previous, row) {
  if (!row?.verified) return previous ? { ...previous, hourly: null, invalidated: true } : null;
  const seen = Number(row?.seen);
  const value = resourceNumber(row?.value);
  if (!Number.isFinite(seen) || !seen || value === null) return previous ?? null;
  if (!previous || previous.invalidated || seen - previous.seen > 300) return { seen, value, hourly: null };
  if (seen <= previous.seen) return previous;
  return { seen, value, hourly: value >= previous.value
    ? (value - previous.value) * 3600 / (seen - previous.seen) : null };
}

// /gold owns the measurement windows, including across page reloads. Older
// gateways may omit resource rates; only then use the two-snapshot fallback.
// A present null/stale rate is unknown, never an invented zero or old estimate.
export function hourlyRate(answer, field, fallback = null, now = responseTime(answer)) {
  let source;
  if (field === 'gold') source = answer;
  else if (field.startsWith('soul_')) source = answer?.souls?.[field.slice(5)];
  else if (Object.hasOwn(answer?.resources ?? {}, field)) source = answer.resources[field];
  else return Number.isFinite(fallback?.hourly) && fallback.hourly >= 0
    && !fallback.invalidated && now - fallback.seen >= 0 && now - fallback.seen <= 300 ? fallback.hourly : null;
  if (!source || (source.status && source.status !== 'measured')
      || !Number.isFinite(source.rate) || source.rate < 0 || !Number.isFinite(source.read)) return null;
  const window = Number.isFinite(source.window) && source.window > 0 ? source.window : 300;
  if (!Number.isFinite(now) || now - source.read < 0 || now - source.read > window + 10) return null;
  return source.rate * 3600;
}

// The total may keep estimating from a dated measured rate while its
// hourly row says unknown/stale. Stop extending after that model's window;
// retain the capped estimate until the next real counter reading syncs it.
export function estimatedCubes(cube, answer, fallback = null, now = responseTime(answer)) {
  const base = resourceNumber(cube?.value);
  if (base === null) return null;
  if (!Number.isFinite(now)) return base;
  const server = Object.hasOwn(answer?.resources ?? {}, 'cubes');
  const model = server ? answer.resources.cubes : fallback;
  const rate = server ? model?.rate : model?.hourly / 3600;
  if (!Number.isFinite(rate) || rate < 0 || model?.invalidated) return base;
  const horizon = Number.isFinite(model?.window) && model.window > 0 ? model.window : 300;
  const modelRead = Number.isFinite(model?.read) ? model.read : model?.seen;
  const remaining = Number.isFinite(modelRead) ? Math.max(0, modelRead + horizon - cube.seen) : 0;
  const elapsed = Math.min(Math.max(0, now - cube.seen), remaining);
  return Math.floor(base + rate * elapsed);
}

// The colours measured, each its game icon and rate: [{ icon, text }];
// [] for none.
export function soulsParts(souls) {
  return ['green', 'blue', 'red'].filter((colour) => typeof souls?.[colour]?.rate === 'number')
    .map((colour) => ({ icon: SOULS[colour], text: `${shortNumber(souls[colour].rate * 3600)}/h` }));
}

// overlay: functions giving the lines written top left; enabled(): the
// plugin is on (nothing is drawn while it is off).
// Confidence grows as the measuring window fills: light blue to white.
export function rateColour(answer) {
  const share = Math.max(0, Math.min(1, (answer?.span ?? 0) / (answer?.window ?? 300)));
  return `rgb(${Math.round(175 + 80 * share)}, ${Math.round(221 + 34 * share)}, 255)`;
}

// The base battle can remain recognisable behind a modal. Only the normal
// battle and its bottom panels leave the combat counters visible. A missing
// or expired classification hides them, regardless of old resource readings.
export function combatCountersVisible(scan, now = Date.now() / 1000) {
  const age = screenObservationAge(scan) ?? now - Number(scan?.at);
  if (scan?.screen !== 'battle' || !Number.isFinite(age) || age < 0 || age > 2) return false;
  if (typeof scan.plain !== 'boolean' || !Array.isArray(scan.overlays)) return false;
  const allowed = new Set(['panel', 'equipment_weapon', 'equipment_accessories', 'character_enhance', 'soul_weapon', 'better_weapon_toast']);
  return scan.overlays.every((name) => allowed.has(name))
    && (!scan.overlays.includes('soul_weapon') || scan.plain === false);
}

// Equipment gains follow the stage actually read, including free play.
// A selected farming mode or an old stage cannot identify the current drop.
export function equipmentRateVisible(answer, field, now = responseTime(answer)) {
  if (!['weapon_l3', 'accessory_l3'].includes(field)) return true;
  const age = now - answer?.farming_read;
  return Number.isFinite(answer?.farming_read) && age >= 0 && age <= 30
    && answer?.farming_drop === (field === 'weapon_l3' ? 'weapon' : 'accessory');
}

export default function goldFeature(api, { overlay, enabled = () => true, screenScan = null }) {
  api.addTranslations?.({
    'Parchemin doré actif · Gold/h divisé par 2': 'Gold Scroll active · Gold/h divided by 2',
    'Parchemin doré inactif · Gold/h de base': 'Gold Scroll inactive · base Gold/h',
    'État du parchemin illisible · Gold/h en attente': 'Scroll state unreadable · Gold/h paused',
    ' · avec parchemin doré ÷2': ' · with Gold Scroll ÷2',
    ' · sans parchemin doré': ' · without Gold Scroll',
    ' · état du parchemin inconnu': ' · Gold Scroll state unknown',
    'Mesure normalisée avec le parchemin doré actif (÷2)': 'Normalized with Gold Scroll active (÷2)',
    'Mesure normalisée sans parchemin doré': 'Normalized with no Gold Scroll',
  });
  const gold = { answer: null, at: 0, timer: null, font: null, cube: null, rates: {} };
  let scan = null;
  let screenPending = false;
  let disposed = false;
  const currentScan = () => screenScan ? screenScan() : scan;
  api.get('/gold-font').catch(() => null).then((font) => {
    if (disposed) return;
    gold.font = font;
    showGold();
  });
  // The lines, top left, under the active scrolls' icons and timers
  // (under the player's level, y 6–8.7 %), above the event banner (from
  // 14 %): two lines of 8-game-pixel glyphs are 20 of the 1040 game
  // pixels, so the lines take 9.2–11.1 %. Redo this if the banner moves.
  const label = document.createElement('canvas');
  label.style.cssText = 'position:absolute;image-rendering:pixelated;left:3%;top:9.2%';
  // Gold moves from 21% on Battle to 15.5% with a bottom panel. Cubes stay
  // between those positions, above or below Gold in turn.
  const cubeRow = document.createElement('div');
  cubeRow.style.cssText = 'position:absolute;left:36.1%;top:18.25%;transform:translateY(-50%);display:flex;align-items:center;gap:2px;pointer-events:none';
  const cubeIcon = document.createElement('img');
  cubeIcon.src = RESOURCE_ICONS.cubes ?? '';
  cubeIcon.alt = '';
  cubeIcon.style.imageRendering = 'pixelated';
  const cubeValue = document.createElement('canvas');
  cubeValue.style.imageRendering = 'pixelated';
  cubeValue.style.position = 'absolute';
  cubeValue.style.top = '50%';
  cubeValue.style.transform = 'translateY(-50%)';
  cubeRow.append(cubeIcon, cubeValue);
  let cubeDrawn = '';
  const showCube = () => {
    const cube = gold.cube;
    if (!cube?.seen || cube.value == null || !enabled() || !combatCountersVisible(currentScan())) {
      cubeRow.remove();
      cubeDrawn = '';
      return;
    }
    const age = Math.max(0, responseTime(gold.answer) - cube.seen);
    const estimated = estimatedCubes(cube, gold.answer, gold.rates.cubes);
    const value = estimated !== null ? estimated.toLocaleString('en-US') :
      String(cube.value?.text ?? cube.value);
    const colour = freshnessColour(age);
    cubeRow.style.opacity = String(gold.answer?.shade ?? 1);
    // Full-digit Gold has its own compact shapes, including its comma;
    // scaling the abbreviated 13-row font loses these strokes/proportions.
    const cell = api.layer.offsetHeight / 1560;
    // Position the ink independently of the icon and outline padding.
    // Never follow the game's changing centred Gold balance bounds.
    cubeValue.style.left = `${(CUBE_NUMBER_LEFT - .361) * api.layer.offsetWidth - 2 * cell}px`;
    cubeValue.title = value;
    const key = `${value}@${colour}@${cell}`;
    if (key === cubeDrawn) return;
    if (!cubeRow.isConnected) api.layer.append(cubeRow);
    drawText(cubeValue, GOLD_COUNTER_FONT, [{ text: value, colour }], cell, { outline: 2 });
    const size = api.layer.offsetHeight / 1040 * 18;
    cubeIcon.style.width = `${size}px`;
    cubeIcon.style.height = `${size}px`;
    cubeDrawn = key;
  };
  const rateRows = RATE_FIELDS.map(([field, src], index) => {
    const row = document.createElement('div');
    row.style.cssText = `position:absolute;right:1%;top:${RATE_TOP + Math.min(index, 5) * RATE_STEP}%;display:flex;align-items:center;gap:2px;pointer-events:none`;
    const icon = document.createElement('img');
    icon.src = src;
    icon.alt = RATE_NAMES[field] ?? field;
    icon.title = RATE_NAMES[field] ?? field;
    icon.style.imageRendering = 'pixelated';
    icon.style.flexShrink = '0';
    const value = document.createElement('canvas');
    value.style.imageRendering = 'pixelated';
    value.style.flexShrink = '0';
    row.append(icon, value);
    return { row, icon, value, field };
  });
  let drawn = '';
  let ratesDrawn = '';
  const showRates = (cell) => {
    if (!cell || !enabled() || !combatCountersVisible(currentScan())) {
      rateRows.forEach(({ row }) => row.remove());
      ratesDrawn = '';
      return;
    }
    const entries = RATE_FIELDS.map(([field]) => {
      if (api.setting(field === 'gold' ? 'goldOverlay' : 'stonesOverlay') === 'off'
          || !equipmentRateVisible(gold.answer, field)) return '';
      const hourly = hourlyRate(gold.answer, field, gold.rates[field]);
      return hourly !== null ? `${shortNumber(hourly)}/h` : '.../h';
    });
    const colour = rateColour(gold.answer);
    const goldHint = gold.answer?.scroll_active === true
      ? api.tr('Mesure normalisée avec le parchemin doré actif (÷2)')
      : gold.answer?.scroll_active === false ? api.tr('Mesure normalisée sans parchemin doré')
        : api.tr('État du parchemin illisible · Gold/h en attente');
    rateRows.forEach(({ row, field }) => {
      row.style.opacity = String(gold.answer?.shade ?? 1);
      row.title = field === 'gold' ? goldHint : '';
    });
    const key = `${entries.join('|')}@${cell}@${colour}`;
    if (key !== ratesDrawn) {
      rateRows.forEach(({ row, icon, value }, index) => {
        if (!entries[index]) { row.remove(); return; }
        if (!row.isConnected) api.layer.append(row);
        value.title = entries[index];
        drawText(value, gold.font, [{ text: entries[index], colour: index ? '#fff' : colour }], cell);
        const size = gold.font.height * cell;
        if (icon.tagName === 'IMG') {
          icon.style.width = `${size}px`;
          icon.style.height = `${size}px`;
        }
      });
      // One compact column, sized from the longest visible value. Each value
      // starts immediately after its icon, even when another row is longer.
      const width = Math.max(0, ...rateRows.map(({ value }, index) =>
        entries[index] ? parseFloat(value.style.width) : 0)) + gold.font.height * cell + 2;
      rateRows.forEach(({ row }) => { row.style.width = `${width}px`; });
      ratesDrawn = key;
    }
  };
  let renderReport = {state: 'unknown', at: null};
  const showLabel = (shown) => {
    renderReport = {state: 'waiting', at: Date.now() / 1000};
    if (!shown) {
      label.remove();
      renderReport = {state: 'hidden', at: Date.now() / 1000};
      drawn = '';
      return;
    }
    if (!label.isConnected) api.layer.appendChild(label);
    const lines = overlay.flatMap((lines) => lines());
    label.title = lines.map((line) => typeof line === 'string' ? line : line.text).join('\n');
    // As high as the level's text above it (8 game pixels, the screen
    // being 1040 of them high), not the gold counter's 13.
    const cell = api.layer.offsetHeight / 1040 * 8 / gold.font.height;
    const key = `${JSON.stringify(lines)}@${cell}`;
    if (key !== drawn) {
      drawText(label, gold.font, lines, cell);
      drawn = key;
    }
    const bounds = label.getBoundingClientRect?.();
    const visible = !bounds || bounds.width > 0 && bounds.height > 0;
    renderReport = {state: label.isConnected && visible && label.width > 0 && label.height > 0 ? 'rendered' : 'waiting', at: Date.now() / 1000};
  };
  const tick = window.setInterval(() => {
    showGold();
    askScreen();
    if (gold.answer?.rate_text) api.refresh();
  }, 1000);
  const rateSource = (field) => field === 'gold' ? gold.answer : field.startsWith('soul_')
    ? gold.answer?.souls?.[field.slice(5)] : gold.answer?.resources?.[field];
  const rateValue = (field) => {
    const hourly = hourlyRate(gold.answer, field, gold.rates[field]);
    if (hourly === null) return '...';
    const value = `${shortNumber(hourly)}/h`;
    if (field !== 'gold') return value;
    const scroll = gold.answer?.scroll_active;
    return value + (scroll === true ? api.tr(' · avec parchemin doré ÷2')
      : scroll === false ? api.tr(' · sans parchemin doré') : api.tr(' · état du parchemin inconnu'));
  };
  const showGold = () => {
    // Mode and timer describe the plugin, even when a menu hides the game's
    // counters or OCR has not produced a reading yet.
    showLabel(Boolean(gold.font && enabled()));
    showRates(gold.font ? api.layer.offsetHeight / 1040 * 8 / gold.font.height : null);
    showCube();
  };
  const askScreen = async () => {
    if (screenScan || disposed || screenPending || !enabled()) return;
    screenPending = true;
    try {
      const answer = await getScreen(api).catch(() => null);
      if (disposed) return;
      scan = answer?.scan ?? null;
      showGold();
    } finally { screenPending = false; }
  };
  const askGold = async () => {
    const started = performance.now() / 1000;
    const [answer, state] = await Promise.all([
      api.get('/gold').then((answer) => {
        observeResponse(answer, started);
        return answer;
      }).catch(() => null), api.get('/game').catch(() => null),
    ]);
    if (disposed) return;
    gold.answer = answer;
    for (const row of state?.resources ?? []) {
      if (RATE_FIELDS.some(([field]) => field === row.field))
        gold.rates[row.field] = measureResourceRate(gold.rates[row.field], row);
    }
    gold.cube = state?.resources?.find((row) => row.field === 'cubes') ?? gold.cube;
    gold.at = Date.now();
    showGold();
    api.refresh();
    window.clearTimeout(gold.timer);
    gold.timer = window.setTimeout(askGold, 2000);
  };
  askGold();
  askScreen();

  return {
    // Draws again (or removes) after the plugin was turned on or off.
    update: () => showGold(),
    runtime: () => ({...renderReport}),
    resourceOptions: RATE_FIELDS.map(([field, icon]) => ({
        type: 'status', key: `hourly-${field}`, label: RATE_LABELS[field], icon, compact: true,
        value: () => rateValue(field),
        timestamp: () => rateSource(field)?.read
          ? observationTimestamp(rateSource(field).read) : '',
        color: () => hourlyRate(gold.answer, field, gold.rates[field]) === null
          ? '#8a919c' : rateColour(rateSource(field)),
      })),
    displayOptions: [
      { type: 'section', key: 'display-rates', label: 'Débits', folded: true, icon: RATES },
      {
        type: 'choice', key: 'goldOverlay', label: 'Gold/h',
        choices: [{ value: 'on', label: 'Affiché' }, { value: 'off', label: 'Masqué' }],
      },
      {
        type: 'choice', key: 'stonesOverlay', label: 'Autres débits/h',
        choices: [{ value: 'on', label: 'Affiché' }, { value: 'off', label: 'Masqué' }],
      },
    ],
    onSetting: (key) => {
      if (key === 'goldOverlay' || key === 'stonesOverlay') showGold();
    },
    dispose: () => {
      disposed = true;
      window.clearTimeout(gold.timer);
      window.clearInterval(tick);
      label.remove();
      rateRows.forEach(({ row }) => row.remove());
      cubeRow.remove();
    },
  };
}
