# 07. État de référence et chemin vers le prototype réel

Dernière mise à jour : 27/12/2026 (point de reprise ; le reste date du
07/09/2026 et décrit le plateau en quadrants). Ce qui est vrai ici est vérifiable
en régénérant ([runbook](08-regenerer.md)) ; les chiffres sont ceux
imprimés par les builds de référence commités.

## Point de reprise au 27/12/2026 : à lire en premier

**La conception a changé.** L'[ADR 0011](../adr/0011-boucles-croisees-tuiles-passives.md)
remplace les quadrants par des boucles croisées sur quatre tuiles
passives et une seule carte active, sans aimants ni chariot, pour un
coût visé de 150 EUR (plafond 180). Elle ne vaut que si
l'[essai des boucles](../../measurements/essai-boucles.md), bobiné à la
main sur neuf cases, réussit. **Tout ce qui suit cette section, phases
et lots compris, décrit l'ancien plateau** et ne se commande pas.

### Où en est l'essai

| Élément | État |
|---|---|
| Plan, achats, critères B0 à B6 | [écrit](../../measurements/essai-boucles.md), chiffres épinglés par les tests |
| Programme de la Nucleo | [`firmware/loops`](../../firmware/loops/README.md), compile en CI ; jamais chargé sur une vraie carte |
| Séance guidée et verdicts | `measurements/loops.py`, répétition `run --simulate` réussie |
| Modèle | `chessboard_calc` (`crossloops`, `looprig`, `loopfield`, `winding`) ; valeurs dans la section `cross_loops` du yaml |
| Câblage et pièces imprimées | [`hardware/loop-rig`](../../hardware/loop-rig/README.md) et [`mechanical/loop-rig`](../../mechanical/README.md), rien d'imprimé |
| Montage en 3D | [images dans le plan](../../measurements/essai-boucles.md), dont la platine d'essai à recopier trou par trou ; rien de câblé |
| Achats | rien de commandé à cette date |

**Rien n'a encore été mesuré sur du matériel réel.**

### La suite, dans l'ordre

1. Commander et imprimer (plan, section 2 et suivantes).
2. À l'arrivée de la Nucleo, avant tout câblage : charger
   `firmware/loops/build/loops.bin` (non versionné, `make -C
   firmware/loops` le reconstruit) et vérifier qu'elle répond, comme le
   décrit la fin du [README du programme](../../firmware/loops/README.md).
3. Construire les boucles, bobiner **un seul** pion noir et lire son
   facteur Q avec `loops.py tune black_pawn`. Sous le critère B0, revoir
   le disque avant de bobiner les six autres. Le roi blanc est le plus
   faible en simulation : le mesurer ensuite.
4. Faire la séance complète (`loops.py run`), puis décider selon la
   section 7 du plan et `rapport.md`. Un rapport signal sur bruit entre
   20 et 30 dB passe B1 mais ralentit la lecture du plateau : en
   discuter avant de dessiner la carte principale.
5. Seulement après la réussite : tuile, carte principale, puis retrait
   de l'ancienne conception, sur liste exacte et validée. `docs/serie/`
   et `mechanical/chessboard.sc` se gardent.

### Points à trancher

- **Deux plans d'essai coexistent** : celui-ci, et la maquette Hall +
  RFID de la [note 25](25-maquette-hall-rfid.md), validée le 12/10/2026
  avant l'ADR 0011 et fondée sur des aimants que l'ADR 0011 supprime.
  Proposition, à confirmer : essai des boucles d'abord, maquette Hall
  seulement s'il échoue.
- Les points ouverts de l'ADR 0011 : bruit, métal sous le plateau, coût
  sans devis, liaison entre tuiles, variante d'ESP32.

### Repères git

- `avant-boucles` : dépôt avant ce travail. `plateau-quadrants` : dernier
  état du plateau en quadrants avant la note 24.
- Sur le poste de travail seulement : une remise git (« Modifications
  KiCad locales du 26/12/2026 », où `brain.kicad_pcb` a tous ses
  composants en double, à ne pas réappliquer sans tri), et deux éléments
  non commités, `analog-board-gerbers/` et `coil-board/log.txt`, dans
  `hardware/mockup-2x2/`.

## Ce qui est fait (phase 0 et phase 1 conception)

