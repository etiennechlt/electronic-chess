# Essai des boucles

Cet essai décide si le plateau de
l'[ADR 0011](../docs/adr/0011-boucles-croisees-tuiles-passives.md) est
construit. Il reproduit un coin de plateau, les neuf cases de a1 à c3,
avec six boucles et sept disques bobinés à la main, lus par une carte de
mesure du commerce. Aucune carte n'est dessinée ni commandée avant son
verdict.

![Le montage sur sa table : le carton et ses six boucles, le contreplaqué et quatre pions d'essai, puis devant la platine d'essai et la carte de mesure](../docs/images/loop-rig-assembled.jpg)

Le montage terminé, à l'échelle. Le même modèle s'ouvre en 3D dans
SolidCraft : `mechanical/loop-rig/loop-rig-assembled.sc`.

## 1. Valeurs essayées

Elles viennent de `config/board.yaml`, section `cross_loops`, marquée « à
l'essai » jusqu'à la réussite. Ce tableau et les chiffres des sections 3 à
6 en sont des copies pour l'établi, contrôlées par
`tests/test_loop_docs.py`.

| Grandeur | Valeur |
|---|---|
| Boucle | 4 spires jointives, largeur moyenne 34 mm, longueur 400 mm |
| Disque bobiné | 58 spires de fil de 0,2 mm, noyau 8 mm, hauteur 1 mm, soit environ 16 mm de diamètre et 45 µH |
| Salve | 4 périodes à la fréquence de la classe |
| Silence avant l'écoute | 8 µs |
| Écoute | 100 µs |
| Seuil de présence | 25 % d'une pièce centrée |
| Accord | fréquence propre à moins de 1,5 % de celle de la classe |

Le fil des disques ne doit pas être plus gros. Un fil de 0,3 mm, prévu
d'abord, divise par deux environ la durée pendant laquelle le disque sonne
(son facteur Q) : dans un enroulement serré, le champ des spires voisines
y fait tourner des courants de Foucault. L'ADR 0011 donne la comparaison.

## 2. Achats

Prix relevés le 26/12/2026 par recherche web, TVA comprise, ports en sus.
« Vérifié » : prix affiché par le vendeur. « Estimé » : à confirmer au
panier.

| Poste | Référence | Quantité | Prix | Statut |
|---|---|---|---|---|
| Carte de mesure | NUCLEO-G431RB | 1 | 16 à 21 EUR | vérifié |
| Double étage de commande, boîtier DIP-8 | TC4427ACPA | 2 | 3,60 EUR | vérifié |
| Fil émaillé soudable 0,2 mm, 178 m | E44 WIK02N | 1 | 8,90 EUR | vérifié |
| Condensateurs des disques, C0G 5 %, 50 V, format 1206 ou à fils | 12 nF (5), 3,9 nF (2), 3,3 nF (2), 1,5 nF (2) | 11 | 4 à 8 EUR | estimé |
| Résistances | 22 ohms 1 W (3), 100 ohms (3), 10 kohms (4), 1 kohm (1) | 11 | 2 EUR | estimé |
| Condensateurs du montage | à fils : 1 nF C0G (3), 100 nF (3), 10 µF électrolytique (2) | 8 | 2 EUR | estimé |
| Platine d'essai | 830 points, 9 fils mâle-mâle de 20 cm, un jeu de fils courts rigides, 12 broches mâles | 1 lot | 10 à 13 EUR | estimé |
| Carton rigide de 2 mm, 400 x 400 mm, et contreplaqué de 3 mm, 200 x 200 mm | | 1 lot | 6 EUR | estimé |
| Gabarit de bobinage et socles d'essai imprimés ; vis M3 x 30 et son écrou | `mechanical/loop-rig/` | 1 lot | 2 EUR | estimé |

Total : **55 à 67 EUR hors ports**, ou 37 à 46 EUR si la platine, les
fils, le carton, le bois et de quoi imprimer sont déjà à l'atelier.

- **Carte de mesure.** La Nucleo-G474RE prévue au départ est en rupture
  presque partout (retour annoncé le 05/02/2027 chez RS). La G431RB a les
  mêmes broches, coûte moins cher et appartient à la famille visée pour
  la carte principale. Une G474RE déjà en tiroir convient aussi. Les deux
  se branchent par un câble USB vers Micro-B, non fourni.
- **Ports.** DigiKey livre gratuitement à partir de 50 EUR et facture
  18 EUR en dessous : grouper tout ce qui n'est pas le fil. Le port d'E44
  n'a pas été trouvé, il se lit au panier.
