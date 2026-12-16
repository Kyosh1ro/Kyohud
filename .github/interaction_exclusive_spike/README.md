# Lot 3 — Interaction exclusive, LuaJIT uniquement

**Verdict : reprise démontrée sous LuaJIT pour une réparation locale `drill_jammed`, pas encore sous Diesel.** À 4 s sur les 8 s publiées dans le test, le panneau KyoHUD disparaît. Au relais suivant, le texte vanilla affiche `RÉPARER [V]` et son unique anneau indique 4,5/8 (56,25 %). C'est la même action : un seul départ, un seul son de départ, aucune réémission réseau de départ. Le HUD du jeu reste natif dès la construction ; rien ici n'est chargé par SuperBLT ni inclus dans le paquet.

### Scène à reproduire

**Ukrainian Job, Normal, solo hôte, au coffre de la salle des caméras à l'arrière de la bijouterie.** Passer en alarme avant de poser la perceuse ordinaire, sans répondre à un pager. Attendre la première panne, sans réparation automatique ni coup de mêlée. Le contenu du coffre n'importe pas. Le [repérage des coffres](https://steamcommunity.com/sharedfiles/filedetails/?id=249067938) situe celui de la salle de sécurité ; `lib/tweak_data/levelstweakdata.lua:335–340` identifie le niveau. Hors furtivité, `CopBrain:clbk_alarm_pager` met fin au pager (`copbrain.lua:1403–1413`). La panne n'a pas d'heure fixe (`timergui.lua:440–456`).

Cette localisation est un **candidat de jeu**, pas une capture. C'est l'unité de l'asset qui fournit son éventuel `_jammed_tweak_data` (`timergui.lua:664–672`). La présence du coffre ou le texte « réparer » ne prouvent pas que l'unité sélectionnée publie `drill_jammed` ; si ce n'est pas le cas, on la laisse native.

### Ce qui passe d'un affichage à l'autre

- **Invite.** `interactiontweakdata.lua:504–516` distingue la réparation de la pose et de l'amélioration. `BaseInteractionExt:selected/update_show_interact` publie `text` et `icon`, après résolution de `BTN_INTERACT` par `LocalizationManager:btn_macro` (`interactionext.lua:215–223,263–335` ; `localizationmanager.lua:173–207`). Le prototype garde la dernière publication, y compris un libellé de relâchement, et l'oublie sur `remove_interact`. Il ne devine ni la touche ni une nouvelle traduction.
- **Progression.** `ObjectInteractionManager:interact` transmet le timer de l'objet. `PlayerStandard:_start_action_interact` conserve le total modifié ; `_update_interaction_timers` publie `current, total` (`playerstandard.lua:2338–2361,2409–2432`). La reprise retire uniquement la racine possédée si elle existe encore, appelle la fabrique originale `_create_interaction(hud)` et restitue la présentation dans le même relais. Un `set_interaction_bar_width` seul est ignoré par vanilla sans cercle : `show_interaction_bar` doit le créer, puis la largeur entrante doit être appliquée immédiatement (`hudinteraction.lua:66–93`). Aucun appel joueur, aucune horloge KyoHUD, aucun polling. Si le premier relais est une annulation, aucun cercle n'est rouvert.
- **Voisins.** Les cinq relais locaux de `hudmanagerpd2.lua:904–931` visent `_hud_interaction`. `_progress_timer` est une autre instance de la même classe (`:933–960`). Le test la laisse visible à 25 % et vérifie aussi le waypoint, le libellé monde et l'état de `lua/ky_pager.lua`. Il ne masque aucune feuille native.

### Annulation et confirmation

| Événement | Ce que constate le banc |
|---|---|
| Touche relâchée en visant toujours la perceuse | Le cercle disparaît, l'invite reste, pas de flash ni de demande de réparation ; la perceuse reste bloquée. |
| 100 %, puis refus de `can_interact` | Le jeu a déjà envoyé `hide_interaction_bar(true)` et programmé le flash **avant** `end_action_interact`. Aucune séquence de réparation ; la perceuse reste bloquée. |
| Séquence demandée, puis reprise de la même unité | Ni la demande ni `sound_done` ne valent succès. Lorsque le banc délivre séparément l'entrée de reprise au `TimerGui` déjà démarré, le code hôte publie `unjammed` et son décompte repart de 97 à 96, sans revenir à 180. |

Sources : `playerstandard.lua:2363–2388`, `objectinteractionmanager.lua:51–82`, `interactionext.lua:538–584,830–871`, `timergui.lua:520–538,544–575,610–621,675–710`. Le replay utilise la voie `UseInteractionExt` ; il **n'exécute pas la séquence Diesel du coffre**. Il distingue la réception du résultat de sa présentation, mais ne prouve pas l'attribution d'une réparation en multijoueur.

### Rejouer depuis la racine du dépôt

```sh
export KYOHUD_PD2_LUA='G:/PD2-Modding-Docs/Payday-2-LuaJIT-Complete'
uv run --offline --with lupa python -B -m unittest discover -s .github -p 'test_hud_exclusive_interaction*.py' -v
```

Les six tests de construction initiaux restent indépendants. Les tests portables de réparation font perdre une feuille, un texte lisible ou une écriture de largeur à mi-course. La variable facultative active en plus le replay des méthodes originales (joueur, manager d'interaction, localisation, HUD, cercle et `TimerGui`) sur des doubles Diesel, sans charger une installation du mod. Sans la variable, ces tests source sont signalés comme ignorés. Les compteurs du banc ne mesurent pas les performances en jeu.

**Décision : pas de branchement.** Seul le banc peut annoncer avant la construction un HUD bureau stock, le niveau, le mode loud et la réparation isolée. La vraie fabrique reçoit `hud`, pas l'unité ciblée. Un autre HUD, une perte du parent commun ou un nom natif déjà occupé ne permettent pas de promettre une restitution sûre. Aucun de ces cas ne justifie d'effacer un panneau tiers ou de prendre la main en production.

**Un seul essai moteur proposé, après accord :** sur le coffre ci-dessus, avec une touche d'interaction remappée et l'identité `drill_jammed` vérifiée, maintenir la touche pendant toute la réparation. Faire disparaître une seule fois le rendu expérimental à mi-course. Attendre une seule invite avec cette touche, un seul anneau qui continue au-delà de la moitié sans second départ, puis la reprise du décompte sur la perceuse. Le prototype hors manifeste ne déclenche pas cette injection en jeu.
