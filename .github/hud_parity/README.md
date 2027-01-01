# Audit de parité du HUD — campagne R13

Cet outil compare, dans des états LuaJIT séparés, les informations produites par le jeu et ce qui reste lisible **après le dernier appel** avec KyoHUD. Il ne modifie ni l’installation ni les sources de référence. Rien sous `.github/` ne fait partie du mod distribué.

- Sans option : interactions locales R13.1, indépendantes des autres domaines et comparables à [R12](r12.json).
- Avec `--campaign` : mêmes interactions, puis les autres domaines jusqu’au cycle de vie et au chat de R13.9. Les observations réelles du jeu sont distinguées des ajouts propres au mod, par exemple le score.

## Prérequis et comparaison des interactions à R12

Depuis la racine du dépôt KyoHUD, dans Git Bash, avec Git, Python 3.10 ou plus récent et `lupa.luajit21`. Les exemples utilisent `uv` et Lupa 2.9 déjà en cache. Avec un environnement Python équipé, on peut appeler directement `python -B -X utf8`.

```bash
export KYOHUD_PD2_LUA='G:/PD2-Modding-Docs/Payday-2-LuaJIT-Complete'
export BLT28='G:/SteamLibrary/steamapps/common/PAYDAY 2/mods/base/req/core/Hooks.lua'
uv --offline run --with lupa==2.9 python -B -X utf8 .github/audit_hud_parity.py --compare .github/hud_parity/r12.json
```

Adapter les deux chemins à la machine. `KYOHUD_PD2_LUA` désigne la racine du clone, pas `lib/`. `BLT28` désigne le fichier du répartiteur SuperBLT, pas le dossier `base`. Utiliser uniquement des sources locales de confiance : le rejeu exécute du Lua. Il ne télécharge rien.

- Le clone PAYDAY 2 doit être à `e3753dc4c34489cfa9d20f51ee592bf612440d85`. Les fichiers consommés doivent être suivis et non modifiés. Une révision différente impose de requalifier les méthodes, les données et les scénarios, pas simplement de changer `PD2_REVISION`.
- [La référence compacte](r12.json) correspond au code KyoHUD de `c29e65c79cb5881745876d80bb73072652f35998`. L’outil lui-même est postérieur : lancer la commande sur la branche qui contient l’audit. Le code KyoHUD mesuré est celui du **répertoire de travail**. `context` distingue le commit, les modifications locales des entrées, leur empreinte `runtime_sha256`, le moteur et l’empreinte de `Hooks.lua`.
- Les résultats locaux sont `.hermes/reports/hud-parity/report.md` et `report.json`. Ils sont remplacés à chaque exécution ; utiliser `--output` pour conserver des passes séparées. Git ignore ce dossier.

| Code | Signification |
|---|---|
| `0` | Aucune perte mesurée parmi les signaux éprouvés. Les lignes manuelles restent ouvertes. |
| `1` | Au moins une perte confirmée hors moteur, même si elle existait déjà dans la référence. |
| `2` | Audit ou comparaison incomplet : consulter `errors` ou la sortie d’erreur. Ne pas adopter cette passe comme référence. |

**Sur R12, le résultat attendu est `1` avec zéro changement par rapport à `r12.json`** : 11 scénarios, 56 observations par configuration et 23 signaux. Les 8 tests témoins sont réexécutés par la commande, pas déduits d’un ancien journal.

| Statut | R12 | Lecture |
|---|---:|---|
| `verified` | 7 | Information vérifiée sur les primitives ou événements observés hors moteur. |
| `native` | 9 | L’information reste assurée par le jeu, y compris au repli. |
| `loss` | 2 | Le témoin vanilla est qualifié ; KyoHUD perd une distinction attendue. |
| `intentional` | 3 | Écart documenté et vérifié : icônes de geste et remplacement des deux animations de fin. |
| `in_game` | 1 | Lisibilité, contraste et superposition à vérifier dans Diesel. |
| `uncovered` | 1 | VR non rejouée. Une mesure automatisée sans preuve reçoit aussi ce statut et rend l’audit incomplet. |

