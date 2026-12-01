# Joueur et Alliés — feuille de route KyoHUD

## Reprendre le travail

Depuis la racine du dépôt, lancer `uv run --with lupa python -B -m unittest discover -s .github -p 'test_*.py'`. `lupa.luajit21` fournit le VM ; PAYDAY 2 et SuperBLT sont nécessaires pour les essais moteur, pas pour cette suite. Dans Claude Code, lire cette note avant d’ouvrir le premier chantier.

## 1. Stabiliser le remplacement en multijoueur

Commencer par Maniac : le rendu Alliés existe, mais un banc LuaJIT a montré qu’une publication distante `HUDManager:set_info_meter` remet le fond vanilla à alpha 1 et que la reprise de l’animation remet le premier plan à alpha 1, pendant que la carte KyoHUD est visible. La médiation distante des couleurs de santé, armure et munitions ne couvre pas ce chemin. Reproduire et corriger cette transition ; vérifier séparément si elle explique la superposition signalée à la chute/réanimation. Ne pas traiter une transition simulée comme une validation en ligne.

- Suivre le relais réseau jusqu’au vrai écrivain, puis l’identité de l’occupant dans `lua/hud/actors.lua`, la collecte et l’arbitrage dans `lua/hud/runtime.lua`, le rendu dans `lua/hud/components/crew_card.lua` et les écritures dans `lua/hud/perk_native_writes.lua`. Ne pas confondre slot natif, position de carte et identité du pair. Les chemins locaux passent notamment par `lua/hud/player.lua` et `lua/hud/components/gauge.lua`.
- Ajouter une régression avec acquisition initiale, publication modifiée, reprise différée et update throttled. Observer l’alpha et la visibilité **avant** une update qui pourrait réparer. Couvrir perte de source, changement de pair/slot et restitution. En jeu, séparer qui possède le perk de qui tombe ; valider en hôte et en client avec un allié humain.
- Préserver l’ordre, les retours et les coroutines des méthodes natives. Le service `native_visibility` ne prend en charge que les feuilles exactes déjà autorisées, après preuve de rendu possédé. En cas de source, de rendu ou d’identité non confirmés, restituer au natif. Aucun masquage de parent ni de contenu tiers.

## 2. Vérifier la reconnaissance des perk decks

Établir une matrice par deck et par famille d’effet (notamment Maniac, Stoic, stockage de santé/armure, absorption, seuils CoPR, esquive et capacités). Pour chaque effet, noter : source Joueur, événement ou donnée réellement synchronisée pour un allié humain, rendu actuel, comportement de repli, tests disponibles et validation moteur manquante. Distinguer une modification passive déjà reflétée dans les valeurs de santé/armure d’un effet à rendre séparément. N’identifier un deck que depuis un ID confirmé ; sinon afficher seulement l’effet observé s’il est suffisamment qualifié, ou le laisser au natif. Ne pas deviner un deck depuis une texture, un getter local ou zéro par défaut. Les bots ne prouvent pas la couverture des pairs distants.

Pour tout ajout ou correctif Joueur applicable aux Alliés, traiter les deux chemins dans la même passe, ou documenter l’absence de source réseau avec repli natif. Prioriser les cas reproduits et livrer par tranches testées ; ne pas créer un second catalogue ou une seconde logique d’identification si un point d’entrée existant convient.

## 3. Supprimer les doublons et mesurer

Relever les collectes, validations, écritures Diesel et rendus répétés (y compris les cadres throttled et reprises différées). Mutualiser la logique effectivement identique : normalisation, helpers et règles de présentation. Garder distinctes les sources locales/distantes, leur identité, leurs conditions de fraîcheur et les preuves de rendu. Ne pas supprimer un contrôle réel pour réduire un compteur ni réutiliser un verdict après un setter natif, un rendu ou un yield. Éliminer aussi les doubles affichages d’un même effet sans cacher une information qui n’est pas reproduite.

Mesurer avant/après sur le même scénario : lectures et écritures natives, allocations, coût Lua et fluidité à l’écran séparément. Sondes opt-in, bornées et silencieuses hors capture ; pas de scan global ni de log permanent. La suite hors moteur ne démontre ni l’équivalence visuelle ni un gain de FPS.

## Périmètre à préserver

Conserver le killfeed hôte/client, la sentry locale côté client, le traitement civil séparé, le score, les médailles et les buffs. Le provider autonome de buffs utilise les API natives : `lua/hudlist.lua`, `lua/hudlist_catalog.lua`, `lua/ky_buff_presentation.lua`. HUDList et GameInfoManager sont des références historiques, pas des dépendances d’exécution. Pas de modification de version, de publication ou d’installation en jeu dans cette passe.
