"""Figures et tableaux pour le rapport, à partir d'un dossier d'essai (~/lmr_resultats/<essai>).

Usage :
    ros2 run lmr_coordination analyse ~/lmr_resultats/nominal_proche_coord_lat0.0
    ros2 run lmr_coordination analyse --plan                 # plan de la cellule seul
    ros2 run lmr_coordination analyse --comparer DOSSIER1 DOSSIER2 ...  --sortie DOSSIER

Figures écrites dans <essai>/figures/ : trajectoires, gantt, batterie, distance.
"""
import argparse
import csv
import json
import math
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

from .graphe import Graphe  # noqa: E402

try:
    from ament_index_python.packages import get_package_share_directory
    CELLULE = os.path.join(get_package_share_directory('lmr_coordination'), 'config', 'cellule.yaml')
except Exception:  # noqa: BLE001
    CELLULE = os.path.join(os.path.dirname(__file__), '..', 'config', 'cellule.yaml')

# couleurs (palette catégorielle validée : ordre fixe, une couleur = une identité)
ROBOT = {'r1': '#2a78d6', 'r2': '#eb6834', 'r3': '#1baf7a'}
ETATS = [  # (clé, libellé, couleur)
    ('deplacement', 'Déplacement', '#2a78d6'),
    ('manutention', 'Levage / pose', '#eda100'),
    ('accostage', 'Accostage / sortie du poste', '#8a6bbf'),
    ('attente', 'Cession, dégagement, attente', '#eb6834'),
    ('arret_securite', 'Arrêt sécurité (lidar)', '#1baf7a'),
    ('panne', 'Panne', '#d03b3b'),
    ('charge', 'En charge (borne)', '#8fbf5a'),
    ('parking', 'Au parking', '#d9d8d3'),
]
ENCRE = '#0b0b0b'
ENCRE2 = '#52514e'
GRILLE = '#e4e3df'

plt.rcParams.update({
    'font.size': 10, 'axes.edgecolor': ENCRE2, 'axes.labelcolor': ENCRE, 'xtick.color': ENCRE2,
    'ytick.color': ENCRE2, 'axes.spines.top': False, 'axes.spines.right': False,
    'axes.grid': True, 'grid.color': GRILLE, 'grid.linewidth': 0.6, 'figure.dpi': 150,
    'savefig.bbox': 'tight', 'legend.frameon': False,
})


def classe_etat(etat, statut):
    if etat in ('lever', 'poser'):
        return 'manutention'
    if etat in ('bloque',):
        return 'arret_securite'
    if etat in ('accostage', 'sortie'):
        return 'accostage'
    if etat in ('cede', 'degagement'):
        return 'attente'
    if etat == 'charge':
        return 'charge'
    if etat == 'repos':
        return 'parking'
    return etat if etat in {k for k, _, _ in ETATS} else 'parking'


# ---------------------------------------------------------------------- plan
def dessiner_cellule(ax, g, etiquettes=True, alpha=1.0):
    """Bâtiment, étagères, piliers, voies, postes (géométrie du monde Gazebo)."""
    ax.add_patch(Rectangle((-15, -25), 30, 50, fill=False, ec=ENCRE2, lw=1.2))
    ax.plot([-7.5, 7.5], [-25, -25], color='white', lw=2.5)          # porte sud
    ax.add_patch(Rectangle((-7.5, -32), 20.5, 7, fc='#efeeea', ec='none', zorder=0))
    for x in (-10, 5, 10):                                           # étagères : murs de 18 m
        ax.add_patch(Rectangle((x - 1.55, -17), 2.1, 34, fc='#c9b8a6', ec='none', alpha=0.8))
    for x in (-7.4, 7.4):
        for y in (0, 7.6, -7.6, 15, -15):
            ax.add_patch(Rectangle((x - 0.2, y - 0.2), 0.4, 0.4, fc=ENCRE2, ec='none'))
    n = g.noeuds
    for a, b in g.cfg['antennes']:
        (xa, ya), (xb, yb) = n[a], n[b]
        ax.plot([xa, xb], [ya, yb], color='#b8860b', lw=1.0, ls=(0, (3, 2)), alpha=alpha)
    acces = {p: v for v, p in g.cfg['antennes']}
    for p, info in g.postes.items():
        (x, y), (xv, yv) = n[p], n[acces[p]]
        yaw = math.atan2(y - yv, x - xv)
        for s in (-0.6, 0.6):
            cx, cy = x - s * math.sin(yaw), y + s * math.cos(yaw)
            w, h = (1.2, 0.15) if abs(math.cos(yaw)) > 0.5 else (0.15, 1.2)
            ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc='#a8a7a2', ec='none'))
    for k, (x, y) in n.items():
        t = g.type[k]
        if t == 'voie':
            continue
        elif t == 'poste':
            ax.plot(x, y, 's', ms=7, color='#3d3c39', zorder=3)
        elif t == 'borne':
            ax.plot(x, y, '^', ms=8, color='#d03b3b', zorder=3)
        else:
            ax.plot(x, y, 'D', ms=6, color='#3d3c39', zorder=3)
        if etiquettes:
            dx = 0.35
            ax.text(x + dx, y + 0.3, k, fontsize=7, color=ENCRE, zorder=4)
    ax.set_aspect('equal')
    ax.set_xlim(-12.5, 6)
    ax.set_ylim(-32.5, 17.5)
    ax.set_xlabel('x (m)')
    ax.set_ylabel('y (m)')