### Les deux écarts à reproduire

1. **P1 `deploy.threshold`** — Pour le sac de soins, activer le mode `tap`, l’affichage de la consigne et un seuil de 1 s. Maintenir la touche sur une zone autorisée puis refaire l’essai sur une zone interdite. Au changement de consigne, le jeu écrit la validité, la largeur puis le nouveau texte blanc. Comparer `tap_good.at` et `tap_bad.at` : seul le cercle vanilla continue à différencier les deux poses. Le rouge revient au pas suivant. Ce constat ne mesure pas une durée à l’écran.
2. **P2 `deploy.gauge`** — En mode normal, comparer `deploy.valid`, `deploy.invalid` et `deploy.restored`. Le rejeu fixe la progression à 50 % et ne change que la validité. Le cercle change de texture ; la piste et le remplissage KyoHUD conservent leurs couleurs. L’avertissement rouge reste lisible dans ce cas. C’est le même repère manquant que pour P1, mais le texte compense encore la perte.

## Lire et comparer les preuves

Le Markdown classe les pertes par impact, puis relie chaque signal aux conditions `S…`, aux méthodes vanilla `V…`, au chemin KyoHUD et au test. Dans le JSON, partir de `signals[].id`, puis de `points` et `observations`. Pour chaque point, comparer `samples.vanilla[point]` et `samples.kyohud[point]` : `received` et `published` décrivent les entrées, pas le résultat. Inspecter les textes, couleurs, cadres, opacités héritées, surfaces retirées et `effects`. La fin du maintien, une demande et la réussite réelle d’une action sont trois événements différents.

Les champs `chevauchement consigne` et `chevauchement icône` indiquent les autres éléments qui recouvrent leur rectangle dessiné. Le contrôle utilise l’encre des textes, pas toute la largeur de leur panneau ; deux bords qui se touchent ne se recouvrent pas. Il porte sur les 40 consignes visibles de chaque configuration et les 31 icônes KyoHUD de R12, repli natif compris pour les consignes. Il ne simule ni les pixels transparents des textures ni les autres blocs du HUD.

```bash
uv --offline run --with lupa==2.9 python -B -X utf8 .github/audit_hud_parity.py --output .hermes/reports/hud-parity/avant --snapshot .hermes/reports/hud-parity/avant/reference.json
uv --offline run --with lupa==2.9 python -B -X utf8 .github/audit_hud_parity.py --output .hermes/reports/hud-parity/apres --compare .hermes/reports/hud-parity/avant/reference.json
```

`--snapshot` crée un **nouveau fichier uniquement**. Ne pas remplacer `r12.json` pour faire disparaître un écart. `--compare` accepte aussi le `report.json` d’une autre passe. La révision vanilla et l’empreinte de `Hooks.lua` doivent correspondre. `comparison.changes` distingue ajouts, suppressions, statuts, impacts et changements de contrat ou de mesures à statut identique. Un signal retiré ou une mesure automatisée redevenue manuelle rend la comparaison incomplète. Les empreintes compactes portent sur les preuves par signal, pas sur tous les pixels ni toutes les données brutes ; conserver le rapport complet pour examiner les valeurs d’origine.

## Campagne R13.1 à R13.9

Avec les deux variables ci-dessus, utiliser un répertoire neuf pour chaque comparaison. Ne pas prendre la référence des seules interactions pour une référence de campagne. Pour éviter la lecture d’un ancien `.pyc`, pointer `PYTHONPYCACHEPREFIX` vers un chemin de cache neuf avant chaque commande (`-B` empêche seulement l’écriture).

```bash
base=.hermes/reports/hud-parity/r13
uv --offline run --no-project --with lupa==2.9 python -B -X utf8 .github/audit_hud_parity.py --campaign --output "$base/avant" --snapshot "$base/avant/reference.json"
uv --offline run --no-project --with lupa==2.9 python -B -X utf8 .github/audit_hud_parity.py --campaign --output "$base/apres" --compare "$base/avant/reference.json"
uv --offline run --no-project --with lupa==2.9 python -B -X utf8 -m unittest discover -s .github -p 'test_hud_parity*.py' -v
```

