# Joueur et Alliés — feuille de route KyoHUD

## Reprendre le travail

Depuis la racine du dépôt, lancer `uv run --with lupa python -B -m unittest discover -s .github -p 'test_*.py' -v`. La suite utilise `lupa.luajit21`, pas le processus du jeu. Les tests sur sources réelles exigent le clone Lua local et `Hooks.lua` ; sans `KYOHUD_PD2_LUA` et `BLT28`, des cas sont ignorés. Pour la suite complète, indiquer aussi la racine de `mods/base` dans `KYOHUD_SUPERBLT` si elle diffère du chemin local par défaut. Vérifier qu’aucun test n’a été ignoré.

Voir [l’audit de parité vanilla / KyoHUD](hud_parity/README.md) : sans option, interactions locales comparables à R12 ; `--campaign` ajoute les contrôles R13.2 à R13.9, jusqu’aux changements de session et au partage du chat. Conserver les rapports de chaque passe dans des répertoires distincts. Un rapport sans perte mesurée ne certifie ni les scénarios absents ni le rendu dans Diesel.

## 1. Stabiliser le remplacement en multijoueur

Commencer par Maniac : le rendu Alliés existe, mais un banc LuaJIT a montré qu’une publication distante `HUDManager:set_info_meter` remet le fond vanilla à alpha 1 et que la reprise de l’animation remet le premier plan à alpha 1, pendant que la carte KyoHUD est visible. La médiation distante des couleurs de santé, armure et munitions ne couvre pas ce chemin. Reproduire et corriger cette transition ; vérifier séparément si elle explique la superposition signalée à la chute/réanimation. Ne pas traiter une transition simulée comme une validation en ligne.

- Suivre le relais réseau jusqu’au vrai écrivain, puis l’identité de l’occupant dans `lua/hud/actors.lua`, la collecte et l’arbitrage dans `lua/hud/runtime.lua`, le rendu dans `lua/hud/components/crew_card.lua` et les écritures dans `lua/hud/perk_native_writes.lua`. Ne pas confondre slot natif, position de carte et identité du pair. Les chemins locaux passent notamment par `lua/hud/player.lua` et `lua/hud/components/gauge.lua`.
- Ajouter une régression avec acquisition initiale, publication modifiée, reprise différée et update throttled. Observer l’alpha et la visibilité **avant** une update qui pourrait réparer. Couvrir perte de source, changement de pair/slot et restitution. En jeu, séparer qui possède le perk de qui tombe ; valider en hôte et en client avec un allié humain.
- Préserver l’ordre, les retours et les coroutines des méthodes natives. Le service `native_visibility` ne prend en charge que les feuilles exactes déjà autorisées, après preuve de rendu possédé. En cas de source, de rendu ou d’identité non confirmés, restituer au natif. Aucun masquage de parent ni de contenu tiers.

### Avancement — 2026-12-01 (hors moteur, aucune validation en ligne)

Cause reproduite du « combat » natif/KyoHUD sur les cartes Alliés : le panneau natif d’un allié humain réécrit en continu des feuilles que la carte tient à alpha 0. Chaque écriture cassait le bail `crew_deck_<slot>` : libération, garde de priorité, carte masquée, puis réacquisition à la frame suivante. Écrivains couverts :

- relais Maniac `set_info_meter` et son tween de 0,2 s ;
- clignotement d’absorption `_animate_update_absorb`, un `set_alpha` par frame. D’après les scripts du jeu, chaque joueur publie son absorption dès qu’un Maniac de l’équipe a des stacks, le joueur local compris : un Maniac local suffit donc à faire clignoter les cartes de tous les alliés ;
- flash de dégâts `_animate_damage_taken`, 3 s après chaque perte de santé d’un allié ;
- `set_custom_radial` et `update_delayed_damage`.

Mesures simulées à 60 fps avant correctif, carte alliée masquée en fin de frame : absorption active, 108 frames sur 120 ; absorption et coup reçu, 136 sur 150 ; publication Maniac distante toutes les 0,5 s, 60 sur 150. Après correctif : 0 dans les trois cas.

- Les écritures sont médiées feuille par feuille dans `lua/hud/perk_native_writes.lua`, seulement tant que la feuille appartient au bail de l’occupant encore présent dans ce slot. Rien n’est conservé d’une écriture à l’autre. Une feuille que le natif vient de rendre visible relance la synchro ordinaire avant de rendre la main au moteur.
- `_sync_crew_perkdeck` résout le slot natif de l’occupant que chaque carte présente (une position de carte n’est pas un slot). Le bail reste indexé par slot natif ; un slot sans occupant identifié reste au natif.
- Pendant le flash de dégâts, la bordure KyoHUD suit l’alpha demandé par l’animation native, conservé comme valeur de restitution du bail.
- Régressions : `.github/test_hud_crew_remote_maniac.py` et `.github/test_hud_crew_remote_deck_writers.py`. Dans `test_hud_local_h5_lifecycle`, le slot 3 du test d’absorption distante est désormais un vrai occupant présenté.