| Livrable | État |
|---|---|
| Calculs `chessboard_calc`, yaml, ADR 0001 à 0009 | complets, épinglés par les tests |
| Carte bobines (4 couches, spirales, passive : LED coupées par `leds.fitted`) | carte du pilote simple du 07/10/2026 : DRC KiCad zéro, gerbers et empreinte commités, [fiche du pilote](../bom-pilote.md) |
| Carte analogique (chaîne complète + tampon LED) | générée : 499 pistes, 259 vias, DRC zéro, 12 raccords de finition posés |
| Firmware Nucleo G474 | compile en CI, deux voies, calibration flash, pilote LED |
| Mécanique CadQuery | pucks, gabarits de bobinage, support aimant, gabarit de perçage bois, STL/STEP exportés |
| Protocole de mesure | M1 à M11, gabarits CSV, notebook d'analyse |
| Approvisionnement | fiche comparée Europe/Asie, prix datés, quatre commandes conseillées |
| Qualité | 66 tests verts, couloir bloquant en CI, ruff propre |

## Pivot du 02/09/2026 (ADR 0010) et état au 03/09/2026

La maquette 2 x 2 n'est plus construite : le plateau 8 x 8 est conçu
directement en quadrants 4 x 4, avec un module plateau invariant et
deux bases interchangeables (fine, ou chariot en option), des cellules
plates, un cerveau à MCU soudé, un emplacement ESP32-S3 et Pi, et une
horloge à bascule séparée en BLE.

Fait : yaml (sections `plateau` et `clock`, `gap.air_mm`, batterie
plate, p = 50 figé), géométrie dérivée et tests, modèles CadQuery du
plateau et de l'horloge avec STL et STEP versionnés dans
`mechanical/exports/`, rendus et vue 3D interactive, ADR 0010 et
[note 10](10-plateau-8x8-et-horloge.md) ; quadrant complet (spirales,
échappées, LED, distribution, FPC, frontal placé et routé) ; cerveau,
puissance, moteurs et horloge générés par `tools/boardgen`
([note 11](11-cartes-du-plateau.md)) ; firmware du cerveau compilé,
pont radio et horloge écrits contre ESP-IDF, protocole fixé
([note 12](12-protocole.md)) ; guide d'ouverture, de vérification et
de test ([note 13](13-revue-et-verification.md)).

## Décision de phasage

