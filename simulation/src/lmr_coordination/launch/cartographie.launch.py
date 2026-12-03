"""Étape 1 : cartographie de la cellule par un seul LMR (slam_toolbox), carte enregistrée à la fin.

    ros2 launch lmr_coordination cartographie.launch.py            # avec Gazebo et RViz
    ros2 launch lmr_coordination cartographie.launch.py gui:=false # sans fenêtre

Le robot r1 part de la traverse (T1, lacet nul), fait le tour de l'allée, puis la carte est
écrite dans ~/lmr_cartes/cellule.{pgm,yaml,posegraph,data} (origine recalée dans le repère du monde).
Les deux autres robots ne sont pas créés : ils apparaîtraient comme des obstacles fixes sur la carte.
"""
import os
import re
import tempfile

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, EmitEvent, IncludeLaunchDescription, OpaqueFunction,
                            RegisterEventHandler, SetEnvironmentVariable)
from launch.event_handlers import OnProcessExit
from launch.events import Shutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

from lmr_coordination.modele_robot import ponts_robot, sdf_robot
from lmr_coordination.gpu import actions_gpu

MONDE = 'cellule'
NOM = 'r1'
X0, Y0 = -1.5, -6.0   # point T1 ; lacet nul pour que le repère map soit parallèle au monde


def lancer(context):
    pkg = get_package_share_directory('lmr_coordination')
    arg = lambda n: LaunchConfiguration(n).perform(context)  # noqa: E731
    gui = arg('gui').lower() == 'true'
    actions = []
    # cartographie de la cellule vide : sans le piéton, qui laisserait une trace d'obstacle dans la voie est
    with open(os.path.join(pkg, 'worlds', 'cellule.sdf')) as f:
        monde = re.sub(r'<actor name="pieton">.*?</actor>', '', f.read(), flags=re.S)
    fichier_monde = os.path.join(tempfile.gettempdir(), 'cellule_sans_pieton.sdf')
    with open(fichier_monde, 'w') as f:
        f.write(monde)
    gz_args = fichier_monde + (' -r' if gui else ' -r -s --headless-rendering')
    actions.append(IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')),
        launch_arguments={'gz_args': gz_args, 'on_exit_shutdown': 'true'}.items()))

    ponts = [{'ros_topic_name': '/clock', 'gz_topic_name': '/clock', 'ros_type_name': 'rosgraph_msgs/msg/Clock',
              'gz_type_name': 'gz.msgs.Clock', 'direction': 'GZ_TO_ROS'}] + ponts_robot(MONDE, NOM)
    fichier_ponts = os.path.join(tempfile.gettempdir(), 'lmr_ponts_carto.yaml')
    with open(fichier_ponts, 'w') as f:
        yaml.safe_dump(ponts, f)
    actions.append(Node(package='ros_gz_bridge', executable='parameter_bridge', name='ponts',
                        parameters=[{'config_file': fichier_ponts, 'use_sim_time': True}], output='log'))

    actions.append(Node(package='ros_gz_sim', executable='create', output='log',
                        arguments=['-string', sdf_robot(pkg, NOM), '-name', NOM,
                                   '-x', str(X0), '-y', str(Y0), '-z', '0.10', '-Y', '0.0']))
    actions.append(Node(package='lmr_coordination', executable='fusion_scans', name=f'fusion_scans_{NOM}',
                        parameters=[{'nom': NOM, 'use_sim_time': True}], output='log'))
    # slam_toolbox est un nœud « lifecycle » sous Jazzy : son lanceur officiel le configure et l'active
    actions.append(IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(get_package_share_directory('slam_toolbox'), 'launch',
                                                   'online_async_launch.py')),
        launch_arguments={'slam_params_file': os.path.join(pkg, 'config', 'slam_cartographie.yaml'),
                          'use_sim_time': 'true'}.items()))
    if arg('parcours').lower() != 'true':     # robot conduit à la main (tests, téléopération)
        return actions
    carto = Node(package='lmr_coordination', executable='cartographie', name='cartographie', output='screen',
                 parameters=[{'nom': NOM, 'x0': X0, 'y0': Y0, 'fichier': arg('fichier'), 'use_sim_time': True}])
    actions.append(carto)
    actions.append(RegisterEventHandler(OnProcessExit(target_action=carto, on_exit=[EmitEvent(event=Shutdown())])))
    if arg('rviz').lower() == 'true':
        actions.append(Node(package='rviz2', executable='rviz2', output='log',
                            arguments=['-d', os.path.join(get_package_share_directory('slam_toolbox'),
                                                          'config', 'slam_toolbox_default.rviz')],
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
        DeclareLaunchArgument('rviz', default_value='true', description='Fenêtre RViz (carte en construction)'),
        DeclareLaunchArgument('parcours', default_value='true', description='false = pas de parcours automatique'),
        DeclareLaunchArgument('fichier', default_value='~/lmr_cartes/cellule', description='carte enregistrée (sans extension)'),
        OpaqueFunction(function=lancer),
    ])
