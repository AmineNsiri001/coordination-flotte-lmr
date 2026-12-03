"""Lance Gazebo (Harmonic) avec le robot q3600, le pont ROS<->Gazebo et, en option, RViz.

Exemples :
    ros2 launch q3600_description gazebo.launch.py
    ros2 launch q3600_description gazebo.launch.py payload:=true payload_x:=0.08
    ros2 launch q3600_description gazebo.launch.py rviz:=true
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    pkg = get_package_share_directory('q3600_description')

    world = LaunchConfiguration('world')
    payload = LaunchConfiguration('payload')
    payload_x = LaunchConfiguration('payload_x')
    meshes = LaunchConfiguration('meshes')
    gui = LaunchConfiguration('gui')
    rviz = LaunchConfiguration('rviz')

    robot_description = ParameterValue(
        Command([
            'xacro ', os.path.join(pkg, 'urdf', 'q3600.urdf.xacro'),
            ' payload:=', payload, ' payload_x:=', payload_x, ' meshes:=', meshes,
        ]),
        value_type=str,
    )

    gz_launch = os.path.join(get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')
    # avec interface graphique
    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(gz_launch),
        launch_arguments={'gz_args': [world, ' -r'], 'on_exit_shutdown': 'true'}.items(),
        condition=IfCondition(gui),
    )
    # serveur seul (gui:=false), rendu hors écran pour les scanners
    gz_sim_serveur = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(gz_launch),
        launch_arguments={'gz_args': [world, ' -r -s --headless-rendering'],
                          'on_exit_shutdown': 'true'}.items(),
        condition=UnlessCondition(gui),
    )

    return LaunchDescription([
        DeclareLaunchArgument('world', default_value=os.path.join(pkg, 'worlds', 'entrepot.sdf')),
        DeclareLaunchArgument('payload', default_value='false',
                              description='Ajoute la charge de 600 kg sur le berceau'),
        DeclareLaunchArgument('payload_x', default_value='0.0',
                              description='Déport de la charge en x (|x| <= 0.08, GE-07)'),
        DeclareLaunchArgument('meshes', default_value='true',
                              description='Visuels Blender (meshes/*.dae) ; false = formes simples'),
        DeclareLaunchArgument('gui', default_value='true', description='Interface graphique Gazebo'),
        DeclareLaunchArgument('rviz', default_value='false'),
        DeclareLaunchArgument('x', default_value='-4.0'),
        DeclareLaunchArgument('y', default_value='1.0'),
        DeclareLaunchArgument('yaw', default_value='0.0'),

        gz_sim,
        gz_sim_serveur,

        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            parameters=[{'robot_description': robot_description, 'use_sim_time': True}],
            output='screen',
        ),

        Node(
            package='ros_gz_sim',
            executable='create',
            arguments=[
                '-topic', 'robot_description', '-name', 'q3600',
                '-x', LaunchConfiguration('x'), '-y', LaunchConfiguration('y'), '-z', '0.005',
                '-Y', LaunchConfiguration('yaw'),
            ],
            output='screen',
        ),

        Node(
            package='ros_gz_bridge',
            executable='parameter_bridge',
            parameters=[{
                'config_file': os.path.join(pkg, 'config', 'ros_gz_bridge.yaml'),
                'use_sim_time': True,
            }],
            output='screen',
        ),

        Node(
            package='rviz2',
            executable='rviz2',
            arguments=['-d', os.path.join(pkg, 'rviz', 'q3600.rviz')],
            parameters=[{'use_sim_time': True}],
            condition=IfCondition(rviz),
        ),
    ])

