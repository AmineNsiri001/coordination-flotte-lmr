"""Nœud coordinateur de la flotte de LMR (sans LLM pour l'instant).

Rôles :
  - file des tâches : reçoit des ordres JSON sur /coordination/ordres ;
  - affectation : choisit le robot de chaque tâche (stratégie « proche » ou « fifo »),
    après contrôle par le vérificateur de plan ;
  - gestion du trafic : les déplacements sont confiés à Nav2 (chaque robot évite
    les obstacles qu'il voit) ; quand deux robots sont à moins de la distance de
    sécurité (1,8 m), le moins prioritaire cède le passage (son but Nav2 est
    suspendu) : à vide cède à chargé, tâche normale cède à tâche urgente, puis
    ordre d'affectation ;
  - dégagement : si deux robots proches restent immobiles l'un contre l'autre (aucun
    des deux ne peut tourner sans toucher l'autre), le moins prioritaire s'écarte de
    1,2 m en ligne droite puis reprend sa mission ;
  - coincement contre un mur ou un obstacle (aucun robot à moins de 1,8 m) : robot en route
    immobile depuis 15 s, sans 0,5 m de progrès vers son but depuis 30 s (il tourne autour de
    l'obstacle ; une rotation sur place, sans déplacement depuis 10 s, à moins de 2 m du but
    est un alignement et ne compte pas) ou Nav2 en échec 3 fois -> aide : dégagement de 0,5 à 1 m vers
    l'espace libre vu par son lidar, obstacles mémorisés effacés, but renvoyé (2 aides au
    plus, 30 s d'écart) ; le compte des aides suit le but (pas la position) : un robot qui
    oscille autour de l'obstacle ne remet pas le compte à zéro ; il n'est résolu que s'il
    arrive 1 m plus près du but que jamais ou atteint ce but ; toujours coincé 60 s après la
    1re aide (2 aides données) -> escalade (statut
    « coince » : plus de tâche, évacuation permise) ; palette pas encore levée : sa tâche est
    réaffectée et il tente de regagner son parking pour libérer le passage (il y redevient
    disponible) ; palette levée : il est arrêté, tâche bloquée, intervention ;
  - pannes : une tâche non commencée d'un robot en panne est réaffectée ; un robot qui
    n'envoie plus son état depuis DELAI_SILENCE (contrôleur planté, liaison perdue) est
    traité comme en panne ; s'il répond de nouveau, il reprend sa tâche s'il porte la
    palette, sinon il retourne à son parking ;
  - recharge : 2 bornes pour 3 robots ; sous 25 % (après la tâche en cours), le robot
    va à une borne libre, ou attend au parking qu'une borne se libère (file FIFO) ;
    il quitte la borne à 90 % et retourne à son parking (comme la recharge automatique
    à seuils du MR-Q3-600D) ;
  - mesures : fichiers CSV et résumé JSON pour le rapport.

Format des ordres (std_msgs/String, JSON) :
  {"type": "transport", "source": "K1", "destination": "P1", "priorite": "normale|urgente"}
  {"type": "evacuer", "robot": "r2"}     # l'opérateur retire un robot en panne ou bloqué
  {"type": "fin"}                         # écrit le résumé
Champs facultatifs (envoyés par le dashboard / le LLM, absents des scénarios d'essai) :
  "robot" dans un transport : robot choisi par le LLM ; le vérificateur le contrôle à la
      réception (existe, ni en panne, ni en recharge, batterie suffisante s'il est libre) ;
      s'il est occupé, la tâche l'attend ; s'il tombe en panne ou part en recharge avant, le
      choix est abandonné et la tâche suit l'affectation normale ;
  "id" : identifiant de la demande ; la réponse du vérificateur est publiée sur
      /coordination/reponses : {"id", "ok", "raisons", "tache"}.
Contrôle à blanc d'un plan (rien n'est créé) :
  {"type": "verifier_plan", "id": "...", "ordres": [ordre, ...]}
  -> /coordination/reponses : {"id", "resultats": [{"ok", "raisons"}, ...]} ; les ordres sont
     contrôlés dans l'ordre, chacun en tenant compte des précédents acceptés.
Tout le journal est aussi publié en JSON sur /coordination/evenements ({t, type, robot,
tache, details}) : le dashboard en tire les alertes et comptes rendus du chat.
"""
import csv
import json
import math
import os
import subprocess
import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, String
from ament_index_python.packages import get_package_share_directory

from .graphe import Graphe
from .mission import etape_borne, etape_parking, mission_transport
from .verificateur import verifier

MARGE_LIBERATION = 0.5    # m : la cession prend fin au-delà de distance_securite + marge
DUREE_MAX_CESSION = 15.0  # s : au-delà, le robot repart (anti-blocage) et Nav2 contourne
ETATS_EN_ROUTE = ('deplacement', 'cede', 'attente', 'bloque', 'arret_securite')
ETATS_MOBILES = ('deplacement', 'accostage', 'sortie', 'arret_securite', 'degagement')
ETATS_IMMOBILISABLES = ('deplacement', 'attente', 'bloque', 'arret_securite', 'cede')
DUREE_AVANT_DEGAGEMENT = 10.0   # s : deux robots proches et immobiles depuis ce temps -> dégagement
DISTANCE_DEGAGEMENT = 1.2       # m parcourus en ligne droite par le moins prioritaire
STATUTS_RECHARGE = ('vers_borne', 'attente_borne', 'charge')
DELAI_SILENCE = 5.0             # s sans état reçu d'un robot -> il ne répond plus (traité comme en panne)
DUREE_AVANT_AIDE = 15.0         # s immobile en route (sans robot proche) -> coincé : aide du coordinateur
MAX_AIDES = 2                   # dégagements vers l'espace libre avant l'escalade
FENETRE_PROGRES = 60.0          # s après la 1re aide avant l'escalade (si toujours coincé après 2 aides)
PROGRES_MIN = 0.5               # m
DUREE_SANS_PROGRES = 30.0       # s en route sans gagner PROGRES_MIN vers le but (robot qui tourne autour d'un obstacle)
DISTANCE_ALIGNEMENT = 2.0       # m du but : une rotation sur place y est un alignement, pas un coincement
RESOLU_MIN = 1.0                # m plus près du but que jamais avant la 1re aide : coincement résolu


