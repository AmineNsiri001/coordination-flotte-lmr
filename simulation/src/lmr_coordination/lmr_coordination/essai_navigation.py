"""Essai de l'étape 2 : chaque robot reçoit une suite de buts NavigateToPose (les trois en même temps).

Pour chaque but : résultat Nav2, durée, et écart final entre la pose vraie (Gazebo) et le but ;
pendant tout l'essai : écart de localisation AMCL / réalité et distance minimale entre robots.
Résultats dans ~/lmr_resultats/<nom_essai>/navigation.yaml.

    ros2 run lmr_coordination essai_navigation --ros-args -p use_sim_time:=true
"""
import math
import os
import time

import rclpy
import tf2_ros
import yaml
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import Pose, PoseWithCovarianceStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile

# buts (x, y, lacet) : croisements dans l'allée, passages entre les postes, retour au parking
MISSIONS = {
    'r1': [(2.0, -14.0, -1.5708), (-1.5, -6.0, 3.1416), (0.5, 15.0, 1.5708)],
    'r2': [(-5.0, -14.0, -1.5708), (2.0, 2.0, 1.5708), (-1.5, 15.0, 1.5708)],
    'r3': [(-1.5, -20.0, 0.0), (-5.0, 4.0, 1.5708), (-3.5, 15.0, 1.5708)],
}


def lacet(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class EssaiNavigation(Node):
    def __init__(self):
        super().__init__('essai_navigation')
        self.nom_essai = self.declare_parameter('nom_essai', 'nav2_etape2').value
        self.vrai, self.amcl, self.etat = {}, {}, {}
        self.resultats = {r: [] for r in MISSIONS}
        self.erreurs_amcl = {r: [] for r in MISSIONS}
        self.dist_min = math.inf
        self.actions = {}
        for r in MISSIONS:
            self.create_subscription(Pose, f'/{r}/pose', lambda m, r=r: self.vrai.__setitem__(
                r, (m.position.x, m.position.y, lacet(m.orientation))), 10)
            self.create_subscription(PoseWithCovarianceStamped, f'/{r}/amcl_pose', lambda m, r=r: self.amcl.__setitem__(
                r, (m.pose.pose.position.x, m.pose.pose.position.y, lacet(m.pose.pose.orientation))),
                QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))   # AMCL publie en « latched »
            self.actions[r] = ActionClient(self, NavigateToPose, f'/{r}/navigate_to_pose')
            self.etat[r] = {'i': 0, 'en_cours': False, 'debut': None}
        self.tf = tf2_ros.Buffer()
        self.tf_ecoute = tf2_ros.TransformListener(self.tf, self)
        self.create_timer(0.5, self.boucle)
        self.debut = None

    def t(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def envoyer(self, r):
        e = self.etat[r]
        x, y, th = MISSIONS[r][e['i']]
        but = NavigateToPose.Goal()
        but.pose.header.frame_id = 'map'
        but.pose.header.stamp = self.get_clock().now().to_msg()
        but.pose.pose.position.x, but.pose.pose.position.y = x, y
        but.pose.pose.orientation.z, but.pose.pose.orientation.w = math.sin(th / 2), math.cos(th / 2)
        e['en_cours'], e['debut'] = True, self.t()
        self.get_logger().info(f'{r} -> ({x}, {y})')
        self.actions[r].send_goal_async(but).add_done_callback(lambda f, r=r: self.accepte(r, f))

    def accepte(self, r, fut):
        h = fut.result()
        if not h.accepted:
            self.fin_but(r, 'refusé')
            return
        h.get_result_async().add_done_callback(lambda f, r=r: self.fin_but(
            r, {GoalStatus.STATUS_SUCCEEDED: 'atteint', GoalStatus.STATUS_ABORTED: 'abandonné',
                GoalStatus.STATUS_CANCELED: 'annulé'}.get(f.result().status, str(f.result().status))))

    def fin_but(self, r, statut):
        e = self.etat[r]
        x, y, th = MISSIONS[r][e['i']]
        vx, vy, vth = self.vrai.get(r, (math.nan,) * 3)
        res = {'but': [x, y, th], 'statut': statut, 'duree_s': round(self.t() - e['debut'], 1),
               'ecart_position_m': round(math.hypot(vx - x, vy - y), 3),
               'ecart_cap_deg': round(math.degrees(abs(math.atan2(math.sin(vth - th), math.cos(vth - th)))), 1)}
        self.resultats[r].append(res)
        self.get_logger().info(f'{r} : {res}')
        e['i'] += 1
        e['en_cours'] = False

    def boucle(self):
        if self.debut is None:
            if all(c.server_is_ready() for c in self.actions.values()) and len(self.amcl) == len(MISSIONS):
                self.debut = self.t()
                self.get_logger().info('Nav2 prêt sur les trois robots : début de l\'essai')
            return
        for r in MISSIONS:   # écart de localisation (AMCL + odométrie, via TF à l'instant présent) / pose vraie
            try:
                t = self.tf.lookup_transform('map', f'{r}/base_footprint', rclpy.time.Time()).transform
            except tf2_ros.TransformException:
                continue
            if r in self.vrai:
                v = self.vrai[r]
                self.erreurs_amcl[r].append(math.hypot(t.translation.x - v[0], t.translation.y - v[1]))
        noms = list(self.vrai)
        for i, a in enumerate(noms):
            for b in noms[i + 1:]:
                self.dist_min = min(self.dist_min, math.hypot(self.vrai[a][0] - self.vrai[b][0],
                                                              self.vrai[a][1] - self.vrai[b][1]))
        fini = True
        for r, e in self.etat.items():
            if e['i'] < len(MISSIONS[r]):
                fini = False
                if not e['en_cours']:
                    self.envoyer(r)
        if fini:
            self.ecrire()
            raise SystemExit

    def ecrire(self):
        dossier = os.path.expanduser(f'~/lmr_resultats/{self.nom_essai}')
        os.makedirs(dossier, exist_ok=True)
        bilan = {
            'duree_totale_s': round(self.t() - self.debut, 1),
            'distance_min_entre_centres_m': round(self.dist_min, 2),
            'erreur_amcl_m': {r: {'moyenne': round(sum(v) / len(v), 3), 'max': round(max(v), 3)}
                              for r, v in self.erreurs_amcl.items() if v},
            'buts': self.resultats,
            'date': time.strftime('%Y-%m-%d %H:%M'),
        }
        with open(os.path.join(dossier, 'navigation.yaml'), 'w') as f:
            yaml.safe_dump(bilan, f, sort_keys=False, allow_unicode=True)
        self.get_logger().info(f'bilan écrit dans {dossier}/navigation.yaml')


def main():
    rclpy.init()
    noeud = EssaiNavigation()
    try:
        rclpy.spin(noeud)
    except (KeyboardInterrupt, SystemExit, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        noeud.destroy_node()
        rclpy.try_shutdown()
