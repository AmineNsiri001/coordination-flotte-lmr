"""Tests du coordinateur LLM (sans appel réseau) et du contrôle des ordres par le coordinateur.

Les tests du coordinateur créent le nœud ROS : ROS 2 doit être sourcé.
"""
import json
import os

import pytest
import yaml

from lmr_coordination import llm

CELLULE = os.path.join(os.path.dirname(__file__), '..', 'config', 'cellule.yaml')


@pytest.fixture(scope='module')
def cellule():
    with open(CELLULE) as f:
        c = yaml.safe_load(f)
    return {'postes': c['postes'], 'robots': c['robots'], 'noeuds': c['noeuds']}


# ---------------------------------------------------------------- contrôle de forme
def test_vers_ordre_transport_avec_robot(cellule):
    o, pb = llm.vers_ordre({'action': 'transport', 'source': 'k2', 'destination': 'Q1',
                            'priorite': 'urgente', 'robot': 'R3'}, cellule)
    assert pb is None and o == {'type': 'transport', 'source': 'K2', 'destination': 'Q1',
                                'priorite': 'urgente', 'robot': 'r3'}


def test_vers_ordre_refuse_poste_ou_robot_invente(cellule):
    assert llm.vers_ordre({'action': 'transport', 'source': 'K9', 'destination': 'Q1'}, cellule)[0] is None
    assert llm.vers_ordre({'action': 'transport', 'source': 'K1', 'destination': 'K1'}, cellule)[0] is None
    assert llm.vers_ordre({'action': 'transport', 'source': 'K1', 'destination': 'P1', 'robot': 'r7'},
                          cellule)[0] is None
    assert llm.vers_ordre({'action': 'evacuer', 'robot': ''}, cellule)[0] is None


def test_consigne_donne_les_distances(cellule):
    etat = {'postes': {'K1': True}, 'taches': [],
            'robots': {'r1': {'statut': 'libre', 'etat': 'repos', 'soc': 80, 'charge': False, 'tache': None,
                              'x': -3.0, 'y': 12.0}}}
    texte = llm.consigne(etat, cellule)
    assert 'K1=2' in texte and 'batterie 80 %' in texte


# ---------------------------------------------------------------- boucle de correction
def faux_llm(reponses, appels):
    def appel(contenus, systeme):
        appels.append(contenus)
        return reponses[len(appels) - 1], 'faux', 0.01
    return appel


def plan(*ordres, texte='plan'):
    return {'texte': texte, 'ordres': [dict(action='transport', source=s, destination=d, priorite='normale',
                                            robot=r) for s, d, r in ordres]}


def test_plan_accepte_sans_correction(monkeypatch, cellule):
    appels = []
    monkeypatch.setattr(llm, 'appel', faux_llm([plan(('K1', 'P1', 'r1'), ('K2', 'P2', 'r2'))], appels))
    res = llm.planifier('deux transports', None, cellule, lambda ordres: [{'ok': True, 'raisons': []}] * len(ordres))
    assert len(appels) == 1 and res['verifie'] and len(res['ordres']) == 2 and not res['refuses']


def test_refus_du_verificateur_renvoye_au_llm_qui_corrige(monkeypatch, cellule):
    appels = []
    monkeypatch.setattr(llm, 'appel', faux_llm([plan(('K1', 'P1', 'r2')), plan(('K1', 'P1', 'r1'))], appels))

    def verifier(ordres):
        return [{'ok': o['robot'] != 'r2', 'raisons': [] if o['robot'] != 'r2' else ['r2 est panne']} for o in ordres]

    res = llm.planifier('K1 vers P1', None, cellule, verifier)
    assert len(appels) == 2
    assert 'r2 est panne' in appels[1][-1][1]           # la raison du refus est donnée au LLM
    assert res['ordres'] == [{'type': 'transport', 'source': 'K1', 'destination': 'P1',
                              'priorite': 'normale', 'robot': 'r1'}]
    assert not res['refuses'] and len(res['appels']) == 2


def test_au_plus_deux_corrections(monkeypatch, cellule):
    appels = []
    monkeypatch.setattr(llm, 'appel', faux_llm([plan(('K1', 'P1', 'r2'))] * 5, appels))
    res = llm.planifier('K1 vers P1', None, cellule, lambda o: [{'ok': False, 'raisons': ['non']}] * len(o))
    assert len(appels) == 1 + llm.MAX_CORRECTIONS
    assert not res['ordres'] and len(res['refuses']) == 1 and 'Non retenu' in res['texte']


