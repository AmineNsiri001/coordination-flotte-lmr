#!/usr/bin/env bash
# Lance, sans interface graphique, tous les essais du rapport puis produit les figures.
# Usage : ./src/lmr_coordination/scripts/lancer_essais.sh   (depuis le dossier simulation/)
# Durée : environ 2 h 30 (la simulation tourne à peu près en temps réel).
# Version Nav2 : un essai déjà fait (fichier TERMINE dans son dossier) n'est pas refait.

ICI="$(cd "$(dirname "$0")" && pwd)"
cd "$ICI/../../.."
source /opt/ros/jazzy/setup.bash
source install/setup.bash
R=~/lmr_resultats

essai() {  # nom  arguments...
  local nom=$1; shift
  if [ -f $R/$nom/TERMINE ]; then echo "=== $nom déjà fait"; return; fi
  echo "=== $nom ($*)"
  "$ICI/arreter_sim.sh" 2>/dev/null; sleep 1
  timeout 2000 ros2 launch lmr_coordination simulation.launch.py gui:=false rviz:=false nom_essai:=$nom "$@" \
      > /tmp/lmr_$nom.log 2>&1
  ros2 run lmr_coordination analyse $R/$nom > /dev/null 2>&1 || echo "analyse de $nom impossible"
  grep -E "toutes_taches|durée maximale" /tmp/lmr_$nom.log | tail -1
  grep -qE "résumé écrit" /tmp/lmr_$nom.log && touch $R/$nom/TERMINE
}

essai E1_nominal        scenario:=nominal strategie:=proche
essai E1_nominal_rep2   scenario:=nominal strategie:=proche
essai E1_nominal_rep3   scenario:=nominal strategie:=proche
essai E2_nominal_fifo   scenario:=nominal strategie:=fifo
essai E3_sans_coord     scenario:=nominal coordination:=false
essai E4_latence0.5s    scenario:=nominal latence:=0.5
essai E4_latence2s      scenario:=nominal latence:=2.0
essai E5_urgence        scenario:=urgence
essai E6_panne          scenario:=panne
essai E7_refus          scenario:=refus
essai E8_images         scenario:=nominal cameras:=true
essai E9_endurance      scenario:=endurance
essai E10_recharge      scenario:=recharge
# ajoutés le 27/11 (après la correction de l'accostage)
essai E3_sans_coord_rep2      scenario:=nominal coordination:=false
essai E3_sans_coord_rep3      scenario:=nominal coordination:=false
essai E4_latence2s_correctif  scenario:=nominal latence:=2.0
essai E14_nominal_correctif   scenario:=nominal strategie:=proche

"$ICI/arreter_sim.sh"
ros2 run lmr_coordination analyse --plan --sortie $R/figures
ros2 run lmr_coordination analyse --sortie $R/figures --comparer \
  $R/E1_nominal $R/E1_nominal_rep2 $R/E1_nominal_rep3 $R/E2_nominal_fifo $R/E3_sans_coord $R/E3_sans_coord_rep2 $R/E3_sans_coord_rep3 \
  $R/E4_latence0.5s $R/E4_latence2s $R/E4_latence2s_correctif $R/E14_nominal_correctif $R/E5_urgence $R/E6_panne $R/E7_refus $R/E9_endurance $R/E10_recharge
echo "résultats : $R"
