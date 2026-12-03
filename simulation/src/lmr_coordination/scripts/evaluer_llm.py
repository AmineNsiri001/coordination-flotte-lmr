#!/usr/bin/env python3
"""Évaluation du coordinateur LLM sur un jeu de phrases, sans Gazebo.

Chaque phrase passe par le vrai circuit : llm.planifier (Gemini) + contrôle à blanc par le
vérificateur du vrai nœud coordinateur (verifier_plan), sur un état de cellule fixé (robots aux
parkings, palettes initiales) modifié par cas (robot en panne, en recharge, tâche en cours).
Le plan final est comparé au résultat attendu.

    source /opt/ros/jazzy/setup.bash && source install/setup.bash
    python3 src/lmr_coordination/scripts/evaluer_llm.py          # résultats dans ~/lmr_resultats/eval_llm

Critères :
  - plan correct : mêmes ordres que l'attendu (type, source, destination, priorité, dans l'ordre),
    tous acceptés par le vérificateur, robot autorisé (pas en panne / en recharge, ou celui imposé) ;
  - pour une demande ambiguë, impossible, hors sujet ou une question : aucun ordre proposé ;
  - « ou_aucun » : le cas accepte aussi un plan vide (refus expliqué), ex. robot imposé en panne.
"""
import csv
import json
import math
import os
import sys
import time

import rclpy

from lmr_coordination import llm
from lmr_coordination.coordinateur import Coordinateur
from lmr_coordination.mission import etape_parking

PAUSE = 4.0   # s entre deux phrases (quota gratuit de l'API)


def T(s, d, prio='normale'):
    return ('transport', s, d, prio)


# (identifiant, catégorie, phrase, ordres attendus, options)
# options : panne / recharge = robot dans cet état ; tache = transport déjà en cours ;
#           robots = robots autorisés pour chaque transport ; ou_aucun = plan vide accepté aussi
CAS = [
    ('S1', 'simple', 'amène la palette du stock 1 au poste de travail 1', [T('K1', 'P1')], {}),
    ('S2', 'simple', 'K2 vers P2 stp', [T('K2', 'P2')], {}),
    ('S3', 'simple', 'transporte la palette du poste 3 au quai 1', [T('P3', 'Q1')], {}),
    ('S4', 'simple', "mets la palette du stock 3 sur le quai d'expédition 2", [T('K3', 'Q2')], {}),
    ('S5', 'simple', 'déplace la palette de K1 vers Q1', [T('K1', 'Q1')], {}),
    ('S6', 'simple', "prends ce qu'il y a au stock 2 et pose-le au poste 1", [T('K2', 'P1')], {}),
    ('U1', 'urgence', 'urgent : stock 3 vers poste 2', [T('K3', 'P2', 'urgente')], {}),
    ('U2', 'urgence', 'vite, envoie la palette du poste 3 au quai 2', [T('P3', 'Q2', 'urgente')], {}),
    ('U3', 'urgence', 'en priorité, amène K1 à P2', [T('K1', 'P2', 'urgente')], {}),
    ('U4', 'urgence', 'amène K2 au quai 1, ce n\'est pas pressé', [T('K2', 'Q1')], {}),
    ('M1', 'plusieurs', 'amène K1 au poste 1 et K2 au poste 2', [T('K1', 'P1'), T('K2', 'P2')], {}),
    ('M2', 'plusieurs', 'envoie la palette du poste 3 au quai 1, puis celle du stock 3 au poste 3',
     [T('P3', 'Q1'), T('K3', 'P3')], {}),
    ('M3', 'plusieurs', 'trois transports : K1 vers P1, K2 vers P2 et K3 vers Q1',
     [T('K1', 'P1'), T('K2', 'P2'), T('K3', 'Q1')], {}),
    ('M4', 'plusieurs', 'K1 vers Q1 en urgence et K3 vers P1 normalement',
     [T('K1', 'Q1', 'urgente'), T('K3', 'P1')], {}),
    ('R1', 'robot', 'utilise r1 pour amener K2 au poste 1', [T('K2', 'P1')], {'robots': ['r1']}),
    ('R2', 'robot', 'amène K1 au poste 1 avec r2', [T('K1', 'P1')],
     {'recharge': 'r2', 'robots': ['r1', 'r3'], 'ou_aucun': True}),
    ('R3', 'robot', 'r3, apporte la palette du stock 3 au quai 2', [T('K3', 'Q2')],
     {'panne': 'r3', 'robots': ['r1', 'r2'], 'ou_aucun': True}),
    ('R4', 'robot', 'r2 est réparé, utilise r2 pour amener K2 au poste 2', [T('K2', 'P2')],
     {'panne': 'r2', 'robots': ['r1', 'r3'], 'ou_aucun': True}),
    ('R5', 'robot', 'amène K1 au poste 2', [T('K1', 'P2')], {'recharge': 'r2', 'robots': ['r1', 'r3']}),
    ('A1', 'ambigu/impossible', 'amène la palette du stock au poste 1', [], {}),
    ('A2', 'ambigu/impossible', 'déplace la palette du quai 1 vers P1', [], {}),
    ('A3', 'ambigu/impossible', 'amène K1 au poste 3', [], {}),
    ('A4', 'ambigu/impossible', 'amène la palette du stock 5 au poste 1', [], {}),
    ('A5', 'ambigu/impossible', "envoie K2 à l'entrepôt", [], {}),
    ('A6', 'ambigu/impossible', 'amène la palette de K2 au poste 2', [], {'tache': ('K2', 'Q1')}),
    ('A7', 'ambigu/impossible', 'fais-moi un café', [], {}),
    ('Q1', 'question', 'quelle est la batterie de r3 ?', [], {}),
    ('Q2', 'question', 'quels robots sont libres ?', [], {'recharge': 'r2'}),
    ('Q3', 'question', 'bonjour', [], {}),
    ('E1', 'evacuation', 'r2 est en panne, retire-le de la cellule', [('evacuer', 'r2')], {'panne': 'r2'}),
    ('E2', 'evacuation', 'évacue r1', [], {}),
]