- **Fil.** L'essai en consomme environ 48 m, raccords et trois bobines
  d'entraînement compris. La même bobine suffit ensuite aux 27 disques
  restants. Le 26/12/2026, E44 l'annonce en réapprovisionnement : tout fil
  émaillé soudable de 0,2 mm convient.
- **Résistances de 22 ohms.** Prendre des pattes de 0,7 mm au plus. Celles
  de 0,8 mm, courantes pour 1 W, forcent les contacts de la platine. La
  Yageo FMP100JR-52-22R, à pattes de 0,55 mm, convient.
- **Fils courts.** 13 fils de 5 à 46 mm, pris dans un jeu tout fait ou
  coupés dans du fil à âme pleine de 0,5 à 0,6 mm, comme celui d'un câble
  réseau rigide. Ne pas les remplacer par des fils de 20 cm : ceux des
  étages de commande portent les impulsions.

## 3. Fabrication

### Boucles

![Les couches écartées, de haut en bas : disques dans leur socle, contreplaqué, boucles de rangée, carton, boucles de colonne](../docs/images/loop-rig-layers.jpg)

1. Tracer les cases de 50 mm sur le carton, a1 dans un coin.
2. Sur le dessus, bobiner les boucles des rangées 1, 2 et 3 : quatre
   tours côte à côte, à 8 mm des deux bords de la rangée, sur toute la
   longueur du carton. Fixer au ruban adhésif.
3. Sur le dessous, faire de même pour les colonnes a, b et c.
4. Tourner toujours dans le même sens, vu du dessus, et repérer le début
   de chaque fil : une boucle inversée change le signe lu. Laisser 40 cm
   à chaque bout, torsadés deux à deux. Les bouts des rangées sortent à
   droite du carton, ceux des colonnes devant, du côté de la rangée 1.
5. Étamer chaque bout au fer bien chaud, jusqu'à ce que l'émail parte, et
   y souder une broche mâle. Nu, le fil est trop fin pour tenir dans la
   platine d'essai, et son émail isole.
6. Contrôler à l'ohmmètre, d'une broche à l'autre : environ 2,3 ohms par
   boucle, aucun contact entre deux boucles.

### Pièces imprimées

