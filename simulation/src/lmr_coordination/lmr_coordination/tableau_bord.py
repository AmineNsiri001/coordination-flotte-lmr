"""Tableau de bord en terminal : état des robots, des tâches et des postes, rafraîchi chaque seconde.

    ros2 run lmr_coordination tableau_bord
"""
import json

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

EFFACER = '\033[2J\033[H'


class TableauBord(Node):
    def __init__(self):
        super().__init__('tableau_bord')
        self.etat = None
        self.journal = []
        self.create_subscription(String, '/coordination/etat', self.cb_etat, 10)
        self.create_subscription(String, '/coordination/journal', self.cb_journal, 50)
        self.create_timer(1.0, self.afficher)

    def cb_etat(self, m):
        self.etat = json.loads(m.data)

    def cb_journal(self, m):
        self.journal.append(m.data)
        self.journal = self.journal[-12:]

    def afficher(self):
        if self.etat is None:
            print('en attente du coordinateur (/coordination/etat)...')
            return
        e = self.etat
        lignes = [EFFACER, f'COORDINATION DES LMR   t = {e["t"]:.0f} s (temps simulé)', '']
        lignes.append(f'{"robot":<6}{"statut":<12}{"état":<16}{"position":<16}{"batterie":<10}{"palette":<9}{"tâche":<7}cède à')
        for n, r in sorted(e['robots'].items()):
            lignes.append(f'{n:<6}{r["statut"]:<12}{r["etat"]:<16}{"(%.1f, %.1f)" % (r["x"], r["y"]):<16}'
                          f'{"%.0f %%" % r["soc"]:<10}{"oui" if r["charge"] else "-":<9}{r["tache"] or "-":<7}'
                          f'{r.get("cede_a") or "-"}')
        lignes += ['', f'{"tâche":<7}{"trajet":<12}{"priorité":<10}{"état":<11}robot']
        for t in e['taches'][-10:]:
            lignes.append(f'{t["id"]:<7}{t["source"] + "->" + t["destination"]:<12}{t["priorite"]:<10}'
                          f'{t["etat"]:<11}{t["robot"] or "-"}')
        lignes += ['', 'postes avec palette : ' + ' '.join(p for p, v in sorted(e['postes'].items()) if v), '',
                   'journal :'] + self.journal
        print('\n'.join(lignes), flush=True)


def main():
    rclpy.init()
    n = TableauBord()
    try:
        rclpy.spin(n)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