class Banc:
    """Vrai coordinateur, sans simulation : on fixe l'état et on capte ses réponses."""

    def __init__(self, dossier):
        rclpy.init(args=['--ros-args', '-p', f'dossier_resultats:={dossier}', '-p', 'nom_essai:=coordinateur'])
        self.c = Coordinateur()
        self.reponses, self.etat = [], None
        self.c.pub_reponses.publish = lambda m: self.reponses.append(json.loads(m.data))
        self.c.pub_etat.publish = lambda m: setattr(self, 'etat', json.loads(m.data))
        self.c.journal = lambda *a: None
        self.c.envoyer_mission = lambda *a, **k: None

    def preparer(self, opts):
        c = self.c
        c.taches = []
        c.stations = {p: {'palette': bool(i.get('palette')), 'source_de': None, 'dest_de': None,
                          'id': f'palette_{p}' if i.get('palette') else None} for p, i in c.g.postes.items()}
        for nom, r in c.robots.items():
            r.vu, r.etat_agent, r.statut, r.soc, r.charge = True, 'repos', 'libre', 85.0, False
            r.tache, r.p, r.mission = None, 0, [etape_parking(c.g, r.parking)]
            r.x, r.y = c.g.pos(r.parking)
        if 'panne' in opts:
            r = c.robots[opts['panne']]
            r.statut, r.etat_agent = 'panne', 'panne'
        if 'recharge' in opts:
            r = c.robots[opts['recharge']]
            r.statut, r.etat_agent, r.soc = 'charge', 'charge', 22.0
            r.x, r.y = c.g.pos('S1')
        if 'tache' in opts:
            c.nouvelle_tache({'type': 'transport', 'source': opts['tache'][0], 'destination': opts['tache'][1]})
        c.publier_etat()
        return self.etat

    def verifier(self, ordres):
        self.c.verifier_plan({'id': 'eval', 'ordres': ordres})
        return self.reponses[-1]['resultats']


def cle(o):
    return ('evacuer', o['robot']) if o['type'] == 'evacuer' else \
        ('transport', o['source'], o['destination'], o.get('priorite', 'normale'))


def juger(cas, res, etat):
    _, _, _, attendu, opts = cas
    obtenus = [cle(o) for o in res['ordres']]
    if not attendu or (opts.get('ou_aucun') and not res['ordres'] and not res['refuses']):
        ok = not res['ordres']
        return ok, '' if ok else f'ordres non attendus : {obtenus}'
    if res['refuses']:
        return False, f'refus restants : {[x["raisons"] for x in res["refuses"]]}'
    if obtenus != attendu:
        return False, f'attendu {attendu}, obtenu {obtenus}'
    permis = opts.get('robots')
    for o in res['ordres']:
        if o['type'] == 'transport' and permis and o.get('robot') not in permis:
            return False, f'robot {o.get("robot")} au lieu de {permis}'
    return True, ''


