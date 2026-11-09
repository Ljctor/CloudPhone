// Slayer Legend plugin, page side: loaded by the Cloud Phone page (see
// plugins.ts in part 04 for the API). This file only assembles the
// features, one module per feature beside it, each a function of the page
// API returning its options, its onSetting and dispose hooks and, for the
// mode, its overlay hook (its lines top left), and, for the developer, its
// debug rows (the plugin's last section, « Debug & développement »).
// Labels are French with their English in ENGLISH below; the gateway's
// texts are {template, params}, their English in templates.json (GET
// /templates). Log records are English, shown as they come.
// The parts:
// - page_screen.js: the game's screen (debug) and stage (its row under
//   the mode's État).
// - page_power.js: the plugin's on/off switch, at the top: while off the
//   gateway taps nothing and nothing is drawn over the game. (The game is
//   launched by the watchdog's relaunch only: no button.)
// - page_mode.js: the mode and its timer ("Mode et farming").
// - page_gold.js: gold per second ("Gold"), written in the game's top bar,
//   and the mode's lines top left, in the gold counter's font
//   (gold_text.js); it calls the overlay hooks while the overlay applies.
// - page_trace.js: "Enregistrer mes parcours" (on by default): each tap
//   the user makes on the game is sent to the gateway, which records the
//   screen before and after it (never replayed). In the debug section.
// - page_watchdog.js: the gateway's watchdog at its last look on the
//   selected mode and « Réessayer », at the end of the mode's État row;
//   the lease and its counters in the debug section.
// - page_game.js: the game's state the gateway scanned, one section per
//   screen (GET /game), greyed while not read again since a relaunch.
// - page_counters.js: the emerald and diamond counters, on this screen
//   only (nothing is sent to Android), cut at their comma or rewritten
//   (counter_rewrite.js, with emerald_mask.js and emerald_font.js).
import counters from './page_counters.js';
import game from './page_game.js';
import gold from './page_gold.js';
import power from './page_power.js';
import { SWORD } from './page_icons.js';
import mode from './page_mode.js';
import navigationDebug from './page_navigation_debug.js';
import screen from './page_screen.js';
import trace from './page_trace.js';
import watchdog from './page_watchdog.js';
import runtime from './page_runtime.js';

