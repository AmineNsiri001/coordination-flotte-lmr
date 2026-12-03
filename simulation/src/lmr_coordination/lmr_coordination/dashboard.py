"""Dashboard web de la flotte : plan 2D en direct, tâches, journal, envoi d'ordres, dispatch LLM.

    ros2 run lmr_coordination dashboard            # puis ouvrir http://localhost:8080
    ros2 run lmr_coordination dashboard --ros-args -p port:=8090

Serveur HTTP de la bibliothèque standard (aucune dépendance à installer) :
  GET  /              page web (dashboard/index.html)
  GET  /api/cellule   postes, parkings, bornes et axes d'entrée (lu dans cellule.yaml)
  GET  /api/flux      flux temps réel (Server-Sent Events, 5 Hz) : robots, état du coordinateur, journal,
                      chemins planifiés par Nav2 (/rX/plan, lecture seule, sous-échantillonnés)
  POST /api/ordre     ordre JSON publié tel quel sur /coordination/ordres (formulaire manuel)
  POST /api/chat      phrase -> plan du LLM contrôlé à blanc par le vérificateur (llm.planifier)
  POST /api/plan      {"plan": id, "decision": "confirmer" | "annuler"} : envoi du plan confirmé,
                      ordre par ordre, avec la réponse du vérificateur pour chacun

Le LLM ne publie jamais lui-même : il propose un plan, le vérificateur le contrôle (et le LLM
corrige les ordres refusés), l'opérateur le confirme, puis le dashboard l'envoie ; à la réception,
le vérificateur du coordinateur garde le dernier mot. Les alertes du coordinateur (pannes,
blocages, batteries faibles, refus) et les comptes rendus (palette posée, fin) sont poussés
dans le flux pour le chat. Chaque décision du LLM est enregistrée dans
~/lmr_resultats/llm_decisions.csv (temps de réponse, essais, issue).
"""
import csv
import json
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from nav_msgs.msg import Path
from rclpy.node import Node
from std_msgs.msg import String

from lmr_coordination import llm

TYPES_ORDRE = ('transport', 'evacuer')
PRIORITES = ('normale', 'urgente')
DELAI_REPONSE = 3.0      # s : attente de la réponse du vérificateur à un ordre ou à un plan
ALERTES = ('panne', 'blocage', 'tache_bloquee', 'reaffectation', 'choix_abandonne', 'preemption',
           'besoin_charge', 'attente_borne', 'degagement', 'ordre_refuse', 'evacuation', 'reprise',
           'coincement', 'coincement_resolu', 'coincement_escalade',
           'palette_posee', 'toutes_taches_finies')
FICHIER_DECISIONS = os.path.expanduser('~/lmr_resultats/llm_decisions.csv')
PAS_CHEMIN = 0.25         # m : sous-échantillonnage du chemin Nav2 envoyé au navigateur


