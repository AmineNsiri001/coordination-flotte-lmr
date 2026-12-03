"""Joue un scénario d'essai : ordres datés, pannes simulées, évacuation par l'opérateur.

Le fichier YAML (config/scenarios/<nom>.yaml) contient :
  duree_max: 900                 # s de simulation, arrêt forcé
  evenements:
    - {t: 0,  ordre: {type: transport, source: K1, destination: P1, priorite: normale}}
    - {t: 45, panne: r2}         # le robot s'arrête net
    - {t: 0, panne: r2, si_noeud: O0}   # ... dès qu'il passe à moins de 0,3 m du point O0
    - {t: 90, ordre: {type: evacuer, robot: r2}}
    - {t: 20, silence: r2}       # le robot ne répond plus (arrêt, plus d'état publié)
    - {t: 90, reprise: r2}       # ... puis répond de nouveau
    - {t: 5, obstacle: K1}       # caisse (1,2 x 1,2 m) posée sur le point d'approche de K1
    - {t: 0, retirer_obstacle: K1, si_journal: coincement_escalade}   # ... retirée après cet événement
Les temps sont comptés en temps simulé à partir du moment où les 3 robots sont prêts.
Le nœud s'arrête quand le coordinateur a écrit son résumé (ce qui arrête le lancement).
"""
import json
import math
import os

import rclpy
import yaml
from rclpy.node import Node
from std_msgs.msg import Bool, String
from ament_index_python.packages import get_package_share_directory