const ENGLISH = {
  'Enregistrer un retour vocal': 'Record voice feedback',
  'Arrêter': 'Stop',
  'Envoyer': 'Send',
  'Ouvrir l’enregistrement sécurisé': 'Open secure recording',
  'Recherche de l’interface HTTPS configurée…': 'Looking up the configured HTTPS interface…',
  'Enregistrement sécurisé indisponible : aucune origine HTTPS configurée.': 'Secure recording unavailable: no HTTPS origin is configured.',
  'Préparation de l’aperçu audio…': 'Preparing audio preview…',
  'Écouter le message, puis Envoyer ou Annuler.': 'Listen to the message, then Send or Cancel.',
  'L’enregistrement direct n’est pas disponible dans ce navigateur.': 'Direct recording is unavailable in this browser.',
  'L’enregistrement direct nécessite la version HTTPS.': 'Direct recording requires the HTTPS interface.',
  'Réessayer l’envoi': 'Retry upload',
  'Envoi du retour vocal…': 'Uploading voice feedback…',
  'Retour vocal enregistré avec sa capture et son overlay.': 'Voice feedback saved with its screenshot and overlay.',
  'Enregistrement annulé.': 'Recording cancelled.',
  'Autorisation du microphone…': 'Requesting microphone access…',
  'Capture et overlay figés': 'Screenshot and overlay frozen',
  'Accès au microphone refusé.': 'Microphone access denied.',
  'Microphone indisponible.': 'Microphone unavailable.',
  'L’enregistrement audio a échoué.': 'Audio recording failed.',
  'Le message vocal est vide ou dépasse 12 Mo.': 'The voice message is empty or exceeds 12 MB.',
  'Aucune image affichée à associer au retour vocal.': 'No displayed image is available to attach to voice feedback.',
  'L’overlay est trop volumineux pour enregistrer ce retour.': 'The overlay is too large to save this feedback.',
  'Enregistrement du retour indisponible.': 'Feedback recording is unavailable.',
  'Retour vocal non enregistré.': 'Voice feedback was not saved.',
  'Chargement du retour vocal…': 'Loading voice feedback…',
  'Retour vocal indisponible · nouvelle tentative automatique': 'Voice feedback unavailable · retrying automatically',
  'Tous': 'All',
  'Autres': 'Other',
  'Famille d’écrans': 'Screen group',
  'Application demandée…': 'Application requested…',
  'Application non confirmée · vérification en cours': 'Application unconfirmed · checking status',
  'Détecté : {detected} · Attendu : {expected}': 'Detected: {detected} · Expected: {expected}',
  'Repère de détection': 'Detection landmark',
  'Corriger une zone': 'Review a zone',
  'Terminer la correction des zones': 'Finish reviewing zones',
  'Supprimer · proposition uniquement': 'Delete · proposal only',
  'Proposition enregistrée pour le développeur · comportement inchangé': 'Proposal saved for the developer · behavior unchanged',
  'Maintenez une zone 0,5 s pour proposer sa suppression. Aucun geste n’est envoyé au jeu.':
    'Hold a zone for 0.5 s to propose its removal. No gesture is sent to the game.',
  'Enregistrer cet écran': 'Record this screen',
  'Mauvais écran détecté': 'Wrong screen detected',
  'Identifier cet écran': 'Identify this screen',
  'Action interdite': 'Action forbidden',
  'Navigation interdite': 'Navigation forbidden',
  'Marquer un bouton d’action': 'Mark an action button',
  'Marquer un élément déplaçable': 'Mark a draggable element',
  'Écran réellement affiché': 'Actual screen displayed',
  'Enregistrer la correction': 'Record correction',
  'Enregistrement de l’écran…': 'Recording screen…',
  'Erreur de détection enregistrée avec la capture': 'Detection error saved with screenshot',
  'Écran enregistré': 'Screen recorded',
  'Jaune arrondi : navigation · orange à angles droits : action · rouge hachuré arrondi : navigation interdite · rouge hachuré à angles droits : action interdite · bleu : progression · turquoise : ressource · vert : identifiant d’écran · rose : déplaçable · violet : slider, chevrons dans le sens du déplacement · pointillés : vos ajouts · tirets transparents : vos suppressions · double trait fin : bouton conditionnel':
    'Rounded yellow: navigation · square orange: action · rounded hatched red: forbidden navigation · square hatched red: forbidden action · blue: progression · turquoise: resource · green: screen identifier · pink: draggable · purple: slider, chevrons show direction · dotted: your additions · transparent dashed: your removals · thin double outline: conditional button',
  "Intention": "Intention",
  "Détail de l’arme": "Weapon details",
  "Vers {destination} · {purpose}": "Going to {destination} · {purpose}",
  "Agrandir le menu de navigation": "Expand navigation menu",
  "Réduire le menu de navigation": "Minimize navigation menu",
  "Capture annulée · Choisis une action": "Capture cancelled \u00b7 Choose an action",
  "Capture avant enregistrée · Trace un rectangle autour de l’élément": "Before capture saved \u00b7 Draw a rectangle around the element",
  "Capture après annotée": "Annotated after capture",
  "Capture avant annotée": "Annotated before capture",
  "Zones connues de l’écran archivé · rouge : geste enregistré": "Known zones for the archived screen \u00b7 red: recorded gesture",
  "Zones historiques indisponibles · rouge : geste enregistré": "Historical zones unavailable \u00b7 red: recorded gesture",
  "Écran historique non identifié": "Historical screen unidentified",
  "Image originale": "Original image",
  "Annulation…": "Cancelling\u2026",

  'Étage à farmer': 'Floor to farm',
  'défaut': 'default',
  'Gold': 'Gold',
  'Gold par heure': 'Gold per hour',
  'Âmes par heure': 'Souls per hour',
  'Cubes/h': 'Cubes/h',
  'Âmes vertes/h': 'Green souls/h',
  'Âmes bleues/h': 'Blue souls/h',
  'Âmes rouges/h': 'Red souls/h',
  'Armes L3/h': 'L3 weapons/h',
  'Accessoires L3/h': 'L3 accessories/h',
  'Autres débits/h': 'Other rates/h',
  'Zones de navigation': 'Navigation zones',
  'Identification écran': 'Screen identification',
  'Outils signalement': 'Feedback tools',
  'Légende navigation': 'Navigation legend',
  'Écran non identifié': 'Unidentified screen',
  'Écran : {screen}': 'Screen: {screen}',
  'Ajouter un bouton de navigation': 'Add a navigation button',
  'Déclarer un bouton de navigation interdit': 'Declare a forbidden navigation button',
  'Marquer une valeur de progression': 'Mark a progression value',
  'Marquer une valeur de ressource': 'Mark a resource value',
  'Marquer un identifiant d’écran': 'Mark a screen identifier',
  'Valeur de progression': 'Progression value',
  'Valeur de ressource': 'Resource value',
  'Identifiant d’écran': 'Screen identifier',
  'Marquer un slider vertical': 'Mark a vertical slider',
  'Marquer un slider horizontal': 'Mark a horizontal slider',
  'Choisis un élément à déclarer': 'Choose an element to declare',
  'Capture avant…': 'Capturing before…',
  'Capture avant enregistrée · Trace le slider': 'Before capture saved · Draw the slider',
  'Capture avant enregistrée · Clique sur l’élément': 'Before capture saved · Tap the element',
  'Capture avant enregistrée · Capture après…': 'Before capture saved · Capturing after…',
  'Captures avant et après enregistrées · Déclaration enregistrée': 'Before and after captures saved · Declaration saved',
  'Échec de l’enregistrement': 'Recording failed',
  'Capture expirée · Choisis une action': 'Capture expired · Choose an action',
  'Capture avant': 'Before capture',
  'Capture après': 'After capture',
  'condition à vérifier': 'condition to check',
  '{mode} · en attente : tu joues · nouvel essai dans {seconds} s': '{mode} · on hold: you are playing · next try in {seconds} s',
  'Reprendre': 'Resume',
  'Affiché': 'Shown',
  'Masqué': 'Hidden',
  'pas encore mesuré': 'not measured yet',
  'non visible': 'not visible',
  'Mode par défaut': 'Default mode',
  'Gold Farming': 'Gold Farming',
  'Gear Farming': 'Gear Farming',
  'Jeu libre': 'Free play',
  'Agent mode': 'Agent mode',
  'Affichage': 'Display',
  'Analyse': 'Analysis',
  'Overlay': 'Overlay',
  'Capture': 'Capture',
  'Capture enregistrée': 'Saved capture',
  'Relevé historique': 'Historical reading',
  'Capture d’exemple': 'Example capture',
  'Capture d’exemple · relevé historique': 'Example capture · historical reading',
  'Date de capture inconnue': 'Capture date unknown',
  'Débits': 'Rates',
  'Mine fermée': 'Closed Mine',
  'Stage Gear Farming': 'Gear Farming stage',
  'Stage Gold Farming': 'Gold Farming stage',
  'Stage Soul Farming': 'Soul Farming stage',
  '— choisir —': '— choose —',
  'État': 'State',
  'Zone à farmer': 'Area to farm',
  'Temps restant': 'Time left',
  'Ajuster (minutes)': 'Adjust (minutes)',
  'plus de parchemin doré': 'no gold scroll',
  'reste {time}': '{time} left',
  'Mine': 'Mine',
  'Choisis l’étage et la zone': 'Choose the floor and the area',
  'Plugin': 'Plugin',
  'Compteur d’émeraudes': 'Emerald counter',
  'Mode et farming': 'Mode and farming',
  'Émeraudes': 'Emeralds',
  'Diamants': 'Diamonds',
  'Compteur de diamants': 'Diamond counter',
  'Inchangé': 'Unchanged',
  'Coupé à la virgule': 'Cut at the comma',
  'Réécrit': 'Rewritten',
  'Nombre affiché (vide : après la virgule)': 'Number shown (empty: after the comma)',
  'détecté': 'detected',
  'non détecté': 'not detected',
  'Écran détecté': 'Detected screen',
  'Écran titre': 'Title screen',
  'Choix de la sauvegarde': 'Save choice',
  'Aucun panneau ouvert': 'No panel open',
  'Économie d’énergie': 'Power Saving',
  'Autre (menu, chargement…)': 'Other (menu, loading…)',
  'Pas de capture d’écran': 'No screenshot',
  'Menu du jeu': 'Game menu',
  'Autre application': 'Another app',
  'inconnu': 'unknown',
  'Arme': 'Weapon',
  'Accessoire': 'Accessory',
  'Stage': 'Stage',
  '{n} par vague': '{n} per wave',
  'Enregistrer mes parcours': 'Record my paths',
  'Activé': 'On',
  'Désactivé': 'Off',
  'Parcours enregistrés': 'Recorded paths',
  '{nodes} écrans, {taps} appuis': '{nodes} screens, {taps} taps',
  'indisponible (gateway sans dossier de données)': 'unavailable (the gateway has no data directory)',
  'Bail': 'Lease',
  'En pause : entrée dans le mode {mode}': 'Paused: entering {mode}',
  '{holder} ({reason})': '{holder} ({reason})',
  'libre': 'free',
  'Surveillance': 'Watchdog',
  '{looks} vérifications, {bad} échecs d’affilée, {alerts} alertes': '{looks} looks, {bad} bad in a row, {alerts} alerts',
  'Debug & développement': 'Debug & development',
  'Détection des émeraudes': 'Emerald detection',
  'Détection des diamants': 'Diamond detection',
  'Réessayer': 'Retry',
  'Progression': 'Progression',
  'Case équipée': 'Equipped slot',
  'Défi': 'Challenge',
  'Niveau affiché sur les armes': 'Level shown on weapons',
  'Promotion affichée': 'Shown promotion',
  'Promotion sélectionnée': 'Selected promotion',
  'Promotions observées': 'Observed promotions',
  'Relevé historique · x/5 : progression affichée, possession non confirmée': 'Historical reading · x/5: displayed progress, ownership unconfirmed',
  'Terminé': 'Complete',
  'x/5 : progression affichée par le jeu ; possession non confirmée': 'x/5: progress displayed by the game; ownership unconfirmed',
  'Équipé': 'Equipped',
  'Gris': 'Grey',
  'Vert': 'Green',
  'Violet': 'Purple',
  'Rouge': 'Red',
  'Bleu': 'Blue',
  'Or': 'Gold',
  'vu à {time}': 'seen at {time}',
};