def test_question_sans_ordre(monkeypatch, cellule):
    appels = []
    monkeypatch.setattr(llm, 'appel', faux_llm([{'texte': 'r3 est à 40 %', 'ordres': []}], appels))
    res = llm.planifier('batterie de r3 ?', None, cellule, lambda o: pytest.fail('rien à vérifier'))
    assert res['texte'] == 'r3 est à 40 %' and not res['ordres']


# ---------------------------------------------------------------- coordinateur
@pytest.fixture
def coord(tmp_path):
    rclpy = pytest.importorskip('rclpy')
    from lmr_coordination.coordinateur import Coordinateur
    rclpy.init(args=['--ros-args', '-p', f'dossier_resultats:={tmp_path}', '-p', 'nom_essai:=test',
                     '-p', f'cellule:={os.path.abspath(CELLULE)}'])
    c = Coordinateur()
    c.reponses = []
    c.pub_reponses.publish = lambda m: c.reponses.append(json.loads(m.data))
    for r in c.robots.values():
        r.vu, r.etat_agent, r.soc = True, 'repos', 90.0
    yield c
    c.destroy_node()
    rclpy.shutdown()


def test_plan_controle_a_blanc_sans_rien_creer(coord):
    coord.verifier_plan({'id': 'a', 'ordres': [
        {'type': 'transport', 'source': 'K1', 'destination': 'P1', 'robot': 'r1'},
        {'type': 'transport', 'source': 'P1', 'destination': 'Q1', 'robot': 'r2'},   # palette apportée par l'ordre 1
        {'type': 'transport', 'source': 'K1', 'destination': 'P2', 'robot': 'r3'},   # palette déjà demandée
    ]})
    res = coord.reponses[-1]['resultats']
    assert [x['ok'] for x in res] == [True, True, False]
    assert 'déjà demandée' in res[2]['raisons'][0]
    assert coord.taches == [] and coord.stations['K1']['source_de'] is None


def test_robot_en_panne_ou_en_recharge_refuse(coord):
    coord.robots['r2'].statut = 'panne'
    coord.robots['r3'].statut = 'charge'
    coord.verifier_plan({'id': 'b', 'ordres': [
        {'type': 'transport', 'source': 'K1', 'destination': 'P1', 'robot': 'r2'},
        {'type': 'transport', 'source': 'K2', 'destination': 'P2', 'robot': 'r3'}]})
    res = coord.reponses[-1]['resultats']
    assert not res[0]['ok'] and 'panne' in res[0]['raisons'][0]
    assert not res[1]['ok'] and 'recharge' in res[1]['raisons'][0]


def test_tache_attend_le_robot_choisi_puis_abandon_si_panne(coord):
    coord.robots['r1'].statut = 'occupe'                   # occupé : accepté, la tâche l'attend
    rep = coord.nouvelle_tache({'type': 'transport', 'source': 'K2', 'destination': 'P2', 'robot': 'r1'})
    tache = coord.taches[-1]
    assert rep['ok'] and tache.robot_demande == 'r1'
    coord.affecter()
    assert tache.etat == 'attente'                         # r2 et r3 sont libres mais pas choisis
    coord.robots['r1'].statut = 'panne'
    coord.affecter()
    assert tache.robot_demande is None and tache.etat == 'affectee'


def test_choix_abandonne_si_le_robot_part_en_recharge(coord):
    coord.robots['r1'].statut = 'occupe'
    coord.nouvelle_tache({'type': 'transport', 'source': 'K2', 'destination': 'P2', 'robot': 'r1'})
    tache = coord.taches[-1]
    coord.robots['r1'].statut = 'vers_borne'
    coord.affecter()
    assert tache.robot_demande is None and tache.etat == 'affectee' and tache.robot in ('r2', 'r3')


def test_plan_refuse_journalise_une_fois_par_raison(coord):
    lignes = []
    coord.journal = lambda type_, *a: lignes.append(type_)
    for r in coord.robots.values():
        r.soc = 26.0                                       # disponible mais trop juste pour K3 -> Q2
    coord.nouvelle_tache({'type': 'transport', 'source': 'K3', 'destination': 'Q2'})
    for _ in range(5):
        coord.affecter()
    assert lignes.count('plan_refuse') == len(coord.robots)   # une fois par robot, pas à chaque seconde
    coord.robots['r1'].soc = 27.0                          # autre pourcentage affiché, toujours trop juste -> journalisé
    coord.affecter()
    assert lignes.count('plan_refuse') == len(coord.robots) + 1