class Dashboard(Node):
    def __init__(self):
        super().__init__('dashboard')
        pkg = get_package_share_directory('lmr_coordination')
        self.declare_parameter('cellule', os.path.join(pkg, 'config', 'cellule.yaml'))
        self.declare_parameter('port', 8080)
        self.dossier_web = os.path.join(pkg, 'dashboard')
        with open(self.get_parameter('cellule').value) as f:
            c = yaml.safe_load(f)
        self.cellule = {'noeuds': c['noeuds'], 'voies': c.get('voies', []), 'antennes': c['antennes'],
                        'postes': c['postes'], 'robots': c['robots'],
                        'distance_securite': c['cellule']['distance_securite'],
                        'seuil_recharge': c['cellule'].get('seuil_recharge', 25),
                        'seuil_reprise': c['cellule'].get('seuil_reprise', 90)}
        self.verrou = threading.Lock()
        self.robots = {}          # nom -> dernier /rX/etat (5 Hz)
        self.etat = None          # dernier /coordination/etat (1 Hz)
        self.journal = []         # (numéro, ligne)
        self.n_journal = 0
        self.alertes = []         # (numéro, événement du coordinateur)
        self.n_alertes = 0
        self.attentes = {}        # id de demande -> [threading.Event, réponse]
        self.plans = {}           # id de plan -> plan du LLM en attente de décision
        self.chemins = {}         # nom -> [[x, y], ...] dernier chemin global calculé par Nav2
        self.pub_ordre = self.create_publisher(String, '/coordination/ordres', 10)
        self.create_subscription(String, '/coordination/etat', self.cb_etat, 10)
        self.create_subscription(String, '/coordination/journal', self.cb_journal, 50)
        self.create_subscription(String, '/coordination/evenements', self.cb_evenement, 50)
        self.create_subscription(String, '/coordination/reponses', self.cb_reponse, 20)
        for n in self.cellule['robots']:
            self.create_subscription(String, f'/{n}/etat', lambda m, n=n: self.cb_robot(n, m), 10)
            self.create_subscription(Path, f'/{n}/plan', lambda m, n=n: self.cb_chemin(n, m), 1)

    def cb_chemin(self, nom, m):
        pts, der = [], None
        for p in m.poses:
            x, y = p.pose.position.x, p.pose.position.y
            if der is None or (x - der[0]) ** 2 + (y - der[1]) ** 2 >= PAS_CHEMIN ** 2:
                pts.append([round(x, 2), round(y, 2)]); der = (x, y)
        if m.poses:
            fin = m.poses[-1].pose.position
            pts.append([round(fin.x, 2), round(fin.y, 2)])
        with self.verrou:
            self.chemins[nom] = pts

    def cb_etat(self, m):
        with self.verrou:
            self.etat = json.loads(m.data)

    def cb_robot(self, nom, m):
        with self.verrou:
            self.robots[nom] = json.loads(m.data)

    def cb_journal(self, m):
        with self.verrou:
            self.n_journal += 1
            self.journal.append((self.n_journal, m.data))
            self.journal = self.journal[-200:]

    def cb_evenement(self, m):
        e = json.loads(m.data)
        if e.get('type') in ALERTES:
            with self.verrou:
                self.n_alertes += 1
                self.alertes.append((self.n_alertes, e))
                self.alertes = self.alertes[-100:]

    def cb_reponse(self, m):
        d = json.loads(m.data)
        attente = self.attentes.get(d.get('id'))
        if attente is not None:
            attente[1] = d
            attente[0].set()

    def demander(self, ordre):
        """Publie un ordre avec un id et attend la réponse du vérificateur (None si pas de réponse)."""
        ident = uuid.uuid4().hex[:12]
        attente = [threading.Event(), None]
        self.attentes[ident] = attente
        self.pub_ordre.publish(String(data=json.dumps({**ordre, 'id': ident})))
        attente[0].wait(DELAI_REPONSE)          # sans tenir self.verrou
        del self.attentes[ident]
        return attente[1]

    def verifier_plan(self, ordres):
        """Contrôle à blanc par le vérificateur du coordinateur : [{'ok', 'raisons'}] ou None."""
        rep = self.demander({'type': 'verifier_plan', 'ordres': ordres})
        return rep['resultats'] if rep else None

    def instantane(self, depuis, depuis_alertes):
        """État à envoyer au navigateur ; `depuis*` = numéros des dernières lignes déjà reçues."""
        with self.verrou:
            return {'robots': self.robots, 'etat': self.etat, 'chemins': self.chemins,
                    'journal': [{'n': n, 'ligne': l} for n, l in self.journal if n > depuis],
                    'alertes': [{'n': n, **e} for n, e in self.alertes if n > depuis_alertes]}

    def chat(self, message):
        with self.verrou:
            etat = self.etat
        plan = llm.planifier(message, etat, self.cellule, self.verifier_plan)
        plan['id'] = uuid.uuid4().hex[:8]
        plan['message'] = message
        if plan['ordres']:
            self.plans[plan['id']] = plan
        self.noter_decision(plan, 'proposé' if plan['ordres'] else 'sans ordre')
        return plan

    def decider(self, ident, decision):
        plan = self.plans.pop(ident, None)
        if plan is None:
            return {'erreur': 'plan inconnu ou déjà traité'}
        if decision != 'confirmer':
            self.noter_decision(plan, 'annulé')
            return {'resultats': []}
        resultats = []
        for ordre in plan['ordres']:
            rep = self.demander(ordre)
            resultats.append({'ordre': ordre, **(rep or {'ok': False, 'raisons': ['pas de réponse du coordinateur']})})
        self.noter_decision(plan, 'confirmé', resultats)
        return {'resultats': resultats}

    def noter_decision(self, plan, issue, resultats=None):
        """Une ligne par décision dans llm_decisions.csv (temps de réponse du LLM, essais, issue)."""
        os.makedirs(os.path.dirname(FICHIER_DECISIONS), exist_ok=True)
        neuf = not os.path.exists(FICHIER_DECISIONS)
        with open(FICHIER_DECISIONS, 'a', newline='') as f:
            w = csv.writer(f)
            if neuf:
                w.writerow(['horodatage', 'plan', 'phrase', 'modele', 'essais', 'durees_appels_s',
                            'duree_decision_s', 'ordres_proposes', 'refuses_apres_correction', 'verifie',
                            'issue', 'ordres', 'reponses_coordinateur'])
            w.writerow([time.strftime('%Y-%m-%d %H:%M:%S'), plan['id'], plan['message'], plan['modele'],
                        len(plan['appels']), ' '.join(str(a['duree_s']) for a in plan['appels']),
                        plan['duree_s'], len(plan['ordres']), len(plan['refuses']), int(plan['verifie']),
                        issue, json.dumps(plan['ordres'], ensure_ascii=False),
                        json.dumps(resultats, ensure_ascii=False) if resultats is not None else ''])

    def publier_ordre(self, ordre):
        """Contrôle de forme seulement : le fond (palette présente, poste libre...) est jugé par le vérificateur."""
        if not isinstance(ordre, dict) or ordre.get('type') not in TYPES_ORDRE:
            return f'type d\'ordre attendu : {", ".join(TYPES_ORDRE)}'
        if ordre['type'] == 'transport':
            ordre.setdefault('priorite', 'normale')
            if not ordre.get('source') or not ordre.get('destination'):
                return 'source et destination obligatoires'
            if ordre.get('robot') and ordre['robot'] not in self.cellule['robots']:
                return f'robot attendu : {", ".join(self.cellule["robots"])}'
            if ordre['priorite'] not in PRIORITES:
                return f'priorité attendue : {", ".join(PRIORITES)}'
        elif ordre.get('robot') not in self.cellule['robots']:
            return f'robot attendu : {", ".join(self.cellule["robots"])}'
        self.pub_ordre.publish(String(data=json.dumps(ordre)))
        self.get_logger().info(f'ordre publié : {ordre}')
        return None


