# Étapes de conception des pièces à dessiner — LMR (Q3-600 simplifié)

**Version 3 — selon le cahier des charges CDC-AMR-MEC-V3.0 (23/10/2026), avec le levage gardé.**

Ce fichier détaille, pièce par pièce, les étapes à faire dans SolidWorks.
Les pièces téléchargées (roues, moteurs, lidars…) sont listées dans `plan_conception_q3600.md`.

> Les cotes marquées **CDC** sont imposées par le cahier des charges.
> Les autres cotes sont des **valeurs de départ** : elles dépendent des pièces téléchargées.
> Les noms d'outils sont ceux de SolidWorks en français.

> ⚠️ **Écart au CDC choisi par l'équipe (GE-05)** : le CDC demande un plateau fixe, « aucun levage ».
> L'équipe garde le **levage de 60 mm** du vrai Q3-600 (LMR).
> **À faire valider par l'encadrant.** Toutes les autres exigences du CDC restent appliquées.
> La version « plateau fixe » du CDC est gardée en **annexe A** pour revenir en arrière facilement.

---

## Vérification CDC — valeurs retenues

| Élément | Valeur CDC | Valeur retenue (V3) | Réf. CDC |
|---|---|---|---|
| Encombrement | 950 × 650, H ≤ 250 | 950 × 650, **250 mm plateau en bas**, 310 mm plateau levé | EX-05 |
| Masse propre | ≤ 132 kg | ≤ 132 kg | Budget masse |
| Garde au sol | ≥ 20 mm | ≥ 20 mm | GE-04 |
| Roues motrices | Ø200, axe à 100 mm, ≥ 7 000 N | identique | GE-04 |
| Position des motrices | x = 0, voie 520 mm | identique | GE-01, GE-02 |
| Castors | Ø125, ≥ 6 000 N, ×4 | identique | GE-06 |
| Position des castors | x = ±350, y = ±260 | identique | GE-03 |
| Châssis | cadre en tubes S235JR | identique (dessus du cadre à 236 mm au lieu de 246) | §6 |
| Plateau | tôle 950 × 650 × 4 S235JR, **fixe** | ⚠️ **écart** : disque de levage Ø480 × 12 alu, course **60 mm** | GE-05 |
| Dessus du robot | la tôle du plateau | ⚠️ **écart** : **capot** alu 2 mm, non porteur | GE-05 |
| Renforts sous le plateau | entraxe ≤ 350 mm | ⚠️ **écart** : plus nécessaires (le capot ne porte pas la charge) ; renforts placés pour le levage | §6 |
| Suspension des motrices | course ≥ 10 mm, ≈ 147 N/mm | identique | GE-08 |
| Fixation motoréducteur | platine ≥ 10 mm, vis M10/M12 | identique | IF-01, IF-03 |
| Batterie | 18 kg, dans un berceau | identique | IF-05 |
| Lidar | 2 scanners de sécurité, 360° | identique | EX-10, IF-06 |
| Pare-chocs | pare-chocs sensible | identique | EX-09 |
| Signalisation | voyant + avertisseur sonore | identique | EX-11 |
| Flèche | ≤ 3 mm sous 600 kg | appliquée au **disque de levage** | AC-04 |

### Incohérence du CDC à valider avec l'encadrant (aggravée par le levage)
- Plateau en bas à 250 mm, disque de 12 mm, capot de 2 mm → **dessus du cadre à 236 mm**.
- Longerons de 50 mm → **bas du cadre à 186 mm**.
- Roue motrice Ø200 → **haut de la roue à 200 mm**, et 210 mm avec la course de suspension.
- Voie 520 mm → plan de la roue à y = ±260 = **face intérieure des longerons**.
- **Résultat :** la roue rentre dans le longeron et le bout de la traverse centrale : **14 mm** à l'arrêt, **24 mm** avec la course (sans levage : 4 et 14 mm).
- Le CDC le prévoit lui-même (§6) : « contrôler passages des motrices… dégagements renforcés si nécessaire ».
- **Solution proposée (à valider, pas imposée par le CDC) :** une **découpe de passage de roue** de 30 mm de haut dans chaque longeron autour de x = 0, fermée par un **pont de renfort** en U au-dessus de la roue (voir P01, étape 6). Jeu restant : 6 mm.

