# KyoHUD – témoin de texture du sélecteur (diagnostic temporaire)

Ce mod SuperBLT indépendant n'est pas un correctif. Il ne contient pas KyoHUD et n'en remplace aucun fichier. Pas de hook, de collecte en continu ni de modification des panneaux natifs.

1. Jeu fermé, extraire le dossier `KyoHUDFiremodePixelProbe` de l'archive dans `PAYDAY 2/mods/`, **à côté** de `kyodev`.
2. Dans les raccourcis des mods, attribuer une touche à **KyoHUD : tester les sélecteurs**.
3. En partie, lorsque les dessins sont visibles sous le HUD, appuyer une fois, sans tirer ni changer d'arme. Une capture montrant le HUD joueur et les trois cases est utile. Un second appui ferme les cases. Pour désinstaller, retirer uniquement le dossier `KyoHUDFiremodePixelProbe` après avoir quitté le jeu.

Les deux premières cases utilisent la même texture native `hud_fireselector` (icône AUTO), le même fond blanc et la même fusion `mul`. Seule l'opacité change : **100 %** puis **0 %**. La troisième case (**VIDE**) n'a pas d'icône. Comparer les dessins, pas les légendes. Si la première case est vide, le témoin n'est pas concluant. Si un dessin reste dans la deuxième mais pas dans la troisième, Diesel dessine cette texture témoin malgré l'alpha nul. Cela ne suffit pas, seul, à attribuer les dessins sous le HUD à une feuille particulière.

Le journal SuperBLT `mods/logs/…_log.txt` contient un bloc `[KyoHUD][FiremodePixels]` par ouverture. Il donne l'arme sélectionnée, le badge KyoHUD et, pour les deux armes, les textures natives, le mode de fusion, la visibilité, les valeurs alpha, les positions en coordonnées HUD et le bail enregistré. Une valeur `?` est une lecture indisponible, pas un zéro. Les tests LuaJIT vérifient la collecte et l'isolation du témoin, pas les pixels produits par Diesel.
