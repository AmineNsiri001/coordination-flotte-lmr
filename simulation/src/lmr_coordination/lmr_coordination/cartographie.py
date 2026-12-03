"""Cartographie de la cellule : un LMR fait le tour de l'allée pendant que slam_toolbox construit la carte.

Le robot est conduit par un simple suivi de points de passage (comme un opérateur qui le
téléguide) ; la carte, elle, est construite par slam_toolbox uniquement à partir du scan
fusionné et de l'odométrie des roues. À la fin, la carte est enregistrée (.pgm + .yaml)
puis recalée dans le repère du monde : le repère « map » de slam_toolbox part de la pose
de départ du robot (lacet nul), il suffit donc de décaler l'origine du fichier .yaml.

    ros2 launch lmr_coordination cartographie.launch.py
"""
import math
import os

import rclpy
import tf2_ros
import yaml
from geometry_msgs.msg import Pose, Twist
from rclpy.node import Node
from slam_toolbox.srv import SaveMap, SerializePoseGraph

# tour de l'allée (repère du monde) ; « tour » = rotation complète sur place pour bien voir autour
PARCOURS = [
    ('T1', -1.5, -6.0, False),   # pas de rotation au départ : le repère de la carte est fixé par les premiers scans
    ('E2', 2.0, -6.0, False), ('E3', 2.0, 0.0, False), ('E5', 2.0, 8.0, False),
    ('E6', 2.0, 12.0, True),
    ('H1', 0.5, 12.0, False), ('bornes', -1.5, 13.5, True),   # devant les parkings / bornes de charge
    ('H3', -3.5, 12.0, False), ('O0', -5.0, 12.0, True),
    ('O2', -5.0, 6.0, False), ('O3', -5.0, 2.0, False), ('O4', -5.0, -6.0, False),
    ('O5', -5.0, -14.0, False), ('O6', -5.0, -22.0, True),
    ('B2', 0.0, -22.0, False), ('E0', 2.0, -22.0, True),
    ('E1', 2.0, -14.0, False), ('E2', 2.0, -6.0, False), ('T1', -1.5, -6.0, True),
]
VITESSE, ROTATION, TOLERANCE = 0.4, 0.4, 0.25
ATTENTE = 5.0   # s : sans elle, la première rotation patine (robot pas encore posé) et l'odométrie dérive de 40°


