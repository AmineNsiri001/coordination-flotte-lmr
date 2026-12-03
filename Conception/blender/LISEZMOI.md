# Modèle Blender du LMR (Q3-600 simplifié) — version 3 (27/11/2026)

Version courante : `q3600_complet.blend`, construite par `p01_cadre.py` puis `q3600_pieces.py`.

## Ce qui change en v3 (par rapport à la v2 du 15/11, sauvegardée dans `versions/v2_reel_2026-11-15/`)
- **2 scanners laser de sécurité 270°** (CDC EX-10) **encastrés dans les coins opposés** (avant gauche,
  arrière droit), centre à (±446, ±298) mm, corps Ø44 tangent aux faces de la coque : entièrement
  dans l'enveloppe 950 × 650. Plan de balayage à 170 mm. Couverture combinée 360° (SLAM laser).
- **Fente de balayage** de 160 à 185 mm sur tout le tour (la coque orange s'arrête à 160 mm),
  avec un bandeau noir mat en retrait (P02e), placé derrière le trajet des rayons rasants.
- Les anciens capteurs avant / arrière derrière les fenêtres deviennent des **caméras 3D d'obstacles** (P14b).
- Ombre résiduelle : ~4° par scanner, rayons rasant le flanc arrêtés par l'enjoliveur de roue motrice.

## Scripts
- `q3600_pieces.py` : pièces P02 à P19 (relançable) + contrôles (masses, interférences, balayage des castors).
  Les interférences « P02b_coque / P12_berceau », « P02b_coque / P13_pattes » et « P02e / P13_pattes »
  sont des faux positifs du booléen (maillages faits de boîtes qui se chevauchent), déjà présents en v2.
- `rendu_presentation.py` : 5 vues dans `presentation/` (dont le détail du scanner avant gauche).
- `exporter_simulation.py` : **maillages du modèle Gazebo de la simulation**
  (`simulation/src/lmr_coordination/models/amr_q3/meshes`, un .obj par lien du model.sdf).
  Les poses des lidars du model.sdf et de `fusion_scans.py` sont les mêmes que dans ce script.
- `exporter_gazebo.py` : ancien export vers le paquet `q3600_description` (non utilisé par la simulation).

Commandes :
    blender -b q3600_complet.blend --python q3600_pieces.py --python-expr "import bpy; bpy.ops.wm.save_mainfile()"
    blender -b q3600_complet.blend --python exporter_simulation.py
    blender -b q3600_complet.blend --python rendu_presentation.py