def plan(sortie):
    g = Graphe(CELLULE)
    fig, ax = plt.subplots(figsize=(6, 11))
    dessiner_cellule(ax, g)
    ax.legend(handles=[
        Patch(fc='#c9b8a6', label='Étagères (obstacle)'),
        plt.Line2D([], [], color='#b8860b', lw=1.0, ls='--', label='Axe d\'entrée (2 m, avant ; sortie arrière)'),
        plt.Line2D([], [], color='#3d3c39', marker='s', ls='', label='Poste K = stock, P = production, Q = quai'),
        plt.Line2D([], [], color='#3d3c39', marker='D', ls='', label='Parking d\'attente C'),
        plt.Line2D([], [], color='#d03b3b', marker='^', ls='', label='Borne de charge S'),
    ], loc='upper center', bbox_to_anchor=(0.5, -0.06), fontsize=8, ncol=1)
    ax.set_title('Cellule de production : postes, parkings et bornes', color=ENCRE, loc='left')
    fig.savefig(os.path.join(sortie, 'plan_cellule.png'))
    plt.close(fig)


# ---------------------------------------------------------------------- essai
def lire(dossier):
    pos = {}
    with open(os.path.join(dossier, 'positions.csv')) as f:
        for r in csv.DictReader(f):
            pos.setdefault(r['robot'], []).append(r)
    evts = list(csv.DictReader(open(os.path.join(dossier, 'evenements.csv'))))
    taches = []
    p = os.path.join(dossier, 'taches.csv')
    if os.path.exists(p):
        taches = list(csv.DictReader(open(p)))
    resume = json.load(open(os.path.join(dossier, 'resume.json'))) if os.path.exists(
        os.path.join(dossier, 'resume.json')) else {}
    return pos, evts, taches, resume


def t0_essai(evts):
    for e in evts:
        if e['type'] == 'tache_creee':
            return float(e['t'])
    return float(evts[0]['t'])


def trajectoires(pos, evts, sortie):
    g = Graphe(CELLULE)
    fig, ax = plt.subplots(figsize=(6, 11))
    dessiner_cellule(ax, g, etiquettes=True, alpha=0.35)
    for r, lignes in sorted(pos.items()):
        xs = [float(l['x']) for l in lignes]
        ys = [float(l['y']) for l in lignes]
        ch = [l['charge'] == '1' for l in lignes]
        ax.plot(xs, ys, color=ROBOT[r], lw=1.0, alpha=0.9, label=r, zorder=5)
        # parties chargées en trait épais
        seg_x, seg_y = [], []
        for x, y, c in zip(xs, ys, ch):
            if c:
                seg_x.append(x)
                seg_y.append(y)
            elif seg_x:
                ax.plot(seg_x, seg_y, color=ROBOT[r], lw=3, alpha=0.9, zorder=6, solid_capstyle='round')
                seg_x, seg_y = [], []
        if seg_x:
            ax.plot(seg_x, seg_y, color=ROBOT[r], lw=3, alpha=0.9, zorder=6)
        ax.plot(xs[0], ys[0], 'o', ms=8, mfc='white', mec=ROBOT[r], mew=2, zorder=7)
    for e in evts:
        if e['type'] == 'panne':
            r = e['robot']
            x, y = (float(v) for v in e['details'].split('(')[1].rstrip(')').split(','))
            ax.plot(x, y, 'X', ms=12, color='#d03b3b', mec='white', zorder=8)
            ax.annotate(f'panne {r}', (x, y), xytext=(8, -12), textcoords='offset points', fontsize=8, color=ENCRE)
    h, lab = ax.get_legend_handles_labels()
    h += [plt.Line2D([], [], color=ENCRE2, lw=3, label='trajet chargé (palette)'),
          plt.Line2D([], [], color=ENCRE2, lw=1, label='trajet à vide'),
          plt.Line2D([], [], marker='o', ls='', mfc='white', mec=ENCRE2, label='position de départ')]
    ax.legend(handles=h, loc='upper center', bbox_to_anchor=(0.5, -0.06), ncol=3, fontsize=8)
    ax.set_title('Trajectoires des robots', color=ENCRE, loc='left')
    fig.savefig(os.path.join(sortie, 'trajectoires.png'))
    plt.close(fig)