---

## 0. Avant de commencer

### 0.1 Réglages communs
1. **Fichier → Nouveau → Pièce.**
2. **Options → Propriétés du document → Unités** : choisir **MMGS** (mm, gramme, seconde).
3. Enregistrer ce fichier vide comme **modèle** (`LMR_piece.prtdot`).
4. Nommer chaque fichier avec son numéro : `P01_cadre.sldprt`, `P03_disque_levage.sldprt`…

### 0.2 Variables globales (Outils → Équations)

| Variable | Valeur | Sens | Source |
|---|---|---|---|
| `L` | 950 mm | Longueur du robot | CDC EX-05 |
| `l` | 650 mm | Largeur du robot | CDC EX-05 |
| `H` | 250 mm | Dessus du plateau en bas | CDC EX-05 |
| `course_lev` | 60 mm | Course du levage | Q3-600 (écart GE-05) |
| `e_disque` | 12 mm | Épaisseur du disque de levage | valeur de départ |
| `e_capot` | 2 mm | Épaisseur du capot | valeur de départ |
| `h_long` | 50 mm | Hauteur des longerons | CDC §6 |
| `y_long` | 275 mm | Position (centre) des longerons | CDC §6 |
| `voie` | 520 mm | Voie des motrices et des castors | CDC GE-02/03 |
| `D_mot` | 200 mm | Diamètre des roues motrices | CDC GE-04 |
| `D_cast` | 125 mm | Diamètre des castors | CDC GE-06 |
| `x_cast` | 350 mm | Position des castors (±) | CDC GE-03 |
| `garde` | 20 mm | Garde au sol minimale | CDC GE-04 |
| `course` | 10 mm | Course de suspension minimale | CDC GE-08 |
| `e_platine` | 10 mm | Épaisseur des platines | CDC IF-03 |

### 0.3 Repère des hauteurs

| Niveau | Plateau en bas | Plateau levé |
|---|---|---|
| Point le plus bas (sauf roues) | ≥ 20 mm | ≥ 20 mm |
| Axe des roues motrices | 100 mm | 100 mm |
| Haut des roues motrices | 200 mm (210 avec la course) | idem |
| Bas du cadre (longerons, traverse centrale) | 186 mm | 186 mm |
| Bas des traverses d'extrémité (40 × 40) | 196 mm | 196 mm |
| Dessus du cadre = dessous du capot | 236 mm | 236 mm |
| Dessus du capot | 238 mm | 238 mm |
| Dessous du disque | 238 mm | 298 mm |
| **Dessus du disque (plateau)** | **250 mm** (CDC) | **310 mm** |

### 0.4 Règle pour l'origine
- **Pièces :** origine au centre de la pièce (vue de dessus) et sur sa face du bas.
- **Assemblage :** origine **au sol, sous l'axe des motrices, au milieu** (x = 0, y = 0, z = 0).
- Axe X vers l'avant, axe Z vers le haut. C'est aussi le repère `base_link` de l'URDF.

### 0.5 Place de chaque organe sous le cadre (vue de dessus)

La zone du centre (x = 0) est très chargée. Répartition proposée (à vérifier avec les pièces téléchargées) :