- Cause séparée, liée à la chute et à la réanimation : si un en-tête d’état apparaissait sur une carte (interaction, allié à terre) pendant une frame de poll, la rangée de buffs avait encore un dessin de retard et `_combat_conflict` masquait les cartes jusqu’au poll suivant, soit 0,5 s de HUD natif. Simulé à 60 fps avec un buff affiché : 3 départs sur 36 avant correctif, 0 après. `lua/hud/crew.lua` laisse maintenant le panneau de combat céder une fois avant de conclure ; un obstacle qui ne cède pas masque toujours les cartes, pour au plus un dessin de plus par poll en conflit. Régression : `.github/test_hud_crew_header_buff_lag.py`.

- Saccades signalées après le premier essai en jeu : mesuré hors moteur, le rendu des indicateurs de deck réécrivait une quarantaine de primitives par carte et par frame, même sans changement, et la vérification relisait forme et couleur de primitives masquées. Désormais la preuve est refaite à chaque passe, mais la réécriture n’a lieu que si la taille de la carte ou les données du deck changent ; une primitive masquée est seulement prouvée masquée. Le clignotement d’absorption d’une feuille déjà tenue n’écrit plus rien dans le moteur : l’alpha demandé devient la valeur de restitution du bail. Banc hors moteur à 60 fps, un allié humain, avant (`d90d2fa`) puis après : au calme 278 puis 138 µs et 62 puis 44 Ko alloués par frame ; absorption active 346 puis 179 µs et 105 puis 47 Ko. Ce banc ne mesure ni les appels moteur ni le ramasse-miettes du jeu. Régression : `.github/test_hud_crew_perkdeck_cost.py`.
- `Card:update` réutilise maintenant ses rectangles et ses fonctions d'écriture de couleur. Sur le banc LuaJIT, les 31 géométries mesurées sur la carte humaine restent les mêmes pendant une interaction, avec nouvelle vérification du rendu. La progression et la restitution native restent contrôlées sur les mises à jour intermédiaires.
- Interactions : tester deux alliés à la fois, l'annulation, la réussite et la perte d'une carte. La barre remplace le cercle et le flash du slot, pas le marqueur en monde. Vérifier également le contraste du pseudo et de la jauge de l'allié rouge, notamment quand les PV sont inconnus.

Reste à faire pour ce chantier :

- Validation moteur en hôte et en client avec un allié humain : Maniac local avec stacks, allié touché, allié Maniac, chute et réanimation.
- Dette distante : `HUDTeammate:update_delayed_damage` écrit les fractions armure et santé dans le rouge, pas dans l’alpha. `crew_progress` lit chaque canal via `crew_deck_leaf_read` ; l’alpha sert à la visibilité et à la restitution. Vérification avec les méthodes du jeu : `test_hud_parity_surfaces.CrewSurface`. Reste à confirmer le contraste en jeu.

## 2. Vérifier la reconnaissance des perk decks

Établir une matrice par deck et par famille d’effet (notamment Maniac, Stoic, stockage de santé/armure, absorption, seuils CoPR, esquive et capacités). Pour chaque effet, noter : source Joueur, événement ou donnée réellement synchronisée pour un allié humain, rendu actuel, comportement de repli, tests disponibles et validation moteur manquante. Distinguer une modification passive déjà reflétée dans les valeurs de santé/armure d’un effet à rendre séparément. N’identifier un deck que depuis un ID confirmé ; sinon afficher seulement l’effet observé s’il est suffisamment qualifié, ou le laisser au natif. Ne pas deviner un deck depuis une texture, un getter local ou zéro par défaut. Les bots ne prouvent pas la couverture des pairs distants.

Pour tout ajout ou correctif Joueur applicable aux Alliés, traiter les deux chemins dans la même passe, ou documenter l’absence de source réseau avec repli natif. Prioriser les cas reproduits et livrer par tranches testées ; ne pas créer un second catalogue ou une seconde logique d’identification si un point d’entrée existant convient.

## 3. Supprimer les doublons et mesurer

Relever les collectes, validations, écritures Diesel et rendus répétés (y compris les cadres throttled et reprises différées). Mutualiser la logique effectivement identique : normalisation, helpers et règles de présentation. Garder distinctes les sources locales/distantes, leur identité, leurs conditions de fraîcheur et les preuves de rendu. Ne pas supprimer un contrôle réel pour réduire un compteur ni réutiliser un verdict après un setter natif, un rendu ou un yield. Éliminer aussi les doubles affichages d’un même effet sans cacher une information qui n’est pas reproduite.

Depuis R11.10, le mod ne charge plus de sonde de performance interne et n’écrit plus de capture. Pour comparer deux révisions, utiliser les mêmes fixtures LuaJIT et observer les appels moteur et les propriétés affichées depuis les tests, hors chronométrage. Ne pas envelopper une méthode dont l’identité conditionne la réutilisation d’une preuve (notamment `_h5_acquire_group`) : l’observateur désactiverait le chemin à vérifier. Distinguer les mises à jour complètes, les mises à jour intermédiaires et les transitions. Les durées, allocations et appels hors moteur ne démontrent ni l’équivalence visuelle ni un gain de FPS dans Diesel.

## Périmètre à préserver

Conserver le killfeed hôte/client, la sentry locale côté client, le traitement civil séparé, le score, les médailles et les buffs. Le provider autonome de buffs utilise les API natives : `lua/hudlist.lua`, `lua/hudlist_catalog.lua`, `lua/ky_buff_presentation.lua`. HUDList et GameInfoManager sont des références historiques, pas des dépendances d’exécution. Pas de modification de version, de publication ou d’installation en jeu dans cette passe.
