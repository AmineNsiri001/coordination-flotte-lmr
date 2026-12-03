# Export des pièces Blender du Q3-600 en maillages Collada (.dae), un fichier par lien URDF,
# chaque maillage exprimé dans le repère de son lien (mêmes origines que q3600.urdf.xacro).
# À lancer après p01_cadre.py et q3600_pieces.py. Seuls les <visual> du xacro utilisent ces fichiers ;
# collisions, masses et liaisons restent celles du xacro.
import bpy, math, os
from mathutils import Matrix

DOSSIER = "/home/amineee/Projects/Projet_semestriel_5/simulation/src/q3600_description/meshes"
os.makedirs(DOSSIER, exist_ok=True)

def T(x, y, z, yaw=0.0):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw, 4, 'Z')

# Repères des liens (origines des <joint> du xacro, en m)
REPERES = {
    "base_link": T(0, 0, 0),
    "motoreducteur_gauche": T(0, 0.235, 0.100), "motoreducteur_droite": T(0, -0.235, 0.100),
    "roue_gauche": T(0, 0.260, 0.100), "roue_droite": T(0, -0.260, 0.100),
    "castor_avant_gauche": T(0.350, 0.260, 0), "castor_avant_droit": T(0.350, -0.260, 0),
    "castor_arriere_gauche": T(-0.350, 0.260, 0), "castor_arriere_droit": T(-0.350, -0.260, 0),
    "levage": T(0, 0, 0.250),
    "batterie": T(-0.310, 0, 0.090), "electronique": T(0.340, 0, 0.085),
    "lidar_avant": T(0.440, 0.290, 0.165, math.pi / 4),
    "lidar_arriere": T(-0.440, -0.290, 0.165, -3 * math.pi / 4),
}
CASTOR = {"avG": "avant_gauche", "avD": "avant_droit", "arG": "arriere_gauche", "arD": "arriere_droit"}

def lien(n):
    cote = "gauche" if n.endswith("gauche") else "droite"
    if n.startswith("P04_"):
        return "roue_" + cote
    if n.startswith(("P05_", "P06_chariot", "P06_flasque")):
        return "motoreducteur_" + cote
    if n.startswith("P07_castor_"):
        return "castor_" + CASTOR[n.split("_")[2]]
    if n.startswith(("P03_", "P09_", "P11_")):
        return "levage"
    if n.startswith(("P12_batterie", "P12_borne")):
        return "batterie"
    if n.startswith(("P13_boitier", "P13_connecteur")):
        return "electronique"
    if n.startswith("P14_scanner_avant_gauche_") and not n.endswith("equerre"):
        return "lidar_avant"
    if n.startswith("P14_scanner_arriere_droit_") and not n.endswith("equerre"):
        return "lidar_arriere"
    return "base_link"

bpy.context.scene.frame_set(1)                 # plateau en bas (levage_joint = 0)
sources = [o for c in ("P01_cadre", "Q3600_pieces") for o in bpy.data.collections[c].all_objects
           if o.type in ('MESH', 'FONT') and o.visible_get()]
groupes = {}
for o in sources:
    groupes.setdefault(lien(o.name), []).append(o)

dg = bpy.context.evaluated_depsgraph_get()
tmp = bpy.data.collections.new("_export_gazebo")
bpy.context.scene.collection.children.link(tmp)
rapport = []
try:
    for nom, objs in sorted(groupes.items()):
        inv = REPERES[nom].inverted()
        copies = []
        for o in objs:
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))   # modificateurs appliqués, texte -> maillage
            c = bpy.data.objects.new("_e_" + o.name, me)
            c.matrix_world = inv @ o.matrix_world
            tmp.objects.link(c)
            copies.append(c)
        for ob in bpy.context.view_layer.objects:
            ob.select_set(False)
        for c in copies:
            c.select_set(True)
        bpy.context.view_layer.objects.active = copies[0]
        chemin = os.path.join(DOSSIER, nom + ".dae")
        bpy.ops.wm.collada_export(filepath=chemin, selected=True, apply_modifiers=True, triangulate=True,
                                  use_texture_copies=False)
        nt = sum(len(c.data.polygons) for c in copies)
        rapport.append(f"{nom:24s} {len(copies):3d} pièces  {nt:6d} faces  {os.path.getsize(chemin) / 1024:7.0f} ko")
        for c in copies:
            m = c.data
            bpy.data.objects.remove(c, do_unlink=True)
            bpy.data.meshes.remove(m)
finally:
    bpy.data.collections.remove(tmp)
print("\n".join(rapport))
