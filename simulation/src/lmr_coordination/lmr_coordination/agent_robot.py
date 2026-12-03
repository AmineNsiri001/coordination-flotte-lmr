"""Agent embarqué d'un LMR (un nœud par robot), version Nav2.

Il exécute la mission envoyée par le coordinateur, étape par étape :
  - « aller »    : déplacement libre confié à Nav2 (action NavigateToPose) ;
  - « accoster » : entrée en marche avant sous la palette, entre les deux murets du
                   support. Nav2 ne sait pas le faire (20 cm de marge de chaque côté) :
                   l'agent s'aligne sur les murets vus par les lidars, puis avance en
                   se centrant sur eux, et s'arrête au milieu du support ;
  - « sortir »   : retour en marche arrière au point d'approche ;
  - actions à l'arrivée : lever / poser la palette (plateau 0 -> 60 mm), garer (parking
    d'attente), charger (borne de charge : seul endroit où la batterie se recharge).

L'agent est le seul à commander les roues (/<robot>/cmd_vel) : la sortie de Nav2
(/<robot>/cmd_vel_nav2) passe par lui, ce qui permet l'arrêt de sécurité lidar.
Quand le coordinateur lui demande de céder le passage (/<robot>/ceder), le but Nav2
en cours est annulé, puis renvoyé quand la voie est libre.
Chargé : emprise 1,2 x 1,2 m (la palette déborde du robot et les lidars ne la voient
pas), vitesse limitée à 0,5 m/s, rotation à 0,3 rad/s.

La pose utilisée est celle d'AMCL (TF map -> <robot>/base_footprint) ; la pose vraie
de Gazebo sert seulement aux mesures (erreur d'accostage, distances entre robots).
"""
import json
import math

import numpy as np
import rclpy
import tf2_ros
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import Point32, Polygon, Pose, Twist
from nav2_msgs.action import NavigateToPose
from nav2_msgs.msg import SpeedLimit
from nav2_msgs.srv import ClearEntireCostmap
from nav_msgs.msg import Odometry
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool, Float64, String

DEMI_LONGUEUR = 0.475
DEMI_LARGEUR = 0.325
EMPRISE_VIDE = (0.475, 0.325)
EMPRISE_CHARGE = (0.60, 0.60)      # palette 1,2 x 1,2 m
V_ACCOSTAGE = 0.2                  # m/s sous le support
TOLERANCE_MURETS = 0.10       # m, saut maximal admis du milieu du support entre deux mesures
DUREE_LEVAGE = 4.0                 # s


def angle_norm(a):
    return math.atan2(math.sin(a), math.cos(a))