def lacet(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


def angle(a):
    return math.atan2(math.sin(a), math.cos(a))


class Cartographie(Node):
    def __init__(self):
        super().__init__('cartographie')
        self.nom = self.declare_parameter('nom', 'r1').value
        self.depart = (self.declare_parameter('x0', -1.5).value, self.declare_parameter('y0', -6.0).value)
        self.fichier = os.path.expanduser(self.declare_parameter('fichier', '~/lmr_cartes/cellule').value)
        os.makedirs(os.path.dirname(self.fichier), exist_ok=True)
        self.pose = None
        self.i = 0
        self.tour = None          # lacet cumulé pendant une rotation complète
        self.fini = False
        self.termine = False      # carte écrite : le nœud s'arrête (et le lancement avec lui)
        self.debut = None         # le robot vient d'être créé : on le laisse se poser sur ses roues
        self.create_subscription(Pose, f'/{self.nom}/pose', self.recu_pose, 10)
        self.cmd = self.create_publisher(Twist, f'/{self.nom}/cmd_vel', 10)
        self.cli_carte = self.create_client(SaveMap, '/slam_toolbox/save_map')
        self.cli_graphe = self.create_client(SerializePoseGraph, '/slam_toolbox/serialize_map')
        self.tf = tf2_ros.Buffer()
        self.tf_ecoute = tf2_ros.TransformListener(self.tf, self)
        self.create_timer(0.1, self.boucle)
        self.get_logger().info(f'cartographie : {len(PARCOURS)} points de passage')

    def recu_pose(self, m):
        self.pose = (m.position.x, m.position.y, lacet(m.orientation))

    def envoyer(self, v, w):
        t = Twist()
        t.linear.x, t.angular.z = float(v), float(w)
        self.cmd.publish(t)

    def boucle(self):
        if self.fini or self.pose is None:
            return
        maintenant = self.get_clock().now().nanoseconds * 1e-9
        if self.debut is None:
            self.debut = maintenant
        if maintenant - self.debut < ATTENTE:
            return
        if self.i >= len(PARCOURS):
            self.envoyer(0, 0)
            self.fini = True
            self.enregistrer()
            return
        nom, xc, yc, tour = PARCOURS[self.i]
        x, y, th = self.pose
        if self.tour is not None:                       # rotation complète en cours
            self.tour[0] += abs(angle(th - self.tour[1]))
            self.tour[1] = th
            if self.tour[0] >= 2 * math.pi:
                self.tour = None
                self.i += 1
                self.envoyer(0, 0)
            else:
                self.envoyer(0, ROTATION)
            return
        d = math.hypot(xc - x, yc - y)
        if d < TOLERANCE:
            self.get_logger().info(f'point {nom} atteint ({self.i + 1}/{len(PARCOURS)})')
            if tour:
                self.tour = [0.0, th]
            else:
                self.i += 1
            return
        err = angle(math.atan2(yc - y, xc - x) - th)
        if abs(err) > 0.3:
            self.envoyer(0, math.copysign(ROTATION, err))
        else:
            self.envoyer(min(VITESSE, 0.5 * d + 0.1), 1.5 * err)

    def enregistrer(self):
        self.get_logger().info(f'parcours terminé, enregistrement de la carte dans {self.fichier}')
        for cli in (self.cli_carte, self.cli_graphe):
            if not cli.wait_for_service(timeout_sec=10.0):
                self.get_logger().error(f'service {cli.srv_name} absent')
                return
        req = SaveMap.Request()
        req.name.data = self.fichier
        self.cli_carte.call_async(req).add_done_callback(self.carte_enregistree)
        req2 = SerializePoseGraph.Request()
        req2.filename = self.fichier
        self.cli_graphe.call_async(req2)

    def carte_enregistree(self, fut):
        if fut.result() is None or fut.result().result != SaveMap.Response.RESULT_SUCCESS:
            self.get_logger().error('échec de l\'enregistrement de la carte')
            self.termine = True
            return
        # repère map = pose de départ (lacet nul) -> repère du monde : décalage de l'origine
        chemin = self.fichier + '.yaml'
        with open(chemin) as f:
            carte = yaml.safe_load(f)
        carte['origin'][0] += self.depart[0]
        carte['origin'][1] += self.depart[1]
        with open(chemin, 'w') as f:
            yaml.safe_dump(carte, f, default_flow_style=None, sort_keys=False)
        self.get_logger().info(f'carte enregistrée et recalée dans le repère du monde : {chemin}')
        # contrôle : pose estimée par le SLAM (repère du monde) comparée à la pose vraie donnée par Gazebo
        try:
            t = self.tf.lookup_transform('map', f'{self.nom}/base_footprint', rclpy.time.Time()).transform
            xs, ys = t.translation.x + self.depart[0], t.translation.y + self.depart[1]
            x, y, th = self.pose
            ecart = f'écart final SLAM / réalité : {math.hypot(xs - x, ys - y):.2f} m, ' \
                    f'{math.degrees(abs(angle(lacet(t.rotation) - th))):.1f}°'
        except tf2_ros.TransformException as e:
            ecart = f'écart final non mesuré ({e})'
        self.get_logger().info(ecart)
        with open(self.fichier + '.TERMINE', 'w') as f:
            f.write(ecart + '\n')
        self.termine = True


def main():
    rclpy.init()
    noeud = Cartographie()
    try:
        while rclpy.ok() and not noeud.termine:
            rclpy.spin_once(noeud, timeout_sec=0.5)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        noeud.destroy_node()
        rclpy.try_shutdown()
