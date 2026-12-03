"""Modèle SDF d'un LMR avec des repères TF propres à chaque robot.

Le plugin DiffDrive de models/amr_q3/model.sdf publie la TF « odom -> base_footprint ».
Avec trois robots, il faut des noms distincts (r1/odom, r1/base_footprint, ...) : on
génère donc le SDF de chaque robot à la volée. Les maillages passent en chemin
model:// parce que le modèle est donné en texte à « create » (-string).
"""
import os


def sdf_robot(pkg_share, nom):
    with open(os.path.join(pkg_share, 'models', 'amr_q3', 'model.sdf')) as f:
        sdf = f.read()
    return (sdf.replace('<uri>meshes/', '<uri>model://amr_q3/meshes/')
               .replace('<frame_id>odom</frame_id>', f'<frame_id>{nom}/odom</frame_id>')
               .replace('<child_frame_id>base_footprint</child_frame_id>',
                        f'<child_frame_id>{nom}/base_footprint</child_frame_id>'))


def ponts_robot(monde, nom):
    """Ponts ROS 2 <-> Gazebo d'un robot (format du fichier de configuration de ros_gz_bridge)."""
    base = f'/world/{monde}/model/{nom}/link'
    return [
        {'ros_topic_name': f'/{nom}/pose', 'gz_topic_name': f'/model/{nom}/pose',
         'ros_type_name': 'geometry_msgs/msg/Pose', 'gz_type_name': 'gz.msgs.Pose', 'direction': 'GZ_TO_ROS'},
        {'ros_topic_name': f'/{nom}/cmd_vel', 'gz_topic_name': f'/model/{nom}/cmd_vel',
         'ros_type_name': 'geometry_msgs/msg/Twist', 'gz_type_name': 'gz.msgs.Twist', 'direction': 'ROS_TO_GZ'},
        {'ros_topic_name': f'/{nom}/odom', 'gz_topic_name': f'/model/{nom}/odometry',
         'ros_type_name': 'nav_msgs/msg/Odometry', 'gz_type_name': 'gz.msgs.Odometry', 'direction': 'GZ_TO_ROS'},
        {'ros_topic_name': '/tf', 'gz_topic_name': f'/model/{nom}/tf',
         'ros_type_name': 'tf2_msgs/msg/TFMessage', 'gz_type_name': 'gz.msgs.Pose_V', 'direction': 'GZ_TO_ROS'},
        {'ros_topic_name': f'/{nom}/levage', 'gz_topic_name': f'/model/{nom}/joint/lift_joint/0/cmd_pos',
         'ros_type_name': 'std_msgs/msg/Float64', 'gz_type_name': 'gz.msgs.Double', 'direction': 'ROS_TO_GZ'},
        {'ros_topic_name': f'/{nom}/scan_avant', 'gz_topic_name': f'{base}/lidar_front/sensor/lidar_front/scan',
         'ros_type_name': 'sensor_msgs/msg/LaserScan', 'gz_type_name': 'gz.msgs.LaserScan', 'direction': 'GZ_TO_ROS'},
        {'ros_topic_name': f'/{nom}/scan_arriere', 'gz_topic_name': f'{base}/lidar_rear/sensor/lidar_rear/scan',
         'ros_type_name': 'sensor_msgs/msg/LaserScan', 'gz_type_name': 'gz.msgs.LaserScan', 'direction': 'GZ_TO_ROS'},
    ]
