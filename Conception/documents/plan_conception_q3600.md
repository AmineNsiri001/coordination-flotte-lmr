# Plan de conception SolidWorks — LMR (modèle Hikrobot Q3-600, version simplifiée)

## 1. But
Dessiner une **version simplifiée** du Q3-600 : la forme extérieure, les roues et le levage.
Elle sert à deux choses : montrer le robot dans le rapport, puis l'exporter en **URDF** pour Gazebo.
On ne dessine **pas** la visserie, les roulements, les câbles ni l'intérieur des moteurs.

Idée clé : **on dessine nous-mêmes les pièces propres à notre robot**, et on **télécharge les pièces du commerce** (moteurs, roues, lidar…) chez les fabricants.

## 2. Dimensions de départ
Hikrobot ne publie pas les dimensions. On part de valeurs **estimées**, à corriger dès qu'on a la fiche constructeur.

| Grandeur | Valeur de départ |
|---|---|
| Longueur × largeur × hauteur (plateau en bas) | ≈ 950 × 650 × 250 mm |
| Course de levage | 60 mm (donnée constructeur) |
| Diamètre roue motrice | ≈ 150 mm |
| Diamètre roue folle | ≈ 75 mm |
| Garde au sol | ≈ 25 mm |

Conseil : mettre ces valeurs dans une **table de paramètres** SolidWorks (Équations) pour tout changer d'un coup.
Attention : choisir d'abord les pièces téléchargées (roues, moteurs), **puis** dessiner le châssis autour d'elles.

## 3. Liste des 17 pièces

Légende : **À dessiner** = conception par l'équipe · **Téléchargeable** = modèle 3D prêt chez un fabricant ou une bibliothèque.

| N° | Pièce | Qté | Origine | Mots-clés pour la recherche |
|---|---|---|---|---|
| P01 | Châssis (plaque de base + bords) | 1 | **À dessiner** | — |
| P02 | Capot supérieur | 1 | **À dessiner** | — |
| P03 | Plateau de levage | 1 | **À dessiner** | — |
| P04 | Roue motrice | 2 | Téléchargeable | « AGV drive wheel », « polyurethane drive wheel 150 mm » |
| P05 | Moteur-réducteur de roue | 2 | Téléchargeable | « brushless gear motor 48V », « planetary gearmotor » |
| P06 | Support de moteur | 2 | **À dessiner** | — (dépend du moteur choisi) |
| P07 | Roue folle | 4 | Téléchargeable | « swivel caster 75 mm », « castor wheel » |
| P08 | Moteur de levage | 1 | Téléchargeable | « DC gear motor », « stepper motor NEMA 23 » |
| P09 | Vis de levage | 1 | Téléchargeable | « trapezoidal lead screw Tr16 », « ball screw » |
| P10 | Écrou de levage | 1 | Téléchargeable | « lead screw nut », « ball screw nut » |
| P11 | Colonne de guidage | 4 | Téléchargeable | « linear shaft 16 mm », « guide post bushing » |
| P12 | Batterie (bloc) | 1 | **À dessiner** | Simple parallélépipède aux dimensions d'une batterie 48 V |
| P13 | Boîtier électronique | 1 | **À dessiner** | Simple boîte |
| P14 | Lidar | 1 | Téléchargeable | « SICK nanoScan3 », « Hokuyo UST-10LX », « RPLIDAR A2 » |
| P15 | Caméra QR (vers le bas) | 1 | Téléchargeable | « industrial camera », « Intel RealSense » |
| P16 | Bouton d'arrêt d'urgence | 2 | Téléchargeable | « emergency stop button 22 mm », « XB4 » |
| P17 | Pare-chocs | 2 | **À dessiner** | — |

**Bilan**
- **7 pièces à dessiner** : P01, P02, P03, P06, P12, P13, P17.
- **10 pièces téléchargeables** : P04, P05, P07, P08, P09, P10, P11, P14, P15, P16.
- **17 pièces différentes → 28 pièces dans l'assemblage final.**

Astuce : certains fabricants vendent un **bloc roue + moteur + réducteur** tout fait (« AGV drive unit »). Si on en trouve un, P04 + P05 deviennent une seule pièce téléchargée.

## 4. Sous-assemblages — 3 sous-assemblages

| Sous-assemblage | Contenu | Nb de pièces | Utilisé |
|---|---|---|---|
| SA1 — Module de traction | P04 + P05 + P06 | 3 | 2 fois (gauche et droite) |
| SA2 — Module de levage | P03 + P08 + P09 + P10 + 4 × P11 | 8 | 1 fois |
| SA3 — Châssis équipé | P01 + 4 × P07 + P12 + P13 + P14 + P15 + 2 × P16 + 2 × P17 | 13 | 1 fois |