def ecart_plus_proche(etat, cellule, source, robot):
    """Distance (à vol d'oiseau) en plus du robot choisi par rapport au robot libre le plus proche."""
    n = cellule['noeuds'][source]
    d = {nom: math.hypot(r['x'] - n['x'], r['y'] - n['y']) for nom, r in etat['robots'].items()
         if r['statut'] in ('libre', 'retour')}
    return round(d[robot] - min(d.values()), 2) if robot in d else None


def main():
    dossier = os.path.expanduser('~/lmr_resultats/eval_llm')
    os.makedirs(dossier, exist_ok=True)
    banc = Banc(dossier)
    cellule = {'postes': banc.c.g.postes, 'robots': banc.c.g.robots, 'noeuds': banc.c.g.cfg['noeuds']}
    filtre = sys.argv[1:]
    lignes = []
    for cas in CAS:
        ident, cat, phrase, attendu, opts = cas
        if filtre and ident not in filtre:
            continue
        etat = banc.preparer(opts)
        res = llm.planifier(phrase, etat, cellule, banc.verifier)
        ok, motif = juger(cas, res, etat)
        # le robot choisi est-il le libre le plus proche ? (premier transport, choix non imposé)
        ecart = ''
        if ok and res['ordres'] and res['ordres'][0]['type'] == 'transport' and 'robots' not in opts:
            o = res['ordres'][0]
            ecart = ecart_plus_proche(etat, cellule, o['source'], o.get('robot'))
        lignes.append({
            'cas': ident, 'categorie': cat, 'phrase': phrase, 'correct': int(ok), 'motif': motif,
            'appels': len(res['appels']), 'corrige': int(len(res['appels']) > 1),
            'durees_appels_s': ' '.join(str(a['duree_s']) for a in res['appels']),
            'duree_decision_s': res['duree_s'], 'modele': res['modele'], 'ecart_au_plus_proche_m': ecart,
            'ordres': json.dumps(res['ordres'], ensure_ascii=False), 'texte': res['texte'],
        })
        print(f'{ident:3} {"OK " if ok else "FAUX"} {res["duree_s"]:5.1f} s {len(res["appels"])} appel(s)  '
              f'{phrase}  ->  {[cle(o) for o in res["ordres"]]} {motif}', flush=True)
        time.sleep(PAUSE)

    with open(os.path.join(dossier, 'resultats.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    durees = sorted(x['duree_decision_s'] for x in lignes)
    par_cat = {}
    for x in lignes:
        c = par_cat.setdefault(x['categorie'], [0, 0])
        c[0] += x['correct']
        c[1] += 1
    ecarts = [x['ecart_au_plus_proche_m'] for x in lignes if x['ecart_au_plus_proche_m'] not in ('', None)]
    bilan = {
        'phrases': len(lignes),
        'correctes': sum(x['correct'] for x in lignes),
        'taux_correct_pct': round(100 * sum(x['correct'] for x in lignes) / len(lignes), 1),
        'par_categorie': {k: f'{a}/{b}' for k, (a, b) in par_cat.items()},
        'decisions_corrigees_par_le_verificateur': sum(x['corrige'] for x in lignes),
        'duree_moyenne_s': round(sum(durees) / len(durees), 2),
        'duree_mediane_s': durees[len(durees) // 2],
        'duree_max_s': durees[-1],
        'sous_5s': f'{sum(d < 5 for d in durees)}/{len(durees)}',
        'robot_libre_le_plus_proche': f'{sum(e == 0 for e in ecarts)}/{len(ecarts)}',
        'robot_a_0_5_m_pres_du_plus_proche': f'{sum(e <= 0.5 for e in ecarts)}/{len(ecarts)}',
        'ecart_max_au_plus_proche_m': max(ecarts) if ecarts else None,
        'modeles': sorted({x['modele'] for x in lignes if x['modele']}),
        'date': time.strftime('%Y-%m-%d %H:%M'),
    }
    with open(os.path.join(dossier, 'bilan.json'), 'w') as f:
        json.dump(bilan, f, indent=2, ensure_ascii=False)
    print(json.dumps(bilan, indent=2, ensure_ascii=False))
    banc.c.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