def lacet(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class AgentRobot(Node):
    def __init__(self):
        super().__init__('agent')
        self.declare_parameter('nom', 'r1')
        self.declare_parameter('soc_initial', 90.0)
        self.declare_parameter('vitesse_charge', 0.5)
        self.declare_parameter('rotation_charge', 0.3)
        self.declare_parameter('lidar_securite', True)
        nom = self.get_parameter('nom').value
        self.nom = nom
        self.soc = float(self.get_parameter('soc_initial').value)
        self.v_charge = self.get_parameter('vitesse_charge').value
        self.w_charge = self.get_parameter('rotation_charge').value
        self.lidar_actif = self.get_parameter('lidar_securite').value

        self.pose = None              # AMCL
        self.vrai = None              # Gazebo (mesures)
        self.odom = None
        self.scan = None              # points (x, y) du scan fusionné, repère robot
        self.cmd_nav2 = Twist()
        self.t_cmd_nav2 = -1.0
        self.etapes = []
        self.mission_id = -1
        self.p = 0                    # dernière étape atteinte
        self.charge = False
        self.panne = False
        self.muet = False             # « ne répond plus » simulé : arrêt, plus d'état publié, missions ignorées
        self.ceder = False
        self.action = None            # (indice, type, t_fin)
        self.actions_faites = []
        self.erreur_accostage = 0.0
        self.v = 0.0
        self.w = 0.0
        self.etat = 'repos'
        self.obstacle_depuis = None
        # Nav2
        self.but = None               # poignée du but en cours
        self.but_etape = None         # indice de l'étape visée par ce but
        self.but_envoye = False
        self.echecs = 0
        self.n_relances = 0
        self.attente_relance = 0.0
        # manœuvres propres (accostage / sortie)
        self.manoeuvre = None         # dict d'état de la manœuvre en cours

        self.pub_cmd = self.create_publisher(Twist, f'/{nom}/cmd_vel', 10)
        self.pub_levage = self.create_publisher(Float64, f'/{nom}/levage', 10)
        self.pub_etat = self.create_publisher(String, f'/{nom}/etat', 10)
        self.pub_limite = self.create_publisher(SpeedLimit, f'/{nom}/speed_limit', 10)
        self.pub_emprise = [self.create_publisher(Polygon, f'/{nom}/{c}/footprint', 10)
                            for c in ('local_costmap', 'global_costmap')]
        self.create_subscription(Pose, f'/{nom}/pose', self.cb_vrai, 10)
        self.create_subscription(Odometry, f'/{nom}/odom', self.cb_odom, 10)
        self.create_subscription(LaserScan, f'/{nom}/scan', self.cb_scan, qos_profile_sensor_data)
        self.create_subscription(Twist, f'/{nom}/cmd_vel_nav2', self.cb_cmd_nav2, 10)
        self.create_subscription(String, f'/{nom}/mission', self.cb_mission, 10)
        self.create_subscription(Bool, f'/{nom}/panne', self.cb_panne, 10)
        self.create_subscription(Bool, f'/{nom}/silence', self.cb_silence, 10)
        self.create_subscription(Bool, f'/{nom}/ceder', self.cb_ceder, 10)
        self.nav = ActionClient(self, NavigateToPose, f'/{nom}/navigate_to_pose')
        self.effacer = [self.create_client(ClearEntireCostmap, f'/{nom}/{c}/clear_entirely_{c}')
                        for c in ('local_costmap', 'global_costmap')]
        self.tf = tf2_ros.Buffer()
        self.tf_ecoute = tf2_ros.TransformListener(self.tf, self)
        self.dt = 0.05
        self.create_timer(self.dt, self.commande)
        self.create_timer(0.2, self.publier_etat)
        self.create_timer(1.0, self.publier_emprise)

    # ------------------------------------------------------------------ entrées
    def t(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def cb_vrai(self, m):
        self.vrai = (m.position.x, m.position.y, lacet(m.orientation))

    def cb_odom(self, m):
        p = m.pose.pose
        self.odom = (p.position.x, p.position.y, lacet(p.orientation))

    def cb_scan(self, m):
        r = np.asarray(m.ranges, dtype=float)
        a = m.angle_min + np.arange(len(r)) * m.angle_increment
        ok = np.isfinite(r) & (r > m.range_min) & (r < m.range_max)
        self.scan = (r[ok] * np.cos(a[ok]), r[ok] * np.sin(a[ok]))

    def cb_cmd_nav2(self, m):
        self.cmd_nav2 = m
        self.t_cmd_nav2 = self.t()

    def cb_panne(self, m):
        if m.data and not self.panne:
            self.get_logger().warn('PANNE simulée : arrêt du robot')
            self.annuler_but()
        self.panne = m.data

    def cb_silence(self, m):
        """Simule un robot qui ne répond plus (contrôleur planté, liaison perdue) : il s'arrête
        (sécurité) et n'échange plus rien avec le coordinateur, jusqu'à data=False."""
        if m.data and not self.muet:
            self.get_logger().warn('SILENCE simulé : le robot ne répond plus')
            self.annuler_but()
        elif not m.data and self.muet:
            self.get_logger().info('fin du silence simulé : le robot répond de nouveau')
        self.muet = m.data

    def cb_ceder(self, m):
        if m.data and not self.ceder:
            self.annuler_but()
        self.ceder = m.data

    def cb_mission(self, m):
        if self.muet:
            return
        d = json.loads(m.data)
        if d['mission_id'] != self.mission_id:
            if not d.get('continuer') or self.p >= len(d['etapes']):
                self.p = 0
                self.actions_faites = []
            self.mission_id = d['mission_id']
            # mission modifiée (préemption, panne d'un autre robot...) : le but Nav2 est recalculé
            self.annuler_but()
        self.etapes = d['etapes']

    def maj_pose(self):
        try:
            t = self.tf.lookup_transform('map', f'{self.nom}/base_footprint', rclpy.time.Time()).transform
            self.pose = (t.translation.x, t.translation.y, lacet(t.rotation))
        except tf2_ros.TransformException:
            pass

    # ------------------------------------------------------------------ sorties
    def envoyer(self, v, w):
        self.v, self.w = v, w
        t = Twist()
        t.linear.x = float(v)
        t.angular.z = float(w)
        self.pub_cmd.publish(t)

    def publier_emprise(self):
        hx, hy = EMPRISE_CHARGE if self.charge else EMPRISE_VIDE
        poly = Polygon(points=[Point32(x=hx, y=hy), Point32(x=hx, y=-hy), Point32(x=-hx, y=-hy), Point32(x=-hx, y=hy)])
        for p in self.pub_emprise:
            p.publish(poly)
        lim = SpeedLimit()
        lim.percentage = False
        lim.speed_limit = float(self.v_charge) if self.charge else 0.0   # 0 = pas de limite
        self.pub_limite.publish(lim)

    # ------------------------------------------------------------------ sécurité
    def obstacle(self, sens, corps=False, demi_largeur=None):
        """Obstacle dans la zone de protection devant le robot (sens = +1 avant, -1 arrière).

        corps=True : zone limitée au châssis (sous un support, la palette passe au-dessus des murets).
        demi_largeur : zone réduite à une bande centrale (entrée sous un support : les murets,
        attendus de part et d'autre, ne doivent pas arrêter le robot s'il est un peu décalé).
        """
        if not self.lidar_actif or self.scan is None:
            return False
        hx, hy = EMPRISE_CHARGE if self.charge and not corps else EMPRISE_VIDE
        if demi_largeur is not None:
            hy = demi_largeur - 0.05
        longueur = 0.25 + self.v * self.v / (2 * 0.8) + 0.2 * abs(self.v)
        x, y = self.scan
        x = x * sens
        return bool(np.any((np.abs(y) < hy + 0.05) & (x > hx) & (x < hx + longueur)))

    # ------------------------------------------------------------------ Nav2
    def annuler_but(self):
        if self.but is not None:
            self.but.cancel_goal_async()
        self.but = None
        self.but_envoye = False
        self.but_etape = None

    def envoyer_but(self, i):
        e = self.etapes[i]
        g = NavigateToPose.Goal()
        g.pose.header.frame_id = 'map'
        g.pose.header.stamp = self.get_clock().now().to_msg()
        g.pose.pose.position.x, g.pose.pose.position.y = float(e['x']), float(e['y'])
        g.pose.pose.orientation.z, g.pose.pose.orientation.w = math.sin(e['yaw'] / 2), math.cos(e['yaw'] / 2)
        self.but_envoye = True
        self.but_etape = i
        mid = self.mission_id
        self.nav.send_goal_async(g).add_done_callback(lambda f: self.but_accepte(f, i, mid))

    def but_accepte(self, fut, i, mid):
        h = fut.result()
        if mid != self.mission_id or self.but_etape != i:
            if h.accepted:
                h.cancel_goal_async()
            return
        if not h.accepted:
            self.but_envoye = False
            return
        self.but = h
        h.get_result_async().add_done_callback(lambda f: self.but_fini(f, i, mid))

    def but_fini(self, fut, i, mid):
        if mid != self.mission_id or self.but_etape != i:
            return                    # but annulé ou remplacé entre-temps
        statut = fut.result().status
        self.but = None
        self.but_envoye = False
        if statut == GoalStatus.STATUS_SUCCEEDED:
            self.echecs = 0
            self.arriver()
        elif statut == GoalStatus.STATUS_ABORTED:
            # Nav2 a abandonné (passage bloqué) : on relance après une courte attente
            self.echecs += 1
            self.n_relances += 1
            self.attente_relance = self.t() + 3.0
            self.get_logger().warn(f'but {i} abandonné par Nav2 ({self.echecs}), nouvelle tentative')

    # ------------------------------------------------------------------ commande
    def commande(self):
        self.maj_pose()
        if self.pose is None:
            return
        self.batterie()
        if self.panne:
            self.etat = 'panne'
            self.envoyer(0.0, 0.0)
            return
        if self.muet:
            self.envoyer(0.0, 0.0)
            return
        if self.action is not None:               # levage / pose en cours
            i, typ, t_fin = self.action
            self.envoyer(0.0, 0.0)
            if self.t() >= t_fin:
                self.charge = typ == 'lever'
                self.publier_emprise()
                self.actions_faites.append([i, typ, self.erreur_accostage])
                self.actions_faites = self.actions_faites[-10:]
                self.action = None
            return
        if not self.etapes or self.p >= len(self.etapes) - 1:
            self.etat = 'charge' if self.etapes and self.etapes[-1]['action'] == 'charger' else 'repos'
            self.envoyer(0.0, 0.0)
            return

        suivante = self.etapes[self.p + 1]
        if suivante['type'] == 'aller':
            self.aller(self.p + 1)
        elif suivante['type'] == 'accoster':
            self.accoster(suivante)
        elif suivante['type'] == 'sortir':
            self.sortir(suivante)
        elif suivante['type'] == 'degager':
            self.degager(suivante)

    def aller(self, i):
        if self.ceder:
            self.etat = 'cede'
            self.envoyer(0.0, 0.0)
            return
        if not self.but_envoye:
            if self.t() < self.attente_relance:
                self.etat = 'bloque' if self.echecs >= 3 else 'attente'
                self.envoyer(0.0, 0.0)
                return
            self.envoyer_but(i)
        # relais de la commande Nav2, avec arrêt de sécurité lidar
        c = self.cmd_nav2 if self.t() - self.t_cmd_nav2 < 0.5 else Twist()
        v, w = c.linear.x, c.angular.z
        if self.charge:
            w = max(-self.w_charge, min(self.w_charge, w))
        if abs(v) > 0.01 and self.obstacle(1.0 if v > 0 else -1.0):
            if self.obstacle_depuis is None:
                self.obstacle_depuis = self.t()
            self.etat = 'arret_securite'
            self.envoyer(0.0, 0.0)
            return
        self.obstacle_depuis = None
        self.etat = 'deplacement' if self.echecs < 3 else 'bloque'
        self.envoyer(v, w)

    def murets(self):
        """Murets du support devant / autour du robot (repère robot).

        Retourne (cap, origine, pente, centre_x) : angle des murets par rapport à l'axe du robot,
        ligne médiane entre les deux murets (y = origine + pente * x) et distance au milieu
        du support. None si les deux murets ne sont pas visibles. Les points à plus de 0,9 m
        derrière le robot sont ignorés (étagères derrière les points d'approche des postes P).
        """
        if self.scan is None:
            return None
        x, y = self.scan
        cotes = []
        for signe in (1, -1):
            m = (x > -0.9) & (x < 3.2) & (signe * y > 0.2) & (signe * y < 0.9)
            if np.count_nonzero(m) < 15:
                return None
            xs, ys = x[m], y[m]
            # face intérieure du muret : points les plus proches de l'axe, par tranches de 10 cm
            tranches = np.round(xs / 0.1)
            fx, fy = [], []
            for tr in np.unique(tranches):
                k = tranches == tr
                fx.append(xs[k].mean())
                fy.append(ys[k][np.argmin(signe * ys[k])])
            fx, fy = np.array(fx), np.array(fy)
            if len(fx) < 5:
                return None
            pente, origine = np.polyfit(fx, fy, 1)
            cotes.append((pente, origine, xs.min(), xs.max()))
        (p1, o1, a1, b1), (p2, o2, a2, b2) = cotes
        cap = math.atan((p1 + p2) / 2)
        centre_x = (max(a1, a2) + min(b1, b2)) / 2      # milieu de la partie commune des deux murets
        return cap, (o1 + o2) / 2, (p1 + p2) / 2, centre_x

    def accoster(self, e):
        m = self.manoeuvre
        if m is None:
            m = self.manoeuvre = {'phase': 'alignement', 't0': self.t()}
        self.etat = 'accostage'
        mes = self.murets()
        if m['phase'] == 'recul':
            # nouvel essai : recul de 0,5 m dans l'axe puis nouvel alignement
            if math.hypot(self.odom[0] - m['od0'][0], self.odom[1] - m['od0'][1]) < 0.5:
                self.envoyer(-0.1, 0.0)
                return
            self.manoeuvre = m = {'phase': 'alignement', 't0': self.t(), 'essais': m['essais']}
        if m['phase'] == 'alignement':
            if mes is None:
                # murets pas encore vus : alignement sur le cap prévu (pose AMCL)
                err = angle_norm(e['yaw'] - self.pose[2])
            else:
                err = mes[0]
            if abs(err) < 0.01 or self.t() - m['t0'] > 20.0:
                m['phase'] = 'entree'
                m['dernier'] = None
            else:
                w = max(-0.3, min(0.3, 1.5 * err))
                self.envoyer(0.0, w if abs(w) > 0.04 else math.copysign(0.04, err))
                return
        if m['phase'] == 'entree':
            if mes is not None and m.get('dernier') is not None:
                # un robot qui passe devant le support allonge les « murets » vus par le scan et
                # recule faussement leur milieu (essai E4 2 s : palette posée 13 cm trop loin).
                # Le milieu ne peut pas s'éloigner plus que le bruit de mesure : sinon, mesure rejetée
                (_, _, _, cx0), od0 = m['dernier']
                prevu = cx0 - math.hypot(self.odom[0] - od0[0], self.odom[1] - od0[1])
                if mes[3] > prevu + TOLERANCE_MURETS:
                    mes = None
            if mes is not None:
                m['dernier'] = (mes, self.odom)
            if m['dernier'] is None:
                # murets pas encore vus : on avance dans l'axe du poste (pose AMCL) jusqu'à les voir
                d = math.hypot(e['x'] - self.pose[0], e['y'] - self.pose[1])
                if d < 1.0 or self.obstacle(1.0, corps=True, demi_largeur=0.2):
                    self.etat = 'bloque' if d < 1.0 else 'arret_securite'
                    self.envoyer(0.0, 0.0)
                    self.bloque_sous_support(m)
                    return
                m.pop('t_arret', None)
                err = angle_norm(math.atan2(e['y'] - self.pose[1], e['x'] - self.pose[0]) - self.pose[2])
                self.envoyer(0.15, max(-0.2, min(0.2, 1.0 * err)))
                return
            (cap, origine, pente, cx), od0 = m['dernier']
            # distance restante jusqu'au milieu du support, corrigée de l'avance depuis la dernière mesure
            avance = math.hypot(self.odom[0] - od0[0], self.odom[1] - od0[1]) if mes is None else 0.0
            reste = cx - avance
            if reste < 0.005:
                self.envoyer(0.0, 0.0)
                self.manoeuvre = None
                self.arriver()
                return
            v = min(V_ACCOSTAGE, max(0.03, 0.8 * reste))
            if self.obstacle(1.0, corps=True, demi_largeur=0.2) and reste > 0.4:
                self.etat = 'arret_securite'
                self.envoyer(0.0, 0.0)
                self.bloque_sous_support(m)
                return
            m.pop('t_arret', None)
            # centrage (poursuite pure) : on vise la ligne médiane des murets à 0,8 m devant
            w = 2.0 * v * (origine + pente * 0.8) / 0.64
            self.envoyer(v, max(-0.2, min(0.2, w)))

    def bloque_sous_support(self, m):
        """Arrêté depuis plus de 15 s pendant l'entrée : on recule et on recommence (3 essais)."""
        m.setdefault('t_arret', self.t())
        if self.t() - m['t_arret'] > 15.0 and m.get('essais', 0) < 3:
            self.get_logger().warn('accostage bloqué : recul et nouvel essai')
            self.manoeuvre = {'phase': 'recul', 'od0': self.odom, 'essais': m.get('essais', 0) + 1}

    def espace_libre(self, sens):
        """Distance libre (m) devant (sens = +1) ou derrière (-1) le robot, dans la largeur de son emprise."""
        if self.scan is None:
            return 0.0
        hx, hy = EMPRISE_CHARGE if self.charge else EMPRISE_VIDE
        x, y = self.scan
        x = x * sens
        bande = (np.abs(y) < hy + 0.05) & (x > hx)
        return float(np.min(x[bande]) - hx) if np.any(bande) else 3.0

    def degager(self, e):
        """Dégagement demandé par le coordinateur, en ligne droite dans l'axe du robot, sans rotation
        (15 s au plus) :
          - deux robots immobilisés l'un contre l'autre : vers le point donné ;
          - mode « libre » (robot coincé contre un mur ou un obstacle) : du côté (avant / arrière)
            où le lidar voit le plus d'espace, de 1 m au plus (0,6 m chargé), puis les obstacles
            mémorisés par Nav2 sont effacés avant de renvoyer le but."""
        m = self.manoeuvre
        if m is None:
            if e.get('mode') == 'libre':
                av, ar = self.espace_libre(1.0), self.espace_libre(-1.0)
                sens = 1.0 if av >= ar else -1.0
                dmax = 0.6 if self.charge else 1.0
                m = {'sens': sens, 'dist': max(0.0, min(dmax, max(av, ar) - 0.3))}
                self.get_logger().info(f'dégagement vers l\'espace libre : {"avant" if sens > 0 else "arrière"} '
                                       f'{m["dist"]:.2f} m (libre : avant {av:.2f} m, arrière {ar:.2f} m)')
            else:
                cap = math.atan2(e['y'] - self.pose[1], e['x'] - self.pose[0])
                m = {'sens': 1.0 if math.cos(cap - self.pose[2]) >= 0 else -1.0,
                     'dist': math.hypot(e['x'] - self.pose[0], e['y'] - self.pose[1])}
            m.update({'od0': self.odom, 't0': self.t(), 'libre': e.get('mode') == 'libre'})
            self.manoeuvre = m
        self.etat = 'degagement'
        fait = math.hypot(self.odom[0] - m['od0'][0], self.odom[1] - m['od0'][1])
        if fait >= m['dist'] or self.t() - m['t0'] > 15.0:
            self.envoyer(0.0, 0.0)
            self.manoeuvre = None
            if m['libre']:
                for c in self.effacer:             # traces d'obstacles mémorisées : nouveau calcul de chemin
                    if c.service_is_ready():
                        c.call_async(ClearEntireCostmap.Request())
                self.echecs = 0
                self.attente_relance = 0.0
            self.arriver()
            return
        if self.obstacle(m['sens'], corps=True):
            self.envoyer(0.0, 0.0)
            return
        self.envoyer((0.1 if self.charge else 0.15) * m['sens'], 0.0)

    def sortir(self, e):
        m = self.manoeuvre
        if m is None:
            m = self.manoeuvre = {'od0': self.odom,
                                  'dist': math.hypot(e['x'] - self.pose[0], e['y'] - self.pose[1])}
        self.etat = 'sortie'
        fait = math.hypot(self.odom[0] - m['od0'][0], self.odom[1] - m['od0'][1])
        reste = m['dist'] - fait
        if reste < 0.01:
            self.envoyer(0.0, 0.0)
            self.manoeuvre = None
            self.arriver()
            return
        if self.obstacle(-1.0, corps=True):
            self.etat = 'arret_securite'
            self.envoyer(0.0, 0.0)
            return
        mes = self.murets()
        w = 0.0
        if mes is not None:                        # murets visibles : on reste parallèle à eux
            w = max(-0.2, min(0.2, 1.0 * mes[0]))
        v = -min(V_ACCOSTAGE, max(0.03, 0.8 * reste))
        self.envoyer(v, w)

    def arriver(self):
        self.p += 1
        e = self.etapes[self.p]
        if e['action'] in ('lever', 'poser'):
            if self.vrai is not None:      # mesure : écart au centre du poste (pose vraie)
                self.erreur_accostage = round(math.hypot(self.vrai[0] - e['x'], self.vrai[1] - e['y']), 3)
            self.pub_levage.publish(Float64(data=0.06 if e['action'] == 'lever' else 0.0))
            self.soc -= 0.3
            self.action = (self.p, e['action'], self.t() + DUREE_LEVAGE)
            self.etat = e['action']
        elif e['action'] in ('garer', 'charger'):
            self.actions_faites.append([self.p, e['action'], 0.0])
            self.actions_faites = self.actions_faites[-10:]

    # ------------------------------------------------------------------ batterie et état
    def batterie(self):
        conso = 0.005 + abs(self.v) * (0.16 if self.charge else 0.08)
        au_parking = (self.etapes and self.p == len(self.etapes) - 1
                      and self.etapes[-1]['action'] == 'charger' and abs(self.v) < 0.01)
        if au_parking:
            self.soc = min(100.0, self.soc + 0.25 * self.dt)
        else:
            self.soc = max(0.0, self.soc - conso * self.dt)

    def publier_etat(self):
        if self.pose is None or self.muet:
            return
        x, y, yaw = self.pose
        xv, yv, _ = self.vrai if self.vrai else self.pose
        e = {'nom': self.nom, 'x': x, 'y': y, 'yaw': yaw, 'xv': xv, 'yv': yv, 'soc': self.soc,
             'charge': self.charge, 'etat': self.etat, 'mission_id': self.mission_id, 'p': self.p, 'v': self.v,
             'relances_nav2': self.n_relances, 'actions_faites': self.actions_faites}
        self.pub_etat.publish(String(data=json.dumps(e)))


def main():
    rclpy.init()
    n = AgentRobot()
    try:
        rclpy.spin(n)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
