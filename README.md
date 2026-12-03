# Coordination d'une flotte de robots mobiles latents (LMR) — ROS 2, Nav2 et LLM

Projet semestriel 5 — ENISo, Département de Mécanique Avancée.

Trois robots mobiles latents inspirés du **Hikrobot MR-Q3-600D** transportent des palettes de 600 kg
dans un entrepôt simulé sous **Gazebo**. Ils se déplacent avec **Nav2** sur une carte construite par
**SLAM**, et un **coordinateur** central leur attribue les tâches, gère le trafic, les pannes et la
recharge. L'opérateur peut donner ses ordres **en langage courant** : un **LLM** (Gemini) les traduit
en plan d'ordres, un vérificateur le contrôle, puis l'opérateur le confirme depuis un tableau de bord web.

<p align="center">
  <img src="docs/media/demo_dashboard.gif" alt="Démonstration du tableau de bord" width="100%">
</p>

▶️ **Vidéo de démonstration (accélérée ×2)** : [`docs/media/demo_dashboard_x2.mp4`](docs/media/demo_dashboard_x2.mp4)
— deux demandes en langage courant, trois transports de palettes (dont un urgent) exécutés de bout
en bout, plan vérifié puis confirmé par l'opérateur. L'animation ci-dessus est accélérée ×8.

---

## Aperçu

| Simulation Gazebo (3 robots, entrepôt) | Robot modélisé sous Blender |
|---|---|
| ![Gazebo](docs/media/gazebo_cellule.jpg) | ![Robot](docs/media/robot_blender.jpg) |

| Tableau de bord « Fleet Command » | Plan proposé par le LLM, à confirmer |
|---|---|
| ![Dashboard](docs/media/dashboard.jpg) | ![Plan LLM](docs/media/dispatch_plan.png) |

| Carte SLAM (slam_toolbox) | Navigation Nav2 dans RViz |
|---|---|
| ![Carte SLAM](docs/media/carte_slam.png) | ![RViz](docs/media/rviz_nav2.png) |

## Fonctionnalités

- **Simulation** Gazebo (ROS 2 Jazzy) : entrepôt, 8 postes (stocks, production, quais d'expédition),
  2 bornes de charge, palettes de 600 kg, piéton mobile.
- **Navigation** : cartographie SLAM (slam_toolbox), localisation AMCL, Nav2 (NavFn + Regulated Pure Pursuit)
  pour chaque robot ; accostage final sous la palette recalé sur les lidars (erreur de quelques millimètres
  à ~1 cm).
- **Coordinateur** : file de tâches avec priorités et préemption des urgences, affectation au robot
  libre le plus proche, vérificateur de plan, règle de priorité entre robots à moins de 1,8 m,
  dégagement d'interblocage, détection de panne / robot muet / robot coincé avec réaffectation,
  recharge automatique (25 % → borne → 90 %).
- **Coordinateur LLM** : la phrase de l'opérateur est découpée en ordres JSON, le robot est choisi,
  le vérificateur contrôle le plan « à blanc » et renvoie les refus au LLM pour correction ;
  **rien n'est exécuté sans confirmation de l'opérateur**.
- **Tableau de bord web** (Python standard + Server-Sent Events, sans dépendance) : carte en direct,
  flotte, missions, journal filtrable, commande manuelle et discussion avec le LLM.

## Résultats principaux

| Essai | Résultat |
|---|---|
| Scénario nominal (5 transports, 3 robots) | 5/5 tâches, 245 à 285 s selon les essais, accostage ≤ 1,3 cm, aucune collision |
| Avec / sans coordination | même durée, mais distance minimale entre robots plus sûre avec coordination |
| Pannes, robot muet, robot coincé | détection et réaffectation automatiques, toutes les tâches terminées |
| Évaluation du LLM (31 phrases) | 30/31 plans corrects avec le modèle principal, décision en 1,85 s en moyenne |
| Tests unitaires | 39 tests (`pytest`) |

| Diagramme de Gantt (nominal) | Trajectoires (nominal) |
|---|---|
| ![Gantt](docs/media/E1_nominal_gantt.png) | ![Trajectoires](docs/media/E1_nominal_trajectoires.png) |

Détails dans le [rapport complet](Rapport/livrables/Rapport_complet.pdf) et le
[rapport court](Rapport/livrables/Rapport_court.pdf).

## Architecture

```
phrase ─> LLM (llm.py) ─ plan ─> vérification à blanc ─> opérateur confirme ─┐
ordres JSON (scénario, formulaire) ─────────────────────────────────────────────┤
                                                                                v
coordinateur ─────────────────────────────────────────> /rX/mission ──> agent_robot (x3) ──> Nav2 / Gazebo
  ├─ file des tâches (urgentes d'abord, préemption)                      ├─ buts Nav2, accostage sous palette
  ├─ affectation (robot le plus proche, ou choisi par le LLM)            ├─ levage, arrêt de sécurité lidar
  ├─ vérificateur (palette, poste libre, robot, batterie)                └─ batterie
  ├─ trafic : priorité sous 1,8 m + dégagement
  ├─ pannes, robot muet, robot coincé -> réaffectation
  └─ recharge : 2 bornes pour 3 robots (25 % / 90 %)
```

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| [`simulation/src/lmr_coordination/`](simulation/src/lmr_coordination) | paquet ROS 2 : coordinateur, agents, LLM, tableau de bord, mondes, scénarios, tests |
| [`simulation/src/q3600_description/`](simulation/src/q3600_description) | description du robot |
| [`Conception/`](Conception) | modèle 3D Blender du robot et ses scripts, plan de conception |
| [`Dossier_technique/`](Dossier_technique) | pièces et assemblages SolidWorks du robot, mises en plan (PDF) |
| [`Rapport/`](Rapport) | sources LaTeX du rapport et PDF finaux dans `livrables/` |
| [`Etat_de_l_art/`](Etat_de_l_art) | état de l'art (LaTeX + PDF) |
| [`docs/media/`](docs/media) | vidéo et captures de ce README |

## Lancer la simulation

Prérequis : Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic, Nav2 et slam_toolbox.

```bash
cd simulation
colcon build && source install/setup.bash
./src/lmr_coordination/scripts/arreter_sim.sh                       # aucune simulation orpheline
ros2 launch lmr_coordination simulation.launch.py scenario:=nominal  # scénario d'essai avec Gazebo
```

Tableau de bord + LLM (simulation lancée sans scénario) :

```bash
ros2 launch lmr_coordination simulation.launch.py      # terminal 1
ros2 run lmr_coordination dashboard                    # terminal 2, puis http://localhost:8080
```

La clé Gemini se lit dans `GEMINI_API_KEY` ou `~/.config/lmr/gemini_api_key`
(`scripts/saisir_cle_gemini.sh`) ; elle n'est jamais stockée dans le dépôt.

Plus de détails : [README du paquet](simulation/src/lmr_coordination/README.md),
[guide de vérification](simulation/src/lmr_coordination/VERIFICATION.md),
[tableau de bord et LLM](simulation/src/lmr_coordination/DASHBOARD.md).

## Crédits

Le monde Gazebo et le modèle de robot de départ proviennent de Chaaben Jasser ; ils ont été adaptés
pour ce projet (palettes, postes, bornes, modèle Blender v3 avec lidars encastrés).
