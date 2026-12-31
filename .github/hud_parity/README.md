# Audit de parité du HUD — interactions locales

Cet outil compare ce que le joueur peut lire **après le dernier appel du jeu**, avec puis sans remplacement du cercle. Il ne modifie ni KyoHUD, ni l’installation, ni les sources de référence. Rien sous `.github/` ne fait partie du mod distribué.

## Rejouer la référence R12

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

## Étendre et tester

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
