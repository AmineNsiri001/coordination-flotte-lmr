#!/usr/bin/env python3
"""Génère worlds/cellule.sdf à partir de config/cellule.yaml.

Le monde reprend l'entrepôt de Jasser (from_jasser/warehouse_world) : sols, bâtiment,
étagères et piéton. On y ajoute les postes (supports + palettes de 600 kg) et le
marquage au sol du graphe de voies. Les robots ne sont pas dans le monde : le
fichier de lancement les fait apparaître sur leurs parkings.

Usage : python3 scripts/generer_monde.py
"""
import math
import os

import yaml

ICI = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(ICI)
SOL = 0.10  # hauteur du sol du bâtiment


def charger():
    with open(os.path.join(PKG, 'config', 'cellule.yaml')) as f:
        return yaml.safe_load(f)


def bande(nom, x1, y1, x2, y2, largeur, couleur, z=SOL + 0.001):
    """Bande peinte au sol (visuel seul, sans collision)."""
    lg = math.hypot(x2 - x1, y2 - y1)
    yaw = math.atan2(y2 - y1, x2 - x1)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    r, g, b = couleur
    return f'''
    <model name="{nom}">
      <static>true</static>
      <pose>{cx:.3f} {cy:.3f} {z:.4f} 0 0 {yaw:.4f}</pose>
      <link name="link">
        <visual name="v">
          <cast_shadows>false</cast_shadows>
          <geometry><box><size>{lg:.3f} {largeur} 0.002</size></box></geometry>
          <material><ambient>{r} {g} {b} 1</ambient><diffuse>{r} {g} {b} 1</diffuse></material>
        </visual>
      </link>
    </model>'''


def disque(nom, x, y, rayon, couleur):
    r, g, b = couleur
    return f'''
    <model name="{nom}">
      <static>true</static>
      <pose>{x} {y} {SOL + 0.002:.4f} 0 0 0</pose>
      <link name="link">
        <visual name="v">
          <cast_shadows>false</cast_shadows>
          <geometry><cylinder><radius>{rayon}</radius><length>0.002</length></cylinder></geometry>
          <material><ambient>{r} {g} {b} 1</ambient><diffuse>{r} {g} {b} 1</diffuse></material>
        </visual>
      </link>
    </model>'''


def fleche(nom, x1, y1, x2, y2):
    """Chevron au milieu d'une voie pour montrer le sens unique."""
    yaw = math.atan2(y2 - y1, x2 - x1)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    out = ''
    for i, s in enumerate((1, -1)):
        a = yaw + s * math.radians(145)
        ex, ey = cx + 0.25 * math.cos(a), cy + 0.25 * math.sin(a)
        out += bande(f'{nom}_{i}', cx, cy, ex, ey, 0.06, (0.95, 0.95, 0.95), z=SOL + 0.0015)
    return out


def generer():
    c = charger()
    n = c['noeuds']
    morceaux = []

    # marquage des axes d'entrée des postes (orange) ; plus de voies imposées avec Nav2
    for a, b in c['antennes']:
        morceaux.append(bande(f'antenne_{a}_{b}', n[a]['x'], n[a]['y'], n[b]['x'], n[b]['y'], 0.08, (0.95, 0.45, 0.05)))
    for nom, p in n.items():
        if p['type'] == 'voie':
            continue
        coul = {'voie': (0.2, 0.2, 0.2), 'poste': (0.1, 0.35, 0.8), 'parking': (0.1, 0.6, 0.2),
                'borne': (0.9, 0.1, 0.1)}[p['type']]
        morceaux.append(disque(f'noeud_{nom}', p['x'], p['y'], 0.18, coul))

    # supports et palettes : l'axe du support suit la direction d'entrée du robot
    acces = {poste: voie for voie, poste in c['antennes']}
    for poste, info in c['postes'].items():
        v = n[acces[poste]]
        p = n[poste]
        yaw = math.atan2(p['y'] - v['y'], p['x'] - v['x'])
        morceaux.append(f'''
    <include>
      <uri>model://support_palette</uri>
      <name>support_{poste}</name>
      <pose>{p['x']} {p['y']} 0 0 0 {yaw:.4f}</pose>
    </include>''')
        if info.get('palette'):
            morceaux.append(f'''
    <include>
      <uri>model://palette_600kg</uri>
      <name>palette_{poste}</name>
      <pose>{p['x']} {p['y']} 0.38 0 0 {yaw:.4f}</pose>
    </include>''')

    gabarit = open(os.path.join(ICI, 'cellule_gabarit.sdf')).read()
    sdf = gabarit.replace('<!--CELLULE-->', ''.join(morceaux))
    sortie = os.path.join(PKG, 'worlds', 'cellule.sdf')
    with open(sortie, 'w') as f:
        f.write(sdf)
    print('écrit :', sortie)


if __name__ == '__main__':
    generer()
