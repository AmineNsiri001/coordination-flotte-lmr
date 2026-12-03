# Rendus de présentation du Q3-600 (4 vues) pour l'encadrant.
# À lancer après p01_cadre.py et q3600_pieces.py. Les objets temporaires (caméra, sol, lumières) sont supprimés à la fin.
import bpy, math, os
from mathutils import Vector

DOSSIER = "/home/amineee/Projects/Projet_semestriel_5/Conception/blender/presentation"
os.makedirs(DOSSIER, exist_ok=True)
CIBLE = Vector((0, 0, 0.12))
VUES = {                                # nom : (azimut °, élévation °, distance m)
    "1_vue_avant_3-4": (35, 22, 2.3),
    "2_vue_arriere_3-4": (215, 22, 2.3),
    "3_vue_profil": (90, 6, 2.2),
    "4_vue_dessus": (-50, 50, 3.0),
    "5_detail_scanner_avant_gauche": (55, 12, 1.1, (0.40, 0.27, 0.16)),   # (cible optionnelle)
}

sc = bpy.context.scene
sc.frame_set(1)                          # plateau en bas
moteurs = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
sc.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in moteurs else 'BLENDER_EEVEE'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1200, 100
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
vt_avant = (sc.view_settings.view_transform, sc.view_settings.look, sc.view_settings.exposure)
sc.view_settings.view_transform = 'Standard'   # couleurs fidèles (orange coque / noir socle)
sc.view_settings.look = 'None'
sc.view_settings.exposure = 0.0
try:
    sc.eevee.taa_render_samples = 64
    sc.eevee.use_shadows = True
except AttributeError:
    pass

# fantômes de roue masqués pendant le rendu
fantome = bpy.data.collections.get("P01_fantome_roue")
etat_fantome = fantome.hide_render if fantome else None
if fantome:
    fantome.hide_render = True

tmp = bpy.data.collections.new("_rendu_presentation")
sc.collection.children.link(tmp)
monde_avant = sc.world
monde = bpy.data.worlds.new("_monde_presentation")
monde.use_nodes = True
fond = monde.node_tree.nodes["Background"]
fond.inputs[0].default_value = (0.82, 0.85, 0.88, 1)
fond.inputs[1].default_value = 0.35
sc.world = monde

# sol gris clair
me = bpy.data.meshes.new("_sol")
me.from_pydata([(-6, -6, 0), (6, -6, 0), (6, 6, 0), (-6, 6, 0)], [], [(0, 1, 2, 3)])
sol = bpy.data.objects.new("_sol", me)
mat = bpy.data.materials.new("_sol_mat"); mat.use_nodes = True
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.45, 0.46, 0.48, 1)
mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
me.materials.append(mat)
tmp.objects.link(sol)

def lumiere(nom, typ, energie, pos, taille=1.0):
    ld = bpy.data.lights.new(nom, typ); ld.energy = energie
    if typ == 'AREA':
        ld.size = taille
    ob = bpy.data.objects.new(nom, ld); ob.location = pos
    ob.rotation_euler = (CIBLE - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    tmp.objects.link(ob)
lumiere("_cle", 'AREA', 180, (2.0, 1.5, 2.5), 2.0)
lumiere("_remplissage", 'AREA', 60, (-2.0, -1.8, 1.8), 2.5)
lumiere("_contre", 'AREA', 90, (-1.0, 2.5, 2.0), 2.0)
lumiere("_soleil", 'SUN', 1.2, (0, 0, 5))

cam_d = bpy.data.cameras.new("_cam"); cam_d.lens = 50
cam = bpy.data.objects.new("_cam", cam_d); tmp.objects.link(cam)
cam_avant = sc.camera
sc.camera = cam
try:
    for nom, (az, el, d, *c) in VUES.items():
        cible = Vector(c[0]) if c else CIBLE
        a, e = math.radians(az), math.radians(el)
        cam.location = cible + d * Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
        cam.rotation_euler = (cible - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(DOSSIER, f"q3600_{nom}.png")
        bpy.ops.render.render(write_still=True)
        print("rendu", sc.render.filepath)
finally:
    sc.camera = cam_avant
    sc.view_settings.view_transform, sc.view_settings.look, sc.view_settings.exposure = vt_avant
    sc.world = monde_avant
    if fantome:
        fantome.hide_render = etat_fantome
    for ob in list(tmp.objects):
        d = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if isinstance(d, bpy.types.Mesh): bpy.data.meshes.remove(d)
        elif isinstance(d, bpy.types.Light): bpy.data.lights.remove(d)
        elif isinstance(d, bpy.types.Camera): bpy.data.cameras.remove(d)
    bpy.data.collections.remove(tmp)
    bpy.data.materials.remove(mat)
    bpy.data.worlds.remove(monde)
