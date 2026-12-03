"""Fusion des deux scanners d'un LMR en un seul scan 360° dans le repère <robot>/base_footprint.

Les deux scanners (270° chacun, encastrés dans les coins opposés) couvrent ensemble tout le tour du robot.
slam_toolbox, AMCL et les costmaps de Nav2 attendent un seul LaserScan : ce nœud
ramène chaque point dans le repère du robot puis le range par secteur d'angle (0,5°),
en gardant le point le plus proche.

Entrées : /<nom>/scan_avant, /<nom>/scan_arriere      Sortie : /<nom>/scan
"""
import math

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan

# pose des scanners dans le repère base_footprint (models/amr_q3/model.sdf) : x, y, lacet
SCANNERS = {
    'scan_avant': (0.446, 0.298, 0.785398),
    'scan_arriere': (-0.446, -0.298, -2.356194),
}
DEMI_LONGUEUR, DEMI_LARGEUR = 0.50, 0.35   # points dans l'emprise du robot : ignorés
PAS = math.radians(0.5)
N = int(round(2 * math.pi / PAS))
PORTEE_MAX = 11.0   # 10 m depuis un coin du robot


class FusionScans(Node):
    def __init__(self):
        super().__init__('fusion_scans')
        self.nom = self.declare_parameter('nom', 'r1').value
        self.repere = f'{self.nom}/base_footprint'
        self.derniers = {}
        self.pub = self.create_publisher(LaserScan, f'/{self.nom}/scan', qos_profile_sensor_data)
        for topic in SCANNERS:
            self.create_subscription(LaserScan, f'/{self.nom}/{topic}',
                                     lambda m, t=topic: self.recu(t, m), qos_profile_sensor_data)

    def points(self, topic, m):
        x0, y0, lacet = SCANNERS[topic]
        r = np.asarray(m.ranges, dtype=float)
        a = m.angle_min + np.arange(len(r)) * m.angle_increment + lacet
        ok = np.isfinite(r) & (r >= m.range_min) & (r < m.range_max)
        x = x0 + r[ok] * np.cos(a[ok])
        y = y0 + r[ok] * np.sin(a[ok])
        hors_robot = (np.abs(x) > DEMI_LONGUEUR) | (np.abs(y) > DEMI_LARGEUR)
        return x[hors_robot], y[hors_robot]

    def recu(self, topic, m):
        self.derniers[topic] = m
        if topic != 'scan_avant' or 'scan_arriere' not in self.derniers:
            return
        arriere = self.derniers['scan_arriere']
        # les deux capteurs tournent à 10 Hz avec un léger décalage : on ignore un scan arrière périmé
        dt = abs((m.header.stamp.sec - arriere.header.stamp.sec)
                 + (m.header.stamp.nanosec - arriere.header.stamp.nanosec) * 1e-9)
        if dt > 0.11:
            self.get_logger().warn(f'scans décalés de {dt:.2f} s', throttle_duration_sec=5.0)
            return
        xs, ys = zip(self.points('scan_avant', m), self.points('scan_arriere', arriere))
        x, y = np.concatenate(xs), np.concatenate(ys)
        d = np.hypot(x, y)
        i = (np.round((np.arctan2(y, x) + math.pi) / PAS).astype(int)) % N
        ranges = np.full(N, np.inf)
        np.minimum.at(ranges, i, d)

        out = LaserScan()
        out.header.stamp = m.header.stamp
        out.header.frame_id = self.repere
        out.angle_min = -math.pi
        out.angle_max = -math.pi + (N - 1) * PAS
        out.angle_increment = PAS
        out.scan_time = m.scan_time
        out.range_min = 0.05
        out.range_max = PORTEE_MAX
        out.ranges = ranges.astype(np.float32).tolist()
        self.pub.publish(out)


def main():
    rclpy.init()
    noeud = FusionScans()
    try:
        rclpy.spin(noeud)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        noeud.destroy_node()
        rclpy.try_shutdown()
