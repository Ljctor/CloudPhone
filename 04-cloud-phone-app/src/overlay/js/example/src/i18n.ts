// Page languages. The page is written in French; tr() returns the English
// text when English is selected. "{name}" placeholders are filled from
// params. A missing translation falls back to French. Log records are
// always in English, whatever the page's language: the server's are shown
// as they come, the page's own are written with english().

export const LANGUAGES = [
  { id: 'fr', label: 'Français' },
  { id: 'en', label: 'English' },
];

let current = 'fr';

export function defaultLanguage() {
  try {
    return (navigator.language || '').toLowerCase().startsWith('fr') ? 'fr' : 'en';
  } catch {
    return 'fr';
  }
}

export function setLanguage(language) {
  current = language === 'en' ? 'en' : 'fr';
  try {
    document.documentElement.lang = current;
  } catch {
    // No document (tests): nothing to update.
  }
}

export function language() {
  return current;
}

const EN = {
  // Bar and screen
  'Marche arrêt': 'Power',
  'Baisser le volume': 'Volume down',
  'Monter le volume': 'Volume up',
  'Applications récentes': 'Recent apps',
  'Accueil': 'Home',
  'Retour': 'Back',
  'Plein écran': 'Fullscreen',
  'Reconnecter la vidéo': 'Reconnect the video',
  'Connexion {state}': 'Connection {state}',
  'Replier la barre (appui long : barre fixe)': 'Fold the bar (long press: docked bar)',
  'Barre fixe : toucher pour la rendre flottante': 'Docked bar: tap to make it float',
  'Afficher la barre (glisser pour déplacer)': 'Show the bar (drag to move)',
  'Contrôles Android': 'Android controls',
  'Navigation Android': 'Android navigation',
  'Écran Android': 'Android screen',
  'Surface tactile Android': 'Android touch surface',
  'Connexion au flux…': 'Connecting to the stream…',
  'Reconnexion…': 'Reconnecting…',
  'Fermer': 'Close',
  'Capture': 'Capture',
  'Capture principale': 'Main capture',
  'Voir': 'View',
  'Masquer': 'Hide',
  'Ouvrir capture': 'Open capture',
  // Panels
  'Serveur': 'Server',
  'État': 'Status',
  'injoignable': 'unreachable',
  'joignable': 'reachable',
  'Service Android': 'Android service',
  'Android démarré': 'Android booted',
  'oui': 'yes',
  'en cours': 'in progress',
  'sans réponse': 'no answer',
  'Appareils connectés': 'Connected devices',
  'Autres appareils': 'Other devices',
  'Déconnecter': 'Disconnect',
  'Un autre appareil a pris la main': 'Another device took over',
  'Touchez ↻ pour la reprendre.': 'Tap ↻ to take it back.',
  'Charge du serveur': 'Server load',
  '{load} tâches pour {cpus} threads': '{load} tasks for {cpus} threads',
  '{load} tâches pour {cpus} threads ({cores} cœurs)': '{load} tasks for {cpus} threads ({cores} cores)',
  '{n} redémarrage': '{n} restart',
  '{n} redémarrages': '{n} restarts',
  'Réseau': 'Network',
  'Ping': 'Ping',
  'Connexion': 'Connection',
  'Chemin': 'Path',
  'Débit vidéo': 'Video bitrate',
  'Paquets perdus': 'Packets lost',
  'Gigue': 'Jitter',
  'Flux vidéo': 'Video stream',
  'Images envoyées': 'Frames sent',
  'Codec': 'Codec',
  'Affichage': 'Display',
  'Images affichées': 'Frames displayed',
  'Images reçues / décodées': 'Frames received / decoded',
  'Gels du décodeur': 'Decoder freezes',
  'Images perdues': 'Frames dropped',
  'Tampon vidéo': 'Video buffer',
  'Écran de l’appareil': 'Device screen',
  'Fenêtre': 'Window',
  'Densité': 'Density',
  'Image affichée': 'Displayed image',
  'Entrées': 'Input',
  'Touches via': 'Touches via',
  'Options': 'Options',
  'Langue': 'Language',
  'Afficher le curseur': 'Show the cursor',
  'Replier la barre 3 s après l’entrée en plein écran': 'Fold the bar 3 s after entering fullscreen',
  'Machine': 'Machine',
  '{cpu} % de {cpus} threads': '{cpu} % of {cpus} threads',
  'CPU (en direct)': 'CPU (live)',
  'Mémoire (en direct)': 'Memory (live)',
  '{percent} % · {used} / {total}': '{percent}% · {used} / {total}',
  'Fréquence': 'Frequency',
  'Mémoire': 'Memory',
  'Émulateur': 'Emulator',
  'Descripteurs Android': 'Android descriptors',
  '{cores} cœurs · {memory}': '{cores} cores · {memory}',
  'Android': 'Android',
  'Images/s du jeu': 'Game frames/s',
  'Moteur de rendu': 'Renderer',
  'Réglages d’Android': 'Android settings',
  'Journaux du serveur': 'Server logs',
  'Configurer': 'Configure',
  'Journaux du client': 'Client logs',
  'Rien pour l’instant': 'Nothing yet',
  'Vidéo connectée': 'Video connected',
  'Le navigateur bloque la lecture automatique': 'The browser blocks autoplay',
  'Le navigateur bloque la lecture automatique.': 'The browser blocks autoplay.',
  'Touchez l’écran pour lancer la vidéo': 'Tap the screen to start the video',
  'Vidéo en connexion…': 'Video connecting…',
  'Vidéo coupée': 'Video cut',
  'Vidéo : {state}': 'Video: {state}',
  'Alertes sur le téléphone': 'Phone alerts',
  'Non disponibles sur ce serveur.': 'Not available on this server.',
  'Alertes par ntfy (même page fermée)': 'Alerts through ntfy (even with the page closed)',
  'Lien topic ntfy': 'ntfy topic link',
  'Copier le lien': 'Copy the link',
  'Copie impossible : touche longuement le lien.': 'Could not copy: long-press the link.',
  'Alerte de test': 'Test alert',
  'Envoyée.': 'Sent.',
  'En attente de réessai.': 'Waiting to retry.',
  'Échec de l’envoi.': 'Sending failed.',
  'Envoyer': 'Send',
  'ntfy est une app de notifications (Android, iOS, web). Installe-la, touche + et colle le lien.':
    'ntfy is a notification app (Android, iOS, web). Install it, tap + and paste the link.',
  // Logs
  'Niveau': 'Level',
  'Tout': 'All',
  'Avertissements et erreurs': 'Warnings and errors',
  'Erreurs': 'Errors',
  'Touchez ↻ pour réessayer.': 'Tap ↻ to retry.',
  'Les touches passent de nouveau par le canal de données': 'Touches go through the data channel again',
  'Les touches passent par le serveur (canal de données fermé) : elles peuvent être plus lentes':
    'Touches go through the server (data channel closed): they may be slower',
  'Cœurs': 'Cores',
  'Android va redémarrer avec ces réglages.': 'Android will restart with these settings.',
  'Lavapipe (recommandé)': 'Lavapipe (recommended)',
  'Couleurs justes, le plus rapide sans carte graphique.': 'Right colours, the fastest without a graphics card.',
  'Rapide, mais certaines couleurs du jeu peuvent être fausses.': 'Fast, but some game colours can be wrong.',
  'Couleurs justes, mais lent et très gourmand.': 'Right colours, but slow and very heavy.',
  'Logiciel (défaut de l’émulateur)': 'Software (emulator default)',
  'Rendu logiciel par défaut de l’émulateur.': 'The emulator’s default software renderer.',
  'Cœurs et mémoire': 'Cores and memory',
  'Mémoire Android': 'Android memory',
  'Swap Android': 'Android swap',
  'Flux envoyé': 'Stream sent',
  '{used} utilisés / {total}': '{used} used / {total}',
  'Go': 'GB',
  'Mo': 'MB',
  // Android screen size
  'Appareil': 'Device',
  'Résolution': 'Resolution',
  'Informations : client et serveur': 'Information: client and server',
  'Options et plugins': 'Options and plugins',
  'Informations': 'Information',
  'Client': 'Client',
  'Plugins': 'Plugins',
  'Aucun plugin installé.': 'No plugin installed.',
  '480p (défaut)': '480p (default)',
  'Appliquer': 'Apply',
  'Tablette 16:10': 'Tablet 16:10',
  'Pliable ouvert': 'Foldable, open',
  'Cette fenêtre': 'This window',
  'Indisponible pour le moment.': 'Unavailable for now.',
  'Non disponible sur ce serveur.': 'Not available on this server.',
  'Demande envoyée, en attente du serveur…': 'Request sent, waiting for the server…',
  'Android redémarre en {size}…': 'Android is restarting at {size}…',
  'Échec : {message}': 'Failed: {message}',
  'Gateway injoignable': 'Gateway unreachable',
  'Erreur {status}': 'Error {status}',
  // The gateway's refusals of a settings change ({template, params}; GET
  // /api/v1/templates gives the same).
  'Un changement est déjà en cours': 'A change is already under way',
  'Attendez {seconds} s avant le prochain changement': 'Wait {seconds} s before the next change',
  'Les changements de réglages d’Android sont désactivés': 'Android settings changes are turned off',
  'renderer, cores et memoryMb sont requis': 'renderer, cores and memoryMb are required',
  'width, height et density vont ensemble': 'width, height and density go together',
  'renderer doit être l’un de {choices}': 'renderer must be one of {choices}',
  'cores doit être entre 1 et {high}': 'cores must be between 1 and {high}',
  'memoryMb doit être un multiple de 512 entre 2048 et {high}': 'memoryMb must be a multiple of 512 between 2048 and {high}',
  '{key} doit être entre {low} et {high}': '{key} must be between {low} and {high}',
  'width et height doivent être pairs': 'width and height must be even',
  'Cela prend une à deux minutes. Les applications ouvertes se ferment ; les données sont conservées.':
    'This takes one to two minutes. Open apps close; data is kept.',
  // Status messages
  'Connexion au serveur…': 'Connecting to the server…',
  'Les options restent accessibles pendant la connexion.': 'Options remain accessible while connecting.',
  'Vérifiez la connexion et WireGuard. Les options restent accessibles.': 'Check the connection and WireGuard. Options remain accessible.',
  'Serveur connecté · vidéo indisponible': 'Server connected · video unavailable',
  'Les options restent accessibles.': 'Options remain accessible.',
  'Reconnexion automatique de la vidéo. Les options restent accessibles.': 'Video reconnects automatically. Options remain accessible.',
  'Serveur connecté · lecture vidéo bloquée': 'Server connected · video playback blocked',
  'Le navigateur bloque la lecture automatique. Touchez l’écran pour lancer la vidéo.': 'The browser blocks automatic playback. Tap the screen to start the video.',
  'Serveur injoignable': 'Server unreachable',
  'Vérifiez que le VPN (WireGuard) est connecté sur cet appareil.':
    'Check that the VPN (WireGuard) is connected on this device.',
  'Changement de résolution': 'Changing resolution',
  'Changement des réglages d’Android': 'Changing Android settings',
  'Android redémarre…': 'Android is restarting…',
  'Android s’est arrêté sur une erreur': 'Android stopped on an error',
  'Il ne redémarre pas tout seul : il faut le relancer sur le serveur.':
    'It will not restart by itself: it must be started again on the server.',
  'Android a planté': 'Android crashed',
  'Redémarrage automatique…': 'Restarting automatically…',
  'Android est arrêté': 'Android is stopped',
  'Il faut le démarrer sur le serveur.': 'It must be started on the server.',
  'Android démarre…': 'Android is starting…',
  'Cela peut prendre une minute.': 'This can take a minute.',
  'Le serveur se reconnecte à Android…': 'The server is reconnecting to Android…',
  'Vidéo interrompue': 'Video interrupted',
  'La vidéo ne se connecte pas': 'The video does not connect',
  'Le réseau bloque peut-être le flux vidéo (UDP). Touchez ↻ pour réessayer.':
    'The network may be blocking the video stream (UDP). Tap ↻ to retry.',
  'Les touches n’arrivent pas à Android': 'Touches do not reach Android',
  'Un autre appareil regarde ce téléphone': 'Another device is watching this phone',
  '{n} autres appareils regardent ce téléphone': '{n} other devices are watching this phone',
  'L’image peut être plus lente.': 'The image may be slower.',
  'Serveur très chargé': 'Server under heavy load',
  'L’image peut ralentir.': 'The image may slow down.',
};