Assemblage final = SA3 + 2 × SA1 + SA2 + P02 (capot)
→ 13 + 6 + 8 + 1 = **28 pièces**.

## 5. Où trouver les modèles 3D

### Bibliothèques générales (toutes marques)
| Site | Ce qu'on y trouve | Remarque |
|---|---|---|
| **3D ContentCentral** (3dcontentcentral.com) | Pièces du commerce au format SolidWorks | Site de Dassault, accessible depuis l'onglet « Bibliothèque de conception » de SolidWorks |
| **SolidWorks Toolbox** | Vis, écrous, rondelles, roulements | Déjà inclus dans SolidWorks |
| **TraceParts** (tracepartsonline.net) | Catalogues de milliers de fabricants | Inscription gratuite |
| **PARTcommunity / CADENAS** (partcommunity.com) | Catalogues fabricants, format SolidWorks natif | Inscription gratuite |
| **GrabCAD Library** (grabcad.com/library) | Modèles partagés par des ingénieurs : robots AGV complets, lidars, moteurs | Qualité variable, vérifier les cotes |
| **Onshape (documents publics)** | Modèles publics exportables en STEP | Compte gratuit |
| **Thingiverse / Printables** | Petites pièces (supports, boîtiers) | Surtout pour l'impression 3D |

### Fabricants par type de pièce
| Pièce | Fabricants qui donnent les fichiers CAO |
|---|---|
| Roues motrices et roues folles | Blickle, Tente, Colson |
| Moteurs-réducteurs | Maxon, Nidec, Bosch Rexroth, Faulhaber |
| Vis, écrous, guidages linéaires | igus, Misumi, HIWIN, Bosch Rexroth |
| Pièces mécaniques diverses | Misumi, McMaster-Carr (téléchargement CAO direct sur la page produit) |
| Lidar | SICK, Hokuyo, Slamtec (RPLIDAR) |
| Caméra | Basler, Intel RealSense |
| Bouton d'arrêt d'urgence | Schneider Electric, Eaton, Siemens |

### Pour s'inspirer du robot complet
Sur GrabCAD, chercher : « jacking AGV », « latent AGV », « Kiva robot », « warehouse robot ».
On n'y trouvera pas le Q3-600 officiel, mais des robots de la même famille utiles pour la forme et le levage.

### Conseils pour les fichiers téléchargés
- Prendre le format **STEP** (.step / .stp) si le format SolidWorks n'existe pas : SolidWorks l'ouvre directement.
- **Simplifier** les pièces téléchargées (supprimer les filetages, logos, petits trous) : sinon l'URDF et Gazebo deviennent lents.
- Vérifier les cotes principales avec la fiche technique du produit.
- Vérifier la licence sur GrabCAD : usage pour un projet d'école en général autorisé, mais citer la source dans le rapport.

## 6. Mouvements à prévoir (utiles pour l'URDF)

| Mouvement | Pièce | Type |
|---|---|---|
| Rotation roue gauche | P04 | Rotation libre (continuous) |
| Rotation roue droite | P04 | Rotation libre (continuous) |
| Montée du plateau | P03 | Glissière 0 → 60 mm (prismatic) |
| Roues folles | P07 | Fixées (simplification pour Gazebo) |

Le Q3-600 réel peut aussi faire tourner le plateau. **On ne le fait pas** dans cette version.

## 7. Étapes de travail

| Étape | Travail | Résultat |
|---|---|---|
| 1 | Choisir et télécharger les pièces du commerce (P04, P05, P07 à P11, P14 à P16) | Dossier « pièces téléchargées » |
| 2 | Simplifier ces pièces et relever leurs cotes | Pièces légères |
| 3 | Fixer les dimensions de départ (table de paramètres) | Fichier de paramètres |
| 4 | Dessiner le châssis P01 et le capot P02 autour des pièces choisies | Forme du robot |
| 5 | Dessiner P06 puis monter SA1 | Module de traction |
| 6 | Dessiner P03 puis monter SA2 | Module de levage |
| 7 | Dessiner P12, P13, P17 puis monter SA3 | Châssis équipé |
| 8 | Assemblage final + vérifier les interférences | Robot complet |
| 9 | Donner les matériaux (acier, aluminium, plastique) | Masse et centre de gravité |
| 10 | Mise en plan + vue éclatée | Images pour le rapport |
| 11 | Export URDF (outil « SolidWorks to URDF Exporter ») | Fichier pour Gazebo |

## 8. Points d'attention
- Placer l'origine de l'assemblage **au sol, au milieu entre les deux roues motrices** : c'est ce que demandent ROS 2 et Nav2.
- Axe X vers l'avant, axe Z vers le haut.
- Garder des formes simples : moins de faces = simulation plus rapide.
- Vérifier que la masse totale est réaliste avant l'export.
- Garder la liste des pièces téléchargées avec leur source : elle servira pour les références du rapport.