def gantt(pos, evts, taches, sortie):
    t0 = t0_essai(evts)
    robots = sorted(pos)
    fig, ax = plt.subplots(figsize=(10, 0.9 * len(robots) + 1.6))
    couleurs = {k: c for k, _, c in ETATS}
    t_max = 0
    for i, r in enumerate(robots):
        lignes = pos[r]
        debut, cl_prec = None, None
        for k, l in enumerate(lignes):
            t = float(l['t']) - t0
            cl = 'panne' if l['statut'] == 'panne' else classe_etat(l['etat'], l['statut'])
            if cl != cl_prec:
                if cl_prec is not None and t > debut:
                    ax.barh(i, t - debut, left=debut, height=0.6, color=couleurs[cl_prec], ec='white', lw=0.5)
                debut, cl_prec = t, cl
            t_max = max(t_max, t)
        if cl_prec is not None:
            ax.barh(i, t_max - debut, left=debut, height=0.6, color=couleurs[cl_prec], ec='white', lw=0.5)
    # étiquettes des tâches au-dessus des barres (prise -> pose)
    for tc in taches:
        if not tc['robot'] or not tc['t_prise']:
            continue
        i = robots.index(tc['robot'])
        tp = float(tc['t_prise']) - t0
        td = float(tc['t_depose']) - t0 if tc['t_depose'] else t_max
        ax.annotate('', xy=(td, i + 0.42), xytext=(tp, i + 0.42),
                    arrowprops=dict(arrowstyle='|-|', color=ENCRE2, lw=0.8, mutation_scale=3))
        ax.text((tp + td) / 2, i + 0.47, f"{tc['id']} {tc['source']}→{tc['destination']}"
                + (' urgente' if tc['priorite'] == 'urgente' else ''),
                ha='center', va='bottom', fontsize=7, color=ENCRE)
    ax.set_yticks(range(len(robots)), robots)
    ax.set_ylim(-0.5, len(robots) - 0.15)
    ax.set_xlim(0, t_max)
    ax.invert_yaxis()
    ax.set_xlabel('temps depuis le premier ordre (s)')
    ax.grid(axis='y', visible=False)
    ax.legend(handles=[Patch(color=c, label=l) for _, l, c in ETATS], loc='upper center',
              bbox_to_anchor=(0.5, -0.25), ncol=4, fontsize=8)
    ax.set_title('Activité des robots (diagramme de Gantt)', color=ENCRE, loc='left')
    fig.savefig(os.path.join(sortie, 'gantt.png'))
    plt.close(fig)


def batterie(pos, evts, sortie):
    t0 = t0_essai(evts)
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for r, lignes in sorted(pos.items()):
        t = [float(l['t']) - t0 for l in lignes]
        s = [float(l['soc']) for l in lignes]
        ax.plot(t, s, color=ROBOT[r], lw=2, label=r)
        ax.text(t[-1] + 3, s[-1], r, color=ENCRE, fontsize=8, va='center')
    g = Graphe(CELLULE).cfg['cellule']
    for seuil, texte in ((g.get('seuil_recharge', 25), 'seuil de recharge'), (g.get('seuil_reprise', 90), 'fin de charge')):
        ax.axhline(seuil, color=ENCRE2, lw=0.8, ls='--')
        ax.text(0, seuil + 1, f'{texte} ({seuil} %)', fontsize=7, color=ENCRE2)
    ax.set_ylabel('batterie (%)')
    ax.set_xlabel('temps depuis le premier ordre (s)')
    ax.set_ylim(0, 100)
    ax.legend(loc='lower left', ncol=3, fontsize=8)
    ax.set_title('État de charge des batteries', color=ENCRE, loc='left')
    fig.savefig(os.path.join(sortie, 'batterie.png'))
    plt.close(fig)