class Robot:
    def __init__(self, nom, parking, etape0):
        self.nom = nom
        self.parking = parking
        # libre | occupe | retour | vers_borne | attente_borne | charge | panne | hors_service
        self.statut = 'libre'
        self.x = self.y = self.yaw = 0.0      # pose estimée par le robot (AMCL)
        self.xv = self.yv = 0.0               # pose vraie (Gazebo), pour les mesures seulement
        self.soc = 100.0
        self.charge = False
        self.etat_agent = 'inconnu'
        self.vu = False
        self.mission = [etape0]
        self.mission_id = 0
        self.p = 0                     # dernière étape atteinte
        self.tache = None
        self.actions_vues = set()
        self.cede_a = None             # robot à qui il cède le passage
        self.cede_depuis = None
        self.exempt = {}               # robot -> instant jusqu'où on ne lui cède plus (anti-blocage)
        self.relances = 0
        self.attente_depuis = None
        self.t_attente = 0.0
        self.distance = 0.0
        self.t_affectation = math.inf
        self.borne = None              # borne réservée (en route ou en charge)
        self.t_attente_borne = None    # début de l'attente d'une borne libre
        self.t_debut_charge = None
        self.n_recharges = 0
        self.temps_charge = 0.0
        self.temps_attente_borne = 0.0
        self.t_dernier_etat = None     # instant du dernier état reçu (surveillance de la liaison)
        self.immobile_depuis = None    # coincement : début de l'immobilité en route
        self.aides = 0                 # dégagements vers l'espace libre déjà commandés
        self.t_aide = -math.inf        # instant de la dernière aide
        self.t_premiere_aide = None
        self.d_ref = None              # meilleure distance au but avant la 1re aide
        self.but_suivi = None          # (tâche, x, y) du but dont on suit le progrès
        self.meilleure = math.inf      # plus petite distance au but atteinte
        self.t_progres = None          # dernier gain de PROGRES_MIN vers le but
        self.yaw_ref, self.t_rotation = None, -1e9   # rotation sur place (alignement avant l'accostage)
        self.ancre, self.t_ancre = None, 0.0         # position fixe depuis t_ancre (à 0,3 m près)
        self.muet = False              # ne répond plus (silence > DELAI_SILENCE)


class Tache:
    compteur = 0

    def __init__(self, source, destination, priorite, t):
        Tache.compteur += 1
        self.id = f'T{Tache.compteur}'
        self.source = source
        self.destination = destination
        self.priorite = priorite
        self.etat = 'attente'          # attente | affectee | en_cours | terminee | bloquee | refusee
        self.robot = None
        self.t_creation = t
        self.t_affectation = None
        self.t_prise = None
        self.t_depose = None
        self.reaffectations = 0
        self.conflits_prevus = 0
        self.robot_demande = None      # robot imposé par l'ordre (choix du LLM), None = libre choix

    def urgente(self):
        return self.priorite == 'urgente'