class Scenario(Node):
    def __init__(self):
        super().__init__('scenario')
        self.declare_parameter('scenario', 'nominal')
        nom = self.get_parameter('scenario').value
        chemin = nom if os.path.isfile(nom) else os.path.join(
            get_package_share_directory('lmr_coordination'), 'config', 'scenarios', f'{nom}.yaml')
        with open(chemin) as f:
            self.sc = yaml.safe_load(f)
        self.evts = sorted(self.sc['evenements'], key=lambda e: e['t'])
        with open(os.path.join(get_package_share_directory('lmr_coordination'), 'config', 'cellule.yaml')) as f:
            self.noeuds = {k: (v['x'], v['y']) for k, v in yaml.safe_load(f)['noeuds'].items()}
        self.positions = {}
        self.duree_max = self.sc.get('duree_max', 1200)
        self.pub_ordre = self.create_publisher(String, '/coordination/ordres', 10)
        self.pub_panne = {}
        self.pub_silence = {}
        self.vus = set()           # types d'événements du coordinateur déjà vus (« si_journal »)
        self.t0 = None
        self.fin = False
        self.robots_prets = set()
        self.create_subscription(String, '/coordination/etat', self.cb_etat, 10)
        self.create_subscription(String, '/coordination/journal', self.cb_journal, 50)
        self.create_timer(0.2, self.tic)
        self.get_logger().info(f'scénario {nom} : {len(self.evts)} événements')

    def t(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def cb_etat(self, m):
        e = json.loads(m.data)
        self.robots_prets = {n for n, r in e['robots'].items() if r['etat'] not in ('inconnu',)}
        self.positions = {n: (r['x'], r['y']) for n, r in e['robots'].items()}
        self.nb_robots = len(e['robots'])

    def cb_journal(self, m):
        mots = m.data.split()
        if len(mots) > 2:
            self.vus.add(mots[2])  # « [   12.3] type ... »
        if 'resume_ecrit' in m.data and self.t0 is not None:
            self.get_logger().info('résumé écrit : fin du scénario')
            self.fin = True

    def condition(self, e):
        """Événement conditionnel : « si_noeud » = le robot en panne doit être sur ce nœud."""
        if e.get('si_journal') and e['si_journal'] not in self.vus:
            return False
        n = e.get('si_noeud')
        if not n:
            return True
        r = self.positions.get(e.get('panne'))
        if r is None:
            return False
        x, y = self.noeuds[n]
        return math.hypot(r[0] - x, r[1] - y) < 0.3

    def obstacle(self, poste, poser):
        """Pose (ou retire) une caisse statique sur le point d'approche d'un poste, dans Gazebo."""
        import subprocess
        from .graphe import Graphe
        from .mission import approche
        nom = f'obstacle_{poste}'
        if poser:
            g = Graphe(os.path.join(get_package_share_directory('lmr_coordination'), 'config', 'cellule.yaml'))
            x, y, _ = approche(g, poste)
            sdf = (f'<sdf version="1.9"><model name="{nom}"><static>true</static><pose>{x} {y} 0.5 0 0 0</pose>'
                   '<link name="l"><collision name="c"><geometry><box><size>1.2 1.2 1.0</size></box></geometry>'
                   '</collision><visual name="v"><geometry><box><size>1.2 1.2 1.0</size></box></geometry>'
                   '<material><diffuse>0.8 0.2 0.1 1</diffuse></material></visual></link></model></sdf>')
            req = f'sdf: {json.dumps(sdf)}'
            cmd = ['gz', 'service', '-s', '/world/cellule/create', '--reqtype', 'gz.msgs.EntityFactory']
        else:
            req = f'name: "{nom}" type: MODEL'
            cmd = ['gz', 'service', '-s', '/world/cellule/remove', '--reqtype', 'gz.msgs.Entity']
        try:
            subprocess.run(cmd + ['--reptype', 'gz.msgs.Boolean', '--timeout', '3000', '--req', req],
                           capture_output=True, timeout=5)
        except Exception as ex:  # noqa: BLE001
            self.get_logger().warn(f'obstacle {nom} : {ex}')

    def palettes(self):
        """Position finale réelle des palettes dans Gazebo (preuve du transport)."""
        import subprocess
        sortie = {}
        for p in ('K1', 'K2', 'K3', 'P3'):
            try:
                r = subprocess.run(['gz', 'model', '-m', f'palette_{p}', '-p'], capture_output=True, text=True, timeout=5)
                lignes = r.stdout.splitlines()
                i = next(k for k, l in enumerate(lignes) if 'Pose' in l)
                x, y, z = (float(v) for v in lignes[i + 1].strip(' []').split())
                sortie[f'palette_{p}'] = [round(x, 2), round(y, 2), round(z, 3)]
            except Exception:  # noqa: BLE001
                pass
        self.get_logger().info(f'palettes (position finale x, y, z) : {sortie}')
        return sortie

    def tic(self):
        if self.fin:
            self.palettes()
            raise SystemExit
        if self.t0 is None:
            if self.robots_prets and len(self.robots_prets) == getattr(self, 'nb_robots', -1):
                self.t0 = self.t() + 2.0
                self.get_logger().info('robots prêts : début du scénario')
            return
        dt = self.t() - self.t0
        for e in list(self.evts):
            if e['t'] > dt or not self.condition(e):
                continue
            self.evts.remove(e)
            if 'ordre' in e:
                self.pub_ordre.publish(String(data=json.dumps(e['ordre'])))
                self.get_logger().info(f't={dt:.0f}s ordre {e["ordre"]}')
            if 'silence' in e or 'reprise' in e:      # robot qui ne répond plus, puis répond de nouveau
                r = e.get('silence') or e.get('reprise')
                if r not in self.pub_silence:
                    self.pub_silence[r] = self.create_publisher(Bool, f'/{r}/silence', 10)
                self.pub_silence[r].publish(Bool(data='silence' in e))
                self.get_logger().info(f't={dt:.0f}s {"silence" if "silence" in e else "reprise"} de {r}')
            if 'obstacle' in e or 'retirer_obstacle' in e:
                self.obstacle(e.get('obstacle') or e.get('retirer_obstacle'), 'obstacle' in e)
                self.get_logger().info(f't={dt:.0f}s {"obstacle posé" if "obstacle" in e else "obstacle retiré"} '
                                       f'({e.get("obstacle") or e.get("retirer_obstacle")})')
            if 'panne' in e:
                r = e['panne']
                if r not in self.pub_panne:
                    self.pub_panne[r] = self.create_publisher(Bool, f'/{r}/panne', 10)
                self.pub_panne[r].publish(Bool(data=True))
                self.get_logger().info(f't={dt:.0f}s panne de {r}')
        if dt > self.duree_max:
            self.get_logger().warn('durée maximale atteinte')
            self.pub_ordre.publish(String(data=json.dumps({'type': 'fin'})))
            self.fin = True


def main():
    rclpy.init()
    n = Scenario()
    try:
        rclpy.spin(n)
    except (KeyboardInterrupt, SystemExit, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