| Organe | Position (x, y) | Remarque |
|---|---|---|
| Vis de levage P09 + écrou tournant P10 | (0, 0) | traverse la traverse centrale |
| Moteur de levage P08 | (+110, 0) | décalé, entraîne l'écrou par courroie |
| Colonnes de guidage P11 ×4 | (±170, ±110) | dans des bagues sur les renforts à x = ±170 |
| Supports moteur P06 + motoréducteurs P05 | sous la traverse centrale, y ≈ ±190 | motoréducteurs à **renvoi d'angle**, corps tourné **vers l'avant** (+x) des deux côtés |
| Batterie P12 | (−310, 0), 200 en x × 350 en y | baie arrière, sous le cadre |
| Boîtier électronique P13 | (+340, 0), 300 en y | baie avant |
| Castors P07 | (±350, ±260) | CDC GE-03 |

---

## P01 — Cadre (châssis mécano-soudé)

**Matériau :** acier S235JR · **Forme :** cadre en tubes soudés.
**Outil :** **Construction soudée** (Éléments mécano-soudés) sur une esquisse.

### Étapes
1. **Activer la construction soudée**
   - Onglet **Construction soudée** → icône **Construction soudée**.
   - Plus tard, SolidWorks crée la liste des tubes (liste des pièces soudées) automatiquement.
2. **Esquisse du squelette** (sur un plan décalé à 236 − 25 = 211 mm, au milieu des longerons)
   - 2 lignes de 950 mm à y = ±275 → **longerons**.
   - 3 lignes de 520 mm entre les longerons, à x = 0 et x = ±455 → **traverses**.
   - 2 lignes de 520 mm à x = ±170 → **renforts de levage** (ils portent les bagues des colonnes).
   - Pas de renfort longitudinal au centre : la vis de levage passe à (0, 0).
3. **Éléments mécano-soudés** (profils ISO, tubes rectangulaires)
   - Longerons : **50 × 30 × 3** (CDC), 50 à la verticale.
   - Traverse centrale : **50 × 50 × 3** (CDC).
   - Traverses d'extrémité : **40 × 40 × 3** (CDC).
   - Renforts de levage : 40 × 40 × 3 (valeur de départ).
   - Pour chaque groupe : **Positionner le profil** pour que le **dessus** des tubes soit à **236 mm**.
4. **Ajuster/Prolonger** : coupe droite des traverses contre les longerons.
5. **Platines des castors** (×4)
   - Sous les longerons, centre à x = ±350, y = ±260.
   - **Plaque** 120 × 100 × `e_platine` (10 mm).
   - **Cale** sous la plaque : hauteur `h_cale` = 186 − 10 − **H_castor**.
     H_castor = hauteur totale du castor Ø125 donnée par le catalogue.
     Exemple : castor de 165 mm → cale de 11 mm.
   - Trous de fixation au pas de la platine du castor (**Assistant pour le perçage**).
   - **Symétrie** par le Plan de face et le Plan de droite.
6. **Passage des roues motrices** (voir « Incohérence du CDC »)
   - Sur chaque longeron, autour de x = 0 : découpe **260 × 30 mm** sur le bas du tube (de 186 à 216 mm).
   - Même découpe au bout de la traverse centrale.
   - Au-dessus de la roue : **pont en U** en tôle de 10 mm qui relie les deux côtés de la découpe (sous 236 mm).
   - Vérifier : jeu ≥ 5 mm entre la roue (210 mm avec la course) et le cadre (216 mm) → jeu de 6 mm.
7. **Passages du levage**
   - Traverse centrale, au centre : trou Ø40 + **fourreau** soudé (tube Ø48 × 4, hauteur 50) pour la vis.
   - Sous la traverse centrale : 4 trous M8 pour le palier de l'écrou tournant P10.
   - Renforts de levage (x = ±170) : 2 trous Ø32 chacun à y = ±110 + **bague** soudée (tube Ø32/Ø20, hauteur 60) pour les colonnes.
   - Support du moteur de levage P08 : petite platine 10 mm sous la traverse centrale, à x = +110.
8. **Trous de fixation**
   - Dessus des tubes : trous M6 pour le capot (pas ≈ 200 mm).
   - Sous la traverse centrale : trous **M10 ou M12** pour les supports moteur (IF-01).
   - Aux 4 coins : trous pour les supports des 2 lidars.
   - Avant et arrière : trous pour les pare-chocs.