[La campagne](campaign.py) exige un clone de référence propre sous `lib/` et `core/`. Elle contrôle les références et l’empreinte des entrées KyoHUD (`mod.txt`, Lua, menus, localisations). `context.modules` et `context.relays` décrivent le sous-ensemble des interactions, pas une exécution intégrale du manifeste. L’empreinte du mode sans option se limite à ses propres entrées.

| Lot | Contrats rejoués | Signaux | Points par configuration |
|---|---|---:|---:|
| R13.1 | Perceuse, pose, validité au seuil, annulation et fin | 23 | 56 |
| R13.2 | Chute, état fatal, aide, garde à vue et échange | 6 | 48 |
| R13.3 | Équipiers : ordre de réception, zéro, identité et réattribution | 2 | 20 |
| R13.4 | Horloge, file centrale et sens du compteur d’objectif | 3 | 34 |
| R13.5 | Vagues, otages, Winters et point de non-retour | 3 | 30 |
| R13.6 | Détection, retour furtif, confirmation, sons demandés et pager | 5 | 43 |
| R13.7 | Dialogue, maintien, chat, buffs, pied des cartes et score | 3 | 39 |
| R13.8 | Tirs hôte/client, tourelle, civil, cumul et médailles | 4 | 48 |
| R13.9 | [Cycle de vie](lifecycle.py) et [relais du chat](handoff.py) | 4 | 70 |
| **Total** | **20 méthodes témoins distinctes** | **53** | **388** |

Un point peut alimenter plusieurs signaux. `context.scenes` compte les 11 séquences d’interaction puis les 27 scénarios distincts au sein des domaines supplémentaires, pas les textes `S…` du Markdown, les variantes internes ou les machines Lua. Par exemple, les deux formats ultralarges partagent un scénario, mais ont des points et verdicts séparés. Les deux lignes manuelles `interaction.diesel` et `interaction.vr` n’ont pas de points.

Le témoin doit être une méthode de test découverte et réussie, pas un nom de classe, une préparation, un test ignoré ou une suite vide. Un échec de fin de classe invalide ses témoins. Sans référence valide ou mesure requise, la ligne ne prouve aucune perte et l’audit renvoie `2`. Un chrono mesuré hors cadre, lui, reste une perte si le témoin est valide. Une mesure non sérialisable est rejetée avant son insertion dans le rapport. Les [contre-épreuves](../test_hud_parity_integrity.py) interdisent de constituer une référence à partir d’une passe incomplète.

Pour le chat, le pied du HUD et la récompense du pager, le banc exige un résultat booléen explicite des lecteurs de visibilité et de recouvrement. Une collision mesurée, une équipe cachée ou une carte transparente restent détectables. Une exception du lecteur ou l’absence de ce résultat interrompt le rejeu (`2`, sans référence), même si le message d’erreur ressemble à celui d’une collision. Les appels directs des tests R12 gardent leurs assertions.

### R13.9 : ce que le banc distingue

- `life.host` et `life.client` : callbacks du menu, relecture des booléens désactivés dans une sauvegarde en mémoire, styles et modes, chute, résolution aller-retour, rechargement de `core.lua`, redémarrage, lobby et nouveau gestionnaire. Vérifier la série séparément du score, du record et du premier kill. Ni changement de langue à chaud ni redémarrage du processus Diesel.
- `chat.relay` et `chat.stock` : un tiers reprend la méthode de mise en page de l’instance pendant la saisie. Observer la zone encore qualifiée sans reprendre la méthode, conserver le brouillon, les historiques et un seul envoi, puis vérifier restitution, reconstruction et fondu. Le tiers simulé appelle le calcul du jeu ; ce n’est pas une garantie pour une classe ou des panneaux remplacés.
- [Contrôles supplémentaires](../test_hud_parity_lifecycle.py) : croiser rôle, français/anglais et mode ; faire varier séparément les formats 16:9, 16:10, 21:9 et 32:9, l’échelle 0,95/1,05, le style et le chat. Ces vérifications n’ajoutent pas de points au tableau. La rangée basse et la première ligne restent fixes pendant le maintien, les messages, la saisie et le fondu. La deuxième ligne peut recouvrir les buffs. Le chat peut croiser les deux : `clear` contrôle les autres surfaces, `buff_overlap` relève séparément les intersections avec les cellules fixes. La lisibilité de la superposition et le contraste restent à vérifier dans Diesel.