// The gateway's texts sent as {template, params} (a refused settings
// change), with their English: GET /api/v1/templates, { French: English }.
// Without it they show in French. Resolves once added.
export async function loadTemplates(gatewayUrl) {
  try {
    const response = await fetch(`${gatewayUrl}/api/v1/templates`, { cache: 'no-store' });
    if (response.ok) addTranslations(await response.json());
  } catch {
    // Not served (an older gateway): French.
  }
}

// Plugins bring their own English texts.
export function addTranslations(english) {
  for (const [french, text] of Object.entries(english ?? {})) {
    if (typeof text === 'string' && !(french in EN)) EN[french] = text;
  }
}

// text: a French text, or {template, params} as the server sends one. A
// param that is itself {template, params} is translated first; a string or
// a number is data, put in as it is.
function translate(english, text, params) {
  if (text && typeof text === 'object') return translate(english, text.template, text.params);
  let out = english ? (EN[text] ?? text) : text;
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      const shown = value && typeof value === 'object' ? translate(english, value) : String(value);
      out = out.split(`{${key}}`).join(shown);
    }
  }
  return out;
}

export function tr(text, params) {
  return translate(current === 'en', text, params);
}

// The English text, whatever the page's language: for log records.
export function english(text, params) {
  return translate(true, text, params);
}
