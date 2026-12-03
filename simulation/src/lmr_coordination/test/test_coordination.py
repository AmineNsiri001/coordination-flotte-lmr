"""Tests unitaires de la logique de coordination, version Nav2 (sans Gazebo).

    cd simulation/src/lmr_coordination && python3 -m pytest -q test/
Les tests de la règle de priorité importent le coordinateur : ROS 2 doit être sourcé.
"""
import math
import os

import pytest

from lmr_coordination.graphe import Graphe
from lmr_coordination.mission import (DISTANCE_APPROCHE, approche, estimer, etape_borne, etape_parking,
                                      mission_retour, mission_transport)
from lmr_coordination.verificateur import RESERVE_BATTERIE, verifier

CELLULE = os.path.join(os.path.dirname(__file__), '..', 'config', 'cellule.yaml')


@pytest.fixture(scope='module')
def g():
    return Graphe(CELLULE)


class FauxRobot:
    def __init__(self, nom='r1', soc=90.0, statut='libre', charge=False, x=0.5, y=15.0, yaw=0.0, v=0.0):
        self.nom, self.soc, self.statut, self.charge = nom, soc, statut, charge
        self.x, self.y, self.yaw, self.v = x, y, yaw, v
        self.tache = None
        self.t_affectation = math.inf


class FausseTache:
    def __init__(self, s, d, priorite='normale'):
        self.source, self.destination, self.priorite = s, d, priorite

    def urgente(self):
        return self.priorite == 'urgente'


def stations(g, **palettes):
    st = {p: {'palette': bool(i.get('palette'))} for p, i in g.postes.items()}
    for p, v in palettes.items():
        st[p]['palette'] = v
    return st


def depart(g, parking='C1'):
    return etape_parking(g, parking)


# ---------------------------------------------------------------- cellule
def test_chaque_poste_parking_et_borne_a_un_axe_d_entree(g):
    for n, typ in g.type.items():
        if typ in ('poste', 'parking', 'borne'):
            assert n in g.acces, n


def test_deux_bornes_pour_trois_robots(g):
    bornes = [n for n, t in g.type.items() if t == 'borne']
    assert len(bornes) == 2 and len(g.robots) == 3
    # deux robots en charge côte à côte restent au-delà de la distance de sécurité
    assert g.dist(*bornes) > g.d_secu


def test_seuils_de_recharge(g):
    c = g.cfg['cellule']
    assert c['seuil_recharge'] == 25 and c['seuil_reprise'] == 90
    assert RESERVE_BATTERIE < c['seuil_recharge'] < c['seuil_reprise']


def test_point_d_approche_a_2_m_dans_l_axe(g):
    for p in g.postes:
        xa, ya, cap = approche(g, p)
        xp, yp = g.pos(p)
        assert math.hypot(xp - xa, yp - ya) == pytest.approx(DISTANCE_APPROCHE)
        # le cap d'entrée pointe du point d'approche vers le centre du support
        assert math.atan2(yp - ya, xp - xa) == pytest.approx(cap)


# ---------------------------------------------------------------- missions
def test_mission_transport_complete(g):
    e = mission_transport(g, depart(g), 'K1', 'P1', 'C1')
    assert [x['type'] for x in e[1:]] == ['aller', 'accoster', 'sortir'] * 2 + ['aller']
    assert [x['action'] for x in e if x['action']] == ['garer', 'lever', 'poser', 'garer']
    assert [x['poste'] for x in e if x['action'] == 'lever'] == ['K1']
    assert [x['poste'] for x in e if x['action'] == 'poser'] == ['P1']
    assert e[-1]['poste'] == 'C1'


def test_seule_la_borne_recharge(g):
    assert etape_parking(g, 'C2')['action'] == 'garer'
    assert etape_borne(g, 'S1')['action'] == 'charger'
    assert mission_retour(g, depart(g), 'C3')[-1]['action'] == 'garer'