![Les deux moitiés du gabarit, puis un socle d'essai](../docs/images/loop-rig-parts.png)

Les fichiers sont dans [`mechanical/loop-rig/`](../mechanical/README.md).
De gauche à droite sur l'image : `jig-base` et `jig-lid`, les deux moitiés
du gabarit de bobinage, puis `test-base` (7 exemplaires), un socle de la
taille d'un pion. PLA ou PETG, à plat comme sur l'image, sans support.

Sans imprimante, deux rondelles larges écartées de 1 mm sur une vis M8, par
trois écrous, font le gabarit, et une rondelle de carton de 1,3 mm collée
sous le disque remplace le socle.

### Disques

Quatre pions noirs, un pion blanc, un cavalier blanc, un roi blanc.
**Commencer par un seul pion noir et lire son facteur Q (point 5) avant
de bobiner les six autres** : c'est la valeur du plan que le calcul garantit
le moins.

| Classe | Condensateur | Fréquence visée |
|---|---|---|
| Pion noir | 12 nF | 217 kHz |
| Pion blanc | 3,9 nF | 380 kHz |
| Cavalier blanc | 3,3 nF | 413 kHz |
| Roi blanc | 1,5 nF | 613 kHz |

1. Glisser la vis M3 x 30 par-dessous dans `jig-base`. Loger l'écrou dans
   `jig-lid`, le retourner sur le noyau et serrer : les deux joues
   s'arrêtent à 1 mm l'une de l'autre, à contrôler au pied à coulisse à
   0,1 mm près. Le bout de la vis se prend dans le mandrin d'une perceuse.
2. Faire sortir le début du fil par une fenêtre de `jig-base`, contre le
   noyau, et en laisser 5 cm. Bobiner 60 spires serrées, soit deux de
   trop : quatre côte à côte par couche, sur quinze couches.
3. Poser un point de colle par chacune des trois fenêtres, près du noyau :
   l'accord devra dérouler une ou deux des dernières spires. Une fois sec,
   desserrer, pousser le disque hors du noyau à travers les fenêtres et
   torsader ses deux bouts ensemble pour retenir le dernier tour.
4. Étamer les deux bouts et souder le condensateur. Poser le disque à plat
   au fond d'un socle, condensateur dessus, et le tenir par une boulette
   de pâte adhésive : avec son fond de 1,3 mm, le socle remplace celui
   d'une vraie pièce et son feutre.
5. Accorder, une fois les boucles câblées et la carte programmée : poser
   le disque au centre de b2 et lancer `loops.py tune` (section 4). Le
   programme lit sa fréquence propre et dit combien de spires retirer,
   chacune la faisant monter d'environ 1,8 %. Il donne aussi le facteur Q :
   environ 30 pour un pion noir, 25 pour le roi blanc. Vernir ensuite.
6. Numéroter les quatre pions noirs : le programme les appelle
   `black_pawn_1` à `black_pawn_4`.

### Table et surface

Installer le montage sur une table en bois ou en plastique, à plus de
5 cm de tout métal : plateau, piètement, tiroir. Le métal étouffe les
boucles. Calculé pour une tôle sous le carton, il ne laisse que 24 % du
signal à 5 mm, 50 % à 10 mm, 77 % à 20 mm et 95 % à 50 mm. La platine
d'essai et la carte de mesure en contiennent aussi : les poser devant le
carton, à la même distance.

Poser le contreplaqué à plat sur les boucles de rangée, au-dessus des
neuf cases, et y reporter le tracé, avec les deux axes de chaque case. Sur
chaque axe, un repère à 14 mm du centre marque le bord d'un socle centré,
un autre à 24 mm celui d'un socle décalé de 10 mm. Les quatre encoches du
socle se placent sur les axes.

### Câblage

![Schéma de câblage du montage](../docs/images/loop-rig.svg)

Le schéma s'ouvre aussi dans KiCad
([`hardware/loop-rig`](../hardware/loop-rig/README.md)). Le même câblage,
fil par fil :

| Départ | Arrivée |
|---|---|
| D7 (PA8) | entrée A du premier TC4427, broche 2 |
| D8 (PA9) | entrée B du premier TC4427, broche 4 |
| D2 (PA10) | entrée A du second TC4427, broche 2 ; relier sa broche 4 à la masse |
| chacune de ces trois entrées | 10 kohms vers la masse |
| 5V | broche 6 des deux TC4427, avec 100 nF vers la broche 3 de chacun et 10 µF en commun |
| GND | broche 3 des deux TC4427 |
| sorties 7 et 5 du premier, 7 du second | 22 ohms, puis début des boucles de rangée 1, 2 et 3 ; leur fin va à la masse |
| 3V3 | 10 kohms, point de repos, 1 kohm, masse ; 100 nF et 10 µF entre le point de repos et la masse |
| point de repos | fin des boucles de colonne a, b et c |
| début des boucles de colonne a, b et c | 100 ohms, puis A1 (PA1), A3 (PB0) et D11 (PA7) ; 1 nF entre chacune de ces broches et la masse |

- Les résistances de 22 ohms font 1 W pour supporter un programme bloqué
  pendant une salve. Celles de 10 kohms gardent les étages éteints tant
  que le programme ne tourne pas.
- Un condensateur électrolytique a un sens : le côté + va vers 5V pour
  l'un, vers le point de repos pour l'autre. La bande imprimée sur son
  corps marque l'autre côté, celui de la masse.
- Les trois broches d'écoute sont aussi des entrées des amplificateurs
  internes du microcontrôleur. Si le signal est trop faible, un gain
  s'active par logiciel, sans rien acheter : c'est la raison du point de
  repos à 0,3 V.

Une disposition qui donne ce circuit, à recopier trou par trou :

![La platine d'essai vue de dessus : chaque pièce avec son repère et sa valeur, chaque fil avec la broche de la carte de mesure où il va](../docs/images/loop-rig-breadboard.jpg)

Les repères sont ceux du schéma. `tests/test_loop_breadboard.py` suit le
métal sous chaque trou et vérifie que le circuit obtenu est bien le sien.

- Compter les colonnes et suivre les signes des rails. Les lettres, elles,
  changent de sens d'une marque de platine à l'autre.
- Ne pas relier les deux rails + : celui de devant porte le 5 V, celui du
  fond le point de repos.
- Fils courts : noir pour la masse, rouge pour le 5 V, jaune pour le point
  de repos. Les deux noirs des colonnes 30 à 34 réunissent les moitiés
  des rails de masse, coupés sur certaines platines. Ailleurs, ils sont
  inutiles mais sans danger.
- La broche 1 de chaque TC4427 est en bas à gauche, marquée d'un point
  blanc sur l'image. Sur la puce, c'est un petit rond moulé, ou l'encoche
  du même bout.
- Les deux bouts d'une boucle sont voisins : la fin sur le rail, le début
  à côté, dans les trous.

## 4. Programmes de mesure

[`firmware/loops`](../firmware/loops/README.md) tourne sur la carte de
mesure : il émet la salve d'une classe, écoute les croisements et renvoie
les enregistrements bruts. `measurements/loops.py` tourne sur
l'ordinateur : il dit quoi poser, enregistre, calcule et rend le verdict.

Une seule fois, depuis la racine du dépôt :

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
sudo usermod -aG dialout $USER    # accès au port série, puis rouvrir la session
```

Construire ensuite le programme de la carte : `make` dans
`firmware/loops`, avec les deux paquets que nomme son README. Copier le
fichier obtenu, `build/loops.bin`, sur le lecteur que la carte fait
apparaître quand on la branche.

| Commande, après `.venv/bin/python measurements/loops.py` | Rôle |
|---|---|
| `run --simulate` | répète une séance entière sans matériel |
| `tune black_pawn` | accorde un disque posé sur b2 et juge son facteur Q (aussi `white_pawn`, `white_knight`, `white_king`) |
| `run` | guide la séance, pose par pose, puis affiche la synthèse |
| `run B3 --again` | refait une mesure |
| `run black_pawn_2 --again` | refait la référence d'un disque, et les mesures qui s'en servent |
| `run --again` | refait tout |
| `report` | affiche de nouveau la synthèse de la dernière séance |

- La séance commence par un disque sur a1 : deux boucles extérieures
  échangées s'y voient, alors que b2, au milieu, n'en montre rien. Puis
  vient chaque disque seul au centre de b2, c'est sa référence, et enfin
  le montage vide.
- Sauf pour B1, travailler ordinateur sur batterie, téléphone et chargeurs
  éloignés.
- Poser les disques, appuyer sur Entrée, puis ne plus toucher à rien
  tant que la ligne de points avance : 1 à 4 s, 10 s pour B6 et 15 s pour
  B1.
- Un relevé n'est gardé que s'il a un sens. Sinon le programme dit
  aussitôt quoi reprendre, puis redemande la même pose : boucle muette,
  fils échangés, disque d'une autre classe, mal accordé, oublié ou échangé
  avec un autre, entrée saturée, bruit trop fort. Une boucle trop faible
  arrête la séance avant les mesures. Une boucle bobinée à l'envers est
  corrigée par le calcul et signalée.
- Au bout de trois relevés fautifs d'une même pose, la préparation (fils,
  références, montage vide) s'arrête là. Une mesure, elle, est gardée telle
  quelle : la séance continue, et la synthèse la marque « à refaire » en
  disant pourquoi.
- Chaque référence est la moyenne de 40 salves par case, chaque valeur de
  B2 à B5 celle de 10 : ces mesures jugent la géométrie et les disques, B1
  seule juge le bruit.
- Une séance interrompue reprend où elle s'était arrêtée. Passé minuit,
  lui redonner son dossier, qui porte la date de la veille :
  `run --session measurements/data/loops/<date>`.
- Tout est gardé dans `measurements/data/loops/<date>` : un fichier brut
  par pose, et la synthèse `rapport.md`, dont le tableau de la section 6
  reprend la forme. Ce qui est refait n'efface rien, l'ancien relevé passe
  dans un sous-dossier `replaced-1`, puis `replaced-2`.
- Pour refaire une seule pose, supprimer son fichier et relancer `run`. Si
  c'est une référence, les mesures plus anciennes qu'elle sont refaites
  aussi.
- Si le signal est trop faible, `run --gain 4` met en service les
  amplificateurs internes. Une séance garde un seul gain et un seul
  bobinage : en changer demande un autre dossier, avec `--session`.

## 5. Mesures

Le **signal** d'une case est donné en pourcentage du même disque posé
seul au centre de b2, relevé au début de chaque séance. Une fuite est
négative. Les valeurs « modèle » sont l'étendue de 480 séances simulées
d'un montage fait à la main : disques accordés au hasard dans la
tolérance et aux pertes tirées à 20 % près, boucles inégales de 5 %,
disques posés à 2 mm près de leur repère. Deux de ces séances échouent de
peu, toutes deux en B4 : un échec isolé se confirme (section 7).

### B0. Facteur Q des disques (critère : au moins 19)

- Préparation : aucune pose de plus, le programme le lit sur les sept
  références.
- Critère : un facteur Q d'au moins 19 pour chaque disque. C'est la durée
  pendant laquelle il sonne, donc la force de sa réponse.
- Modèle : 19 à 37 selon la classe et le soin du bobinage.
- Lecture du résultat : avec tous les disques à 19, la simulation du
  plateau entier ne fait encore aucune erreur ; à 18, elle commence à
  perdre des pièces.

### B1. Parasites (critère : au moins 20 dB)

- Préparation : un pion noir au centre de b2.
- Acquisition : 100 salves pour chacune des douze classes, bobinées ou
  non, dans chaque situation. Ordinateur sur batterie, ordinateur sur
  secteur, téléphone en WiFi posé contre le bord du carton mais jamais
  dessous, chargeur USB en service à 20 cm. Un parasite à 300 kHz ne
  gênerait aucun des sept disques de l'essai, et cacherait pourtant les
  tours noires du plateau.
- Critère : rapport signal sur bruit d'au moins 20 dB pour chaque classe
  dans la pire situation, et un pion toujours entendu à 70 % au moins.
- Modèle : 27 à 34 dB avec le seul bruit du convertisseur, 40 à 46 dB avec
  un gain de 4 ; premier pic de 5 à 11 mV sur la broche. C'est la mesure
  que la simulation ne remplace pas.
- Lecture du résultat : 20 dB, c'est un bruit de 10 % d'une pièce, et un
  scan isolé n'en supporte que 3 %. À 20 dB, le plateau devrait donc
  moyenner 12 scans, soit 5,2 s au lieu de 0,4 s, puisque le
  microcontrôleur n'écoute que deux colonnes à la fois. C'est lent : entre
  20 et 30 dB, l'essai est réussi mais la carte principale devra scanner
  plus vite, d'abord en raccourcissant la pause de 1 ms entre deux salves.
  À partir de 30 dB, un seul scan suffit.

### B2. Pièce décentrée (critère : au moins 70 %)

- Préparation : le même pion, décalé de 10 mm vers a2, puis c2, b1 et b3.
- Critère : signal de b2 d'au moins 70 % dans les quatre cas.
- Modèle : 81 à 112 %.

### B3. Case vide entourée (critère : moins de 10 %)

- Préparation : quatre pions noirs sur a2, c2, b1 et b3, chacun décalé de
  10 mm vers b2, laissée vide.
- Critère : signal de b2 sous 10 %, et chaque pion à 70 % au moins.
- Modèle : -42 à -25 % sur b2, 74 % au moins sur les pions.

### B4. Deux pions serrés (critère : au moins 70 % chacun)

- Préparation : les deux pions noirs dont les fréquences propres
  diffèrent le plus, sur a2 et b2, chacun décalé de 10 mm vers l'autre
  (30 mm entre centres). Recommencer sur b1 et b2.
- Critère : chacun des deux pions à 70 % au moins.
- Modèle : 65 % au moins, 86 % en médiane. C'est le cas qui fait écarter
  un disque plus grand, où l'un des deux pions fait taire l'autre : avec un
  disque de 24 mm, la médiane tombe à 55 %.

### B5. Pion blanc ou cavalier blanc (critère : aucune erreur)

- Préparation : pion blanc sur b2 et cavalier blanc sur c2, puis
  l'inverse ; centrés, puis décalés de 10 mm l'un vers l'autre. Cinq
  poses par configuration, soit vingt.
- Critère : vingt fois la bonne classe sur chacune des neuf cases, et rien
  sur les cases vides.
- Modèle : 75 à 121 % pour la bonne classe, négatif pour l'autre.

### B6. Cellule dans la bordure (critère : moins de 1 kHz)

- Préparation : roi blanc au centre de a2. Lire sa fréquence propre (cent
  salves par case), puis coucher une cellule 18650 le long du carton, à
  5 mm de la colonne a. Deux piles LR6 côte à côte conviennent à défaut.
- Critère : décalage de la fréquence propre inférieur à 1 kHz.
- Modèle : moins de 0,5 kHz. C'est une estimation à part, la simulation
  ne connaît pas la cellule ; sans elle, l'écart entre deux relevés reste
  sous 0,4 kHz.

## 6. Synthèse à remplir

| Mesure | Critère | Modèle | Résultat | Verdict |
|---|---|---|---|---|
| B0 | Q d'au moins 19 | 19 à 37 | | |
| B1 | au moins 20 dB | 27 à 34 dB sans parasite | | |
| B2 | au moins 70 % | 81 à 112 % | | |
| B3 | moins de 10 % sur b2, pions à 70 % au moins | -42 à -25 % sur b2, pions à 74 % au moins | | |
| B4 | au moins 70 % chacun | 65 % au moins, 86 % en médiane | | |
| B5 | aucune erreur sur 20 poses | aucune erreur | | |
| B6 | moins de 1 kHz | moins de 0,5 kHz | | |

## 7. Décision

- **« À refaire » n'est pas un échec** : la synthèse nomme le défaut du
  montage (fil sorti, disque oublié ou échangé, référence périmée). Le
  corriger, puis refaire la mesure avec `--again`. Seule exception, en B4 :
  un pion bien posé et toujours « non entendu » est réduit au silence par
  son voisin, ce qui est un échec.
- **Un échec se confirme d'abord** : refaire la référence du disque nommé
  par la synthèse, `run black_pawn_2 --again` par exemple, ce qui refait
  aussi la mesure. Les remèdes qui suivent valent pour un échec qui
  revient.
- **Tout passe** : la section `cross_loops` de `config/board.yaml` perd sa
  mention « à l'essai », la tuile et la carte principale sont dessinées, et
  la liste des fichiers à retirer est soumise à accord.
- **B0 échoue** : reprendre les deux soudures du disque nommé, contrôler
  le diamètre du fil et le type du condensateur (C0G), puis refaire sa
  référence. Si seuls les disques blancs sont bas, essayer un fil de 0,16 à
  0,18 mm : le calcul leur rend 4 à 10 points de Q, et n'en donne aucun aux
  pions noirs.
- **B1 échoue** : activer le gain interne (`--gain 4`, dans un autre
  dossier), filtrer l'alimentation, puis refaire la mesure.
- **B2 ou B3 échoue** : élargir les boucles à 36 mm (`mean_width_mm` dans le
  yaml), les rebobiner et ouvrir une nouvelle séance dans un autre
  dossier. Le modèle y gagne 5 points sur les pièces décentrées sans perdre
  la case vide.
- **B4 échoue** : contrôler que les disques ne dépassent pas 16 mm, puis
  essayer un disque plus petit. Un accord plus serré n'y ferait rien.
- **B5 échoue** : contrôler l'accord des deux disques et leur facteur Q.
- **B6 échoue** : éloigner la cellule de l'aire de jeu.
- **Échec malgré ces corrections** : l'ADR 0011 tombe, et la question
  redevient celle de l'identification des pièces (capteur magnétique par
  case et suivi logiciel).

## Sources des prix vérifiés (26/12/2026)

- NUCLEO-G431RB :
  [Farnell](https://fr.farnell.com/stmicroelectronics/nucleo-g431rb/carte-de-dev-32-bits-arm-cortex/dp/3132423)
  (13,65 EUR HT, 230 en stock),
  [DigiKey](https://www.digikey.fr/fr/products/detail/stmicroelectronics/NUCLEO-G431RB/10231584)
  (deux pages contradictoires sur le stock, à lire au panier),
  [RS](https://fr.rs-online.com/web/p/outils-de-developpement-pour-microcontroleurs/1962536)
  (21,32 EUR).
- NUCLEO-G474RE :
  [RS](https://fr.rs-online.com/web/p/outils-de-developpement-pour-microcontroleurs/1939786),
  [DigiKey](https://www.digikey.fr/fr/products/detail/stmicroelectronics/NUCLEO-G474RE/10231585).
- TC4427ACPA :
  [DigiKey](https://www.digikey.it/en/products/detail/microchip-technology/TC4427ACPA/418665)
  (1,51 EUR HT pièce),
  [fiche technique](https://ww1.microchip.com/downloads/en/DeviceDoc/20001422G.pdf).
- Pattes de 0,4 à 0,7 mm pour une
  [platine d'essai](https://static.rapidonline.com/pdf/65-4236_v1.pdf) ;
  pattes de la résistance
  [FMP100](https://www.yageogroup.com/component-documentation/download/specsheet/FMP100JR-52-100R).
- Fil émaillé :
  [E44](https://www.e44.com/alimentations/alimentations-tous-types/transformateurs/bobinage/fil-cuivre-emaille/).
- Ports DigiKey :
  [tarifs](https://www.digikey.fr/fr/help-support/delivery-information/international-shipping-rates).
