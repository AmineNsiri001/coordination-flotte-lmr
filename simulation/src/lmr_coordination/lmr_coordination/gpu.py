"""Choix de la carte graphique pour Gazebo et RViz.

Le PC a deux processeurs graphiques : l'Intel intégré (par défaut) et une NVIDIA RTX 3050.
Le rendu de Gazebo (moteur ogre2) et les scanners simulés (capteurs gpu_lidar) passent par
OpenGL / EGL : ces variables les envoient sur la NVIDIA (« PRIME render offload »).
La physique de Gazebo (DART) et les nœuds ROS 2 (Nav2, coordinateur) restent sur le processeur :
Gazebo ne sait pas calculer la physique sur la carte graphique.

La NVIDIA n'est utilisée que si son pilote propriétaire est chargé ; sinon (pilote libre
nouveau, ou PC sans NVIDIA) rien ne change et la simulation reste sur l'Intel.
Forcer un choix : LMR_GPU=nvidia ou LMR_GPU=intel.
"""
import os

from launch.actions import LogInfo, SetEnvironmentVariable

EGL_NVIDIA = '/usr/share/glvnd/egl_vendor.d/10_nvidia.json'


def pilote_nvidia_charge():
    return os.path.exists('/proc/driver/nvidia/version')


def actions_gpu():
    """Actions de lancement à placer avant Gazebo et RViz."""
    choix = os.environ.get('LMR_GPU', 'auto').lower()
    if choix == 'intel' or (choix == 'auto' and not pilote_nvidia_charge()):
        msg = ('[GPU] rendu sur la carte Intel'
               + ('' if choix == 'intel' else ' : pilote NVIDIA absent (voir simulation/LISEZMOI_GPU.md)'))
        return [LogInfo(msg=msg)]
    actions = [
        SetEnvironmentVariable('__NV_PRIME_RENDER_OFFLOAD', '1'),      # OpenGL (fenêtres Gazebo, RViz)
        SetEnvironmentVariable('__GLX_VENDOR_LIBRARY_NAME', 'nvidia'),
        SetEnvironmentVariable('__VK_LAYER_NV_optimus', 'NVIDIA_only'),
    ]
    if os.path.exists(EGL_NVIDIA):                                     # rendu sans fenêtre (gui:=false)
        actions.append(SetEnvironmentVariable('__EGL_VENDOR_LIBRARY_FILENAMES', EGL_NVIDIA))
    actions.append(LogInfo(msg='[GPU] rendu Gazebo/RViz et scanners gpu_lidar sur la carte NVIDIA'))
    return actions