def fabrique_gestionnaire(noeud):
    class Gestionnaire(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def repondre(self, code, corps, type_='application/json; charset=utf-8'):
            if isinstance(corps, (dict, list)):
                corps = json.dumps(corps)
            if isinstance(corps, str):
                corps = corps.encode()
            self.send_response(code)
            self.send_header('Content-Type', type_)
            self.send_header('Content-Length', str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def lire_json(self):
            n = int(self.headers.get('Content-Length', 0))
            try:
                return json.loads(self.rfile.read(n) or b'{}')
            except json.JSONDecodeError:
                return None

        def do_GET(self):
            if self.path in ('/', '/index.html'):
                with open(os.path.join(noeud.dossier_web, 'index.html'), 'rb') as f:
                    self.repondre(200, f.read(), 'text/html; charset=utf-8')
            elif self.path == '/api/cellule':
                self.repondre(200, noeud.cellule)
            elif self.path == '/api/flux':
                self.flux()
            else:
                self.repondre(404, {'erreur': 'introuvable'})

        def flux(self):
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            depuis = depuis_alertes = 0
            try:
                while rclpy.ok():
                    d = noeud.instantane(depuis, depuis_alertes)
                    if d['journal']:
                        depuis = d['journal'][-1]['n']
                    if d['alertes']:
                        depuis_alertes = d['alertes'][-1]['n']
                    self.wfile.write(f'data: {json.dumps(d)}\n\n'.encode())
                    self.wfile.flush()
                    time.sleep(0.2)
            except (BrokenPipeError, ConnectionResetError):
                pass   # onglet fermé

        def do_POST(self):
            corps = self.lire_json()
            if corps is None:
                self.repondre(400, {'erreur': 'JSON invalide'})
            elif self.path == '/api/ordre':
                erreur = noeud.publier_ordre(corps)
                self.repondre(400 if erreur else 200, {'erreur': erreur} if erreur else {'ok': True})
            elif self.path == '/api/chat':
                self.repondre(200, noeud.chat(corps.get('message', '')))
            elif self.path == '/api/plan':
                d = noeud.decider(corps.get('plan'), corps.get('decision'))
                self.repondre(404 if 'erreur' in d else 200, d)
            else:
                self.repondre(404, {'erreur': 'introuvable'})

    return Gestionnaire


def main():
    rclpy.init()
    noeud = Dashboard()
    port = noeud.get_parameter('port').value
    serveur = ThreadingHTTPServer(('0.0.0.0', port), fabrique_gestionnaire(noeud))
    serveur.daemon_threads = True
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    noeud.get_logger().info(f'dashboard : http://localhost:{port}')
    try:
        rclpy.spin(noeud)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        serveur.shutdown()
        noeud.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