9. **Matériau** : Acier S235JR (σe = 235 MPa, E = 210 GPa, ρ = 7 850 kg/m³).

### Vérifications
- **Propriétés de masse** : structure + capot + jupes + levage ≤ 70 kg (budget CDC).
- Les roues motrices et les castors touchent le sol au même niveau (vérifier dans l'assemblage).
- Rien ne descend sous 20 mm du sol.

---

## P02 — Capot et jupes (carénage)

**Matériau :** aluminium · **Forme :** P02a = capot du dessus, P02b = 4 jupes autour du cadre.

### P02a — Capot (non porteur)
1. **Tôle** : **Rectangle par le centre** `L` × `l` (950 × 650), **Base/Bossage extrudé** `e_capot` = 2 mm. Dans l'assemblage, la face du bas est à 236 mm.
2. **Trous du levage** : 1 trou Ø40 au centre (vis), 4 trous Ø24 à (±170, ±110) (colonnes).
3. **Coins** : **Congé** R10 sur les 4 arêtes verticales.
4. **Fixation** : trous Ø6,5 en face des trous M6 du cadre.

### P02b — Jupes
1. **Tôlerie** → **Tôle de base** sur une esquisse de contour 940 × 640 (rectangle ouvert sur un coin).
   - Épaisseur 1,5 mm, de z = 45 à z = 235 (sous le capot).
2. **Fenêtres des lidars** : aux 2 coins en diagonale (avant-gauche, arrière-droit).
   - Découpe en arc de 270° autour du coin, hauteur 40 mm, centrée sur le plan du scan.
3. **Boutons d'arrêt d'urgence** : 2 trous Ø22,5 sur les côtés gauche et droit (EX-09).
4. **Voyant et avertisseur** : 1 trou pour le voyant d'état, 1 trou pour le buzzer (EX-11).
5. **Passages de roues** : découpes pour les motrices (Ø200 + 20 mm de jeu).
6. **Trous de fixation** : faits **dans l'assemblage** (Assistant pour le perçage d'assemblage).
7. **Apparence** : couleur du robot réel.

---

## P03 — Disque de levage (plateau)

**Matériau :** aluminium 6061 · **Forme :** disque plat, tenu au centre par la vis.

### Étapes
1. **Disque** : sur le **Plan de dessus**, cercle Ø480, **Base/Bossage extrudé** `e_disque` = 12 mm.
2. **Fixation de la vis** : au centre, trou taraudé **M16** borgne, profondeur 10 mm (le bout de la vis P09 y est vissé et collé).
   - Rien ne dépasse sous le disque : au repos, il pose à plat sur le capot (la traverse centrale est juste dessous).
3. **Fixation des colonnes** : 4 trous taraudés M10 borgnes à (±170, ±110) pour les colonnes P11.
4. **Dessus antidérapant** : apparence caoutchouc (ou rainures de 0,5 mm avec **Enlèvement de matière**).
5. **Bords** : **Congé** R3 sur l'arête du dessus.

### Vérifications
- **Propriétés de masse** ≈ 6 kg.
- **SolidWorks Simulation** : flèche **≤ 3 mm** sous 600 kg (AC-04), disque tenu au centre par la vis. Estimation à la main : ≈ 1 mm. Si c'est trop, passer à 15 mm.
- Centre de gravité de la charge à |x| ≤ 80 mm (GE-07) : les colonnes reprennent le moment.

---

## P06 — Support de moteur avec suspension

**Matériau :** acier S235JR · **Forme :** platine + flasque + 2 guides avec ressort. Même pièce à gauche et à droite (symétrie).

