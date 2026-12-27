# ADR 0011. Boucles croisées sur tuiles passives, une seule carte active

Date : 2026-12-26. Statut : acceptée, sous réserve de
l'[essai des boucles](../../measurements/essai-boucles.md). Remplace les
ADR 0004 et 0010, tranche l'ADR 0007. Le vocabulaire est celui du
[glossaire](../../CONTEXT.md).

## Contexte

Le plateau en quadrants (ADR 0010) donne à chaque case sa propre bobine
et la chaîne qui la pilote. Ses cartes portent 1 399 composants et
coûtent 450 à 500 EUR assemblées ([nomenclature](../bom-plateau.md)),
sans les pièces, le bois, la carte puissance ni l'horloge. Au commit
étiqueté `plateau-quadrants`, le routage du quadrant laisse encore
24 nets ouverts.

Le nouveau cadre est de 150 EUR pour le projet entier hors outillage, de
150 composants au plus et d'une seule carte active, sans renoncer à
reconnaître n'importe quelle pièce sur n'importe quelle case.

## Décisions

1. **Le principe de l'ADR 0001 est conservé** : un résonateur passif par
   pièce, douze classes, la même inductance et les mêmes condensateurs.
2. **Huit boucles de rangée émettent, huit boucles de colonne
   écoutent.** Une rangée émet une salve et se tait, puis les colonnes
   écoutent le ringdown ; le croisement donne la case. Seize boucles
   remplacent 64 bobines.
3. **Une pièce se reconnaît à sa fréquence propre et à son signe.** Elle
   laisse sur les cases voisines une fuite de signe opposé. Le calcul
   retire d'abord la fuite moyenne, connue d'avance, puis le signe écarte
   ce qu'il en reste : l'un sans l'autre laisse des erreurs. Le
   comparateur de l'ADR 0007 (voie B) ne donne pas la phase, donc pas le
   signe : la voie A, par convertisseur, est retenue.
4. **Quatre tuiles passives identiques et une carte principale.** Les
   tuiles (200 x 200 mm, deux couches) ne portent que des boucles et des
   témoins. Le minimum de commande de cinq pièces donne quatre tuiles et
   une de rechange.
5. **Un seul modèle de disque bobiné, petit, de fil fin et sans
   aimant.** Seul le condensateur change d'une classe à l'autre. Un grand
   disque donnerait plus de signal, mais deux pièces de même classe posées
   côte à côte échangeraient alors leur énergie, et l'une des deux
   disparaîtrait. Un fil plus gros sonnerait moins longtemps, à cause des
   courants de Foucault. Le lest est du sable de quartz placé au-dessus du
   disque : aucun métal dans la pièce. Il faut 34 disques, avec deux dames
   de promotion.
6. **Proportions d'échecs normales, donc pas de chariot.** Les socles
   vont de 28 mm (pion) à 38 mm (roi). Ces pièces ne pourront jamais être
   déplacées par un chariot : c'est un renoncement, pas un report.
7. **Un témoin blanc par case**, dans un coin, visible à travers le
   placage. Il ne signale que les coups, les erreurs et l'échec.
8. **Un STM32G4 mesure, un ESP32 relie.** Le Raspberry Pi et son
   isolation disparaissent. Le plateau tient la pendule et sert sa page
   au téléphone ; l'horloge à bascule devient un projet à part. On joue
   d'abord à deux sans réseau, puis sur Lichess, y compris contre son
   ordinateur ; aucun moteur d'échecs n'est embarqué.
9. **Une seule cellule 18650, dans la bordure**, rechargée en USB-C, pour
   au moins 10 h de jeu. Jamais deux cellules amovibles en parallèle :
   insérées à des tensions différentes, elles se déchargeraient
   brutalement l'une dans l'autre.
10. **Du bois partout où l'on regarde.** Contreplaqué percé posé
    directement sur les tuiles, placage à deux teintes, bordure de 25 mm,
    environ 450 x 450 x 24 mm hors tout.
11. **Plafond de 180 EUR.** Si les devis le dépassent, le bois et
    l'assemblage se simplifient d'abord, jamais la lecture.

## Ce qui fonde le choix

Le plateau complet a été simulé : seize boucles, jusqu'à 32 pièces
décentrées et couplées entre elles, avec des défauts d'exécution (gain
± 5 %, hauteur + 1 mm, accord ± 1,5 %, facteur Q ± 20 % autour de sa
valeur calculée, et un bruit de 2 %, celui du convertisseur seul).

Chaque case du tableau donne la part de positions mal lues sur 1 200 :
la position de départ puis des positions quelconques, toutes pièces
penchées au maximum, et enfin des positions quelconques aux pièces
penchées au hasard. Le bruit, en millivolts, est le même partout.

