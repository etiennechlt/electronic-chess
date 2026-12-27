# Échiquier électronique

Un échiquier en bois qui reconnaît chaque pièce posée sur n'importe
quelle case, et dont la partie se suit sur un téléphone. Ce glossaire
fixe le sens des mots du projet ; les choix techniques sont dans le
[journal des décisions](docs/adr/README.md).

## Langage

### Les pièces

**Pièce** :
Figurine d'échecs dont le socle contient un résonateur.
_À éviter_ : puck, pion (pour désigner une pièce quelconque)

**Classe** :
Le type et la couleur d'une pièce, pris ensemble. Il y en a douze, et
c'est tout ce que le plateau sait d'une pièce.
_À éviter_ : type, identité, note

**Disque bobiné** :
La petite bobine plate logée dans le socle, la même pour toutes les
pièces.
_À éviter_ : bobine de pièce, spirale, puck

**Résonateur** :
Un disque bobiné et son condensateur. La valeur du condensateur fait la
classe.
_À éviter_ : étiquette, puce, tag

**Fréquence propre** :
La fréquence à laquelle sonne le résonateur d'une pièce précise, voisine
de la fréquence nominale de sa classe.
_À éviter_ : note, fréquence de la classe

**Accord** :
L'ajustement d'un disque bobiné, à la spire près, qui amène la fréquence
propre d'une pièce sur celle de sa classe.
_À éviter_ : calibration, tri

**Facteur Q** :
Ce qui dit combien de temps un résonateur continue de sonner. Plus il est
élevé, plus la pièce s'entend.
_À éviter_ : qualité, rendement

### Le plateau

**Aire de jeu** :
Les 64 cases, sans la bordure.
_À éviter_ : plateau (l'objet entier)

**Bordure** :
Le cadre de bois qui entoure l'aire de jeu et loge la carte principale et
la cellule.
_À éviter_ : base, lisière, bande de frontal

**Tuile** :
Une carte passive qui couvre un quart de l'aire de jeu et ne porte que
des boucles et des témoins.
_À éviter_ : quadrant, carte bobines

**Carte principale** :
L'unique carte active du plateau.
_À éviter_ : cerveau, carte puissance, frontal

**Boucle de rangée** :
Le conducteur qui longe une rangée entière et émet.
_À éviter_ : bobine de case, spirale, antenne

**Boucle de colonne** :
Le conducteur qui longe une colonne entière et écoute.
_À éviter_ : bobine de case, spirale, antenne

**Témoin** :
La lumière unique d'une case, invisible quand elle est éteinte.
_À éviter_ : LED de camp, lumière de camp

### La lecture

**Salve** :
La courte émission d'une boucle de rangée à la fréquence d'une classe.
_À éviter_ : impulsion, excitation

**Ringdown** :
L'oscillation qu'un résonateur poursuit seul après la salve. Le plateau
n'écoute rien d'autre.
_À éviter_ : écho, réponse

**Fuite** :
Le signal de signe opposé qu'une pièce laisse sur les cases voisines de
la sienne.
_À éviter_ : diaphonie, parasite

**Couplage entre pièces** :
L'échange d'énergie entre deux pièces de même classe trop proches, qui
peut faire taire l'une des deux.
_À éviter_ : fuite, détuning mutuel

**Scan** :
Une passe complète sur les 64 cases et les douze classes.
_À éviter_ : balayage, lecture

**Position lue** :
L'occupation des 64 cases donnée par le dernier scan.
_À éviter_ : position (seul)

**Position de la partie** :
L'occupation des 64 cases qui résulte des coups joués. Quand la position
lue s'en écarte, les témoins le signalent.
_À éviter_ : position (seul)

### La partie

**Pendule** :
Le temps restant de chaque joueur, tenu par le plateau et affiché sur le
téléphone.
_À éviter_ : horloge (l'ancien accessoire à bascule)

**Page du plateau** :
La page web que le plateau sert au téléphone : pendule, partie et
réglages.
_À éviter_ : application

### La mise au point

**Essai des boucles** :
L'épreuve, sur un coin de plateau bobiné à la main, qui décide si la
conception est retenue.
_À éviter_ : maquette, banc (l'ancienne conception)
