"""Simulation de la cellule (version Nav2) : Gazebo + carte + Nav2 x 3 + agents + coordinateur (+ scénario).

Exemples :
    ros2 launch lmr_coordination simulation.launch.py
    ros2 launch lmr_coordination simulation.launch.py scenario:=nominal
    ros2 launch lmr_coordination simulation.launch.py scenario:=nominal gui:=false rviz:=false coordination:=false
    ros2 launch lmr_coordination simulation.launch.py scenario:=panne strategie:=fifo latence:=2.0

Sans scénario, on envoie les ordres à la main :
    ros2 topic pub --once /coordination/ordres std_msgs/msg/String \\
        "{data: '{\\"type\\": \\"transport\\", \\"source\\": \\"K1\\", \\"destination\\": \\"P1\\"}'}"

Les robots se localisent avec AMCL sur la carte construite par SLAM (cartographie.launch.py)
et se déplacent avec Nav2 ; l'agent de chaque robot fait lui-même l'accostage sous les palettes.
"""
import os

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, EmitEvent, IncludeLaunchDescription,
                            OpaqueFunction, RegisterEventHandler, SetEnvironmentVariable)
from launch.event_handlers import OnProcessExit
from launch.events import Shutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

from lmr_coordination.gpu import actions_gpu

MONDE = 'cellule'

# caméras fixes : x y z roulis tangage lacet
CAMERAS = {
    'vue_ensemble': '-1.5 -19 8 0 0.38 1.5708',  # allée centrale, vers le nord (sous le toit à 12,6 m)
    'vue_quais': '6.5 -31 4 0 0.35 2.45',        # quais d'expédition, dehors
    'vue_postes': '3.0 -3.5 3.5 0 0.38 1.98',    # postes de production et voie est
    'vue_dessus': '-1.5 4 11.5 0 1.5708 1.5708', # verticale au-dessus des postes (toit à 12,6 m)
}
CAMERA_SDF = """<sdf version='1.9'><model name='{nom}'><static>true</static>
<link name='link'><sensor name='camera' type='camera'><update_rate>0.2</update_rate><always_on>true</always_on>
<camera><horizontal_fov>1.2</horizontal_fov><image><width>1600</width><height>1000</height></image>
<clip><near>0.1</near><far>200</far></clip><save enabled='true'><path>{dossier}</path></save></camera>
</sensor></link></model></sdf>"""


def lancer(context):
    pkg = get_package_share_directory('lmr_coordination')
    with open(os.path.join(pkg, 'config', 'cellule.yaml')) as f:
        cellule = yaml.safe_load(f)
    arg = lambda n: LaunchConfiguration(n).perform(context)  # noqa: E731
    scenario = arg('scenario')
    batteries = {}
    if scenario:
        chemin = scenario if os.path.isfile(scenario) else os.path.join(pkg, 'config', 'scenarios', f'{scenario}.yaml')
        with open(chemin) as f:
            batteries = yaml.safe_load(f).get('batteries', {})
    nom_essai = arg('nom_essai') or (f'{scenario or "manuel"}_{arg("strategie")}'
                                     f'_{"coord" if arg("coordination") == "true" else "sanscoord"}'
                                     f'_lat{arg("latence")}')

    # Gazebo, ponts, carte, AMCL et Nav2 des trois robots
    actions = [IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(pkg, 'launch', 'navigation.launch.py')),
        launch_arguments={'gui': arg('gui'), 'rviz': arg('rviz'), 'agents': 'true'}.items())]

    for r in cellule['robots']:
        actions.append(Node(package='lmr_coordination', executable='agent_robot', name=f'agent_{r}', output='log',
                            parameters=[{'nom': r, 'soc_initial': float(batteries.get(r, 90.0)),
                                         'lidar_securite': arg('lidar').lower() == 'true',
                                         'use_sim_time': True}]))

    actions.append(Node(package='lmr_coordination', executable='coordinateur', name='coordinateur', output='screen',
                        parameters=[{'strategie': arg('strategie'),
                                     'coordination': arg('coordination').lower() == 'true',
                                     'latence': float(arg('latence')),
                                     'nom_essai': nom_essai,
                                     'monde': MONDE,
                                     'use_sim_time': True}]))
    # caméras de capture (images PNG pour le rapport), sans effet sur la simulation
    if arg('cameras').lower() == 'true':
        dossier = os.path.join(os.path.expanduser('~/lmr_resultats'), nom_essai, 'images')
        os.makedirs(dossier, exist_ok=True)
        for nom, pose in CAMERAS.items():
            sdf = CAMERA_SDF.format(nom=nom, dossier=os.path.join(dossier, nom))
            x, y, z, ro, ta, la = pose.split()
            actions.append(Node(package='ros_gz_sim', executable='create', output='log',
                                arguments=['-string', sdf, '-name', nom, '-x', x, '-y', y, '-z', z,
                                           '-R', ro, '-P', ta, '-Y', la]))
    if scenario:
        sc = Node(package='lmr_coordination', executable='scenario', name='scenario', output='screen',
                  parameters=[{'scenario': scenario, 'use_sim_time': True}])
        actions.append(sc)
        if arg('arret_fin').lower() == 'true':
            actions.append(RegisterEventHandler(OnProcessExit(target_action=sc, on_exit=[EmitEvent(event=Shutdown())])))
    return actions


def generate_launch_description():
    pkg = get_package_share_directory('lmr_coordination')
    modeles = os.path.join(pkg, 'models')
    return LaunchDescription([
        # Gazebo sur l'interface locale : la simulation ne dépend pas du wifi (sinon, une coupure au
        # lancement laisse le serveur injoignable : « multicast : Network is unreachable »)
        SetEnvironmentVariable('GZ_IP', '127.0.0.1'),
        SetEnvironmentVariable('GZ_SIM_RESOURCE_PATH', modeles + ':' + os.environ.get('GZ_SIM_RESOURCE_PATH', '')),
        *actions_gpu(),   # rendu Gazebo/RViz et gpu_lidar sur la carte NVIDIA si son pilote est chargé
        DeclareLaunchArgument('gui', default_value='true', description='Fenêtre Gazebo'),
        DeclareLaunchArgument('rviz', default_value='true', description='Fenêtre RViz'),
        DeclareLaunchArgument('scenario', default_value='', description='nominal | urgence | panne | refus | endurance | recharge | test'),
        DeclareLaunchArgument('strategie', default_value='proche', description='proche | fifo'),
        DeclareLaunchArgument('coordination', default_value='true',
                              description='false = pas de règle de priorité (Nav2 seul)'),
        DeclareLaunchArgument('latence', default_value='0.0', description='retard réseau simulé (s)'),
        DeclareLaunchArgument('lidar', default_value='true', description='arrêt de sécurité lidar'),
        DeclareLaunchArgument('nom_essai', default_value='', description='dossier dans ~/lmr_resultats'),
        DeclareLaunchArgument('cameras', default_value='false', description='enregistre des vues PNG toutes les 5 s'),
        DeclareLaunchArgument('arret_fin', default_value='true', description='tout arrêter à la fin du scénario'),
        OpaqueFunction(function=lancer),
    ])
