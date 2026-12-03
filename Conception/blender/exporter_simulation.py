# Export du Q3-600 Blender vers le modèle Gazebo de la simulation (simulation/src/lmr_coordination/models/amr_q3).
# Un maillage .obj (+ .mtl) par lien du model.sdf, exprimé dans le repère de ce lien.
# Seuls les <visual> du SDF utilisent ces fichiers ; collisions, masses, liaisons et plugins restent ceux du SDF.
# À lancer sur q3600_complet.blend (après q3600_pieces.py) :
#   blender -b q3600_complet.blend --python exporter_simulation.py
import bpy, math, os
from mathutils import Matrix

DOSSIER = "/home/amineee/Projects/Projet_semestriel_5/simulation/src/lmr_coordination/models/amr_q3/meshes"
os.makedirs(DOSSIER, exist_ok=True)

def T(x, y, z, yaw=0.0):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw, 4, 'Z')

# poses des liens dans le repère du modèle (= base_footprint, au sol) : mêmes valeurs que model.sdf
REPERES = {
    "base_link": T(0, 0, 0.09),
    "left_wheel": T(0, 0.26, 0.10), "right_wheel": T(0, -0.26, 0.10),
    "lift_tray": T(0, 0, 0.216),
    "lidar_front": T(0.446, 0.298, 0.170, math.pi / 4),
    "lidar_rear": T(-0.446, -0.298, 0.170, -3 * math.pi / 4),
}

def lien(n):
    if n.startswith("P04_"):
        return "left_wheel" if n.endswith("gauche") else "right_wheel"
    if n.startswith(("P03_", "P09_", "P11_")):
        return "lift_tray"
    if n.startswith("P14_scanner_avant_gauche_") and not n.endswith("equerre"):
        return "lidar_front"
    if n.startswith("P14_scanner_arriere_droit_") and not n.endswith("equerre"):
        return "lidar_rear"
    return "base_link"

bpy.context.scene.frame_set(1)                 # plateau en bas
sources = [o for c in ("P01_cadre", "Q3600_pieces") for o in bpy.data.collections[c].all_objects
           if o.type in ('MESH', 'FONT') and o.visible_get()]
groupes = {}
for o in sources:
    groupes.setdefault(lien(o.name), []).append(o)

dg = bpy.context.evaluated_depsgraph_get()
tmp = bpy.data.collections.new("_export_simulation")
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
        chemin = os.path.join(DOSSIER, nom + ".obj")
        bpy.ops.wm.obj_export(filepath=chemin, export_selected_objects=True, apply_modifiers=True,
                              export_triangulated_mesh=True, export_materials=True, export_normals=True,
                              export_uv=False, forward_axis='Y', up_axis='Z', path_mode='STRIP')
        nt = sum(len(c.data.polygons) for c in copies)
        rapport.append(f"{nom:12s} {len(copies):3d} pièces  {nt:6d} faces  {os.path.getsize(chemin) / 1024:7.0f} ko")
        for c in copies:
            m = c.data
            bpy.data.objects.remove(c, do_unlink=True)
            bpy.data.meshes.remove(m)
finally:
    bpy.data.collections.remove(tmp)
print("\n".join(rapport))
