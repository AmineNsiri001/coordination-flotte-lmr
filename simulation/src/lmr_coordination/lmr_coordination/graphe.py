"""Graphe de voies de la cellule : nœuds, voies à sens unique, antennes des postes.

Le graphe est lu dans config/cellule.yaml. Il sert à :
  - calculer le trajet le plus rapide d'un robot (Dijkstra sur l'état nœud + cap,
    pour compter le temps des rotations sur place) ;
  - savoir quels nœuds sont « en conflit » : deux robots ne peuvent pas tenir en
    même temps deux nœuds plus proches que la distance de sécurité.
"""
import heapq
import math

import yaml


def angle_norm(a):
    return math.atan2(math.sin(a), math.cos(a))


class Graphe:
    def __init__(self, chemin_yaml):
        with open(chemin_yaml) as f:
            c = yaml.safe_load(f)
        self.cfg = c
        p = c['cellule']
        self.d_secu = p['distance_securite']
        self.v_vide = p['vitesse_vide']
        self.v_charge = p['vitesse_charge']
        self.w_rot = p['vitesse_rotation']
        self.levage = p['hauteur_levage']

        self.noeuds = {k: (v['x'], v['y']) for k, v in c['noeuds'].items()}
        self.type = {k: v['type'] for k, v in c['noeuds'].items()}
        self.postes = c['postes']
        self.robots = c['robots']

        # arcs : u -> [(v, mode)] ; mode 'avant' ou 'arriere'
        self.arcs = {k: [] for k in self.noeuds}
        for a, b in c.get('voies', []):
            self.arcs[a].append((b, 'avant'))
        # antenne : entrée en marche avant, sortie en marche arrière
        self.acces = {}  # poste/parking -> nœud de voie
        for voie, poste in c['antennes']:
            self.arcs[voie].append((poste, 'avant'))
            self.arcs[poste].append((voie, 'arriere'))
            self.acces[poste] = voie

        # conflits : nœuds trop proches pour être tenus par deux robots différents
        self.conflits = {}
        for a, pa in self.noeuds.items():
            self.conflits[a] = {b for b, pb in self.noeuds.items()
                                if math.dist(pa, pb) < self.d_secu}

    # ------------------------------------------------------------------ géométrie
    def pos(self, n):
        return self.noeuds[n]

    def dist(self, a, b):
        return math.dist(self.noeuds[a], self.noeuds[b])

    def cap_arc(self, a, b, mode):
        """Cap du robot pendant le parcours a -> b (en marche arrière il regarde à l'opposé)."""
        (xa, ya), (xb, yb) = self.noeuds[a], self.noeuds[b]
        c = math.atan2(yb - ya, xb - xa)
        return c if mode == 'avant' else angle_norm(c + math.pi)

    def noeud_proche(self, x, y, types=('voie', 'poste', 'parking')):
        return min((n for n in self.noeuds if self.type[n] in types),
                   key=lambda n: math.dist((x, y), self.noeuds[n]))

    # ------------------------------------------------------------------ trajets
    def duree_arc(self, a, b, charge):
        v = self.v_charge if charge else self.v_vide
        return self.dist(a, b) / v + v / 0.5   # croisière + pertes d'accélération (0,5 m/s²)

    def trajet(self, depart, arrivee, cap0, charge=False, interdits=()):
        """Trajet le plus rapide de depart à arrivee.

        Retourne (liste de (nœud, mode), durée estimée en s), ou (None, inf).
        Les postes et parkings ne sont traversables qu'en départ ou en arrivée.
        """
        if depart == arrivee:
            return [(depart, 'avant')], 0.0
        file = [(0.0, 0, depart, round(cap0, 2), None)]
        vus = {}
        compteur = 1
        meilleur = {}
        while file:
            t, _, n, cap, parent = heapq.heappop(file)
            cle = (n, cap)
            if cle in vus:
                continue
            vus[cle] = parent
            if n == arrivee:
                # reconstitution
                chemin = []
                k = cle
                while k is not None:
                    prec = vus[k]
                    chemin.append((k[0], prec[2] if prec else 'avant'))
                    k = (prec[0], prec[1]) if prec else None
                chemin.reverse()
                return chemin, t
            for (m, mode) in self.arcs[n]:
                if m in interdits:
                    continue
                if m != arrivee and self.type[m] != 'voie':
                    continue
                cap_m = self.cap_arc(n, m, mode)
                rot = abs(angle_norm(cap_m - cap)) / self.w_rot
                tm = t + rot + self.duree_arc(n, m, charge)
                cm = (m, round(cap_m, 2))
                if cm in vus or tm >= meilleur.get(cm, math.inf):
                    continue
                meilleur[cm] = tm
                heapq.heappush(file, (tm, compteur, m, round(cap_m, 2), (n, cap, mode)))
                compteur += 1
        return None, math.inf

    def longueur(self, chemin):
        return sum(self.dist(a[0], b[0]) for a, b in zip(chemin, chemin[1:]))
