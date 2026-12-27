# Programme du montage d'essai des boucles

Il tourne sur la Nucleo-G431RB de
l'[essai des boucles](../../measurements/essai-boucles.md), ou sur une
Nucleo-G474RE. Il émet une salve sur une boucle de rangée, écoute une
boucle de colonne et envoie l'enregistrement brut. Il ne calcule rien :
fréquences, signaux et verdicts viennent de `measurements/loops.py`.

CMSIS nu, sans HAL, comme les autres firmwares du dépôt.

## Construire et charger

```bash
make                     # build/loops.bin, Nucleo-G431RB
make MCU=STM32G474xx     # build/STM32G474xx/loops.bin, Nucleo-G474RE
make config              # regénère src/rig_config.h depuis config/board.yaml
make test                # logique de la console, sur l'ordinateur
```

Paquets Debian : `gcc-arm-none-eabi` et `libnewlib-arm-none-eabi`. Pour
charger, copier `build/loops.bin` sur le lecteur que la carte fait
apparaître, ou `st-flash write build/loops.bin 0x8000000`.

`make config` a besoin des dépendances Python du projet : il prend le
`.venv` de la racine quand il existe, sinon `python3`. Le fichier produit
est commité.

## Protocole

Texte sur le port série de la sonde ST-Link, à la vitesse
`cross_loops.rig.console_baud` du yaml. `measurements/looplink.py` en est
le client ; un terminal suffit pour essayer à la main.

| Commande | Réponse |
|---|---|
| `i` | identité et temps de mesure |
| `s <classe> <gain> [case]` | une salve et un enregistrement par case, ou pour la seule case nommée |
| `h` | aide et liste des classes |

Au démarrage et à chaque `i` :

```
# loops fs_hz=2236842 samples=224 cycles=4 blanking_ns=8000 clock=crystal
# end
```

`clock=internal` signale un quartz muet : les fréquences ne sont plus
sûres qu'à 1 % près. La commande `s` répond ainsi :

```
# scan class=0 name=black_pawn burst_hz=216561 fs_hz=2236842 samples=224 cycles=4 blanking_ns=8000 gain=1 clock=crystal
a1,<224 codes>,<somme>
b1,<224 codes>,<somme>
...
# end
```

Une ligne par case, de a1 à c3 : les codes du convertisseur, séparés par
des virgules, puis leur somme, qui sert de contrôle. Toute anomalie répond
`# error` et sa cause, par exemple `# error converter timeout on b2`.

## Séquence d'une mesure

1. Repos, le temps que le ringdown précédent s'éteigne.
2. Le timer 1 émet seul la salve : en mode une impulsion, il s'arrête
   après le nombre de périodes de son compteur de répétition. Les deux
   autres rangées restent tenues à zéro.
3. Silence, puis le convertisseur remplit la mémoire sans le processeur.
   Son horloge est une fraction de celle du cœur : l'enregistrement
   commence au même instant après chaque salve, à 18 ns près.
4. L'enregistrement part tel quel sur le port série.

Avec un gain de 2, 4 ou 8, la broche passe par un amplificateur interne.

## Pièges du microcontrôleur, et leur parade

| Piège | Parade |
|---|---|
| Errata 2.5.10 : la première conversion après un arrêt peut lire l'entrée 0 et rendre zéro | deux échantillons de plus au début, jetés |
| Errata 2.5.9 : une conversion faite plus de 1 ms après la précédente peut être fausse | les mêmes |
| Errata 2.3.1 : effacer le drapeau global du DMA pendant qu'il travaille peut masquer une erreur de transfert | canal arrêté d'abord, drapeaux effacés un par un |
| Errata 2.2.6 : la première écriture dans un bloc de mémoire de 16 Ko, après un redémarrage, peut se perdre | une lecture de chaque bloc d'abord, dans `src/startup.c` |
| RM0440 40.5.6 : un caractère de trop, reçu pendant une réponse, fait perdre tous les suivants | file de huit caractères et drapeau effacé dès que la réponse est partie, dans `src/uart.c` |
| Errata 2.7.1 : un front sur PA3, réception de la console, perturbe l'amplificateur 1 | l'ordinateur se tait pendant un relevé |
| AN4776 : en mode PWM 1, la sortie resterait haute après la salve | mode PWM 2, sortie basse au repos |
| RM0440 6.1.5 : passer à 170 MHz demande la plage de tension renforcée et un bus ralenti pendant la bascule | séquence de `src/clock.c` |

Sources :
[errata ES0431](https://www.st.com/resource/en/errata_sheet/es0431-stm32g431xx441xx-device-errata-stmicroelectronics.pdf),
[AN4776](https://www.st.com/resource/en/application_note/an4776-generalpurpose-timer-cookbook-for-stm32-microcontrollers-stmelectronics.pdf),
[fiche technique](https://www.st.com/resource/en/datasheet/stm32g431rb.pdf).

## Ce qui reste à voir sur la vraie carte

Le binaire a tourné sur un modèle logiciel de la Nucleo, relié au montage
simulé : horloges, salves, conversions, port série et séance complète. Il
n'a encore jamais tourné sur une carte. Premier contrôle, sans disque,
dans un terminal : `i`, qui rend la ligne d'identité, puis `s 0 1 b2`,
dont les codes doivent rester autour de 375, la tension de repos.
