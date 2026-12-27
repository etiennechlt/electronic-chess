# Montage d'essai des boucles, schéma de câblage

Schéma de la platine d'essai de
l'[essai des boucles](../../measurements/essai-boucles.md) : une Nucleo,
deux TC4427, six boucles bobinées à la main. Il n'y a pas de carte à
fabriquer, donc pas de fichier de circuit imprimé.

`loop-rig.kicad_sch` est produit par `tools/loopwiring.py` depuis
`cross_loops.rig` dans `config/board.yaml` : ne pas l'éditer, le
redessiner. `tests/test_loopwiring.py` vérifie que KiCad y relit
exactement le circuit du yaml, sans erreur électrique, et que la liste
d'achats du plan d'essai le couvre.

Pour câbler, suivre la [vue de la platine](../../docs/images/loop-rig-breadboard.jpg) :
le même circuit, trou par trou.