def test_robot_qui_ne_repond_plus_traite_comme_en_panne(coord):
    from lmr_coordination.coordinateur import DELAI_SILENCE
    coord.nouvelle_tache({'type': 'transport', 'source': 'K1', 'destination': 'P1', 'robot': 'r1'})
    tache = coord.taches[-1]
    assert tache.robot == 'r1' and tache.etat == 'affectee'
    for r in coord.robots.values():
        r.t_dernier_etat = coord.t()
    coord.robots['r1'].t_dernier_etat = coord.t() - DELAI_SILENCE - 1
    coord.surveiller_liaisons()
    r1 = coord.robots['r1']
    assert r1.muet and r1.statut == 'panne'
    assert tache.robot in ('r2', 'r3') and tache.etat == 'affectee'   # palette non levée : réaffectée
    coord.reprise(r1, {'etat': 'repos', 'charge': False})
    assert not r1.muet and r1.statut == 'retour' and r1.tache is None


def test_robot_charge_qui_repond_de_nouveau_reprend_sa_tache(coord):
    coord.nouvelle_tache({'type': 'transport', 'source': 'K1', 'destination': 'P1', 'robot': 'r1'})
    tache, r1 = coord.taches[-1], coord.robots['r1']
    tache.etat, r1.charge = 'en_cours', True                # palette déjà levée
    r1.t_dernier_etat = coord.t() - 60
    coord.surveiller_liaisons()
    assert tache.etat == 'bloquee'                          # palette sur un robot muet : intervention
    coord.reprise(r1, {'etat': 'deplacement', 'charge': True})
    assert tache.etat == 'en_cours' and r1.statut == 'occupe' and r1.tache is tache


# ---------------------------------------------------------------- coincement
def preparer_coincement(coord, charge=False):
    """r1 en route vers K1 (tâche T affectée), immobile ; les robots aux parkings, loin les uns des autres."""
    horloge = [1000.0]
    coord.t = lambda: horloge[0]
    for r, (x, y) in zip(coord.robots.values(), [(0.5, 15.0), (-1.5, 25.0), (-3.5, 35.0)]):
        r.x, r.y, r.v, r.vu = x, y, 0.0, True
    coord.nouvelle_tache({'type': 'transport', 'source': 'K1', 'destination': 'P1', 'robot': 'r1'})
    r1, tache = coord.robots['r1'], coord.taches[-1]
    r1.p, r1.etat_agent, r1.charge = 0, 'deplacement', charge
    if charge:
        tache.etat = 'en_cours'
    return horloge, r1, tache


def test_coince_aide_apres_15_s_puis_escalade(coord):
    from lmr_coordination.coordinateur import DUREE_AVANT_AIDE, FENETRE_PROGRES
    horloge, r1, tache = preparer_coincement(coord)
    coord.aider_coinces()                                   # début de l'immobilité
    horloge[0] += DUREE_AVANT_AIDE - 1
    coord.aider_coinces()
    assert r1.aides == 0
    horloge[0] += 2
    coord.aider_coinces()
    assert r1.aides == 1 and r1.mission[r1.p + 1]['type'] == 'degager' and r1.mission[r1.p + 1]['mode'] == 'libre'
    r1.p += 1                                               # dégagement fait, toujours immobile
    coord.aider_coinces()
    horloge[0] += DUREE_AVANT_AIDE + 1
    coord.aider_coinces()
    assert r1.aides == 2
    r1.p += 1
    coord.aider_coinces()
    horloge[0] += FENETRE_PROGRES
    coord.aider_coinces()
    assert r1.statut == 'coince' and r1.tache is None
    assert tache.robot in ('r2', 'r3') and tache.reaffectations == 1
    assert r1.mission[-1]['action'] == 'garer'              # il libère le passage
    assert coord.raisons_evacuation('r1') == [] and coord.raisons_robot('r1', 'K2', 'P2')


def test_coince_charge_tache_bloquee(coord):
    from lmr_coordination.coordinateur import DUREE_AVANT_AIDE, FENETRE_PROGRES
    horloge, r1, tache = preparer_coincement(coord, charge=True)
    for _ in range(2):
        coord.aider_coinces()
        horloge[0] += DUREE_AVANT_AIDE + 1
        coord.aider_coinces()
        r1.p += 1
    coord.aider_coinces()
    horloge[0] += FENETRE_PROGRES
    coord.aider_coinces()
    assert r1.statut == 'coince' and tache.etat == 'bloquee' and r1.tache is tache


def test_coince_s_il_tourne_sans_progresser(coord):
    from lmr_coordination.coordinateur import DUREE_SANS_PROGRES
    horloge, r1, _ = preparer_coincement(coord)
    for k in range(int(DUREE_SANS_PROGRES) + 2):           # il bouge (v > 0) mais reste autour du même point
        r1.v = 0.4
        r1.x = 0.5 + 0.3 * (k % 2)
        coord.aider_coinces()
        horloge[0] += 1
    assert r1.aides == 1