Les limites propres à chaque domaine figurent dans `report.md`. Les polices, les animations, le son entendu, le transport réseau réel, les autres HUD et les performances exigent une vérification dans PAYDAY 2 avec SuperBLT. Voir aussi les [captures facultatives de KyoDebug](../kyodebug/README.md).

## Étendre et tester les interactions locales

1. Dans [replay.py](replay.py), retrouver les vrais producteurs, données et méthodes. Vérifier leurs signatures et le sous-ensemble des scripts dans `mod.txt`. Ajouter une séquence à `SCENES` ou compléter une scène ; chaque `scène.étape` doit être unique et référencée. Les deux configurations utilisent des états LuaJIT distincts. Garder les transitions d’un même geste sur le même HUD.
2. Dans [interaction.lua](interaction.lua), observer les primitives et leurs parents après les appels, sans utiliser le verdict interne du rendu. Distinguer une valeur nulle, `false`, une absence et un retrait. Ne pas importer de code ou d’assets du jeu dans le dépôt.
3. Dans [interaction.py](interaction.py), définir un `Signal` avec source, acteur, horloge, distinction, retrait, repli, impact et reproduction. Une mesure doit d’abord qualifier le témoin vanilla. Pour un instant de maintien supplémentaire, inscrire la durée, la progression et le texte du chrono attendus dans `DRILL_POSITIONS` ou `DEPLOY_POSITIONS`. Ne pas déduire ces valeurs du rendu observé. Pour un autre bloc, séparer ses scènes, son hôte et son catalogue ; conserver les contrats de [model.py](model.py) et la comparaison de [report.py](report.py). Adapter explicitement le point d’entrée et le rapport à ce nouveau périmètre.
4. Dans [test_hud_parity.py](../test_hud_parity.py), relier la mesure à une méthode de `InteractionReplay`. Prouver le cas correct puis injecter un défaut dans une VM isolée avec `before_read` et `through`, au point précis, sans modifier l’entrée ni le code livré. Vérifier aussi le retour au natif et la disparition. Un témoin absent, ignoré ou en échec ne valide rien.

```bash
uv --offline run --with lupa==2.9 python -B -X utf8 -m unittest discover -s .github -p test_hud_parity.py -v
```

Les tests de régression sont distincts des témoins de la commande. Ils retirent aussi, un par un, les éléments lisibles des observations et simulent le retour d’une ancienne consigne sur l’autre canal. Sur R12, cela représente 196 retraits isolés et 112 réapparitions. Ces contrôles sur les observations complètent les défauts injectés directement dans les primitives Lua. Au seuil du mode `tap`, le contrôle accepte une consigne de relâchement rouge sur l’un ou l’autre texte, ou une jauge distincte. Un ancien libellé, une consigne doublée ou masquée ne suffisent pas.

Sans les deux variables, les tests qui dépendent des références sont ignorés et la commande d’audit renvoie `2`. Un `OK` accompagné de tests ignorés ne valide donc pas le rejeu.

**Limites.** Joueur local `PlayerStandard` sur bureau, perceuse bloquée et sac de soins. Le contexte `lib/managers/hudmanagerpd2` est chargé partiellement, dans l’ordre du manifeste. Le panneau simulé mesure 1280 × 720 ; traductions et métriques de test. Pour la jauge actuelle, un écart RVB inférieur à `0,005` sur chaque canal est ignoré comme dans `M._paint` : ce n’est pas un seuil de perception. Une autre représentation de la validité demandera sa propre preuve. Les appels sonores et réseau ne prouvent pas leur réception. Ni les autres blocs, ni les autres états joueur, pairs, IA, mods, langues, résolutions ou performances ne sont validés ici. La vérification visuelle finale se fait dans PAYDAY 2 avec SuperBLT.