def test_estimation_croissante_et_energie_positive(g):
    e = mission_transport(g, depart(g, 'C2'), 'K2', 'Q1', 'C2')
    arrivees, energie = estimer(g, e, 0, *g.pos('C2'))
    temps = [arrivees[i] for i in sorted(arrivees)]
    assert temps == sorted(temps) and temps[0] == 0.0
    assert energie > 0
    # un trajet chargé coûte plus cher que le même trajet à vide
    _, e_vide = estimer(g, [depart(g)] + [etape_parking(g, 'C3')], 0, *g.pos('Q1'))
    _, e_plein = estimer(g, [depart(g)] + [etape_parking(g, 'C3')], 0, *g.pos('Q1'), charge0=True)
    assert e_plein > e_vide


# ---------------------------------------------------------------- vérificateur
def test_verificateur_accepte_un_plan_valide(g):
    e = mission_transport(g, depart(g), 'K1', 'P1', 'C1')
    res = verifier(g, FauxRobot(), e, 0, stations(g), FausseTache('K1', 'P1'))
    assert res['ok'], res['raisons']
    assert 0 < res['eta_prise'] < res['eta_fin']


def test_verificateur_refuse_source_vide_et_destination_occupee(g):
    e = mission_transport(g, depart(g), 'P1', 'K2', 'C1')
    res = verifier(g, FauxRobot(), e, 0, stations(g), FausseTache('P1', 'K2'))
    assert not res['ok']
    assert any('pas de palette' in r for r in res['raisons'])
    assert any('occupé' in r for r in res['raisons'])


def test_verificateur_refuse_robot_en_panne(g):
    e = mission_transport(g, depart(g), 'K1', 'P1', 'C1')
    res = verifier(g, FauxRobot(statut='panne'), e, 0, stations(g), FausseTache('K1', 'P1'))
    assert not res['ok']


def test_verificateur_refuse_batterie_insuffisante(g):
    e = mission_transport(g, depart(g), 'P3', 'Q1', 'C1')
    _, besoin = estimer(g, e, 0, *g.pos('C1'))
    res = verifier(g, FauxRobot(soc=RESERVE_BATTERIE + besoin - 1), e, 0, stations(g), FausseTache('P3', 'Q1'))
    assert not res['ok'] and any('batterie' in r for r in res['raisons'])
    res = verifier(g, FauxRobot(soc=RESERVE_BATTERIE + besoin + 1), e, 0, stations(g), FausseTache('P3', 'Q1'))
    assert res['ok']


# ---------------------------------------------------------------- règle de priorité
@pytest.fixture(scope='module')
def coord():
    pytest.importorskip('rclpy')
    from lmr_coordination.coordinateur import Coordinateur
    return Coordinateur


def test_a_vide_cede_a_charge(coord):
    vide, plein = FauxRobot('r1'), FauxRobot('r2', charge=True)
    assert sorted((vide, plein), key=coord.priorite)[0] is plein


def test_normale_cede_a_urgente(coord):
    a, b = FauxRobot('r1'), FauxRobot('r2')
    a.tache, a.t_affectation = FausseTache('K1', 'P1'), 10.0
    b.tache, b.t_affectation = FausseTache('K2', 'P2', 'urgente'), 50.0
    assert sorted((a, b), key=coord.priorite)[0] is b


def test_a_egalite_le_premier_affecte_passe(coord):
    a, b = FauxRobot('r2'), FauxRobot('r1')
    a.tache, a.t_affectation = FausseTache('K1', 'P1'), 10.0
    b.tache, b.t_affectation = FausseTache('K2', 'P2'), 20.0
    assert sorted((a, b), key=coord.priorite)[0] is a


def test_robots_qui_s_eloignent_ne_cedent_pas(coord):
    a = FauxRobot('r1', x=0.0, y=0.0, yaw=0.0, v=0.5)        # roule vers l'est
    b = FauxRobot('r2', x=1.5, y=0.0, yaw=0.0, v=0.5)        # devant lui, même sens
    assert coord.vers(a, b) and not coord.vers(b, a)
    b.yaw = math.pi                                           # face à face
    assert coord.vers(b, a)
    a.x, a.yaw = 3.0, 0.0                                     # a est passé à l'est de b et s'éloigne
    b.yaw = math.pi / 2                                       # b part vers le nord
    assert not coord.vers(a, b) and not coord.vers(b, a)
