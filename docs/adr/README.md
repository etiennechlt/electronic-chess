# Journal des décisions d'architecture

Chaque décision structurante du projet est consignée ici, avec son
contexte et ses conséquences. Les décisions marquées « ouverte » sont
paramétrées dans `config/board.yaml` et seront tranchées sur mesures.

| ADR | Titre | Statut |
|---|---|---|
| [0001](0001-lc-resonators-for-piece-identification.md) | Identification des pièces par résonateurs LC passifs | acceptée |
| [0002](0002-hard-ferrite-piece-magnets.md) | Aimant de pièce en ferrite dure, jamais en néodyme | sans objet depuis 0011 |
| [0003](0003-stm32-master-pi-optional.md) | STM32 maître, Raspberry Pi optionnel | acceptée, amendée par 0011 |
| [0004](0004-four-quadrant-sensing-pcb.md) | PCB de détection découpé en 4 quadrants | remplacée par 0011 |
| [0005](0005-power-and-noise-architecture.md) | Architecture d'alimentation et plan anti-bruit | acceptée, amendée par 0011 |
| [0006](0006-pitch-parametric-open.md) | Pas de case paramétrique, 40 ou 50 mm | tranchée à 50 mm par 0010, maintenu par 0011 |
| [0007](0007-frequency-extraction-dual-path.md) | Extraction de fréquence : FFT et capture de période | tranchée par 0011 (voie A) |
| [0008](0008-mockup-two-boards-adg709.md) | Maquette en deux cartes, mux différentiel, excitation hors mux | remplacée par 0010 (maquette), chaîne analogique conservée |
| [0009](0009-led-camp-et-surface-bois.md) | LED de camp par case, surface en bois | acceptée pour le bois, LED remplacées par 0011 |
| [0010](0010-plateau-8x8-base-interchangeable-horloge.md) | Plateau 8 x 8 direct en quadrants, base interchangeable, horloge à bascule | remplacée par 0011 |
| [0011](0011-boucles-croisees-tuiles-passives.md) | Boucles croisées sur tuiles passives, une seule carte active | acceptée, sous réserve de l'essai des boucles |

Les statuts qui citent 0011 dépendent de la réussite de
l'[essai des boucles](../../measurements/essai-boucles.md).

Retour a la [base de connaissances](../README.md).