| Variante simulée | Départ, au maximum | Quelconque, au maximum | Quelconque, au hasard |
|---|---|---|---|
| **Retenue** : disque de 16 mm, 58 spires de fil de 0,2 mm, boucles de 34 mm, seuil de 25 % | 0 | 0 | 0 |
| Fil de 0,3 mm, 69 spires | 20 % | 11 % | 11 % |
| Disque de 24 mm, même fil et même inductance | 14 % | 0,1 % | 0 |
| Fuite moyenne non retirée, signe seul | 1 % | 1 % | 0,3 % |
| Fuite moyenne retirée, signe ignoré | 0 | 1,4 % | 0 |

La variante retenue se recalcule avec
`python -m chessboard_calc loops --boards 3000 --seed 1` : aucune erreur en
9 000 positions. Si une pièce est manquée en position de départ, le
plateau peut demander de la recentrer, puisque la position est connue.

**Le fil fin est contre-intuitif.** Un premier dimensionnement en fil de
0,3 mm annonçait un facteur Q de 43 à 106. Il négligeait les courants que
le champ des spires voisines fait tourner dans le cuivre : deux calculs
indépendants, spire par spire puis cuivre découpé en anneaux, donnent
12 à 16. Le disque retenu en donne 25 à 31. `chessboard_calc/winding.py`
fait désormais ce calcul, et l'essai commence par le vérifier (B0) : la
lecture tient avec tous les disques à 19 et perd des pièces à partir
de 18.

Le modèle ignore les parasites réels (chargeurs, téléphone,
convertisseurs du plateau) et les joints entre tuiles. Il montre en
revanche ce qu'ils ne doivent pas dépasser : la lecture est sans erreur
jusqu'à un bruit de 3 % d'une pièce, se trompe sur moins d'une position
sur 1 000 à 4 %, sur 0,7 % à 5 %, et sur presque toutes à 10 %. L'essai des
boucles existe pour mesurer ce bruit.

## Alternatives écartées

- **Un capteur magnétique par case et un suivi logiciel** : moins cher,
  mais une pièce posée sans historique reste inconnue. C'est le recours
  si l'essai échoue.
- **Une carte unique de 400 mm** : le minimum de commande ferait payer
  cinq cartes de ce format pour en garder une.
- **Des quadrants allégés** : les 64 chaînes de pilotage restent, et
  l'essentiel du prix avec elles.

## Conséquences

- **Rien n'est supprimé avant la réussite de l'essai.** L'ancienne
  conception peut encore servir, et le générateur de cartes réutilisable
  dépend de son code. Son dernier état porte l'étiquette
  `plateau-quadrants`.
- `config/board.yaml`, le README, les notes et les nomenclatures
  décrivent encore le plateau en quadrants. Seule la section `cross_loops`
  du yaml porte les valeurs nouvelles, marquées « à l'essai » jusqu'à la
  réussite.
- Aucun quadrant n'est commandé, et le
  [protocole M1 à M11](../../measurements/protocol.md) est suspendu.
- Le test de couloir ne protégeait que le chariot. Il disparaîtra avec
  les anciens socles.
- Les condensateurs C0G à 1 % sont rares : aucun trouvé chez LCSC le
  26/12/2026 en 8,2, 3,9, 2,7 ou 1,8 nF, boîtiers 0805 et 1206. Des
  modèles à 5 % suffisent, l'accord de chaque disque compense l'écart.
- L'ADR 0002 est sans objet (plus d'aimant), les ADR 0003 et 0005 sont
  amendées (ni Raspberry Pi, ni moteurs, une seule cellule), l'ADR 0009
  ne vaut plus que pour le bois.

## Points ouverts

- La tenue aux parasites, que seul l'essai mesure. Au-delà de 3 % de
  bruit par scan, il faudra moyenner, donc lire moins vite : à 10 %, le
  plus que l'essai accepte, 12 scans et 5,2 s au lieu de 0,4 s. Le
  STM32G431 n'a que deux convertisseurs, donc n'écoute que deux colonnes à
  la fois. L'essentiel de cette durée est la pause de 1 ms entre deux
  salves, que la carte principale devra raccourcir.
- Le métal sous le plateau. D'après un calcul fait sur le montage de
  l'essai, une table métallique à 20 mm sous les boucles retire environ un
  quart du signal, à 5 mm les trois quarts : la hauteur des pieds, ou un
  avertissement, reste à décider.
- Le facteur Q de disques bobinés à la main, calculé mais pas encore
  mesuré.
- Le coût : estimé entre 135 et 195 EUR sans aucun devis, la borne haute
  dépasse donc le plafond.
- La liaison électrique entre les tuiles.
- La variante d'ESP32, C3 ou S3.

## Antériorité

Lire une position par de longues boucles sous les rangées et les colonnes
est connu : US 6,168,158 (DGT Projects, déposé en 1999) et US 5,129,654
(Brehn Corp, déposé en 1991), tous deux affichés comme expirés.
