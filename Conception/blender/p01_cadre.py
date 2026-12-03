# P01 — Cadre mécano-soudé du Q3-600 (LMR), généré dans Blender.
# Cotes : CDC-AMR-MEC-V3.0 + Conception/documents/etapes_conception_pieces.md (P01).
# Repère = base_link de l'URDF : origine au sol sous l'axe des motrices,
# X vers l'avant, Z vers le haut. Unités Blender = mètres (affichage en mm).
# Relançable : supprime puis recrée uniquement la collection "P01_cadre".
import bpy, bmesh, math
from mathutils import Vector

mm = 0.001
RHO = 7850.0                     # acier S235JR, kg/m3

# ---------- Paramètres (mm) ----------
L, Y_LONG = 934, 275             # longueur (934 : le cadre doit rentrer dans la coque 940 x 640), axe des longerons
LONG_W, LONG_H, EP = 30, 50, 3   # tube 50 x 30 x 3, 50 vertical
Z_BAS, Z_HAUT = 186, 236         # dessous / dessus du cadre
Y_INT = Y_LONG - LONG_W / 2      # face intérieure des longerons = 260
TRAV_C = 50                      # traverse centrale 50 x 50 x 3
TRAV_E = 40                      # traverses d'extrémité 40 x 40 x 3
X_TRAV_E = L / 2 - TRAV_E / 2    # 455
X_RENF = 170                     # renforts de levage 40 x 40 x 3
DEC_L, DEC_H = 260, 30           # découpe passage de roue
DEC_Y = 30                       # longueur coupée au bout de la traverse centrale (HYP)
PONT_EP, PONT_L, PONT_JAMBE = 10, 300, 20   # pont en U (HYP de forme)
X_CAST, Y_CAST = 350, 260
PLAT = (120, 100, 10)            # platine castor
H_CASTOR = 165
CALE_H = Z_BAS - PLAT[2] - H_CASTOR          # 11 mm
CALE = (100, 80)
FOUR_D, FOUR_EP, FOUR_H = 48, 4, 50          # fourreau de la vis
BAGUE_DE, BAGUE_DI, BAGUE_H = 32, 20, 60     # bagues des colonnes
COL_Y = 110
PLAT_MOT = (-25, 160, 100, 10)               # platine moteur de levage x0, x1, larg y, ép (HYP)
ROUE_R, ROUE_LG, COURSE_SUSP = 100, 50, 10

COLL = "P01_cadre"