> Faire cette pièce **après** avoir téléchargé le motoréducteur P05 (à renvoi d'angle) et la roue P04 (Ø200).

### Étapes
1. **Platine haute**
   - Esquisse sur le **Plan de dessus** : rectangle 160 × 120 mm.
   - **Base/Bossage extrudé** : `e_platine` = **10 mm** (IF-03).
   - **Assistant pour le perçage** : 4 trous **M10** (ou M12) pour la fixation sous la traverse centrale (IF-01).
2. **Guides de suspension**
   - Sous la platine : 2 cylindres Ø16 × 60 mm (tiges de guidage).
   - 2 cylindres Ø30 × 40 mm autour, pour montrer les ressorts (apparence simple).
3. **Flasque mobile** (le support du moteur)
   - Plaque verticale de 10 mm qui glisse sur les 2 guides.
   - Trou de centrage du motoréducteur = diamètre de la bride + 0,1 mm.
   - Position du trou : axe de roue à **100 mm du sol**, soit **86 mm sous le dessus de la platine** (186 − 100).
   - Trous de la bride : au diamètre et à l'entraxe du catalogue, **Répétition circulaire**.
4. **Butées** : prévoir **≥ 10 mm** de course vers le haut et vers le bas (GE-08).
5. **Nervures** : **Nervure** de 8 mm entre la platine et la flasque fixe.
6. **Finitions** : **Congé** R5 dans les angles.

### Vérifications
- Couple de la roue : ≈ 43,4 N·m en traction, 18 N·m au parking (le motoréducteur doit les tenir).
- Raideur des ressorts ≈ 147 N/mm (deux ressorts en parallèle → ≈ 73,5 N/mm chacun) ; à valider.
- La roue reste dans le passage du cadre sur toute la course.
- Le corps du motoréducteur ne touche pas le moteur de levage P08 ni les colonnes P11.

---

## P08 à P11 — Mécanisme de levage

**Principe :** la **vis** est fixée sous le disque et ne tourne pas. L'**écrou tourne** dans un palier fixé sous la traverse centrale. Le moteur fait tourner l'écrou par une courroie. Ainsi, la vis ne sort jamais au-dessus du disque.

| N° | Pièce | Origine | Cotes de départ |
|---|---|---|---|
| P08 | Moteur de levage + réducteur | téléchargé | ≈ 3 kg, à x = +110 sous la traverse centrale |
| P09 | Vis trapézoïdale Tr20 × 4 | téléchargée (ou cylindre) | longueur 140 mm, bout M16 vissé dans le disque |
| P10 | Écrou tournant + palier + poulie | téléchargé | palier sous la traverse centrale |
| P11 | Colonnes de guidage ×4 | **à dessiner** | Ø20 × 140 mm, acier |

### P11 — Colonne de guidage (à dessiner)
1. Cercle Ø20, **Base/Bossage extrudé** 140 mm.
2. En haut : bout fileté M10 × 15 (**Filetage cosmétique**) pour la visser sous le disque.
3. En bas : **Chanfrein** 1 mm.
4. Matériau : acier C45 (rectifié pour glisser dans la bague).

### Vérifications du levage
- **Plateau en bas** : la vis descend jusqu'à 238 − 140 = **98 mm** ; les colonnes aussi. Tout reste ≥ 20 mm du sol et ne touche ni la batterie ni les motoréducteurs.
- **Plateau levé** : bas de la vis à 158 mm, écrou de 146 à 186 mm → la vis reste engagée sur toute la hauteur de l'écrou.
- **Rien ne dépasse** au-dessus du disque, en bas comme en haut.
- **Effort** : (600 + 6) kg × 9,81 ≈ 5 950 N sur la vis.
- **Couple de l'écrou** ≈ 11 N·m (Tr20 × 4, rendement ≈ 0,35). Vis **irréversible** : le plateau ne descend pas seul.
- Ces valeurs sont des **valeurs de départ** (pas dans le CDC).

---

## P12 — Batterie (bloc) + berceau

**Matériau :** masse fixée · **Forme :** boîte simple avec deux bornes.

### Étapes
1. **Bloc** : **Rectangle par le centre** 350 × 200 mm, **Base/Bossage extrudé** 120 mm.
2. **Arrondis** : **Congé** R5 sur les arêtes verticales.
3. **Bornes** : 2 cylindres Ø12 × 10 mm écartés de 60 mm (rouge +, noir −).
4. **Masse** : **Outils → Évaluer → Propriétés de masse → Remplacer la masse** : **18 kg** (IF-05).
5. **Berceau** : une tôle en U de 3 mm sous la batterie, fixée sous le cadre dans la baie arrière (x ≈ −310).
   - Bas du berceau à 186 − 120 − 3 = 63 mm : **≥ 20 mm** au-dessus du sol (OK).
   - Prévoir l'accès sur le côté pour sortir la batterie (IF-05).

### Vérifications
- La batterie ne touche ni les castors arrière (x = −350, y = ±260) ni les colonnes (x = −170).
- La batterie à l'arrière décale un peu le centre de gravité (≈ 30 mm) : à compenser avec le boîtier P13 à l'avant.

---

## P13 — Boîtier électronique

**Matériau :** aluminium · **Forme :** boîte creuse avec trous d'aération.

### Étapes
1. **Boîte** : rectangle 300 × 200 mm, **Base/Bossage extrudé** 100 mm.
2. **Creuser** : **Coque** de 2 mm (garder la boîte fermée).
3. **Pattes** : 4 languettes 30 × 20 × 3 mm avec un trou Ø6,6 ; **Symétrie**.
4. **Aération** : fente 40 × 4 mm, **Répétition linéaire** ×8, pas de 8 mm.
5. **Connecteurs** : 3 trous Ø16 sur une face d'extrémité.
6. **Masse** : **Remplacer la masse** ≈ 3 kg.

### Vérifications
- Électronique + 2 scanners + câblage ≤ **8 kg** (budget CDC).
- Indice de protection visé : IP54 pour l'électronique (CDC §5).

---

## P17 — Pare-chocs sensible

**Matériau :** caoutchouc (apparence) · **Forme :** barre arrondie avec un contact d'arrêt. Même pièce à l'avant et à l'arrière.

### Étapes
1. **Profil** : sur le **Plan de droite**, rectangle 30 × 40 mm ; côté avant remplacé par un **arc tangent**.
2. **Barre** : **Base/Bossage extrudé**, **Plan milieu**, 600 mm.
3. **Bouts** : **Congé** R15.
4. **Bande de contact** : à l'intérieur, un **Enlèvement de matière** de 10 × 10 mm sur toute la longueur → logement de la bande sensible (contact qui arrête le robot, EX-09).
5. **Fixation** : 2 trous M8 borgnes, profondeur 15 mm, écartés de 400 mm.
6. **Apparence** : caoutchouc noir + bande jaune.

### Vérifications
- Bas du pare-chocs **≥ 20 mm** au-dessus du sol (par exemple de z = 40 à z = 80).
- Il ne coupe pas le plan de scan des lidars.

---

## Pièces ajoutées par le CDC (téléchargées, pas à dessiner)

| N° | Pièce | Qté | Réf. CDC |
|---|---|---|---|
| P14 | Scanner LiDAR de sécurité (SICK nanoScan3, microScan3…) | **2** (avant : 1) | EX-10, IF-06 |
| P18 | Voyant d'état / colonne lumineuse | 1 | EX-11 |
| P19 | Avertisseur sonore (buzzer) | 1 | EX-11 |

---

## Budget de masse (à vérifier avec Propriétés de masse)

| Groupe | Budget CDC | Estimation V3 | Pièces concernées |
|---|---|---|---|
| Structure, capot, jupes, soudures, visserie | 70 kg (levage compris) | ≈ 30 kg | P01, P02 |
| Levage (disque, vis, écrou, moteur, colonnes) | (dans les 70 kg) | ≈ 13 kg | P03, P08 à P11 |
| Batterie | 18 kg | 18 kg | P12 |
| Motoréducteurs, motrices, suspensions | 24 kg | à vérifier | P04, P05, P06 |
| Électronique, scanners, câblage | 8 kg | à vérifier | P13, P14, P15, P16, P18, P19 |
| Castors ×4 | 12 kg | à vérifier | P07 |
| **Total robot vide** | **≤ 132 kg** | | |
| Charge utile | 600 kg | | — |
| **Total en charge** | **732 kg** | | |

---

## Récapitulatif

| N° | Pièce | Outils principaux | Difficulté | Temps estimé |
|---|---|---|---|---|
| P01 | Cadre mécano-soudé | Construction soudée, Ajuster, Plaque, Perçage | ★★★ | 5 à 7 h |
| P02 | Capot + jupes | Extrusion, Tôlerie, Perçage d'assemblage | ★★ | 2 à 3 h |
| P03 | Disque de levage | Extrusion, Perçage (taraudage), Congé | ★ | 1 h |
| P06 | Support moteur + suspension | Extrusion, Perçage, Nervure | ★★★ | 2 à 3 h |
| P11 | Colonne de guidage | Extrusion, Filetage cosmétique | ★ | 20 min |
| P12 | Batterie + berceau | Extrusion, Congé, Remplacer la masse | ★ | 45 min |
| P13 | Boîtier électronique | Extrusion, Coque, Répétition linéaire | ★ | 1 h |
| P17 | Pare-chocs sensible | Esquisse avec arc, Extrusion, Enlèvement | ★ | 45 min |

### Ordre conseillé
1. P03, P11 et P12 (faciles, pour prendre en main les réglages).
2. P01 (le cadre fixe toutes les positions).
3. Télécharger P08, P09, P10 et monter le levage dans un sous-assemblage.
4. P06 (dès que le motoréducteur P05 et la roue P04 Ø200 sont téléchargés).
5. P13, puis P02 (le capot et les jupes dépendent du cadre, du levage et des lidars).
6. P17 en dernier.

### Mouvements dans l'URDF (mis à jour)
- Roues motrices : liaison **continue** (`continuous`), axe à z = 100 mm, y = ±260 mm.
- Castors : liaison **fixe** (ou `continuous` si besoin de réalisme).
- Plateau (disque) : liaison **prismatique** (`prismatic`) selon z, de 0 à 60 mm.
- Suspension : non simulée dans Gazebo pour la version simplifiée.

### Checklist pour chaque pièce
- [ ] Origine au centre et sur la face du bas.
- [ ] Cotes CDC liées aux variables globales.
- [ ] Esquisses entièrement contraintes (noires, pas bleues).
- [ ] Matériau ou masse donnée.
- [ ] Apparence (couleur) donnée.
- [ ] Fichier nommé `Pxx_nom.sldprt`.

---

## Annexe A — Version plateau fixe du CDC (sans levage)

À utiliser si l'encadrant refuse l'écart GE-05. Changements par rapport à la V3 :

| Élément | Version plateau fixe (CDC) |
|---|---|
| P03 | **Tôle 950 × 650 × 4 S235JR**, fixe, dessus à 250 mm, congés R10, trous Ø9 fraisés (M8), masse ≈ 19,4 kg |
| P02a capot | supprimé (la tôle du plateau ferme le dessus) |
| P08 à P11 | supprimés |
| Dessus du cadre | 246 mm (bas du cadre à 196, traverses d'extrémité à 206) |
| Squelette P01 | plan à 221 mm |
| Renforts P01 | transversaux à x = ±227,5 + 1 longitudinal à y = 0 (entraxe ≤ 350 mm) |
| Cale des castors | 196 − 10 − H_castor (castor de 165 mm → 21 mm) |
| P06 | axe de roue à 96 mm sous le dessus de la platine |
| Jupes P02b | de z = 45 à z = 245 |
| Interférence roue / longeron | 4 mm à l'arrêt, 14 mm avec la course ; même découpe 260 × 30 |
| URDF | plateau fixe |
