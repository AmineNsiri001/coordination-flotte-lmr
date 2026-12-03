cmake_minimum_required(VERSION 3.8)
project(q3600_description)

find_package(ament_cmake REQUIRED)

install(DIRECTORY urdf meshes launch config worlds rviz
  DESTINATION share/${PROJECT_NAME})

install(PROGRAMS scripts/bilan_masse.py
  DESTINATION lib/${PROJECT_NAME})

ament_package()