# ---------- Nettoyage ----------
old = bpy.data.collections.get(COLL)
if old:
    for o in list(old.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(old.children_recursive):
        bpy.data.collections.remove(c)
    bpy.data.collections.remove(old)
for n in ("P01_fantome_roue",):
    if n in bpy.data.collections:
        for o in list(bpy.data.collections[n].objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(bpy.data.collections[n])

sc = bpy.context.scene
sc.unit_settings.system = 'METRIC'
sc.unit_settings.scale_length = 1.0
sc.unit_settings.length_unit = 'MILLIMETERS'

coll = bpy.data.collections.new(COLL)
sc.collection.children.link(coll)
racine = bpy.data.objects.new("P01_cadre", None)
racine.empty_display_type = 'ARROWS'
racine.empty_display_size = 0.15
coll.objects.link(racine)

def materiau(nom, rgba, metal=0.8, rough=0.4):
    m = bpy.data.materials.get(nom) or bpy.data.materials.new(nom)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    m.diffuse_color = rgba
    return m

M_TUBE = materiau("S235_peint", (0.20, 0.22, 0.25, 1))
M_TOLE = materiau("S235_tole", (0.45, 0.47, 0.50, 1))
M_FANT = materiau("fantome_roue", (1.0, 0.5, 0.0, 0.25), 0, 0.8)

# ---------- Constructeurs ----------
def objet(nom, bm, mat):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(nom)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(nom, me)
    o.data.materials.append(mat)
    coll.objects.link(o)
    o.parent = racine
    return o

def boite_bm(bm, x0, x1, y0, y1, z0, z1):
    v = [bm.verts.new(Vector((x, y, z)) * mm) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        bm.faces.new([v[i] for i in f])

def boite(nom, x0, x1, y0, y1, z0, z1, mat=M_TOLE):
    bm = bmesh.new(); boite_bm(bm, x0, x1, y0, y1, z0, z1)
    return objet(nom, bm, mat)

def tube_rect(nom, axe, a0, a1, c1, c2, l1, l2, ep, mat=M_TUBE):
    """Tube rectangulaire creux le long de 'x' ou 'y'.
    (c1, c2) = centre de la section (y,z) ou (x,z) ; l1 x l2 = section ; ep = paroi."""
    bm = bmesh.new()
    def pt(a, u, w):
        return Vector((a, u, w) if axe == 'x' else (u, a, w)) * mm
    def rect(a, d):
        h1, h2 = l1 / 2 - d, l2 / 2 - d
        return [bm.verts.new(pt(a, c1 + s1 * h1, c2 + s2 * h2))
                for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    o0, i0, o1, i1 = rect(a0, 0), rect(a0, ep), rect(a1, 0), rect(a1, ep)
    for k in range(4):
        n = (k + 1) % 4
        bm.faces.new((o0[k], o0[n], o1[n], o1[k]))       # paroi extérieure
        bm.faces.new((i0[k], i1[k], i1[n], i0[n]))       # paroi intérieure
        bm.faces.new((o0[k], i0[k], i0[n], o0[n]))       # extrémité a0
        bm.faces.new((o1[k], o1[n], i1[n], i1[k]))       # extrémité a1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return objet(nom, bm, mat)

def tube_rond(nom, x, y, z0, z1, de, di, mat=M_TOLE, seg=48):
    bm = bmesh.new()
    def cercle(r, z):
        return [bm.verts.new(Vector((x + r * math.cos(2 * math.pi * k / seg),
                                     y + r * math.sin(2 * math.pi * k / seg), z)) * mm) for k in range(seg)]
    ob, ib, oh, ih = cercle(de / 2, z0), cercle(di / 2, z0), cercle(de / 2, z1), cercle(di / 2, z1)
    for k in range(seg):
        n = (k + 1) % seg
        bm.faces.new((ob[k], ob[n], oh[n], oh[k]))
        bm.faces.new((ib[k], ih[k], ih[n], ib[n]))
        bm.faces.new((ob[k], ib[k], ib[n], ob[n]))
        bm.faces.new((oh[k], oh[n], ih[n], ih[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return objet(nom, bm, mat)

def outils(nom):
    bm = bmesh.new(); return bm

def cyl_bm(bm, x, y, z0, z1, d, axe='z', seg=24):
    r = d / 2
    if axe == 'z':
        res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r * mm, radius2=r * mm,
                                    depth=(z1 - z0) * mm)
        bmesh.ops.translate(bm, verts=res['verts'], vec=Vector((x, y, (z0 + z1) / 2)) * mm)

def percer(cible, construire):
    """Enlève à 'cible' le volume construit par construire(bm) (booléen EXACT)."""
    bm = bmesh.new(); construire(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("_outil"); bm.to_mesh(me); bm.free()
    out = bpy.data.objects.new("_outil", me)
    coll.objects.link(out)
    mod = cible.modifiers.new("decoupe", 'BOOLEAN')
    mod.operation = 'DIFFERENCE'; mod.solver = 'EXACT'; mod.object = out
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = cible.evaluated_get(dg)
    nouveau = bpy.data.meshes.new_from_object(ev)
    ancien = cible.data
    cible.modifiers.remove(mod)
    cible.data = nouveau
    bpy.data.meshes.remove(ancien)
    bpy.data.objects.remove(out, do_unlink=True)
    bpy.data.meshes.remove(me)
    cible.data.name = cible.name

# ---------- 1. Longerons 50 x 30 x 3 ----------
zc = (Z_BAS + Z_HAUT) / 2
longerons = {}
for s, cote in ((1, "gauche"), (-1, "droit")):
    longerons[s] = tube_rect(f"P01_longeron_{cote}", 'x', -L / 2, L / 2, s * Y_LONG, zc, LONG_W, LONG_H, EP)

# ---------- 2. Traverses (coupe droite contre les longerons) ----------
trav_c = tube_rect("P01_traverse_centrale", 'y', -Y_INT, Y_INT, 0, zc, TRAV_C, LONG_H, EP)
for s, cote in ((1, "avant"), (-1, "arriere")):
    tube_rect(f"P01_traverse_{cote}", 'y', -Y_INT, Y_INT, s * X_TRAV_E, Z_HAUT - TRAV_E / 2, TRAV_E, TRAV_E, EP)
renforts = {}
for s, cote in ((1, "avant"), (-1, "arriere")):
    renforts[s] = tube_rect(f"P01_renfort_levage_{cote}", 'y', -Y_INT, Y_INT, s * X_RENF,
                            Z_HAUT - TRAV_E / 2, TRAV_E, TRAV_E, EP)

# ---------- 6. Passages des roues motrices ----------
for s, lo in longerons.items():
    # découpe 260 x 30 sur le bas du longeron (186 -> 216) ; l'outil déborde de 1 mm
    percer(lo, lambda bm, s=s: boite_bm(bm, -DEC_L / 2, DEC_L / 2, s * Y_LONG - 20, s * Y_LONG + 20,
                                        Z_BAS - 1, Z_BAS + DEC_H))
    # trous M6 du capot sur le dessus (pas 200)
    percer(lo, lambda bm, s=s: [cyl_bm(bm, x, s * Y_LONG, Z_HAUT - 5, Z_HAUT + 1, 6.6)
                                for x in (-400, -200, 200, 400)])
def dec_trav(bm):
    for s in (1, -1):
        y0, y1 = sorted((s * (Y_INT + 1), s * (Y_INT - DEC_Y)))
        boite_bm(bm, -TRAV_C / 2 - 1, TRAV_C / 2 + 1, y0, y1, Z_BAS - 1, Z_BAS + DEC_H)
    cyl_bm(bm, 0, 0, Z_BAS - 1, Z_HAUT + 1, 40)                       # 7. trou Ø40 de la vis
    for x in (-15, 15):                                               # 8. M12 supports moteur (IF-01)
        for y in (-215, -165, 165, 215):
            cyl_bm(bm, x, y, Z_BAS - 1, Z_BAS + EP + 1, 13)
percer(trav_c, dec_trav)

# Pont en U (HYP de forme) : tôle de 10 mm de chaque côté du longeron,
# profil en U renversé (bande 216 -> 236 + deux jambes jusqu'à 186).
for s, cote in ((1, "gauche"), (-1, "droit")):
    for face, nom in ((Y_LONG + LONG_W / 2, "ext"), (Y_LONG - LONG_W / 2 - PONT_EP, "int")):
        y0 = s * face if s > 0 else -(face + PONT_EP)
        y1 = y0 + PONT_EP
        # profil en U renversé dans le plan XZ, extrudé sur l'épaisseur de la tôle
        h, j, zb, zm = PONT_L / 2, DEC_L / 2, Z_BAS, Z_BAS + DEC_H
        profil = [(-h, zb), (-j, zb), (-j, zm), (j, zm), (j, zb), (h, zb), (h, Z_HAUT), (-h, Z_HAUT)]
        bm = bmesh.new()
        bas = [bm.verts.new(Vector((u, y0, v)) * mm) for u, v in profil]
        haut = [bm.verts.new(Vector((u, y1, v)) * mm) for u, v in profil]
        bm.faces.new(bas); bm.faces.new(haut)
        for k in range(len(profil)):
            n = (k + 1) % len(profil)
            bm.faces.new((bas[k], bas[n], haut[n], haut[k]))
        o = objet(f"P01_pont_roue_{cote}_{nom}", bm, M_TOLE)
        if nom == "int":   # côté intérieur : interrompu par la traverse centrale
            percer(o, lambda bm: boite_bm(bm, -TRAV_C / 2, TRAV_C / 2, y0 - 1, y1 + 1, Z_BAS - 1, Z_HAUT + 1))

# ---------- 5. Platines et cales des castors ----------
for sx in (1, -1):
    for sy in (1, -1):
        tag = ("av" if sx > 0 else "ar") + ("G" if sy > 0 else "D")
        x, y = sx * X_CAST, sy * Y_CAST
        p = boite(f"P01_platine_castor_{tag}", x - PLAT[0] / 2, x + PLAT[0] / 2, y - PLAT[1] / 2, y + PLAT[1] / 2,
                  Z_BAS - PLAT[2], Z_BAS)
        percer(p, lambda bm, x=x, y=y: [cyl_bm(bm, x + a, y + b, Z_BAS - PLAT[2] - 1, Z_BAS + 1, 10.5)
                                       for a in (-50, 50) for b in (-40, 40)])
        boite(f"P01_cale_castor_{tag}", x - CALE[0] / 2, x + CALE[0] / 2, y - CALE[1] / 2, y + CALE[1] / 2,
              Z_BAS - PLAT[2] - CALE_H, Z_BAS - PLAT[2])

# ---------- 7. Passages du levage ----------
tube_rond("P01_fourreau_vis", 0, 0, Z_BAS - FOUR_H, Z_BAS, FOUR_D, FOUR_D - 2 * FOUR_EP)
for s, r in renforts.items():
    percer(r, lambda bm, s=s: [cyl_bm(bm, s * X_RENF, y, Z_HAUT - TRAV_E - 1, Z_HAUT + 1, BAGUE_DE)
                               for y in (-COL_Y, COL_Y)])
    for y in (-COL_Y, COL_Y):
        tube_rond(f"P01_bague_colonne_{'av' if s > 0 else 'ar'}{'G' if y > 0 else 'D'}",
                  s * X_RENF, y, Z_HAUT - TRAV_E - BAGUE_H + TRAV_E, Z_HAUT, BAGUE_DE, BAGUE_DI)
# platine du moteur de levage (HYP) : sous la traverse centrale, prolongée vers +x jusqu'à x = 160
pm = boite("P01_platine_moteur_levage", PLAT_MOT[0], PLAT_MOT[1], -PLAT_MOT[2] / 2, PLAT_MOT[2] / 2,
           Z_BAS - PLAT_MOT[3], Z_BAS)
percer(pm, lambda bm: [cyl_bm(bm, 0, 0, Z_BAS - 20, Z_BAS + 1, FOUR_D + 2)] +
       [cyl_bm(bm, 110 + a, b, Z_BAS - 20, Z_BAS + 1, 8.5) for a in (-25, 25) for b in (-25, 25)])

# ---------- Fantôme de la roue motrice (contrôle du jeu) ----------
fc = bpy.data.collections.new("P01_fantome_roue")
sc.collection.children.link(fc)
for s in (1, -1):
    bpy_bm = bmesh.new()
    res = bmesh.ops.create_cone(bpy_bm, cap_ends=True, segments=64, radius1=(ROUE_R + COURSE_SUSP) * mm,
                                radius2=(ROUE_R + COURSE_SUSP) * mm, depth=ROUE_LG * mm)
    bmesh.ops.rotate(bpy_bm, verts=res['verts'], cent=Vector(), matrix=__import__('mathutils').Matrix.Rotation(math.pi / 2, 3, 'X'))
    bmesh.ops.translate(bpy_bm, verts=res['verts'], vec=Vector((0, s * 260, ROUE_R)) * mm)
    me = bpy.data.meshes.new("fantome"); bpy_bm.to_mesh(me); bpy_bm.free()
    o = bpy.data.objects.new(f"fantome_roue_{'G' if s > 0 else 'D'}_R110", me)
    o.data.materials.append(M_FANT); o.display_type = 'WIRE'
    fc.objects.link(o)

# ---------- Vérifications ----------
dg = bpy.context.evaluated_depsgraph_get()
total, rapport = 0.0, []
zmin_glob = 1e9
for o in sorted(coll.objects, key=lambda o: o.name):
    if o.type != 'MESH':
        continue
    bm = bmesh.new(); bm.from_mesh(o.data)
    vol = abs(bm.calc_volume(signed=True)); bm.free()
    m = vol * RHO
    total += m
    cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = [min(c[i] for c in cs) / mm for i in range(3)]
    hi = [max(c[i] for c in cs) / mm for i in range(3)]
    zmin_glob = min(zmin_glob, lo[2])
    rapport.append(f"{o.name:34s} x[{lo[0]:7.1f},{hi[0]:7.1f}] y[{lo[1]:7.1f},{hi[1]:7.1f}] "
                   f"z[{lo[2]:6.1f},{hi[2]:6.1f}]  {m:6.2f} kg")
print("\n".join(rapport))
print(f"MASSE P01 = {total:.2f} kg   (budget structure+capot+jupes+levage : 70 kg)")
print(f"Point le plus bas du cadre = {zmin_glob:.1f} mm (exigence >= 20)")

# jeu roue/cadre : point le plus bas des pièces du cadre au-dessus de l'emprise de la roue
emprise = lambda p: abs(p.x / mm) <= ROUE_R + 1 and 235 <= abs(p.y / mm) <= 285
zmin_roue = 1e9
for o in coll.objects:
    if o.type != 'MESH':
        continue
    for v in o.data.vertices:
        p = o.matrix_world @ v.co
        if emprise(p) and p.z / mm > 150:
            zmin_roue = min(zmin_roue, p.z / mm)
print(f"Dessous du cadre au-dessus des roues = {zmin_roue:.1f} mm ; "
      f"jeu avec roue + course (210) = {zmin_roue - 210:.1f} mm (exigence >= 5)")

# défaut cube éventuel : on le masque seulement
c = bpy.data.objects.get("Cube")
if c and c.type == 'MESH' and len(c.data.vertices) == 8:
    c.hide_set(True); c.hide_render = True
