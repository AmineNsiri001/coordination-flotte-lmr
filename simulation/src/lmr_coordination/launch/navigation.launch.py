"""Étape 2 : trois LMR localisés par AMCL sur la carte SLAM et pilotés par Nav2.

    ros2 launch lmr_coordination navigation.launch.py               # Gazebo + RViz
    ros2 launch lmr_coordination navigation.launch.py gui:=false rviz:=false

Chaque robot a sa pile Nav2 dans son espace de noms (/r1, /r2, /r3) : AMCL, planificateur,
contrôleur, comportements de secours, navigateur (action /rX/navigate_to_pose) et lisseur de
vitesse. La carte (cartes/cellule.yaml) est servie une seule fois sur /map.
Les repères TF sont uniques par robot (rX/odom, rX/base_footprint) et partagent l'arbre /tf.
"""
import os
import tempfile

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

from lmr_coordination.modele_robot import ponts_robot, sdf_robot
from lmr_coordination.gpu import actions_gpu

MONDE = 'cellule'
NOEUDS_NAV2 = ['amcl', 'controller_server', 'planner_server', 'behavior_server', 'velocity_smoother', 'bt_navigator']


def pile_nav2(pkg, nom, x, y, lacet, sortie_cmd='cmd_vel'):
    """Nœuds Nav2 d'un robot, avec ses paramètres (modèle config/nav2_lmr.yaml, « ROBOT » remplacé)."""
    with open(os.path.join(pkg, 'config', 'nav2_lmr.yaml')) as f:
        params = yaml.safe_load(f.read().replace('ROBOT', nom))
    fichier = os.path.join(tempfile.gettempdir(), f'lmr_nav2_{nom}.yaml')
    with open(fichier, 'w') as f:
        yaml.safe_dump({nom: params}, f)   # nœuds dans l'espace de noms /<nom>
    commun = {'use_sim_time': True}
    # le contrôleur et les comportements publient vers le lisseur, qui seul commande le robot
    vers_lisseur = [('cmd_vel', 'cmd_vel_nav')]
    noeuds = [
        Node(package='nav2_amcl', executable='amcl', name='amcl', namespace=nom, output='log',
             parameters=[fichier, commun, {'initial_pose': {'x': x, 'y': y, 'z': 0.0, 'yaw': lacet}}]),
        Node(package='nav2_controller', executable='controller_server', name='controller_server', namespace=nom,
             output='log', parameters=[fichier, commun], remappings=vers_lisseur),
        Node(package='nav2_planner', executable='planner_server', name='planner_server', namespace=nom,
             output='log', parameters=[fichier, commun]),
        Node(package='nav2_behaviors', executable='behavior_server', name='behavior_server', namespace=nom,
             output='log', parameters=[fichier, commun], remappings=vers_lisseur),
        Node(package='nav2_velocity_smoother', executable='velocity_smoother', name='velocity_smoother',
             namespace=nom, output='log', parameters=[fichier, commun],
             remappings=[('cmd_vel', 'cmd_vel_nav'), ('cmd_vel_smoothed', sortie_cmd)]),
        Node(package='nav2_bt_navigator', executable='bt_navigator', name='bt_navigator', namespace=nom,
             output='log', parameters=[fichier, commun]),
        Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name='lifecycle_manager_navigation',
             namespace=nom, output='log',
             parameters=[commun, {'autostart': True, 'node_names': NOEUDS_NAV2, 'bond_timeout': 0.0}]),
    ]
    return noeuds