**Phase 1 : tout doit fonctionner sans chariot.** Base fine, module
plateau, cerveau, puissance, horloge, firmware et application. Le
chariot (base chariot, carte moteurs, ailes de capture, actionneur
d'aimant, arbitre de déplacement) est la **phase 2** et ne commence
qu'une fois la phase 1 jouable de bout en bout. Ce qui est déjà conçu
pour le chariot (carte moteurs, base chariot, nappe vers le cerveau,
interlock) est conservé tel quel et n'est ni commandé ni testé avant.

## Phase 1, dans l'ordre

Chaque lot a un critère de sortie ; on ne passe au suivant qu'une
fois le critère tenu. L'ordre n'est pas arbitraire : chaque lot
dépend du précédent et coûte de plus en plus cher à reprendre (une
relecture est gratuite, une carte recommandée coûte trois semaines et
une centaine d'euros, un bobinage refait coûte une soirée).

### 1. Revue des cartes

**Quoi.** Ouvrir les quatre projets de la phase 1 dans KiCad 9
(quadrant, cerveau, puissance, horloge), lancer le DRC, fermer à la
main les nets que le routeur a laissés ouverts (8, 25, 10 et 6),
relire les brochages marqués « à vérifier » contre les fiches
techniques, confirmer les vias d'éventail de 0,45 mm chez le
fabricant ou les remplacer, compléter les codes LCSC.
Méthode : [note 13](13-revue-et-verification.md), sections 1 et 2.

**Pourquoi.** Les cartes sortent d'un générateur qui garantit la
cohérence schéma-PCB, les valeurs dérivées du yaml et l'isolement de
ce qui est tracé, mais pas trois choses : ce qui n'est pas tracé (les
nets ouverts), ce que les bibliothèques KiCad ne savent pas (les
fonctions alternatives du STM32, l'application type des BQ, le sens
des câbles), et ce que le fabricant accepte (vias). Une erreur de
brochage découverte après commande se répare au fil volant au mieux,
par une nouvelle commande au pire. C'est le lot le moins cher et
celui qui évite les reprises les plus chères.

**Sortie.** Zéro erreur DRC, zéro net ouvert, liste des « à vérifier »
cochée, BOM avec un code LCSC ou une source par ligne.

**État au 03/09/2026.** Revue faite ([note 14](14-revue-des-cartes.md)) :
brochages relus, huit erreurs bloquantes corrigées dans les générateurs
(court-circuit GND/5VA du schéma du quadrant, FET d'entrée et de
protection de la carte puissance, réseau de température et consignes
de charge, UART de l'ESP32, rétroéclairage et lecture de charge de
l'horloge), DRC KiCad ramené aux nets ouverts et à la sérigraphie,
outil `tools/drc.py` et test netlist contre circuit ajoutés. Reste :
fermer les nets ouverts, trancher le LDO 5VA, la CTN des cellules, le
plafond de luminosité et le type des nappes, confirmer trois points sur
les fiches, compléter les codes LCSC.

**Complément du 17/09/2026.** La fermeture de la carte de banc
([note 19](19-cerveau-et-banc-nucleo.md)) a montré que le bilan de
`boardgen` sous-comptait les nets ouverts (couloirs de sortie sans
cuivre, pastilles rondes, voir la
[note 04](04-routeur-et-garanties.md)) ; le cœur est corrigé et
vérifie désormais la connexité exacte. Cerveau, puissance, moteurs et
horloge ont été générés avant : à régénérer avec le runbook, relire
leurs nets ouverts, puis `tools/drc.py`.

**Complément du 18/09/2026.** La comptabilité de connexité n'existe
plus qu'en un exemplaire (`tools/quadgen/connect.py`), importée par
les deux générateurs, et la bande de frontal du quadrant a été
reroutée dessus : bus réespacés pour qu'un via puisse les atteindre,
plan de masse à la place du bus de masse, prises des cellules et
sorties de la chaîne LED dessinées dans le générateur
([note 04](04-routeur-et-garanties.md)). Le quadrant 2 x 2 passe de
117 éléments non connectés au DRC à sept, puis à **zéro** : les sept
demandaient des passages hors de portée du routeur (un chas de
0,475 mm dans le champ d'échappées du connecteur, deux nappes longues
comme la bande, quatre pastilles que les rails analogiques enjambent,
une crique du plan de masse) et sont tracées dans
`tools/quadgen/hand.py`, avant le routage, donc redessinées et
vérifiées à chaque build. Bilan dans son
[README](../../hardware/quadrant-2x2/README.md). Le quadrant 4 x 4 a
été régénéré le 20/09 avec la même comptabilité, les masses en premier
et la passe de finition : 47 nets ouverts, 52 éléments non connectés au
DRC, tous expliqués par trois champs d'échappées que rien ne traverse
(les deux multiplexeurs LFCSP face à face, les décodeurs à une rangée
de vias, la colonne d'amplification). Le lot des éventails à la main a
été fait les 20/09 et 04/10 (multiplexeurs tournés et empilés avec
leurs seize entrées dessinées, décodeurs et amplificateurs échappés
sous leur boîtier, étage de sortie à la liaison, rip-up par recherche
du mur) : 24 nets ouverts au build commité, pour une cause désormais
mesurée, la capacité de la bande de 20 mm dans les rangées de ses
cellules et sous les décodeurs. Les options restantes sont des
décisions de conception ([note 04](04-routeur-et-garanties.md)). Bilan
dans son [README](../../hardware/quadrant/README.md).

La revue du routage contre les règles de la profession
([note 21](21-routage-et-regles-de-l-art.md)) avait laissé deux points à
trancher avant la commande. La garde des trous de fixation est tranchée :
montage en nylon, vis, écrous et rondelles, la carte ne change pas. Le
rapprochement du découplage a été écrit, essayé en trois variantes et
mesuré : il gagne de 12,3 à 2,9 mm sur le pire cas, mais chaque
déplacement rouvre deux à trois liaisons, la bande étant saturée. Il est
donc reporté à la révision des quatre quadrants, où la bande est
retracée de toute façon ; la recette est dans la note 21. Les autres
écarts sont assumés et expliqués dans la note.

### 2. Simulation

**Quoi.** Lancer `chain-spice.cir` (AD8421 puis Sallen-Key) et écrire
le banc SPICE de la cellule d'excitation et d'amortissement (bobine
de case 16 µH, AO3400A, roue libre SS34FL, écrêteurs BAV99, 330 ohms
devant le mux) : impulsion de 100 ns environ, retour à zéro, tension
vue par le mux. Méthode : note 13, section 3, et le skill `spice` pour les bancs
automatiques sur les sous-circuits détectés ([note 15](15-skills-embarques.md)).

**Pourquoi.** La chaîne a été validée sur la maquette mais ses
valeurs ont été reprises dans un nouveau schéma : une relecture par
simulation coûte une heure et attrape une erreur de recopie. La
cellule n'a jamais été simulée avec ses composants définitifs ; c'est
elle qui décide si l'impulsion excite bien le résonateur sans
saturer ni casser le mux (le ADG1607 tolère peu au delà de ses rails),
et le seul moyen de le savoir avant d'avoir la carte est de la
simuler. Une cellule mal dimensionnée touche seize fois par quadrant,
donc soixante-quatre fois.

**Sortie.** Gain plat de 200 à 650 kHz avec les coupures attendues ;
sur la cellule, pic d'excitation dans la plage prévue par la note 01,
amortissement complet avant la fenêtre de mesure, aucune tension hors
rail à l'entrée du mux.

### 3. Commande et fabrication

**Quoi.** Exporter les gerbers avec `tools/gerbers.py` (il refuse
toute carte dont le routage n'est pas fermé), commander quatre
quadrants (4 couches, assemblés), un cerveau (4 couches), une carte
puissance et une horloge (2 couches) ; acheter les trois cellules
plates, les aimants ferrite, le fil, le feutre ; imprimer les pièces
de `mechanical/exports/` (socle fin, contreplaqué gabarit, pucks,
gabarits de bobinage, boîtier d'horloge) ; percer le contreplaqué avec
`surface-template`. Pas de carte moteurs ni de base chariot.
Méthode : note 13, section 4, avec les skills `release-pcba-fabrication`
(version figée, empreintes de hachage, manifeste) et
`operate-jlcpcb-order` (devis, appariement, aperçu de placement,
panier) de la [note 15](15-skills-embarques.md).

**Pourquoi.** C'est le point de non-retour financier, d'où sa place
après la revue et la simulation. Commander les quatre quadrants d'un
coup est délibéré : c'est le même fichier, le prix marginal est
faible, et un quadrant seul suffit aux mesures pendant que les trois
autres attendent. Le contreplaqué et les impressions se lancent en
parallèle parce qu'ils ne dépendent pas des cartes et que leur délai
est le plus long après celui du fabricant.

**Préalable (07/09/2026).** Demander le devis JLCPCB du quadrant tel
quel (220 x 200 mm, 4 couches, cinq pièces au minimum) avant de
commander ou de redécouper : la réflexion sur le coût des cartes, les
tuiles 100 x 100 et le quadrant intelligent, et l'ordre des décisions
sont dans la [note 16](16-cout-des-cartes.md). Le choix différentiel
vrai contre single-ended (ADR 0004) passe avant tout chiffrage.

**État au 19/09/2026.** L'audit avant commande est fait, carte par
carte, et il tient dans la [note 23](23-commande-jlcpcb.md) : deux
cartes sont commandables en l'état, le **quadrant 2 x 2** et le
**banc**, en cartes nues, cinq exemplaires, avec leurs archives
vérifiées par empreinte. Les quatre cartes de la phase 1 ne le sont
pas : 23 liaisons ouvertes sur le cerveau, 12 sur la carte puissance,
11 sur l'horloge, et le quadrant 4 x 4 n'a pas été régénéré depuis que
la comptabilité de connexité est exacte. Leur routeur n'a ni la passe
de finition ni le labyrinthe qui ont fermé la carte analogique : les
brancher sur `boardgen` et `quadgen` est le lot suivant. Deux points de
fabrication tranchés au passage : les vias d'éventail de 0,45 mm
passent chez JLCPCB (minimum 0,25 mm en quatre couches), et le cuivre
interne demande une décision, l'empilement standard donnant 0,5 oz là
où le modèle de spirale suppose 1 oz (ESR +50 %, Q d'un tiers plus
bas, chiffres dans la note 23). Les codes LCSC manquants (dont le
multiplexeur ADG1607) restent le seul obstacle à un ordre
d'assemblage, d'où les cartes nues.

**État au 20/09/2026.** Le cerveau est fermé : routage sans net
ouvert, DRC de KiCad sans élément non connecté ni erreur, archive
`brain-gerbers.zip` et empreinte commitées ; il rejoint le quadrant
2 x 2 et le banc parmi les cartes commandables nues. Ce qui l'a fermé
(éventails et VBAT dessinés à la main, nets de liaison routés en
premier, masses en premier, rip-up et reroutage, passe de finition)
est dans la [note 04](04-routeur-et-garanties.md) et vaut pour la
puissance et l'horloge, non reconstruites depuis. Le quadrant 4 x 4,
régénéré, reste à 47 nets ouverts pour une cause qui lui est propre,
trois champs d'échappées que rien ne traverse, et n'a pas d'archive :
ses éventails à la main sont le lot suivant, un à deux jours.

**État au 04/10/2026.** Le quadrant 4 x 4 est passé de 47 à 24 nets
ouverts par les éventails et échappées dessinés à la main et un rip-up
qui cherche le mur ; le reste est un écart de capacité de la bande,
mesuré voie par voie, qui demande une décision (bande de 24 mm, six
couches ou cellule allégée, [note 04](04-routeur-et-garanties.md)).
Toujours pas d'archive pour lui ; le 2 x 2, le banc et le cerveau
restent les cartes commandables.

**Sortie.** Tout le matériel de la phase 1 reçu et inventorié contre
la BOM, pièces imprimées ajustées à blanc dans le socle.

### 4. Bring-up électrique

**Quoi.** Dans l'ordre de la note 13, section 5 : quadrant hors
tension (continuité des bus, absence de court, chaque bobine mesurée),
cerveau seul sous USB-C (rails 5 V, 3,3 V, 5VA, courant au repos,
console série), quadrant sur le cerveau (scan d'un quadrant, CSV), LED
(camps allumés, chaîne des quatre quadrants), carte puissance d'abord
sous alimentation de laboratoire limitée en courant puis sur cellules
avec charge USB-C PD, en lisant l'INA219 et le BQ76920.

**Pourquoi.** Chaque étape n'alimente qu'un sous-ensemble et ne peut
détruire que lui : une bobine en court ou un rail inversé se voient
au multimètre avant de coûter un circuit intégré. Le cerveau seul
avant le quadrant isole les problèmes de rail de ceux de mesure. La
carte puissance passe en dernier et sous limitation de courant parce
que c'est la seule qui peut mettre le feu : un BQ76920 mal câblé sur
des cellules lithium ne pardonne pas. Le firmware du cerveau expose
déjà tout ce qu'il faut pour ce lot (commandes `h`, `1` à `4`, `l`,
`o`), donc il ne demande aucun développement.

**Sortie.** Un quadrant scanne ses 16 cases avec un SNR positif sur
un puck de test, les 128 LED répondent, le pack charge et se protège
(coupure sur sous-tension et surintensité vérifiée à la charge
factice).

### 5. Mesures M1 à M11 et calibration

**Quoi.** Dérouler le [protocole](../../measurements/protocol.md)
écrit pour la maquette, le quadrant remplaçant la carte bobines et le
cerveau la Nucleo : Q à vide et avec ferrite, SNR, séparation des 12
classes, dispersion entre cases et entre pucks, tenue au bois, bruit
des LED, comparaison des deux voies d'extraction. Puis calibrer les
12 classes en flash sur les 64 cases et remplir le tableau de
synthèse.

**Pourquoi.** Le projet repose sur une hypothèse physique (un
résonateur passif sous aimant ferrite reste discriminable à travers
7 mm de bois et d'air) qui n'a été que calculée. M2 est la mesure
décisive : si le Q chute trop avec la ferrite, il faut revoir les
classes ou l'aimant avant tout le reste. M4 à M6 donnent les marges
réelles de calibration, M9 choisit la voie d'extraction que le
firmware gardera, M11 dit si les LED peuvent rester allumées pendant
la mesure. Faire ces mesures sur le matériel définitif, et non plus
sur une maquette, évite de valider une chose pour en construire une
autre.

**Sortie.** Tableau M1 à M11 rempli, chaque pièce identifiée sur
chaque case avec la marge de séparation attendue (au moins 2,4
largeurs de raie), voie d'extraction choisie.

### 6. Firmware du cerveau

**Quoi.** Ajouter à `firmware/board` ce qui manque pour jouer :
l'arbitre (génération des coups légaux, roque, promotion, prise en
passant, détection du coup joué à partir de deux scans), les messages
de partie `B`, `M`, `F`, `S` de la [note 12](12-protocole.md), l'I2C
vers la carte puissance (jauge, tensions de cellule, extinction
propre), le buzzer, les LED d'état, le bouton, l'aide au coup par les
LED de case.

**Pourquoi.** Après le lot 5 le plateau sait lire ; il ne sait pas
encore jouer. L'arbitre vient avant la radio parce que le cerveau
doit rester maître de la partie sans horloge ni réseau (décision de
l'ADR 0010) et parce que le protocole de la note 12 ne transporte que
ce que l'arbitre produit. Le développer sur une mesure calibrée, et
non sur des valeurs simulées, évite d'écrire une détection de coup
pour des données qui n'existent pas.

**Sortie.** Une partie humain contre humain jouée sur le plateau seul,
coups illégaux refusés et signalés par les LED, position finale
correcte à l'export FEN sur la console.

### 7. Pont radio, horloge, application

**Quoi.** Première compilation ESP-IDF du pont et de l'horloge
(`firmware/esp32`), appairage BLE, échange des lignes `N`, `C`, `T`,
`R`, puis WiFi et client Lichess Board sur le pont (`X` pour le coup
adverse, `L` pour l'aide), et l'interface minimale sur l'horloge
(cadences, mode, appairage).

**Pourquoi.** Ce lot ne touche ni au plateau ni au cerveau, qui sont
alors stables et testés : tout ce qui casse ici est côté radio, ce
qui rend le débogage simple. L'horloge d'abord parce qu'elle est
autonome (une seule liaison, un protocole texte lisible au terminal),
Lichess ensuite parce que l'API impose une authentification et une
gestion de session qu'il vaut mieux mettre au point une fois le reste
figé.

**Sortie.** Partie en cadence Fischer avec l'horloge, partie en ligne
jouée jusqu'au bout contre un adversaire distant, reconnexion propre
après coupure BLE.

### 8. Assemblage final

**Quoi.** Base fine complète (cartes et cellules sur leur empreinte,
nappes FPC, interrupteur, USB-C), module plateau (quadrants, entretoises,
contreplaqué, feutre), finition du bois, horloge dans son boîtier, et
le tournage de la série vidéo.

**Pourquoi.** Dernier parce que tout ce qui précède se fait plus
facilement sur table, cartes visibles et sondes accessibles. Fermer
le plateau avant la fin des mesures obligerait à le rouvrir.

**Sortie.** Un plateau fermé, jouable, rechargeable, avec son horloge,
et les rushs de la série.

## Phase 2 : chariot

Commander et tester la carte moteurs, imprimer la base chariot et les
ailes, monter le CoreXY et l'actionneur d'aimant, valider M7 (approche
du N42) et l'interlock scan / aimant, écrire le déplacement (A* dans
les interstices, parking hors zone) et la partie contre le moteur
avec pièces déplacées par le plateau. Tout ce qui précède reste
valable : le module plateau et le cerveau ne changent pas, seule la
base est remplacée et la carte moteurs branchée sur la nappe prévue.

## Ce que chaque mesure décide

| Mesure | Décision alimentée |
|---|---|
| M2 (chute de Q avec ferrite) | viabilité du choix ferrite, la mesure décisive du projet |
| M4 à M6 (SNR, séparation, dispersion) | marges de calibration au pas p = 50 |
| M7 (approche du N42) | distance de parking du chariot (phase 2) |
| M8 (buck contre LDO, radio) | buck seul ou LDO renforcé sur le cerveau |
| M9 (voies A/B) | voie d'extraction retenue |
| M10 (bois contre acrylique) | valide la surface contreplaqué (attendu : neutre) |
| M11 (bruit LED) | valide le fenêtrage structurel |

## La maquette 2 x 2 (référence, non construite)

Ses fichiers restent dans `hardware/mockup-2x2/` et `firmware/mockup/`
comme référence de la chaîne analogique et de la double voie
d'extraction. Ses points ouverts (sept nets à fermer sur la carte
analogique, jack J1 à décaler) ne sont plus à traiter.
