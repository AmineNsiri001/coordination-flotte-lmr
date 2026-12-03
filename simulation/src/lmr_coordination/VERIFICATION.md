# Vérifier que le projet marche (guide pas à pas, version Nav2)

Toutes les commandes se lancent depuis `~/Projects/Projet_semestriel_5/simulation`.
Avant tout, dans chaque nouveau terminal :
```bash
cd ~/Projects/Projet_semestriel_5/simulation && source /opt/ros/jazzy/setup.bash && source install/setup.bash
```
Après une modification du code ou de la configuration : `colcon build --packages-select lmr_coordination`
(les fichiers sont copiés dans `install/`, pas liés).

**Toujours arrêter une simulation précédente avant d'en lancer une autre** : un Gazebo resté
ouvert en arrière-plan fausse tout (odométrie qui « dérive », robots en double).
```bash
./src/lmr_coordination/scripts/arreter_sim.sh
```

## 1. Les tests unitaires (5 s, sans simulation)
```bash
cd src/lmr_coordination && python3 -m pytest -q test/ && cd ../..
```
Attendu : `39 passed`. Ils vérifient la description de la cellule (axes d'entrée, 2 bornes
pour 3 robots, seuils de recharge), la construction des missions (aller / accoster / sortir),
le vérificateur de plan, la règle de priorité entre robots, la détection d'un robot muet ou
coincé, et le coordinateur LLM (avec un faux modèle, sans Internet).

## 2. Voir la simulation complète (environ 5 min)
Terminal 1 (Gazebo + RViz) :
```bash
ros2 launch lmr_coordination simulation.launch.py scenario:=nominal arret_fin:=false
```
Terminal 2 (tableau de bord en direct) :
```bash
ros2 run lmr_coordination tableau_bord
```
Ce que vous devez voir :
- dans RViz : la carte SLAM de la cellule, les 3 robots localisés dessus (nuage de particules
  AMCL), le chemin calculé par Nav2 pour chacun ;
- les 3 robots quittent leur parking (en haut, y = 15) et vont **librement** (plus de voies
  imposées) jusqu'au point d'approche de leur poste, 2 m devant le support ;
- chaque robot entre seul sous la palette en marche avant, en se calant entre les deux murets,
  la soulève (6 cm), ressort en marche arrière puis la livre de la même façon ;
- au départ, r2 et r3 se croisent près des parkings : l'un des deux affiche l'état `cede`
  (colonne « cède à » du tableau de bord) pendant quelques secondes, puis repart ;
- un robot chargé roule plus lentement (0,5 m/s) ;
- à la fin, les 5 tâches sont `terminee` (environ 260 à 285 s) et les robots rentrent à leur
  parking.

Dans Gazebo : clic gauche = tourner, molette = zoom, clic droit = déplacer. Les axes d'entrée
des postes sont en orange au sol, les bornes de charge (hall sud-ouest) sont des disques rouges.
Sans fenêtres : ajouter `gui:=false rviz:=false`.

