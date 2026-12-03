#!/usr/bin/env python3
"""Bilan de masse et centre de gravité du modèle URDF (EX-03, EX-04, EX-06).

Usage :
    ros2 run q3600_description bilan_masse.py                 # robot à vide
    ros2 run q3600_description bilan_masse.py payload:=true   # robot chargé 600 kg
    ros2 run q3600_description bilan_masse.py fichier.urdf
"""
import math
import os
import subprocess
import sys
import xml.etree.ElementTree as ET


def matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def transform(xyz, rpy):
    r, p, y = rpy
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr, xyz[0]],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr, xyz[1]],
        [-sp, cp * sr, cp * cr, xyz[2]],
        [0, 0, 0, 1],
    ]


def origin(elem):
    o = elem.find('origin') if elem is not None else None
    if o is None:
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    xyz = [float(v) for v in o.get('xyz', '0 0 0').split()]
    rpy = [float(v) for v in o.get('rpy', '0 0 0').split()]
    return xyz, rpy


def charger_urdf(args):
    if args and args[0].endswith('.urdf'):
        return ET.parse(args[0]).getroot()
    try:
        from ament_index_python.packages import get_package_share_directory
        xacro_file = os.path.join(get_package_share_directory('q3600_description'), 'urdf', 'q3600.urdf.xacro')
    except Exception:
        xacro_file = os.path.join(os.path.dirname(__file__), '..', 'urdf', 'q3600.urdf.xacro')
    sortie = subprocess.run(['xacro', xacro_file] + args, check=True, capture_output=True, text=True).stdout
    return ET.fromstring(sortie)


def cdg(robot, q_levage):
    joints = {j.find('child').get('link'): j for j in robot.findall('joint')}
    cache = {}

    def pose_link(nom):
        if nom in cache:
            return cache[nom]
        j = joints.get(nom)
        if j is None:
            t = transform([0, 0, 0], [0, 0, 0])
        else:
            xyz, rpy = origin(j)
            t = matmul(pose_link(j.find('parent').get('link')), transform(xyz, rpy))
            if j.get('type') == 'prismatic':
                axe = [float(v) for v in j.find('axis').get('xyz').split()]
                t = matmul(t, transform([q_levage * a for a in axe], [0, 0, 0]))
        cache[nom] = t
        return t

    masse, moment = 0.0, [0.0, 0.0, 0.0]
    for link in robot.findall('link'):
        inertial = link.find('inertial')
        if inertial is None:
            continue
        m = float(inertial.find('mass').get('value'))
        xyz, rpy = origin(inertial)
        p = matmul(pose_link(link.get('name')), transform(xyz, rpy))
        masse += m
        for i in range(3):
            moment[i] += m * p[i][3]
    return masse, [c / masse for c in moment]


def main():
    args = sys.argv[1:]
    robot = charger_urdf(args)
    charge = any(l.get('name') == 'charge_link' for l in robot.findall('link'))

    print('Masses par organe :')
    for link in robot.findall('link'):
        inertial = link.find('inertial')
        if inertial is not None:
            print(f"  {link.get('name'):<30s} {float(inertial.find('mass').get('value')):8.2f} kg")

    for q, nom, limite in ((0.0, 'disque en bas ', 0.45), (0.060, 'disque en haut', 0.50)):
        m, g = cdg(robot, q)
        print(f'\n{nom} : masse = {m:.2f} kg ; CDG = ({g[0]*1000:.1f} ; {g[1]*1000:.1f} ; {g[2]*1000:.1f}) mm')
        if charge:
            ok = 'OK' if g[2] <= limite else 'NON CONFORME'
            print(f'  EX-06 : h = {g[2]:.3f} m <= {limite:.2f} m -> {ok}')
    if not charge:
        m, _ = cdg(robot, 0.0)
        print(f"\nEX-03 : masse propre = {m:.2f} kg <= 132 kg -> {'OK' if m <= 132.0 + 1e-6 else 'NON CONFORME'}")
        print('  (EX-06 se vérifie en charge : relancer avec payload:=true)')


if __name__ == '__main__':
    main()
