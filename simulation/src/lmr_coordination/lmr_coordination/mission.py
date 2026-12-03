"""Construction des missions (version Nav2) et estimation de leur durée et de leur énergie.

Une mission est une liste d'étapes {type, x, y, yaw, action} (repère de la carte) :
  - type   : 'aller' (déplacement confié à Nav2), 'accoster' (entrée en marche avant
             sous le support d'un poste) ou 'sortir' (retour en marche arrière au point
             d'approche) ;
  - action : None, 'lever', 'poser', 'garer' (parking d'attente) ou 'charger' (borne),
             exécutée à l'arrivée ;
  - poste  : nom du poste ou du parking concerné (journal, mesures).
L'étape 0 est le point de départ du robot.

Chaque poste a un point d'approche à 2 m du centre du support, dans l'axe d'entrée
donné par son « antenne » dans config/cellule.yaml (nœud de voie -> poste).
"""
import math

DUREE_ACTION = {None: 0.0, 'lever': 4.0, 'poser': 4.0, 'garer': 0.0, 'charger': 0.0}
FACTEUR_DETOUR = 1.3        # longueur d'un trajet Nav2 / distance à vol d'oiseau (estimation)
DUREE_ACCOSTAGE = 18.0      # s : alignement sur les murets + 2 m à 0,2 m/s
DUREE_SORTIE = 12.0         # s : 2 m en marche arrière
DUREE_ROTATIONS = 8.0       # s par déplacement Nav2 (rotations sur place au départ et à l'arrivée)
DISTANCE_APPROCHE = 2.0     # m entre le point d'approche et le centre du support


def etape(typ, x, y, yaw, action=None, poste=None):
    return {'type': typ, 'x': float(x), 'y': float(y), 'yaw': float(yaw), 'action': action, 'poste': poste}


def approche(g, poste):
    """Point d'approche d'un poste ou d'un parking et cap d'entrée."""
    (xa, ya), (xp, yp) = g.pos(g.acces[poste]), g.pos(poste)
    cap = math.atan2(yp - ya, xp - xa)
    d = min(DISTANCE_APPROCHE, math.hypot(xp - xa, yp - ya))
    return xp - d * math.cos(cap), yp - d * math.sin(cap), cap


def etapes_poste(g, poste, action):
    xa, ya, cap = approche(g, poste)
    xp, yp = g.pos(poste)
    return [etape('aller', xa, ya, cap, poste=poste),
            etape('accoster', xp, yp, cap, action, poste),
            etape('sortir', xa, ya, cap, poste=poste)]


def etape_parking(g, parking, action='garer'):
    """Arrêt sur un parking d'attente ('garer') ou sur une borne de charge ('charger')."""
    xa, ya, cap = approche(g, parking)
    xp, yp = g.pos(parking)
    return etape('aller', xp, yp, cap, action, parking)


def etape_borne(g, borne):
    return etape_parking(g, borne, 'charger')


def mission_transport(g, depart, source, destination, parking):
    """Départ -> source (lever) -> destination (poser) -> parking (garer)."""
    return [depart] + etapes_poste(g, source, 'lever') + etapes_poste(g, destination, 'poser') + \
        [etape_parking(g, parking)]


def mission_retour(g, depart, parking):
    return [depart, etape_parking(g, parking)]


def estimer(g, etapes, debut, x0, y0, charge0=False):
    """Durées d'arrivée prévues à chaque étape (s, depuis maintenant) et énergie (%), depuis la pose (x0, y0).

    Estimation grossière : sans carte des trajets ni prévision des autres robots
    (Nav2 choisit le chemin et contourne les obstacles en temps réel).
    """
    from .verificateur import CONSO_LEVAGE, CONSO_PAR_METRE_CHARGE, CONSO_PAR_METRE_VIDE
    t, e = 0.0, 0.0
    charge = charge0
    x, y = x0, y0
    arrivees = {debut: 0.0}
    for i in range(debut + 1, len(etapes)):
        s = etapes[i]
        d = math.hypot(s['x'] - x, s['y'] - y)
        if s['type'] == 'aller':
            d *= FACTEUR_DETOUR
            t += d / (g.v_charge if charge else g.v_vide) + DUREE_ROTATIONS
        else:
            t += DUREE_ACCOSTAGE if s['type'] == 'accoster' else DUREE_SORTIE
        e += d * (CONSO_PAR_METRE_CHARGE if charge else CONSO_PAR_METRE_VIDE)
        arrivees[i] = t
        t += DUREE_ACTION[s['action']]
        if s['action'] == 'lever':
            charge = True
            e += CONSO_LEVAGE
        elif s['action'] == 'poser':
            charge = False
            e += CONSO_LEVAGE
        x, y = s['x'], s['y']
    return arrivees, e