Tableau de bord web (plan 2D en direct, tâches, journal, envoi d'ordres) :
```bash
ros2 run lmr_coordination dashboard      # puis ouvrir http://localhost:8080
```

## 3. Donner un ordre à la main
Lancer la simulation sans scénario :
```bash
ros2 launch lmr_coordination simulation.launch.py
```
puis dans un autre terminal :
```bash
ros2 topic pub --once /coordination/ordres std_msgs/msg/String "{data: '{\"type\": \"transport\", \"source\": \"K1\", \"destination\": \"Q1\", \"priorite\": \"normale\"}'}"
```
Postes : K1 K2 K3 (stock, palettes au départ), P1 P2 P3 (production, palette en P3),
Q1 Q2 (quais dehors). Un ordre impossible (source sans palette, poste inconnu, destination
occupée) est refusé : on le voit dans le journal (`ordre_refuse` + raison).

Simuler une panne puis l'évacuation du robot :
```bash
ros2 topic pub --once /r2/panne std_msgs/msg/Bool "{data: true}"
ros2 topic pub --once /coordination/ordres std_msgs/msg/String "{data: '{\"type\": \"evacuer\", \"robot\": \"r2\"}'}"
```
Si la palette n'était pas encore levée, la tâche est confiée à un autre robot (`reaffectation`).

## 4. Vérifier la recharge (2 bornes pour 3 robots, environ 13 min)
```bash
ros2 launch lmr_coordination simulation.launch.py scenario:=recharge
```
Les 3 robots partent avec une batterie basse (37, 29, 28 %). Dans le journal :
`besoin_charge` (sous 25 %, après la tâche en cours) -> `vers_borne` -> `en_charge` ;
le 3ᵉ robot affiche `attente_borne` et attend à son parking ; à 90 % un robot fait
`fin_de_charge`, libère sa borne, et le robot en attente y va. Le scénario s'arrête quand
les trois robots ont fini de se recharger.

## 5. Les briques Nav2 seules (facultatif)
```bash
ros2 launch lmr_coordination navigation.launch.py        # 3 robots, carte, AMCL, Nav2, sans coordinateur
ros2 run lmr_coordination essai_navigation --ros-args -p use_sim_time:=true   # 2e terminal : 3 buts par robot
ros2 launch lmr_coordination cartographie.launch.py      # refait la carte SLAM (r1 seul, parcours auto)
```
`essai_navigation` doit atteindre les 9 buts (5 à 15 cm de précision, erreur AMCL ~10 cm) ;
résultats dans `~/lmr_resultats/<nom_essai>/navigation.yaml`.
`cartographie.launch.py` enregistre la nouvelle carte dans `~/lmr_cartes/cellule.{pgm,yaml}` ;
la carte utilisée par la navigation reste celle de `cartes/` tant qu'on ne l'y a pas copiée
(puis `colcon build`).

## 6. Les essais du rapport (sans fenêtre, environ 2 h, résultats dans ~/lmr_resultats)
```bash
./src/lmr_coordination/scripts/lancer_essais.sh
```
Un essai déjà fait (fichier `TERMINE` dans son dossier) n'est pas refait : pour le relancer,
déplacer ou renommer son dossier. Chaque dossier contient `resume.json` (indicateurs, dont la
position finale réelle des palettes dans Gazebo), `taches.csv`, `evenements.csv` (journal
complet), `positions.csv` (pose vraie et pose AMCL) et `figures/` (trajectoires, Gantt,
batterie, distance). `~/lmr_resultats/figures/` contient le plan de la cellule et la
comparaison des variantes du nominal.

Valeurs de référence (26–27/11, chapitre 6 du rapport) :

| Essai | Attendu |
|---|---|
| E1 nominal (×3) + E8 + E13 + E14 | 5/5 tâches, 256–283 s, distance mini 1,28–1,48 m, accostage ≈ 1 cm |
| E2 FIFO | 5/5, 282 s, plus de cessions de passage |
| E3 sans coordination (×3) | 5/5, 244–303 s, distance mini 0,81–0,94 m, 2–3 arrêts lidar |
| E4 latence 0,5 s / 2 s | 5/5, 260 / 251 s ; 2 s rejoué après correction de l'accostage : 255 s, accostage ≤ 1,1 cm |
| E5 urgence | 4/4, préemption d'un robot à t ≈ 16 s |
| E6 panne | 3/3, réaffectation de la tâche du robot en panne, évacuation à 200 s |
| E7 refus | 4 ordres refusés avec leur raison, 1 exécuté |
| E9 endurance | 7/7, 441 s |
| E10 recharge | 3/3 tâches, 3 recharges, un robot attend ~2 min une borne libre |
| E11 silence / E12 coincement | robot muet détecté en 5 s ; robot coincé : 2 aides puis tâche réaffectée |

Avec Nav2, les durées varient d'environ 10 % d'un essai à l'autre : c'est normal.