def test_oscillation_autour_de_l_obstacle_ne_remet_pas_les_aides_a_zero(coord):
    """Cas vu dans Gazebo : il s'approche un peu de la caisse, recule, revient... -> escalade."""
    horloge, r1, tache = preparer_coincement(coord)
    but = r1.mission[r1.p + 1]
    def tourner(secondes):
        for k in range(secondes):
            r1.v = 0.3
            r1.x, r1.y = but['x'] - 2.0 - 0.7 * (k % 10) / 10, but['y']   # 2,0 à 2,7 m du but
            coord.aider_coinces()
            horloge[0] += 1
    tourner(35)
    assert r1.aides == 1
    r1.p += 1                                               # dégagement fait
    tourner(35)
    assert r1.aides == 2
    r1.p += 1
    tourner(40)
    assert r1.statut == 'coince' and tache.robot in ('r2', 'r3')


def test_coincement_resolu_quand_il_atteint_le_but(coord):
    from lmr_coordination.coordinateur import DUREE_AVANT_AIDE
    horloge, r1, _ = preparer_coincement(coord)
    vus, journal = [], coord.journal
    coord.journal = lambda type_, *a: (vus.append(type_), journal(type_, *a))
    coord.aider_coinces()
    horloge[0] += DUREE_AVANT_AIDE + 1
    coord.aider_coinces()
    assert r1.aides == 1
    r1.p += 1                                               # dégagement fait
    b = r1.mission[r1.p + 1]
    r1.x, r1.y, r1.v = b['x'], b['y'], 0.3                  # il arrive à l'approche
    coord.aider_coinces()
    assert r1.aides == 0 and 'coincement_resolu' in vus


def test_rotation_sur_place_pres_du_but_n_est_pas_un_coincement(coord):
    """Cas vu dans Gazebo (nominal) : r3 tourne 30 s sur place à 0,8 m de l'approche de K1, puis repart."""
    from lmr_coordination.coordinateur import DUREE_SANS_PROGRES
    horloge, r1, _ = preparer_coincement(coord)
    but = r1.mission[r1.p + 1]
    r1.x, r1.y, r1.v = but['x'] - 0.8, but['y'], 0.0
    for k in range(int(DUREE_SANS_PROGRES) + 20):
        r1.yaw = 0.35 * k                                   # il tourne, sans avancer
        coord.aider_coinces()
        horloge[0] += 1
    assert r1.aides == 0
    r1.etat_agent = 'bloque'                                # Nav2 abandonne : l'aide est donnée
    horloge[0] += 1
    coord.aider_coinces()
    assert r1.aides == 1


def test_oscillation_pres_du_but_en_tournant_reste_un_coincement(coord):
    """Cas vu dans Gazebo (caisse sur l'approche de K1) : r3 tourne ET se déplace de 1 à 2 m, à moins
    de 2 m du but : ce n'est pas un alignement, l'aide doit venir."""
    horloge, r1, _ = preparer_coincement(coord)
    but = r1.mission[r1.p + 1]
    for k in range(35):
        r1.v, r1.yaw = 0.4, 0.5 * k
        r1.x, r1.y = but['x'] - 1.0 - 0.8 * (k % 6) / 5, but['y'] + 0.6 * (k % 4) / 3
        coord.aider_coinces()
        horloge[0] += 1
    assert r1.aides == 1


def test_pas_d_aide_si_un_robot_est_proche(coord):
    from lmr_coordination.coordinateur import DUREE_AVANT_AIDE
    horloge, r1, _ = preparer_coincement(coord)
    coord.robots['r2'].x, coord.robots['r2'].y = r1.x + 1.0, r1.y   # cas des deux robots : autre règle
    coord.aider_coinces()
    horloge[0] += DUREE_AVANT_AIDE + 1
    coord.aider_coinces()
    assert r1.aides == 0


def test_evacuation_reservee_aux_robots_en_panne(coord):
    assert not coord.evacuer('r1')['ok']
    assert coord.robots['r1'].statut == 'libre'
    coord.robots['r2'].statut = 'panne'
    assert coord.raisons_evacuation('r2') == []


def test_ordre_avec_id_recoit_une_reponse(coord):
    from std_msgs.msg import String
    coord.cb_ordre(String(data=json.dumps({'type': 'transport', 'source': 'K9', 'destination': 'P1', 'id': 'x'})))
    assert coord.reponses[-1]['id'] == 'x' and not coord.reponses[-1]['ok']