def lancer(context):
    pkg = get_package_share_directory('lmr_coordination')
    arg = lambda n: LaunchConfiguration(n).perform(context)  # noqa: E731
    gui = arg('gui').lower() == 'true'
    with open(os.path.join(pkg, 'config', 'cellule.yaml')) as f:
        cellule = yaml.safe_load(f)

    actions = []
    monde = arg('monde') or os.path.join(pkg, 'worlds', 'cellule.sdf')
    gz_args = monde + (' -r' if gui else ' -r -s --headless-rendering')
    actions.append(IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')),
        launch_arguments={'gz_args': gz_args, 'on_exit_shutdown': 'true'}.items()))

    ponts = [{'ros_topic_name': '/clock', 'gz_topic_name': '/clock', 'ros_type_name': 'rosgraph_msgs/msg/Clock',
              'gz_type_name': 'gz.msgs.Clock', 'direction': 'GZ_TO_ROS'}]
    for r in cellule['robots']:
        ponts += ponts_robot(MONDE, r)
    fichier_ponts = os.path.join(tempfile.gettempdir(), 'lmr_ponts_nav2.yaml')
    with open(fichier_ponts, 'w') as f:
        yaml.safe_dump(ponts, f)
    actions.append(Node(package='ros_gz_bridge', executable='parameter_bridge', name='ponts',
                        parameters=[{'config_file': fichier_ponts, 'use_sim_time': True}], output='log'))

    # carte commune
    actions.append(Node(package='nav2_map_server', executable='map_server', name='map_server', output='log',
                        parameters=[{'yaml_filename': arg('carte'), 'use_sim_time': True}]))
    actions.append(Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name='lifecycle_manager_carte',
                        output='log', parameters=[{'use_sim_time': True, 'autostart': True,
                                                   'node_names': ['map_server']}]))

    lacet = 1.5708   # robots tournés vers le nord sur leur parking
    for r, info in cellule['robots'].items():
        p = cellule['noeuds'][info['parking']]
        actions.append(Node(package='ros_gz_sim', executable='create', output='log',
                            arguments=['-string', sdf_robot(pkg, r), '-name', r, '-x', str(p['x']), '-y', str(p['y']),
                                       '-z', '0.10', '-Y', str(lacet)]))
        actions.append(Node(package='lmr_coordination', executable='fusion_scans', name='fusion_scans', namespace=r,
                            parameters=[{'nom': r, 'use_sim_time': True}], output='log'))
        # avec les agents, la commande Nav2 passe par l'agent du robot (seul maître des roues)
        sortie = 'cmd_vel_nav2' if arg('agents').lower() == 'true' else 'cmd_vel'
        actions += pile_nav2(pkg, r, float(p['x']), float(p['y']), lacet, sortie)

    if arg('rviz').lower() == 'true':
        actions.append(Node(package='rviz2', executable='rviz2', output='log',
                            arguments=['-d', os.path.join(pkg, 'config', 'navigation.rviz')],
                            parameters=[{'use_sim_time': True}]))
    return actions


def generate_launch_description():
    pkg = get_package_share_directory('lmr_coordination')
    return LaunchDescription([
        # Gazebo sur l'interface locale : la simulation ne dépend pas du wifi (sinon, une coupure au
        # lancement laisse le serveur injoignable : « multicast : Network is unreachable »)
        SetEnvironmentVariable('GZ_IP', '127.0.0.1'),
        SetEnvironmentVariable('GZ_SIM_RESOURCE_PATH',
                               os.path.join(pkg, 'models') + ':' + os.environ.get('GZ_SIM_RESOURCE_PATH', '')),
        *actions_gpu(),   # rendu Gazebo/RViz et gpu_lidar sur la carte NVIDIA si son pilote est chargé
        DeclareLaunchArgument('gui', default_value='true', description='Fenêtre Gazebo'),
        DeclareLaunchArgument('rviz', default_value='true', description='Fenêtre RViz'),
        DeclareLaunchArgument('agents', default_value='false',
                              description='true : la commande Nav2 passe par les agents (simulation.launch.py)'),
        DeclareLaunchArgument('monde', default_value='', description='fichier SDF du monde (défaut : worlds/cellule.sdf)'),
        DeclareLaunchArgument('carte', default_value=os.path.join(pkg, 'cartes', 'cellule.yaml'),
                              description='carte de la cellule (étape 1)'),
        OpaqueFunction(function=lancer),
    ])