class Coordinateur(Node):
    def __init__(self):
        super().__init__('coordinateur')
        pkg = get_package_share_directory('lmr_coordination')
        self.declare_parameter('cellule', os.path.join(pkg, 'config', 'cellule.yaml'))
        self.declare_parameter('strategie', 'proche')        # proche | fifo
        self.declare_parameter('coordination', True)         # False : pas de verrous (comparaison)
        self.declare_parameter('latence', 0.0)               # s, retard réseau simulé
        self.declare_parameter('dossier_resultats', os.path.expanduser('~/lmr_resultats'))
        self.declare_parameter('nom_essai', time.strftime('essai_%Y%m%d_%H%M%S'))
        self.declare_parameter('monde', 'cellule')

        self.g = Graphe(self.get_parameter('cellule').value)
        self.strategie = self.get_parameter('strategie').value
        self.coordination = self.get_parameter('coordination').value
        self.latence = float(self.get_parameter('latence').value)
        self.monde = self.get_parameter('monde').value

        self.d_secu = self.g.d_secu
        cel = self.g.cfg['cellule']
        self.seuil_recharge = float(cel.get('seuil_recharge', 25))
        self.seuil_reprise = float(cel.get('seuil_reprise', 90))
        self.bornes = {n: None for n, typ in self.g.type.items() if typ == 'borne'}   # borne -> robot
        self.file_bornes = []          # robots qui attendent une borne libre (FIFO)
        self.robots = {n: Robot(n, r['parking'], etape_parking(self.g, r['parking']))
                       for n, r in self.g.robots.items()}
        # « id » : nom du modèle Gazebo de la palette présente (suivi pour le contrôle final)
        self.stations = {p: {'palette': bool(i.get('palette')), 'source_de': None, 'dest_de': None,
                             'id': f'palette_{p}' if i.get('palette') else None}
                         for p, i in self.g.postes.items()}
        self.taches = []
        self.differes = []             # messages retardés (latence réseau)

        self.pub_mission = {n: self.create_publisher(String, f'/{n}/mission', 10) for n in self.robots}
        self.pub_ceder = {n: self.create_publisher(Bool, f'/{n}/ceder', 10) for n in self.robots}
        self.pub_etat = self.create_publisher(String, '/coordination/etat', 10)
        self.pub_journal = self.create_publisher(String, '/coordination/journal', 50)
        self.pub_evenements = self.create_publisher(String, '/coordination/evenements', 50)
        self.pub_reponses = self.create_publisher(String, '/coordination/reponses', 20)
        for n in self.robots:
            self.create_subscription(String, f'/{n}/etat', lambda m, n=n: self.cb_etat_robot(n, m), 20)
        self.create_subscription(String, '/coordination/ordres', self.cb_ordre, 20)

        # mesures
        dossier = os.path.join(self.get_parameter('dossier_resultats').value,
                               self.get_parameter('nom_essai').value)
        os.makedirs(dossier, exist_ok=True)
        self.dossier = dossier
        self.f_evt = open(os.path.join(dossier, 'evenements.csv'), 'w', newline='')
        self.w_evt = csv.writer(self.f_evt)
        self.w_evt.writerow(['t', 'type', 'robot', 'tache', 'details'])
        self.f_pos = open(os.path.join(dossier, 'positions.csv'), 'w', newline='')
        self.w_pos = csv.writer(self.f_pos)
        self.w_pos.writerow(['t', 'robot', 'x', 'y', 'yaw', 'etat', 'statut', 'charge', 'soc', 'v', 'x_amcl', 'y_amcl'])
        self.d_min = math.inf
        self.d_min_info = ''
        self.n_arrets_secu = 0
        self.erreurs_accostage = []
        self.n_conflits_evites = 0
        self.n_degagements = 0
        self.immobiles = {}            # paire de robots -> début de l'immobilisation commune
        self.t_debut = None
        self.fini = False
        self.demande = None            # id de l'ordre en cours de traitement (repris dans les événements)
        self.derniers_refus = {}       # (robot, tâche) -> raisons déjà journalisées (affectation tentée chaque seconde)

        self.create_timer(0.1, self.boucle)
        self.create_timer(0.5, self.enregistrer_positions)
        self.create_timer(1.0, self.affecter)
        self.create_timer(1.0, self.gerer_batteries)
        self.create_timer(1.0, self.publier_etat)
        self.create_timer(1.0, self.surveiller_liaisons)
        self.journal('demarrage', '', '', f'strategie={self.strategie} coordination={self.coordination} '
                     f'latence={self.latence}s resultats={dossier}')

    # ------------------------------------------------------------------ outils
    def t(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def journal(self, type_, robot, tache, details):
        t = self.t()
        self.w_evt.writerow([f'{t:.2f}', type_, robot, tache, details])
        self.f_evt.flush()
        msg = f'[{t:7.1f}] {type_:<18} {robot:<3} {tache:<4} {details}'
        self.get_logger().info(msg)
        self.pub_journal.publish(String(data=msg))
        self.pub_evenements.publish(String(data=json.dumps(
            {'t': round(t, 1), 'type': type_, 'robot': robot, 'tache': tache, 'details': details,
             'demande': self.demande},
            ensure_ascii=False)))

    def envoyer_mission(self, r, continuer=True):
        msg = {'mission_id': r.mission_id, 'etapes': r.mission, 'continuer': continuer}
        data = json.dumps(msg)
        if self.latence > 0:
            self.differes.append((time.monotonic() + self.latence, r.nom, data))
        else:
            self.pub_mission[r.nom].publish(String(data=data))

    # ------------------------------------------------------------------ entrées
    def cb_ordre(self, msg):
        try:
            o = json.loads(msg.data)
        except json.JSONDecodeError:
            self.journal('ordre_invalide', '', '', msg.data)
            return
        typ = o.get('type')
        if typ == 'verifier_plan':
            self.verifier_plan(o)
            return
        if self.t_debut is None:
            self.t_debut = self.t()
        reponse = None
        self.demande = o.get('id')
        if typ == 'transport':
            reponse = self.nouvelle_tache(o)
        elif typ == 'evacuer':
            reponse = self.evacuer(o.get('robot'))
        elif typ == 'fin':
            self.ecrire_resume()
        else:
            self.journal('ordre_inconnu', '', '', msg.data)
            reponse = {'ok': False, 'raisons': [f'type d\'ordre inconnu : {typ}']}
        self.demande = None
        if 'id' in o:
            self.pub_reponses.publish(String(data=json.dumps(
                {'id': o['id'], **(reponse or {'ok': True, 'raisons': []})}, ensure_ascii=False)))

    def raisons_transport(self, s, d, stations, taches):
        """Contrôle d'un transport sur un état (postes, tâches) : liste des raisons de refus."""
        raisons = []
        if s not in stations:
            raisons.append(f'poste source inconnu {s}')
        if d not in stations:
            raisons.append(f'poste destination inconnu {d}')
        if raisons:
            return raisons
        # une palette doit être là (ou arriver) et ne pas être déjà demandée
        arrive = any(x.destination == s and x.etat in ('attente', 'affectee', 'en_cours') for x in taches)
        if not stations[s]['palette'] and not arrive:
            raisons.append(f'pas de palette au poste {s}')
        if stations[s]['source_de']:
            raisons.append(f'palette de {s} déjà demandée par {stations[s]["source_de"]}')
        part = any(x.source == d and x.etat in ('attente', 'affectee') for x in taches)
        if stations[d]['palette'] and not part:
            raisons.append(f'poste {d} occupé')
        if stations[d]['dest_de']:
            raisons.append(f'poste {d} déjà réservé par {stations[d]["dest_de"]}')
        return raisons

    def raisons_robot(self, nom, s, d):
        """Contrôle du robot choisi par le LLM pour un transport s -> d."""
        r = self.robots.get(nom)
        if r is None:
            return [f'robot inconnu {nom}']
        if r.statut in ('panne', 'hors_service', 'coince'):
            return [f'{nom} est {r.statut.replace("_", " ").replace("coince", "coincé")}']
        if r.statut in STATUTS_RECHARGE:
            return [f'{nom} est en recharge (batterie {r.soc:.0f} %, repart à {self.seuil_reprise:.0f} %)']
        if not r.vu or r.etat_agent in ('panne', 'inconnu'):
            return [f'{nom} ne répond pas']
        if r.statut in ('libre', 'retour'):
            if r.soc < self.seuil_recharge:
                return [f'batterie de {nom} sous le seuil de recharge ({r.soc:.0f} %)']
            if s in self.stations and d in self.stations:
                res = self.evaluer(r, Tache.__new__(Tache), s, d)
                if not res['ok']:
                    return res['raisons']
        return []   # occupé : la tâche attendra la fin de sa tâche en cours

    def verifier_plan(self, o):
        """Contrôle à blanc d'une suite d'ordres, sans rien créer."""
        stations = {p: dict(v) for p, v in self.stations.items()}
        taches = list(self.taches)
        resultats = []
        for k, ordre in enumerate(o.get('ordres', [])):
            typ = ordre.get('type')
            if typ == 'transport':
                s, d = ordre.get('source'), ordre.get('destination')
                raisons = self.raisons_transport(s, d, stations, taches)
                if ordre.get('robot'):
                    raisons += self.raisons_robot(ordre['robot'], s, d)
                if not raisons:
                    fictive = Tache.__new__(Tache)
                    fictive.source, fictive.destination, fictive.etat = s, d, 'attente'
                    taches.append(fictive)
                    stations[s]['source_de'] = stations[d]['dest_de'] = f'ordre {k + 1}'
            elif typ == 'evacuer':
                raisons = self.raisons_evacuation(ordre.get('robot'))
            else:
                raisons = [f'type d\'ordre inconnu : {typ}']
            resultats.append({'ok': not raisons, 'raisons': raisons})
        self.pub_reponses.publish(String(data=json.dumps({'id': o.get('id'), 'resultats': resultats},
                                                         ensure_ascii=False)))

    def nouvelle_tache(self, o):
        s, d = o.get('source'), o.get('destination')
        prio = o.get('priorite', 'normale')
        tache = Tache(s, d, prio, self.t())
        raisons = self.raisons_transport(s, d, self.stations, self.taches)
        if o.get('robot'):
            raisons += self.raisons_robot(o['robot'], s, d)
        if raisons:
            tache.etat = 'refusee'
            self.taches.append(tache)
            self.journal('ordre_refuse', '', tache.id, '; '.join(raisons))
            return {'ok': False, 'raisons': raisons, 'tache': tache.id}
        self.stations[s]['source_de'] = tache.id
        self.stations[d]['dest_de'] = tache.id
        tache.robot_demande = o.get('robot') or None
        self.taches.append(tache)
        self.journal('tache_creee', '', tache.id, f'{s}->{d} {prio}'
                     + (f' robot demandé {tache.robot_demande}' if tache.robot_demande else ''))
        self.affecter()
        return {'ok': True, 'raisons': [], 'tache': tache.id}

    def cb_etat_robot(self, nom, msg):
        r = self.robots[nom]
        e = json.loads(msg.data)
        r.t_dernier_etat = self.t()
        if r.muet:
            self.reprise(r, e)
        if r.vu:
            r.distance += math.hypot(e['xv'] - r.xv, e['yv'] - r.yv)
        elif e['mission_id'] != r.mission_id:
            # premier contact : le robot reçoit sa mission initiale (rester au parking, en charge)
            self.envoyer_mission(r)
        r.vu = True
        r.x, r.y, r.yaw = e['x'], e['y'], e['yaw']
        r.xv, r.yv = e['xv'], e['yv']
        r.relances = e.get('relances_nav2', 0)
        r.soc = e['soc']
        r.charge = e['charge']
        r.v = e.get('v', 0.0)
        ancien = r.etat_agent
        r.etat_agent = e['etat']

        if e['etat'] == 'panne' and r.statut not in ('panne', 'hors_service'):
            self.panne(r)
        if e['etat'] == 'arret_securite' and ancien != 'arret_securite':
            self.n_arrets_secu += 1
            self.journal('arret_securite', nom, r.tache.id if r.tache else '', f'obstacle lidar à ({r.x:.1f},{r.y:.1f})')
        if e['etat'] == 'bloque' and ancien != 'bloque':
            self.journal('blocage', nom, r.tache.id if r.tache else '', 'Nav2 a abandonné 3 fois de suite')
        if e['mission_id'] != r.mission_id or r.statut in ('panne', 'hors_service'):
            return
        if e['p'] != r.p:
            r.p = e['p']
        # les missions sont toujours prolongées (préfixe conservé) : l'indice d'étape suffit
        for (i, act, err) in e.get('actions_faites', []):
            if i in r.actions_vues or i >= len(r.mission):
                continue
            r.actions_vues.add(i)
            if act in ('lever', 'poser'):
                self.erreurs_accostage.append(err)
            self.action_faite(r, i, act, err)

    # ------------------------------------------------------------------ trafic
    @staticmethod
    def priorite(r):
        """Clé de priorité (la plus petite passe) : chargé, puis tâche urgente, puis ordre d'affectation."""
        urg = r.tache is not None and r.tache.urgente()
        t_aff = r.t_affectation if r.tache is not None else math.inf
        return (not r.charge, not urg, t_aff, r.nom)

    def boucle(self):
        # messages retardés
        if self.differes:
            maintenant = time.monotonic()
            restants = []
            for (t, nom, data) in self.differes:
                if t <= maintenant:
                    self.pub_mission[nom].publish(String(data=data))
                else:
                    restants.append((t, nom, data))
            self.differes = restants
        if self.coordination:
            self.regle_priorite()
            self.degager_blocages()
            self.aider_coinces()
        self.surveiller_distances()

    def regle_priorite(self):
        """Cession de passage entre deux robots à moins de la distance de sécurité.

        Le robot le moins prioritaire cède s'il est en route (déplacement Nav2), que
        l'autre bouge et que l'un des deux se dirige vers l'autre (deux robots côte à côte
        qui s'éloignent ne se gênent pas) ; il repart quand ils se sont éloignés, quand
        l'autre s'est arrêté, ou au bout de DUREE_MAX_CESSION (Nav2 contourne alors le
        robot arrêté).
        """
        t = self.t()
        actifs = [r for r in self.robots.values() if r.vu and r.statut not in ('hors_service',)]
        # fin des cessions en cours
        for r in actifs:
            if r.cede_a is None:
                continue
            a = self.robots[r.cede_a]
            d = math.hypot(r.x - a.x, r.y - a.y)
            raison = None
            if d > self.d_secu + MARGE_LIBERATION:
                raison = f'{a.nom} à {d:.1f} m'
            elif a.etat_agent not in ETATS_MOBILES or a.statut == 'hors_service':
                raison = f'{a.nom} arrêté ({a.etat_agent})'
            elif t - r.cede_depuis > DUREE_MAX_CESSION:
                raison = f'durée maximale atteinte, {r.nom} repart et contourne {a.nom}'
                r.exempt[a.nom] = t + 20.0
            if raison:
                r.t_attente += t - r.cede_depuis
                r.cede_a, r.cede_depuis = None, None
                self.pub_ceder[r.nom].publish(Bool(data=False))
                self.journal('fin_cession', r.nom, r.tache.id if r.tache else '', raison)
        # nouvelles cessions
        for i, a in enumerate(actifs):
            for b in actifs[i + 1:]:
                d = math.hypot(a.x - b.x, a.y - b.y)
                if d >= self.d_secu:
                    continue
                haut, bas = sorted((a, b), key=self.priorite)
                if bas.cede_a is not None or bas.statut in ('panne',) or haut.statut == 'panne':
                    continue
                if bas.etat_agent not in ETATS_EN_ROUTE or haut.etat_agent not in ETATS_MOBILES:
                    continue
                if haut.cede_a == bas.nom or bas.exempt.get(haut.nom, 0.0) > t:
                    continue
                if not (self.vers(a, b) or self.vers(b, a)):
                    continue
                bas.cede_a, bas.cede_depuis = haut.nom, t
                self.n_conflits_evites += 1
                self.pub_ceder[bas.nom].publish(Bool(data=True))
                self.journal('cession', bas.nom, bas.tache.id if bas.tache else '',
                             f'cède le passage à {haut.nom} (distance {d:.2f} m, '
                             f'{"chargé" if haut.charge else "à vide"})')

    def degager_blocages(self):
        """Deux robots proches, tous deux arrêtés en pleine navigation depuis 10 s : le moins
        prioritaire s'écarte de l'autre en ligne droite (étape « degager » insérée dans sa mission)."""
        t = self.t()
        actifs = [r for r in self.robots.values() if r.vu and r.statut not in ('hors_service', 'panne')]
        vus = set()
        for i, a in enumerate(actifs):
            for b in actifs[i + 1:]:
                cle = (a.nom, b.nom)
                d = math.hypot(a.x - b.x, a.y - b.y)
                coinces = (d < self.d_secu and all(abs(getattr(r, 'v', 0.0)) < 0.02 and r.etat_agent in ETATS_IMMOBILISABLES
                                                   and r.p + 1 < len(r.mission) for r in (a, b)))
                if not coinces:
                    continue
                vus.add(cle)
                debut = self.immobiles.setdefault(cle, t)
                if t - debut < DUREE_AVANT_DEGAGEMENT:
                    continue
                haut, bas = sorted((a, b), key=self.priorite)
                if bas.mission[bas.p + 1]['type'] == 'degager':
                    continue
                ux, uy = bas.x - haut.x, bas.y - haut.y
                n = math.hypot(ux, uy) or 1.0
                # dans l'axe du robot (pas de rotation), du côté qui l'éloigne de l'autre
                sens = 1.0 if math.cos(bas.yaw) * ux + math.sin(bas.yaw) * uy >= 0 else -1.0
                xd = bas.x + sens * DISTANCE_DEGAGEMENT * math.cos(bas.yaw)
                yd = bas.y + sens * DISTANCE_DEGAGEMENT * math.sin(bas.yaw)
                bas.mission = bas.mission[:bas.p + 1] + [
                    {'type': 'degager', 'x': xd, 'y': yd, 'yaw': bas.yaw, 'action': None, 'poste': None}] + \
                    bas.mission[bas.p + 1:]
                bas.mission_id += 1
                self.envoyer_mission(bas, continuer=True)
                self.immobiles[cle] = t + 30.0      # pas de nouveau dégagement de cette paire avant 40 s
                self.n_degagements += 1
                self.journal('degagement', bas.nom, bas.tache.id if bas.tache else '',
                             f'bloqué contre {haut.nom} à {d:.2f} m depuis {DUREE_AVANT_DEGAGEMENT:.0f} s : '
                             f's\'écarte de {DISTANCE_DEGAGEMENT} m en {"avant" if sens > 0 else "arrière"}')
        for cle in list(self.immobiles):
            if cle not in vus and self.immobiles[cle] <= t:
                del self.immobiles[cle]

    def aider_coinces(self):
        """Robot coincé contre un mur ou un obstacle fixe : aide (dégagement vers l'espace libre),
        puis escalade s'il ne progresse pas (voir l'en-tête du module)."""
        t = self.t()
        actifs = [r for r in self.robots.values() if r.vu and r.statut not in ('hors_service', 'panne', 'coince')
                  and not r.muet]
        for r in actifs:
            suivante = r.mission[r.p + 1] if r.p + 1 < len(r.mission) else None
            if suivante is not None and suivante['type'] == 'degager':
                continue                                     # aide en cours
            en_route = suivante is not None and suivante['type'] == 'aller' and \
                r.etat_agent in ('deplacement', 'attente', 'bloque', 'arret_securite')
            proche = any(math.hypot(r.x - o.x, r.y - o.y) < self.d_secu for o in self.robots.values()
                         if o is not r and o.vu and o.statut != 'hors_service')
            if not en_route or proche:                       # deux robots : règle de priorité et dégagement
                r.immobile_depuis = None
                if proche:
                    r.t_progres = t                          # le temps passé à céder n'est pas compté
                continue
            d_but = math.hypot(r.x - suivante['x'], r.y - suivante['y'])
            # Le but est repéré par sa position (et la tâche), pas par le numéro de mission : une aide
            # insère une étape sans changer de but, le suivi et le compte des aides continuent.
            but = (r.tache.id if r.tache else None, round(suivante['x'], 1), round(suivante['y'], 1))
            if r.but_suivi != but:                           # nouveau but : on repart de zéro
                if r.aides:
                    self.journal('coincement_resolu', r.nom, r.tache.id if r.tache else '',
                                 'a atteint le but où il était coincé')
                r.but_suivi, r.meilleure, r.t_progres = but, d_but, t
                r.aides, r.t_premiere_aide, r.d_ref = 0, None, None
            elif d_but < r.meilleure - PROGRES_MIN:
                r.meilleure, r.t_progres = d_but, t
            if r.aides and d_but < r.d_ref - RESOLU_MIN:     # plus près que jamais : l'aide a suffi
                self.journal('coincement_resolu', r.nom, r.tache.id if r.tache else '',
                             f'progresse de nouveau ({r.d_ref - d_but:.1f} m plus près de son but)')
                r.aides, r.t_premiere_aide, r.d_ref = 0, None, None
            if r.yaw_ref is None or abs(math.remainder(r.yaw - r.yaw_ref, 2 * math.pi)) > 0.2:
                if r.yaw_ref is not None:
                    r.t_rotation = t
                r.yaw_ref = r.yaw
            if r.ancre is None or math.hypot(r.x - r.ancre[0], r.y - r.ancre[1]) > 0.3:
                r.ancre, r.t_ancre = (r.x, r.y), t
            if d_but < DISTANCE_ALIGNEMENT and t - r.t_rotation < 3.0 and t - r.t_ancre >= 10.0:
                # il tourne SUR PLACE (sans se déplacer depuis 10 s) près de son but : Nav2 s'aligne
                # avant l'accostage, pas coincé ; un robot qui tourne en se déplaçant autour d'un
                # obstacle reste suivi. S'il n'y arrive pas, Nav2 abandonne (« bloque ») -> aide
                r.immobile_depuis, r.t_progres = None, t
            elif abs(getattr(r, 'v', 0.0)) < 0.02:
                r.immobile_depuis = r.immobile_depuis or t
            else:
                r.immobile_depuis = None
            sans_progres = t - r.t_progres >= DUREE_SANS_PROGRES
            coince = (r.immobile_depuis is not None and t - r.immobile_depuis >= DUREE_AVANT_AIDE) or \
                r.etat_agent == 'bloque' or sans_progres
            if not coince or t - r.t_aide < DUREE_AVANT_AIDE:
                continue
            if r.aides < MAX_AIDES:
                r.aides += 1
                r.t_aide = t
                if r.aides == 1:
                    r.t_premiere_aide, r.d_ref = t, r.meilleure   # meilleure distance atteinte avant l'aide
                r.mission = r.mission[:r.p + 1] + [
                    {'type': 'degager', 'mode': 'libre', 'x': r.x, 'y': r.y, 'yaw': r.yaw,
                     'action': None, 'poste': None}] + r.mission[r.p + 1:]
                r.mission_id += 1
                self.envoyer_mission(r, continuer=True)
                cause = 'Nav2 en échec 3 fois' if r.etat_agent == 'bloque' else \
                    f'immobile depuis {DUREE_AVANT_AIDE:.0f} s' if r.immobile_depuis is not None and \
                    t - r.immobile_depuis >= DUREE_AVANT_AIDE else \
                    f'aucun progrès vers son but depuis {t - r.t_progres:.0f} s'
                self.journal('coincement', r.nom, r.tache.id if r.tache else '',
                             f'{cause} à ({r.x:.1f},{r.y:.1f}) : aide {r.aides}/{MAX_AIDES}, '
                             f'dégagement vers l\'espace libre')
                r.immobile_depuis, r.t_progres = None, t     # nouvelle fenêtre de 30 s après l'aide
            elif t - r.t_premiere_aide >= FENETRE_PROGRES:
                self.escalader(r)

    def escalader(self, r):
        """Robot toujours coincé après les aides (statut « coince » : plus de tâche, pas d'aide).
        À vide : sa tâche est réaffectée et il tente de regagner son parking pour libérer le
        passage (il y redevient disponible). Chargé : arrêté, tâche bloquée, intervention."""
        r.statut = 'coince'
        tache = r.tache
        lieu = f'à ({r.x:.1f},{r.y:.1f})'
        if not r.charge:
            if tache is not None:
                tache.etat, tache.robot = 'attente', None
                tache.reaffectations += 1
                r.tache = None
            self.greffer(r, etape_parking(self.g, r.parking))
            self.journal('coincement_escalade', r.nom, tache.id if tache else '',
                         f'toujours coincé {lieu} après {MAX_AIDES} aides : '
                         + ('tâche réaffectée, ' if tache else '') + f'retour au parking {r.parking}')
            self.affecter()
        else:
            r.mission = r.mission[:r.p + 1]                 # il s'arrête où il est (obstacle signalé)
            r.mission_id += 1
            self.envoyer_mission(r, continuer=True)
            if tache is not None:
                tache.etat = 'bloquee'
            self.journal('coincement_escalade', r.nom, tache.id if tache else '',
                         f'toujours coincé {lieu}, chargé : arrêté, tâche bloquée, intervention nécessaire')

    @staticmethod
    def vers(a, b):
        """Le robot a roule-t-il en direction du robot b (à moins de 70° près) ?"""
        v = getattr(a, 'v', 0.0)
        if abs(v) < 0.05:
            return False
        cap = a.yaw if v > 0 else a.yaw + math.pi
        ecart = math.atan2(b.y - a.y, b.x - a.x) - cap
        return abs(math.atan2(math.sin(ecart), math.cos(ecart))) < math.radians(70)

    def surveiller_distances(self):
        rs = [r for r in self.robots.values() if r.vu and r.statut != 'hors_service']
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                d = math.hypot(rs[i].xv - rs[j].xv, rs[i].yv - rs[j].yv)   # mesure : poses vraies
                if d < self.d_min:
                    self.d_min = d
                    self.d_min_info = f'{rs[i].nom}-{rs[j].nom} à t={self.t():.1f}'

    # ------------------------------------------------------------------ affectation
    @staticmethod
    def premiere_action(r):
        """Indice de la première étape à venir qui lève ou pose une palette (ou None)."""
        for k in range(r.p + 1, len(r.mission)):
            if r.mission[k]['action'] in ('lever', 'poser'):
                return k
        return None

    @staticmethod
    def depart_possible(r):
        """Étape après laquelle on peut greffer une nouvelle mission.

        C'est l'étape atteinte, sauf si le robot est sous un support ou en train d'en
        sortir : la nouvelle mission commence alors après la sortie.
        """
        i = r.p
        while i + 1 < len(r.mission) and r.mission[i + 1]['type'] in ('accoster', 'sortir') \
                and r.mission[i + 1]['action'] not in ('lever', 'poser'):
            i += 1
        return i

    def evaluer(self, r, tache, source=None, destination=None):
        """Plan d'un transport par r, contrôlé par le vérificateur. Avec source et destination
        données (contrôle d'un ordre pas encore créé), seuls robot et batterie sont vérifiés."""
        i = self.depart_possible(r)
        etapes = r.mission[:i + 1] + mission_transport(self.g, r.mission[i], source or tache.source,
                                                       destination or tache.destination, r.parking)[1:]
        res = verifier(self.g, r, etapes, i, self.stations, None if source else tache)
        res['etapes'] = etapes
        return res

    def disponible(self, r):
        if r.statut not in ('libre', 'retour'):
            return False
        if r.etat_agent in ('panne', 'inconnu') or not r.vu:
            return False
        if r.soc < self.seuil_recharge:
            return False
        return True

    def affecter(self):
        attente = [t for t in self.taches if t.etat == 'attente']
        attente.sort(key=lambda t: (not t.urgente(), t.t_creation))
        for tache in attente:
            if not self.stations[tache.source]['palette'] or self.stations[tache.destination]['palette']:
                continue   # palette pas encore arrivée ou destination pas encore vidée
            impose = None
            if tache.robot_demande:
                impose = self.robots[tache.robot_demande]
                if impose.statut in ('panne', 'hors_service', 'coince') or impose.statut in STATUTS_RECHARGE:
                    raison = 'en recharge' if impose.statut in STATUTS_RECHARGE else \
                        impose.statut.replace('coince', 'coincé')
                    self.journal('choix_abandonne', impose.nom, tache.id,
                                 f'robot demandé {raison} : affectation normale')
                    tache.robot_demande, impose = None, None
            candidats = [r for r in self.robots.values() if self.disponible(r)]
            if not candidats and tache.urgente():
                candidats = self.robots_preemptables()
            if impose is not None:
                candidats = [r for r in candidats if r is impose]   # la tâche attend son robot
            choix = None
            for r in sorted(candidats, key=lambda r: r.nom):
                res = self.evaluer(r, tache)
                if not res['ok']:
                    raisons = '; '.join(res['raisons'])
                    if self.derniers_refus.get((r.nom, tache.id)) != raisons:   # seulement si la raison change
                        self.derniers_refus[(r.nom, tache.id)] = raisons
                        self.journal('plan_refuse', r.nom, tache.id, raisons)
                    continue
                cout = res['eta_prise']
                if self.strategie == 'fifo':
                    choix = (cout, r, res)
                    break
                if choix is None or cout < choix[0]:
                    choix = (cout, r, res)
            if choix:
                self.lancer(tache, choix[1], choix[2])

    def robots_preemptables(self):
        """Robots qui vont chercher une palette pour une tâche normale (rien n'est encore levé)."""
        out = []
        for r in self.robots.values():
            if r.statut == 'occupe' and r.tache and r.tache.etat == 'affectee' and not r.tache.urgente() \
                    and not r.charge and r.etat_agent not in ('panne', 'inconnu'):
                k = self.premiere_action(r)
                if k is not None and k > r.p + 1:   # pas encore en train d'entrer sous sa palette
                    out.append(r)
        return out

    def lancer(self, tache, r, res):
        if r.statut == 'occupe' and r.tache is not None:
            ancienne = r.tache
            ancienne.etat = 'attente'
            ancienne.robot = None
            ancienne.reaffectations += 1
            self.journal('preemption', r.nom, ancienne.id, f'remplacée par la tâche urgente {tache.id}')
        r.mission = res['etapes']
        r.mission_id += 1
        r.t_affectation = self.t() + 1e-3 * len(self.taches)   # ordre strict entre affectations simultanées
        r.statut = 'occupe'
        r.tache = tache
        tache.etat = 'affectee'
        tache.robot = r.nom
        if tache.t_affectation is None:
            tache.t_affectation = self.t()
        self.envoyer_mission(r, continuer=True)
        self.journal('affectation', r.nom, tache.id,
                     f'{tache.source}->{tache.destination} eta_prise={res["eta_prise"]:.0f}s '
                     f'eta_pose={res["eta_fin"]:.0f}s energie={res["energie"]:.1f}%')

    # ------------------------------------------------------------------ recharge
    def gerer_batteries(self):
        """Recharge à seuils : 2 bornes partagées par les 3 robots.

        Un robot sans tâche (retour au parking ou au parking) sous le seuil de recharge
        réserve une borne libre et y va ; sans borne libre, il rejoint son parking et
        entre dans la file d'attente. À seuil_reprise, il quitte la borne pour son parking
        (il redevient disponible) et la borne passe au premier robot de la file.
        """
        t = self.t()
        for r in self.robots.values():
            if not r.vu or r.statut in ('panne', 'hors_service'):
                continue
            if r.statut in ('libre', 'retour') and r.soc < self.seuil_recharge and r.tache is None:
                r.statut = 'attente_borne'
                r.t_attente_borne = t
                self.file_bornes.append(r.nom)
                self.journal('besoin_charge', r.nom, '', f'batterie {r.soc:.0f} %')
            elif r.statut == 'charge' and r.soc >= self.seuil_reprise:
                self.quitter_borne(r)
        # attribution des bornes libres dans l'ordre d'arrivée
        for borne, occupant in self.bornes.items():
            if occupant is None and self.file_bornes:
                self.envoyer_borne(self.robots[self.file_bornes.pop(0)], borne)
        for nom in self.file_bornes:
            r = self.robots[nom]
            if not getattr(r, 'annonce_file', False):
                r.annonce_file = True
                self.journal('attente_borne', nom, '', f'aucune borne libre, attente au parking {r.parking}')

    def greffer(self, r, etape_finale):
        """Remplace la fin de la mission du robot (après l'étape en cours) par une étape."""
        i = self.depart_possible(r)
        r.mission = r.mission[:i + 1] + [etape_finale]
        r.mission_id += 1
        self.envoyer_mission(r, continuer=True)

    def envoyer_borne(self, r, borne):
        t = self.t()
        self.bornes[borne] = r.nom
        r.borne = borne
        r.annonce_file = False
        if r.t_attente_borne is not None:
            r.temps_attente_borne += t - r.t_attente_borne
            r.t_attente_borne = None
        r.statut = 'vers_borne'
        self.greffer(r, etape_borne(self.g, borne))
        self.journal('vers_borne', r.nom, '', f'{borne}, batterie {r.soc:.0f} %')

    def quitter_borne(self, r):
        t = self.t()
        if r.t_debut_charge is not None:
            r.temps_charge += t - r.t_debut_charge
            r.t_debut_charge = None
        self.journal('fin_de_charge', r.nom, '', f'{r.borne} libérée, batterie {r.soc:.0f} %')
        self.bornes[r.borne] = None
        r.borne = None
        r.statut = 'retour'
        self.greffer(r, etape_parking(self.g, r.parking))
        self.verifier_fin()

    # ------------------------------------------------------------------ événements
    def action_faite(self, r, i, act, err=0.0):
        tache = r.tache
        noeud = r.mission[i]['poste']
        if act in ('lever', 'poser') and tache and noeud != (tache.source if act == 'lever' else tache.destination):
            self.journal('anomalie', r.nom, tache.id, f'{act} en {noeud} au lieu du poste prévu')
        if act == 'lever' and tache:
            tache.etat = 'en_cours'
            tache.t_prise = self.t()
            self.stations[noeud]['palette'] = False
            self.stations[noeud]['source_de'] = None
            r.palette_id, self.stations[noeud]['id'] = self.stations[noeud]['id'], None
            self.journal('palette_levee', r.nom, tache.id, f'{noeud} erreur_accostage={err * 100:.1f}cm')
        elif act == 'poser' and tache:
            tache.etat = 'terminee'
            tache.t_depose = self.t()
            self.stations[noeud]['palette'] = True
            self.stations[noeud]['dest_de'] = None
            self.stations[noeud]['id'], r.palette_id = getattr(r, 'palette_id', None), None
            self.journal('palette_posee', r.nom, tache.id,
                         f'{noeud} duree={tache.t_depose - tache.t_creation:.1f}s erreur_accostage={err * 100:.1f}cm')
            r.tache = None
            r.statut = 'retour'
            if r.soc < self.seuil_recharge:      # recharge après la tâche en cours
                self.gerer_batteries()
            self.verifier_fin()
        elif act == 'garer':
            if r.statut in ('retour', 'coince'):
                if r.statut == 'coince':
                    self.journal('coincement_resolu', r.nom, '', f'a regagné son parking {r.parking} : disponible')
                r.statut = 'libre'
            self.journal('au_parking', r.nom, '', f'batterie {r.soc:.0f} %')
        elif act == 'charger':
            r.statut = 'charge'
            r.n_recharges += 1
            r.t_debut_charge = self.t()
            self.journal('en_charge', r.nom, '', f'{noeud}, batterie {r.soc:.0f} %')

    def surveiller_liaisons(self):
        """Un robot qui n'envoie plus son état depuis DELAI_SILENCE est traité comme en panne."""
        t = self.t()
        for r in self.robots.values():
            if not r.vu or r.muet or r.statut in ('panne', 'hors_service') or r.t_dernier_etat is None:
                continue
            if t - r.t_dernier_etat > DELAI_SILENCE:
                r.muet = True
                self.panne(r, f'ne répond plus depuis {DELAI_SILENCE:.0f} s')

    def reprise(self, r, e):
        """Le robot muet répond de nouveau."""
        r.muet = False
        if r.statut != 'panne' or e['etat'] == 'panne':
            return
        tache = r.tache
        if tache is not None and tache.etat == 'bloquee' and e['charge']:
            tache.etat = 'en_cours'                 # il porte la palette : il reprend sa tâche
            r.statut = 'occupe'
            self.journal('reprise', r.nom, tache.id, 'répond de nouveau : reprend sa tâche')
        else:
            r.tache = None                          # sa tâche a été réaffectée
            r.statut = 'retour'
            self.greffer(r, etape_parking(self.g, r.parking))
            self.journal('reprise', r.nom, '', f'répond de nouveau : retour au parking {r.parking}')

    def panne(self, r, cause=''):
        r.statut = 'panne'
        tache = r.tache
        details = (f'{cause}, ' if cause else '') + f'à ({r.x:.1f},{r.y:.1f})'
        self.journal('panne', r.nom, tache.id if tache else '', details)
        if tache is None:
            return
        if tache.etat == 'affectee':
            tache.etat = 'attente'
            tache.robot = None
            tache.reaffectations += 1
            r.tache = None
            self.journal('reaffectation', r.nom, tache.id, 'palette non levée : tâche remise en file')
            self.affecter()
        else:
            tache.etat = 'bloquee'
            self.journal('tache_bloquee', r.nom, tache.id, 'palette sur le robot en panne : intervention')

    def raisons_evacuation(self, nom):
        r = self.robots.get(nom)
        if r is None:
            return [f'robot inconnu {nom}']
        if r.statut == 'hors_service':
            return [f'{nom} est déjà évacué']
        if r.statut not in ('panne', 'coince') and r.etat_agent != 'bloque':
            return [f'{nom} fonctionne ({r.statut}) : l\'évacuation est réservée à un robot en panne ou coincé']
        return []

    def evacuer(self, nom):
        raisons = self.raisons_evacuation(nom)
        if raisons:
            self.journal('ordre_refuse', nom if nom in self.robots else '', '', '; '.join(raisons))
            return {'ok': False, 'raisons': raisons}
        r = self.robots[nom]
        try:
            subprocess.run(['gz', 'service', '-s', f'/world/{self.monde}/remove',
                            '--reqtype', 'gz.msgs.Entity', '--reptype', 'gz.msgs.Boolean',
                            '--timeout', '3000', '--req', f'name: "{nom}" type: MODEL'],
                           check=False, capture_output=True, timeout=5)
        except Exception as ex:  # noqa: BLE001
            self.get_logger().warn(f'retrait de {nom} : {ex}')
        r.statut = 'hors_service'
        self.journal('evacuation', nom, '', 'robot retiré par l\'opérateur')
        return {'ok': True, 'raisons': []}

    # ------------------------------------------------------------------ sorties
    def enregistrer_positions(self):
        t = self.t()
        for r in self.robots.values():
            if r.vu and r.statut != 'hors_service':
                self.w_pos.writerow([f'{t:.2f}', r.nom, f'{r.xv:.3f}', f'{r.yv:.3f}', f'{r.yaw:.3f}',
                                     r.etat_agent, r.statut, int(r.charge), f'{r.soc:.1f}',
                                     f'{getattr(r, "v", 0.0):.2f}', f'{r.x:.3f}', f'{r.y:.3f}'])
        self.f_pos.flush()

    def publier_etat(self):
        etat = {
            't': round(self.t(), 1),
            'robots': {r.nom: {'statut': r.statut, 'etat': r.etat_agent, 'x': round(r.x, 2),
                               'y': round(r.y, 2), 'soc': round(r.soc, 1), 'charge': r.charge,
                               'tache': r.tache.id if r.tache else None,
                               'cede_a': r.cede_a} for r in self.robots.values()},
            'taches': [{'id': t.id, 'source': t.source, 'destination': t.destination,
                        'priorite': t.priorite, 'etat': t.etat, 'robot': t.robot} for t in self.taches],
            'postes': {p: s['palette'] for p, s in self.stations.items()},
        }
        self.pub_etat.publish(String(data=json.dumps(etat)))

    def controler_palettes(self):
        """Position réelle (Gazebo) de chaque palette comparée au poste où le coordinateur la croit posée."""
        out = {}
        for poste, s in self.stations.items():
            if not s['id']:
                continue
            try:
                txt = subprocess.run(['gz', 'model', '-m', s['id'], '-p'], capture_output=True, text=True,
                                     timeout=10).stdout.splitlines()
                k = next(i for i, ligne in enumerate(txt) if 'Pose [' in ligne)
                x, y, z = (float(v) for v in txt[k + 1].strip(' []').split())
            except Exception:  # noqa: BLE001
                out[poste] = {'palette': s['id'], 'ecart_cm': None}
                continue
            xp, yp = self.g.pos(poste)
            out[poste] = {'palette': s['id'], 'ecart_cm': round(100 * math.hypot(x - xp, y - yp), 1),
                          'hauteur_m': round(z, 3)}
        return out

    def verifier_fin(self):
        actives = [t for t in self.taches if t.etat in ('attente', 'affectee', 'en_cours')]
        recharges = [r for r in self.robots.values() if r.statut in STATUTS_RECHARGE]
        if not actives and not recharges and self.taches and not self.fini:
            self.journal('toutes_taches_finies', '', '', '')
            self.ecrire_resume()

    def ecrire_resume(self):
        finies = [t for t in self.taches if t.etat == 'terminee']
        with open(os.path.join(self.dossier, 'taches.csv'), 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['id', 'source', 'destination', 'priorite', 'etat', 'robot', 't_creation',
                        't_affectation', 't_prise', 't_depose', 'duree', 'reaffectations', 'conflits_prevus'])
            for t in self.taches:
                duree = (t.t_depose - t.t_creation) if t.t_depose else ''
                w.writerow([t.id, t.source, t.destination, t.priorite, t.etat, t.robot,
                            *(f'{x:.2f}' if x is not None else '' for x in
                              (t.t_creation, t.t_affectation, t.t_prise, t.t_depose)),
                            f'{duree:.2f}' if duree != '' else '', t.reaffectations, t.conflits_prevus])
        for r in self.robots.values():
            if r.cede_depuis is not None:
                r.t_attente += self.t() - r.cede_depuis
                r.cede_depuis = self.t()
        resume = {
            'strategie': self.strategie,
            'coordination': self.coordination,
            'latence_s': self.latence,
            'taches_total': len(self.taches),
            'taches_terminees': len(finies),
            'taches_refusees': sum(t.etat == 'refusee' for t in self.taches),
            'taches_bloquees': sum(t.etat == 'bloquee' for t in self.taches),
            'duree_moyenne_tache_s': round(sum(t.t_depose - t.t_creation for t in finies) / len(finies), 1) if finies else None,
            'attente_affectation_moy_s': round(sum(t.t_affectation - t.t_creation for t in finies) / len(finies), 1) if finies else None,
            'makespan_s': round(max(t.t_depose for t in finies) - self.t_debut, 1) if finies and self.t_debut else None,
            'distance_min_entre_robots_m': round(self.d_min, 2) if self.d_min < math.inf else None,
            'distance_min_info': self.d_min_info,
            'erreur_accostage_moy_cm': round(100 * sum(self.erreurs_accostage) / len(self.erreurs_accostage), 1) if self.erreurs_accostage else None,
            'erreur_accostage_max_cm': round(100 * max(self.erreurs_accostage), 1) if self.erreurs_accostage else None,
            'cessions_de_passage': self.n_conflits_evites,
            'degagements': self.n_degagements,
            'arrets_securite_lidar': self.n_arrets_secu,
            'temps_cession_s': {r.nom: round(r.t_attente, 1) for r in self.robots.values()},
            'relances_nav2': {r.nom: r.relances for r in self.robots.values()},
            'distance_parcourue_m': {r.nom: round(r.distance, 1) for r in self.robots.values()},
            'batterie_finale_pct': {r.nom: round(r.soc, 1) for r in self.robots.values()},
            'recharges': {r.nom: r.n_recharges for r in self.robots.values()},
            'temps_en_charge_s': {r.nom: round(r.temps_charge, 1) for r in self.robots.values()},
            'attente_borne_s': {r.nom: round(r.temps_attente_borne, 1) for r in self.robots.values()},
        }
        resume['controle_palettes'] = self.controler_palettes()
        with open(os.path.join(self.dossier, 'resume.json'), 'w') as f:
            json.dump(resume, f, indent=2, ensure_ascii=False)
        self.journal('resume_ecrit', '', '', json.dumps(resume, ensure_ascii=False))
        self.fini = True


def main():
    rclpy.init()
    n = Coordinateur()
    try:
        rclpy.spin(n)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        if not n.fini:
            try:
                n.ecrire_resume()
            except Exception:  # noqa: BLE001
                pass
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