def distances(pos, evts, sortie):
    """Distance minimale entre deux robots au cours du temps (centres)."""
    t0 = t0_essai(evts)
    par_t = {}
    for r, lignes in pos.items():
        for l in lignes:
            par_t.setdefault(l['t'], {})[r] = (float(l['x']), float(l['y']))
    ts, ds = [], []
    for t in sorted(par_t, key=float):
        p = list(par_t[t].values())
        if len(p) < 2:
            continue
        d = min(math.dist(p[i], p[j]) for i in range(len(p)) for j in range(i + 1, len(p)))
        ts.append(float(t) - t0)
        ds.append(d)
    fig, ax = plt.subplots(figsize=(8, 3.0))
    ax.plot(ts, ds, color='#2a78d6', lw=2)
    # 1,8 m : distance de sécurité (règle de priorité) ; 1,075 m : demi-palette (0,6 m) + demi-robot (0,475 m),
    # contact possible dès qu'un des deux robots porte une palette et qu'ils sont alignés
    ax.axhline(1.8, color='#555555', lw=0.9, ls=':')
    ax.text(ts[0] if ts else 0, 1.9, 'distance de sécurité (1,8 m)', fontsize=7, color=ENCRE2)
    ax.axhline(1.075, color='#d03b3b', lw=0.9, ls='--')
    ax.text(ts[0] if ts else 0, 0.75, 'contact possible avec un robot chargé (< 1,08 m)', fontsize=7, color='#d03b3b')
    ax.set_ylabel('distance mini (m)')
    ax.set_xlabel('temps depuis le premier ordre (s)')
    ax.set_ylim(0, max(ds + [5]) * 1.05 if ds else 5)
    ax.set_title('Distance minimale entre deux robots', color=ENCRE, loc='left')
    fig.savefig(os.path.join(sortie, 'distance_min.png'))
    plt.close(fig)


def captures(dossier, sortie, pas=12):
    """Copie une image sur `pas` (caméras à 0,2 Hz : 12 images = 60 s) avec un nom lisible."""
    import re
    import shutil
    racine = os.path.join(dossier, 'images')
    if not os.path.isdir(racine):
        return
    dest = os.path.join(sortie, 'captures')
    os.makedirs(dest, exist_ok=True)
    for vue in sorted(os.listdir(racine)):
        fichiers = []
        for f in os.listdir(os.path.join(racine, vue)):
            m = re.search(r'_(\d+)\.png$', f)
            if m:
                fichiers.append((int(m.group(1)), f))
        for i, f in sorted(fichiers):
            if i % pas == 0:
                shutil.copy(os.path.join(racine, vue, f), os.path.join(dest, f'{vue}_t{i * 5:04d}s.png'))


