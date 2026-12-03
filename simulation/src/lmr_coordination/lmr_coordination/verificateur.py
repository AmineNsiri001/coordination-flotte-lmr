"""Vérificateur de plan : contrôle une affectation (tâche -> robot) AVANT son exécution.

Contrôles (une raison de refus par contrôle qui échoue) :
  1. le robot existe, n'est ni en panne ni hors service ;
  2. le poste source a une palette, le poste destination est libre ;
  3. la batterie suffit pour la mission complète avec une réserve de 15 %.
Il donne aussi les durées prévues (prise, pose) qui servent à choisir le robot.

Avec Nav2, les trajets ne sont plus connus à l'avance (le planificateur les calcule
et les contourne en temps réel) : la prévision des conflits par horaires de passage
de l'ancienne version a été retirée. Les croisements sont réglés pendant l'exécution
par la règle de priorité du coordinateur.
"""
from .mission import estimer

RESERVE_BATTERIE = 15.0         # % minimum à l'arrivée au parking
CONSO_PAR_METRE_VIDE = 0.08     # % / m
CONSO_PAR_METRE_CHARGE = 0.16   # % / m
CONSO_LEVAGE = 0.3              # % par levée ou pose


def verifier(g, robot, etapes, debut, stations, tache=None):
    """Retourne un dict : ok, raisons, eta_prise, eta_fin, energie."""
    raisons = []
    if robot is None:
        return {'ok': False, 'raisons': ['robot inconnu']}
    if robot.statut in ('panne', 'hors_service'):
        raisons.append(f'{robot.nom} est {robot.statut}')
    if tache is not None:
        if not stations[tache.source]['palette']:
            raisons.append(f'pas de palette au poste {tache.source}')
        if stations[tache.destination]['palette']:
            raisons.append(f'le poste {tache.destination} est occupé')
    arrivees, energie = estimer(g, etapes, debut, robot.x, robot.y, robot.charge)
    if robot.soc - energie < RESERVE_BATTERIE:
        raisons.append(f'batterie insuffisante ({robot.soc:.0f} % pour {energie:.1f} % nécessaires)')
    i_prise = next((i for i in range(debut, len(etapes)) if etapes[i]['action'] == 'lever'), None)
    i_pose = next((i for i in range(debut, len(etapes)) if etapes[i]['action'] == 'poser'), None)
    return {
        'ok': not raisons,
        'raisons': raisons,
        'eta_prise': arrivees.get(i_prise, 0.0),
        'eta_fin': arrivees.get(i_pose, 0.0),
        'energie': energie,
    }
