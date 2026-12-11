# But de la session Cloud Phone

Une page : pourquoi cette session existe, quand elle a fini, ce qu'elle ne
fait jamais, où vit l'état.

## But

Faire tourner seul, jour et nuit, le téléphone Android dans le cloud
(parties 01 à 05 de ce dépôt) et son plugin Slayer Legend
(`05-plugins/slayer-legend`). Le plugin farme selon le mode choisi (Gear,
Gold, Soul Farming, la mine, le Mini-jeu, le jeu libre) avec le bon
équipement : stage, preset, Soul Weapon et gravure, et le lien Miho <> Lictor
en Gold Farming. Il répare seul ce qui le bloque et prévient sans spammer.

## Ce qui compte comme terminé

Une demande est terminée seulement quand :

- la cause est trouvée dans les logs ou les captures réelles, sans supposition ;
- la correction a un test, `05-plugins/scripts/verify.sh` est à jour, et
  aucun échec nouveau n'apparaît par rapport aux échecs déjà connus ;
- le chargement du plugin est vérifié sur une copie du serveur ;
- le code est commité, poussé, construit et installé, avec l'annonce de
  déploiement envoyée ;
- le résultat est vu en vrai sur le jeu, ou bien il est dit clairement
  qu'il ne l'est pas encore ;
- l'utilisateur a reçu un compte rendu en français par le ntfy Cloud Phone.

## Ce qui n'est jamais fait

- Toucher AUTO, Unequip, un achat, le menu ≡, les réglages Android ou
  graphiques, ou l'invite de débogage USB.
- Toucher le jeu pendant que l'utilisateur joue ou en jeu libre.
- Calibrer sur autre chose qu'une capture réelle.
- Toucher au « − » d'un lien, à une gravure non bleue, ou à un écran jamais vu.
- Envoyer une alerte critique quand le Cloud Phone reprend la main après des
  touches. Seul l'avertissement « reprise dans 2 min » de fin de jeu libre
  est critique.
- Envoyer des dizaines d'alertes pour un même blocage.
- Utiliser un autre canal que le ntfy Cloud Phone.
- Mettre un secret dans un message.
- Toucher l'émulateur ou adb d'une autre session.
- Committer un secret, une adresse ou un nom.
- Contacter un tiers.

## Où vit l'état

- **Code et règles :** ce dépôt, sur la branche déployée. Voir `AGENTS.md`
  à la racine et dans chaque partie, et `docs/METHOD.md`.
- **Ce qui reste à faire, ou attend l'utilisateur :** `docs/TODO.md`.
- **Tâches de la session :** la worklist de Pi (`.pi/worklist.json`, non
  versionné).
- **Demandes exactes de l'utilisateur :** `.pi/verbatims.md`, non versionné.
- **État en production :** sur le serveur, jamais dans le dépôt.
  - Les journaux de la passerelle, l'état du mode et les vérifications :
    l'API du Cloud Phone.
  - Les données du plugin (`state.json`, `failures/`, `manual-clicks/`) :
    son répertoire de données.
- **Réveil :** un heartbeat de 30 min relance la session tant que des tâches
  restent ouvertes.
