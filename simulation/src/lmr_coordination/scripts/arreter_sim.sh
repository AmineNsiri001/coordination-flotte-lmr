#!/usr/bin/env bash
# Arrête proprement tout ce qui reste d'une simulation (serveur Gazebo orphelin, ponts, nœuds).
# Les motifs commencent par « ^ » : ils ne visent que les processus lancés par la simulation.
for motif in '^/usr/bin/python3 /opt/ros/jazzy/bin/ros2 launch lmr_coordination' '^gz sim ' '^/bin/sh -c ruby .*gz sim' \
             '^ruby .*gz sim' 'lib/lmr_coordination/(agent_robot|coordinateur|scenario|fusion_scans|cartographie|essai_navigation|dashboard)' 'slam_toolbox_node' 'lib/nav2_[a-z_]+/' 'lib/rviz2/rviz2' 'ros_gz_bridge/parameter_bridge' \
             'ros_gz_sim/create'; do
  pkill -INT -f "$motif" 2>/dev/null
done
sleep 3
for motif in '^gz sim ' '^/bin/sh -c ruby .*gz sim' '^ruby .*gz sim' 'lib/lmr_coordination/(agent_robot|coordinateur|scenario|fusion_scans|cartographie|essai_navigation|dashboard)' 'slam_toolbox_node' 'lib/nav2_[a-z_]+/' 'lib/rviz2/rviz2' \
             'ros_gz_bridge/parameter_bridge'; do
  pkill -KILL -f "$motif" 2>/dev/null
done
exit 0