def analyser(dossier):
    sortie = os.path.join(dossier, 'figures')
    os.makedirs(sortie, exist_ok=True)
    pos, evts, taches, resume = lire(dossier)
    trajectoires(pos, evts, sortie)
    gantt(pos, evts, taches, sortie)
    batterie(pos, evts, sortie)
    distances(pos, evts, sortie)
    captures(dossier, sortie)
    print('figures :', sortie)
    print(json.dumps(resume, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------------- comparaison
INDICATEURS = [
    ('taches_terminees', 'Tâches terminées'),
    ('makespan_s', 'Durée totale (s)'),
    ('duree_moyenne_tache_s', 'Durée moyenne d\'une tâche (s)'),
    ('attente_affectation_moy_s', 'Attente avant affectation (s)'),
    ('cessions_de_passage', 'Cessions de passage'),
    ('degagements', 'Dégagements'),
    ('arrets_securite_lidar', 'Arrêts sécurité lidar'),
    ('distance_min_entre_robots_m', 'Distance mini entre robots (m)'),
    ('erreur_accostage_moy_cm', 'Erreur d\'accostage moyenne (cm)'),
    ('erreur_accostage_max_cm', 'Erreur d\'accostage maximale (cm)'),
]


def comparer(dossiers, sortie):
    os.makedirs(sortie, exist_ok=True)
    lignes = []
    for d in dossiers:
        r = json.load(open(os.path.join(d, 'resume.json')))
        r['essai'] = os.path.basename(os.path.normpath(d))
        lignes.append(r)
    # tableau LaTeX
    with open(os.path.join(sortie, 'comparaison.tex'), 'w') as f:
        f.write('\\begin{tabular}{l' + 'c' * len(lignes) + '}\n\\toprule\n')
        f.write('Indicateur & ' + ' & '.join(l['essai'].replace('_', '\\_') for l in lignes) + ' \\\\\n\\midrule\n')
        for k, lab in INDICATEURS:
            f.write(lab + ' & ' + ' & '.join(str(l.get(k, '--')) for l in lignes) + ' \\\\\n')
        f.write('\\bottomrule\n\\end{tabular}\n')
    with open(os.path.join(sortie, 'comparaison.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['indicateur'] + [l['essai'] for l in lignes])
        for k, lab in INDICATEURS:
            w.writerow([lab] + [l.get(k, '') for l in lignes])
    print(open(os.path.join(sortie, 'comparaison.csv')).read())
    figure_comparaison(lignes, sortie)


def figure_comparaison(lignes, sortie):
    """Petits multiples : un graphique par indicateur (jamais deux échelles sur un même axe)."""
    nominal = [l for l in lignes if l['essai'].startswith(('E1', 'E2', 'E3', 'E4'))]
    if not nominal:
        return
    noms = {'E1_nominal': 'plus proche', 'E1_nominal_rep2': 'plus proche (2)',
            'E1_nominal_rep3': 'plus proche (3)', 'E2_nominal_fifo': 'FIFO',
            'E3_sans_coord': 'sans coordination', 'E3_sans_coord_rep2': 'sans coordination (2)',
            'E3_sans_coord_rep3': 'sans coordination (3)', 'E4_latence0.5s': 'latence 0,5 s',
            'E4_latence2s': 'latence 2 s', 'E4_latence2s_correctif': 'latence 2 s, accostage corrigé',
            'E14_nominal_correctif': 'plus proche, accostage corrigé'}
    etiquettes = [noms.get(l['essai'], l['essai']) for l in nominal]
    mesures = [('makespan_s', 'Durée totale des 5 tâches (s)', None),
               ('distance_min_entre_robots_m', 'Distance mini entre robots (m)', 1.8),
               ('arrets_securite_lidar', 'Arrêts d\'urgence lidar', None)]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
    y = list(range(len(nominal)))
    for ax, (k, titre, seuil) in zip(axes, mesures):
        vals = [l.get(k) or 0 for l in nominal]
        couleurs = ['#eb6834' if 'sans_coord' in l['essai'] else '#2a78d6' for l in nominal]
        ax.barh(y, vals, color=couleurs, height=0.6, ec='white', lw=2)
        for yi, v in zip(y, vals):
            ax.text(v, yi, f' {v:g}', va='center', fontsize=8, color=ENCRE)
        if seuil:
            ax.axvline(seuil, color=ENCRE2, lw=0.9, ls='--')
            ax.text(seuil, len(nominal) - 0.6, 'distance de sécurité ', fontsize=7, color=ENCRE2,
                    rotation=90, ha='right', va='bottom')
        ax.set_title(titre, fontsize=9, color=ENCRE, loc='left')
        ax.grid(axis='y', visible=False)
        ax.set_axisbelow(True)
        ax.set_xlim(0, max(vals + [1, seuil or 0]) * 1.25)
    axes[0].set_yticks(y, etiquettes)
    axes[0].set_ylim(len(nominal) - 0.5, -0.8)
    fig.legend(handles=[Patch(color='#2a78d6', label='avec coordination (règle de priorité)'),
                        Patch(color='#eb6834', label='sans coordination')],
               loc='lower center', ncol=2, bbox_to_anchor=(0.5, -0.08), fontsize=8)
    fig.suptitle('Scénario nominal : comparaison des variantes', x=0.01, ha='left', color=ENCRE)
    fig.savefig(os.path.join(sortie, 'comparaison_nominal.png'))
    plt.close(fig)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('dossier', nargs='?')
    p.add_argument('--plan', action='store_true')
    p.add_argument('--comparer', nargs='+')
    p.add_argument('--sortie', default=os.path.expanduser('~/lmr_resultats/figures'))
    a = p.parse_args()
    if a.plan:
        os.makedirs(a.sortie, exist_ok=True)
        plan(a.sortie)
        print('plan :', a.sortie)
    if a.comparer:
        comparer(a.comparer, a.sortie)
    if a.dossier:
        analyser(os.path.expanduser(a.dossier))


if __name__ == '__main__':
    main()
