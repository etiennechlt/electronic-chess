# Mécanique (CadQuery)

Modèles paramétriques pilotés par `config/board.yaml`. Construction :

```bash
.venv/bin/python mechanical/build_all.py     # STL + STEP dans exports/ (versionnés)
.venv/bin/python mechanical/scenes.py        # rendus pour la doc (docs/images/)
.venv/bin/python mechanical/viewer.py        # vue 3D interactive (exports/plateau-3d.html)
.venv/bin/python mechanical/scenes.py --film-meshes media/pitch/commun/meshes  # maillages des films
```

Les films de présentation ([media/pitch](../media/pitch/README.md))
chargent les solides eux-mêmes : `--film-meshes` exporte en STL,
couche par couche et couleur par couleur, le plateau fin (base, trois
cellules, cartes, quatre quadrants, contreplaqué), la base chariot
sans son module et l'horloge avec sa barre à part, plus un
`manifest.json` (pivot de la barre). Ces maillages sont commités pour
rendre les films sans CadQuery ; les relancer après une modification
de la géométrie.

## Plateau 8 x 8 et horloge (ADR 0010)

- `plateau.py` : module plateau (contreplaqué à 128 points lumineux,
  quatre quadrants avec spirales, LED et bande de frontal), base fine,
  base chariot (CoreXY, ailes de capture, lisière), électronique sur
  empreinte commune, pièces. `assembly(cfg, gantry)` rend la liste des
  `Part` ; `exploded()` les écarte pour les vues éclatées.
- `clock.py` : boîtier de l'horloge à bascule (face inclinée, fenêtre
  d'écran, évidement de la barre, encodeur, grille, USB-C), fond,
  barre, bouton, intérieur. `horloge-boitier`, `horloge-fond` et
  `horloge-barre` s'impriment ; la barre est exportée à plat.
- `viewer_template.html` plus `viewer.py` : la vue interactive
  three.js, régénérée depuis les mêmes solides.
- Les cotes sont dérivées par `chessboard_calc/plateau.py` et
  épinglées par `tests/test_plateau.py` ; raisons dans la
  [note 10](../docs/notes/10-plateau-8x8-et-horloge.md).

Le rendu (`render_stl.py`) est un rasteriseur à tampon de profondeur
en numpy : occlusions exactes, sans OpenGL.

## Pièces de l'essai des boucles (ADR 0011)

`loop_rig.py` décrit les trois pièces imprimées de
l'[essai des boucles](../measurements/essai-boucles.md) et les fait
construire par SolidCraft, sans ouvrir sa fenêtre :

```bash
.venv/bin/python mechanical/loop_rig.py      # loop-rig/ et docs/images/loop-rig-parts.png (~5 s)
```

- `jig-base` et `jig-lid` : gabarit de bobinage. Le noyau donne le
  diamètre intérieur du disque, sa butée dans l'autre moitié la hauteur
  de l'enroulement. Trois fenêtres laissent passer le début du fil, la
  colle, puis de quoi pousser le disque dehors. Vis M3 x 30, écrou noyé.
- `test-base` : socle de la taille d'un pion, dont le fond place le disque
  à la hauteur qu'il aura dans une vraie pièce. Quatre encoches marquent
  ses axes.

`loop-rig/` contient les STL à imprimer, les STEP, et `loop-rig.sc`, le
modèle à ouvrir dans SolidCraft : chaque cote y porte un nom. Tout vient de
`cross_loops` et `gap` dans le yaml, et
`tests/test_loop_printed_parts.py` échoue si les fichiers ne suivent plus.
Pour dessiner l'image sur la puce graphique Intel, placer
`VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json` devant la
commande.

## Montage de l'essai des boucles, en 3D

`loop_rig_view.py` assemble le montage entier sur sa table et en tire les
trois images du plan d'essai :

```bash
.venv/bin/python mechanical/loop_rig_view.py  # loop-rig-assembled.sc et trois images (~2 min)
```

- `loop_breadboard.py` : le trou de chaque patte sur la platine d'essai.
  `tests/test_loop_breadboard.py` compare le circuit obtenu au schéma de
  câblage.
- `loop_rig_layout.py` : la place de chaque chose sur la table et le chemin
  des fils.
- `loop_rig_parts.py` et `loop_rig_nucleo.py` : la platine, les composants
  et la carte de mesure, aux cotes de leurs fiches techniques.
- `loop_rig_scene.py` : l'assemblage, et la recherche de pièces qui se
  traversent.
- `labelled_view.py` et `solidcraft_cli.py` : images légendées et appels à
  SolidCraft.

`loop-rig/loop-rig-assembled.sc` ne contient que les étapes du dessin, pour
rester léger : SolidCraft recalcule les formes à l'ouverture, en une
vingtaine de secondes. Chaque image porte l'empreinte de ce qu'elle montre,
et `tests/test_loop_rig_view.py` échoue si le yaml a changé depuis.

## Pièces de la maquette 2 x 2 (référence)

- `puck-<classe>-black` : pucks de test des 4 résonateurs bas de bande
  (pion, cavalier, fou, tour noirs). Alésage étagé par le dessous :
  logement bobine (2 mm), poche aimant ferrite ajustée, fente latérale
  pour le condensateur C0G et son accès de soudure. Impression tête en
  bas, 0,2 mm, sans support.
- `jig-core-d*` et `jig-washer-d*` : gabarits de bobinage, un par
  diamètre de bobine distinct. Le noyau donne le diamètre intérieur,
  les flasques l'épaisseur de 2 mm ; axe M3, encoche de sortie de fil.
  Monter le noyau dans une perceuse ou un petit tour, bobiner, coller
  au vernis, retirer la rondelle.
- `magnet-bracket-base` et `magnet-cup` : support d'aimant réglable
  sous la case S3 de la carte bobines. La platine se visse aux 4 trous
  M3 espacés de 34 mm, l'écrou central capture une vis M3 qui monte ou
  descend la coupelle porte-aimant (mesure 7 : distance de parking).

Quincaillerie : vis M3 x 8 (platine), M3 x 30 + 2 écrous (réglage),
entretoises M3 x 25 pour la carte bobines.

Les exports STL/STEP sont regénérés à la demande et ne sont pas
commités (`.gitignore`).

## Gabarit de perçage de la surface

`surface-template` reprend le contour de la carte bobines avec les
quatre trous de visserie et les deux points lumineux par case au
droit des LED de camp (ADR 0009). L'imprimer à plat (ou exporter le
DXF), le scotcher sur le contreplaqué et percer au travers ; les
points lumineux font `leds.light_hole_d_mm` (2,5 mm), à remplir
d'époxy translucide si l'on veut une surface affleurante.
