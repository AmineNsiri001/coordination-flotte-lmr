# Faire tourner la simulation sur la carte graphique NVIDIA

Le PC a deux cartes graphiques : l'Intel Iris Xe intégrée et une NVIDIA RTX 3050.
Les lancements (`simulation`, `navigation`, `cartographie`) envoient automatiquement sur la NVIDIA
le rendu de Gazebo, les scanners simulés (`gpu_lidar`) et RViz (module `lmr_coordination/gpu.py`),
**dès que le pilote NVIDIA est installé**. Aujourd'hui, c'est le pilote libre `nouveau` qui est
chargé : il ne donne pas accès à la RTX, donc le rendu reste sur l'Intel.

Ce qui reste sur le processeur, quoi qu'on fasse : la physique de Gazebo (DART), Nav2,
AMCL, les agents et le coordinateur. Gazebo ne calcule pas la physique sur carte graphique.

## 1. Installer le pilote NVIDIA (une seule fois)

```bash
sudo ubuntu-drivers install
```

Le Secure Boot est activé : `ubuntu-drivers` installe des modules déjà signés par Canonical.
Si l'installation demande malgré tout un mot de passe MOK, il faut le choisir puis, au
redémarrage, valider « Enroll MOK » sur l'écran bleu.

```bash
sudo reboot
```

## 2. Vérifier

```bash
nvidia-smi
```

Au lancement de la simulation, le journal affiche
`[GPU] rendu Gazebo/RViz et scanners gpu_lidar sur la carte NVIDIA`, et `nvidia-smi` montre
`gz sim` et `rviz2` dans la liste des processus.

## Forcer un choix

```bash
LMR_GPU=intel  ros2 launch lmr_coordination simulation.launch.py   # rester sur l'Intel
LMR_GPU=nvidia ros2 launch lmr_coordination simulation.launch.py   # forcer la NVIDIA
```
