# lmr_coordination — coordination d'une flotte de LMR (PS5, ENISo)

Trois robots mobiles latents (modèle `amr_q3` de Jasser, inspiré du Hikrobot Q3-600) transportent
des palettes de 600 kg dans l'entrepôt de Jasser. Déplacements par Nav2 (carte SLAM, AMCL), ordres
JSON venant d'un scénario d'essai, du formulaire manuel ou du **coordinateur LLM** (Gemini) du dashboard :
la phrase de l'opérateur devient un plan d'ordres (robot choisi par ordre), contrôlé à blanc par le
vérificateur (le LLM corrige les ordres refusés), puis confirmé par l'opérateur. Voir `DASHBOARD.md`.

## Architecture
```
phrase ─> LLM (llm.py) ─ plan ─> vérification à blanc ─> opérateur confirme ─┐
ordres JSON (scénario, formulaire) ─────────────────────────────────────────────┤
                                                                                v
coordinateur ─────────────────────────────────────────> /rX/mission ──> agent_robot (x3) ──> Nav2 / Gazebo
  ├─ file des tâches (urgentes d'abord, préemption)       (étapes)       ├─ buts Nav2, accostage sous support
  ├─ affectation (proche | fifo, ou robot choisi par le LLM)             ├─ levage, arrêt sécurité lidar
  ├─ vérificateur (palette, poste libre, robot, batterie)                ├─ dégagements commandés
  ├─ trafic : règle de priorité sous 1,8 m + dégagement de 2 robots      └─ batterie
  ├─ robot coincé (mur, obstacle) : aide (dégagement vers l'espace libre) puis escalade
  ├─ pannes, robot qui ne répond plus (5 s) -> réaffectation
  ├─ recharge : 2 bornes pour 3 robots (25 % / 90 %)
  └─ journal, événements (alertes du chat), mesures CSV/JSON   <── /rX/etat ──┘
```

## Fichiers
| Fichier | Rôle |
|---|---|
| `config/cellule.yaml` | postes, parkings, bornes, axes d'entrée, vitesses, seuils de recharge (source unique) |
| `scripts/generer_monde.py` | génère `worlds/cellule.sdf` depuis `cellule.yaml` |
| `models/` | modèles de Jasser + `palette_600kg` + `support_palette` |
| `lmr_coordination/graphe.py` | postes, parkings, bornes et axes d'entrée lus dans `cellule.yaml` |
| `lmr_coordination/mission.py` | construction des missions et horaires prévus |
| `lmr_coordination/verificateur.py` | contrôle d'un plan avant exécution |
| `lmr_coordination/coordinateur.py` | nœud coordinateur |
| `lmr_coordination/agent_robot.py` | nœud embarqué (un par robot) |
| `lmr_coordination/scenario.py` | joue un scénario daté |
| `lmr_coordination/analyse.py` | figures et tableaux du rapport |
| `lmr_coordination/tableau_bord.py` | tableau de bord en terminal (robots, tâches, cessions) |
| `lmr_coordination/dashboard.py`, `dashboard/index.html` | dashboard web (plan en direct, chat LLM, alertes) |
| `lmr_coordination/llm.py` | coordinateur LLM (Gemini, secours Ollama) : phrase -> plan vérifié |
| `scripts/evaluer_llm.py` | évaluation du LLM sur 31 phrases (sans Gazebo) |
| `scripts/saisir_cle_gemini.sh` | enregistre la clé Gemini (saisie masquée) |
| `config/scenarios/*.yaml` | nominal, urgence, panne, refus, endurance, recharge, silence (robot qui ne répond plus), coincement (obstacle sur un point d'approche), test |
| `scripts/lancer_essais.sh` | tous les essais du rapport, sans fenêtre, puis les figures |
| `scripts/arreter_sim.sh` | arrête ce qui reste d'une simulation (serveur Gazebo orphelin) |
| `test/test_coordination.py` | tests de la cellule, des missions, du vérificateur, de la règle de priorité |
| `test/test_llm.py` | tests du LLM (faux modèle), du contrôle des ordres, des pannes, du silence, du coincement |
| `VERIFICATION.md` | guide pas à pas pour vérifier que tout marche |
| `BILAN_NUIT.md` | résultats de tous les essais et points ouverts |

## Utilisation
```bash
cd ~/Projects/Projet_semestriel_5/simulation
colcon build --packages-select lmr_coordination && source install/setup.bash
ros2 launch lmr_coordination simulation.launch.py scenario:=nominal          # avec Gazebo
ros2 launch lmr_coordination simulation.launch.py scenario:=panne gui:=false # sans fenêtre
ros2 run lmr_coordination analyse ~/lmr_resultats/<essai>                     # figures
./src/lmr_coordination/scripts/lancer_essais.sh                              # tous les essais
```
Options de lancement : `strategie:=proche|fifo`, `coordination:=true|false`, `latence:=0.0`,
`lidar:=true|false`, `cameras:=true` (caméras fixes ; images à lire sur leurs topics, voir BILAN_NUIT.md), `nom_essai:=...`, `arret_fin:=false`
(garder Gazebo ouvert à la fin du scénario).

Tableau de bord : `ros2 run lmr_coordination tableau_bord`. Tests : `python3 -m pytest -q test/`.

Ordre à la main (simulation lancée sans scénario) :
```bash
ros2 topic pub --once /coordination/ordres std_msgs/msg/String \
  "{data: '{\"type\": \"transport\", \"source\": \"K1\", \"destination\": \"P1\", \"priorite\": \"urgente\"}'}"
ros2 topic echo /coordination/journal
```