export default function activate(api) {
  api.addTranslations(ENGLISH);
  // The gateway's texts come as {template, params} (a field's `_t`, the
  // watchdog's line and status): their English is templates.json's, served
  // by the gateway. Without it they show in French.
  api.get('/templates').catch(() => null).then((templates) => {
    if (!templates || typeof templates !== 'object') return;
    api.addTranslations(templates);
    api.refresh();
  });
  // Started in this order (each asks the gateway as it starts)...
  // Turning the plugin on or off redraws what the parts draw (below).
  const powerPart = power(api, { changed: () => drawers.forEach((part) => part.update()) });
  const counterPart = counters(api, { enabled: powerPart.on });
  const screenPart = screen(api);
  const watchdogPart = watchdog(api);
  const modePart = mode(api, { known: screenPart.known, watchdog: watchdogPart, stage: screenPart.stage });
  const goldPart = gold(api, { overlay: [modePart.overlay], enabled: powerPart.on });
  const drawers = [counterPart, goldPart];
  const tracePart = trace(api);
  const navigationDebugPart = navigationDebug(api, { enabled: powerPart.on });
  drawers.push(navigationDebugPart);
  const gamePart = game(api, { resourceOptions: goldPart.resourceOptions,
    displayOptions: [...counterPart.options, ...goldPart.displayOptions] });
  const runtimePart = runtime(api, {clientSources: {overlay: goldPart.runtime, mode_selector: modePart.runtime}});
  const parts = [runtimePart, powerPart, counterPart, screenPart, modePart, goldPart, tracePart,
    navigationDebugPart, watchdogPart, gamePart];
  // ...and shown in this one, then « Debug & développement », last and
  // folded: the parts' developer rows and the plugin's log records.
  const shown = [powerPart, runtimePart, modePart];
  const debug = [
    { type: 'section', key: 'debug', label: 'Debug & développement', folded: true },
    ...[screenPart, counterPart, watchdogPart, tracePart, navigationDebugPart].flatMap((part) => part.debug ?? []),
    { type: 'log', match: (record) => record.source === api.id },
  ];
  const options = [...shown.flatMap((part) => part.options), ...debug];
  // The game's sections before « Debug & développement ».
  gamePart.rows(options, options.length - debug.length);
  return {
    icon: SWORD,
    options,
    onSetting: (key, value) => {
      for (const part of parts) part.onSetting?.(key, value);
    },
    dispose: () => {
      for (const part of parts) part.dispose?.();
    },
  };
}
