# Q3-600 (LMR) — pièces P02 à P19 dans Blender, autour du cadre P01.
# À lancer APRÈS p01_cadre.py. Repère base_link (sol, sous l'axe des motrices,
# X avant, Z haut), unités m, cotes écrites en mm.
# Cotes : CDC-AMR-MEC-V3.0 + Conception/documents/etapes_conception_pieces.md.
# Relançable : supprime puis recrée la collection "Q3600_pieces".
import bpy, bmesh, math
from mathutils import Vector, Matrix

mm = 0.001
RACINE = "Q3600_pieces"

# ---------------- Paramètres (mm) ----------------
L, W = 950, 650
Z_CADRE_BAS, Z_CADRE_HAUT = 186, 236
CAPOT_EP = 2
# --- Extérieur copié sur le Q3-600D réel (photos constructeur), hors CDC ---
JUPE_LX, JUPE_LY, JUPE_EP, JUPE_R = 940, 640, 2, 60     # coque orange, coins R60, en retrait de 5 mm sur le socle
SOCLE_Z0, SOCLE_ZC, SOCLE_Z1 = 30, 42, 60    # socle noir à rebord : bas incliné 30 -> 42, droit jusqu'à 60
SOCLE_R, SOCLE_RETRAIT, SOCLE_EP = 65, 8, 2
ROUE_OUV_D = 200                             # ouverture des flancs au droit des roues (enjoliveur noir visible)
JUPE_Z0, JUPE_Z1 = SOCLE_Z1, 185             # bandeau orange ; au-dessus, capot noir incliné jusqu'au plateau
CAPOT_LY = 614                               # largeur du capot en haut (pente latérale 185 -> 236)
PAN_Z0, PAN_Z1, PAN_ZC = 60, 130, 95         # panneau noir avant/arrière, bord haut en chevron (bas : 95 au centre)
FEN_Y, FEN_Z0, FEN_Z1 = 55, 115, 150         # fenêtre capteur dans le nez orange (avant et arrière)
PLAT_LX, PLAT_LY, PLAT_R, PLAT_EP = 860, 640, 80, 12    # plateau de levage carré, coins R80
COURSE = 60
COL_X, COL_Y, COL_D, COL_LG = 170, 110, 20, 140
VIS_D, VIS_LG = 20, 140
ROUE_D, ROUE_LG, VOIE = 200, 50, 520
CAST_X, CAST_Y, CAST_D, CAST_LG, CAST_H, CAST_DEPORT = 350, 260, 125, 40, 165, 38
BATT = (200, 300, 140)                       # x, y, z (300 en y : hors du balayage des castors arrière)
BATT_X = -310
ELEC = (200, 300, 100)
ELEC_X = 340
# 2 scanners de sécurité 270° (CDC EX-10) encastrés dans les coins opposés (avant gauche, arrière droit),
# entièrement dans l'enveloppe 950 x 650 et dans la coque ; plan de balayage à 170 mm dans la fente sous le capot
LIDAR_X, LIDAR_Y, LIDAR_D, LIDAR_Z = 446, 298, 44, 170
FENTE_Z0 = 160                               # haut de la coque orange : fente de balayage 160 -> 185 sur tout le tour

# ---------------- Nettoyage ----------------
def suppr_coll(nom):
    c = bpy.data.collections.get(nom)
    if not c:
        return
    for o in list(c.all_objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for e in list(c.children_recursive):
        bpy.data.collections.remove(e)
    bpy.data.collections.remove(c)
suppr_coll(RACINE)
for m in [m for m in bpy.data.meshes if m.users == 0]:
    bpy.data.meshes.remove(m)
for a in [a for a in bpy.data.actions if a.name.startswith("levage")]:
    bpy.data.actions.remove(a)

sc = bpy.context.scene
racine_coll = bpy.data.collections.new(RACINE)
sc.collection.children.link(racine_coll)

def empty(nom, coll, parent=None):
    e = bpy.data.objects.new(nom, None)
    e.empty_display_type = 'ARROWS'; e.empty_display_size = 0.1
    coll.objects.link(e); e.parent = parent
    return e
q_root = empty("Q3600", racine_coll)
# groupe mobile du levage : déplacer "Q3600_levage" en z de 0 à 0,060 m
lev = empty("Q3600_levage", racine_coll, q_root)

COLLS = {}
def coll(nom):
    if nom not in COLLS:
        c = bpy.data.collections.new(nom); racine_coll.children.link(c); COLLS[nom] = c
    return COLLS[nom]

# ---------------- Matériaux ----------------
def mat(nom, rgba, metal=0.0, rough=0.5, emis=0.0):
    m = bpy.data.materials.get(nom) or bpy.data.materials.new(nom)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emis:
        b.inputs["Emission Color"].default_value = rgba
        b.inputs["Emission Strength"].default_value = emis
    m.diffuse_color = rgba
    return m
M = dict(
    caisse=mat("Q_coque_orange", (0.80, 0.22, 0.015, 1), 0.0, 0.35),
    socle=mat("Q_socle_noir", (0.025, 0.025, 0.03, 1), 0.1, 0.55),
    capot=mat("Q_capot_noir", (0.04, 0.04, 0.045, 1), 0.2, 0.5),
    plateau=mat("Q_plateau_noir", (0.03, 0.03, 0.035, 1), 0.5, 0.45),
    blanc=mat("Q_marquage_blanc", (0.95, 0.95, 0.95, 1), 0.0, 0.4),
    alu=mat("Q_alu", (0.75, 0.76, 0.78, 1), 1.0, 0.3),
    acier=mat("Q_acier", (0.55, 0.56, 0.58, 1), 1.0, 0.35),
    caout=mat("Q_caoutchouc", (0.04, 0.04, 0.04, 1), 0.0, 0.9),
    pu=mat("Q_PU_roue", (0.15, 0.15, 0.16, 1), 0.0, 0.7),
    jaune=mat("Q_jaune_securite", (0.95, 0.70, 0.02, 1), 0.0, 0.5),
    rouge=mat("Q_rouge", (0.75, 0.02, 0.02, 1), 0.0, 0.4),
    vert=mat("Q_voyant_vert", (0.05, 0.9, 0.2, 1), 0.0, 0.3, 3.0),
    led=mat("Q_LED_bleue", (0.1, 0.45, 1.0, 1), 0.0, 0.3, 4.0),
    noir=mat("Q_noir", (0.02, 0.02, 0.025, 1), 0.3, 0.4),
    vitre=mat("Q_vitre_scanner", (0.02, 0.03, 0.05, 1), 0.5, 0.1),
    gris=mat("Q_gris_fonce", (0.18, 0.18, 0.19, 1), 0.2, 0.5),
    moteur=mat("Q_moteur", (0.10, 0.10, 0.11, 1), 0.6, 0.4),
    batt=mat("Q_batterie", (0.10, 0.25, 0.55, 1), 0.2, 0.5),
)

# ---------------- Constructeurs ----------------
def objet(nom, bm, m, c, parent=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(nom); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(nom, me); o.data.materials.append(m)
    coll(c).objects.link(o); o.parent = parent or q_root
    return o

def boite_bm(bm, x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1)); z0, z1 = sorted((z0, z1))
    v = [bm.verts.new(Vector((x, y, z)) * mm) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        bm.faces.new([v[i] for i in f])

def cyl_bm(bm, c, d, lg, axe='z', d2=None, seg=32):
    """Cylindre (ou cône si d2) centré en c (mm), d'axe x, y ou z."""
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=d / 2 * mm,
                              radius2=(d2 if d2 is not None else d) / 2 * mm, depth=lg * mm)
    if axe == 'x':
        bmesh.ops.rotate(bm, verts=r['verts'], cent=Vector(), matrix=Matrix.Rotation(math.pi / 2, 3, 'Y'))
    elif axe == 'y':
        bmesh.ops.rotate(bm, verts=r['verts'], cent=Vector(), matrix=Matrix.Rotation(-math.pi / 2, 3, 'X'))
    bmesh.ops.translate(bm, verts=r['verts'], vec=Vector(c) * mm)

def contour_rond(lx, ly, r, n=6, cx=0, cy=0):
    pts = []
    for (ax, ay, a0) in ((lx / 2 - r, ly / 2 - r, 0), (-lx / 2 + r, ly / 2 - r, 90),
                         (-lx / 2 + r, -ly / 2 + r, 180), (lx / 2 - r, -ly / 2 + r, 270)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + ax + r * math.cos(a), cy + ay + r * math.sin(a)))
    return pts

def prisme_bm(bm, pts, a0, a1, plan='xy'):
    """Polygone 2D (u, v) extrudé de a0 à a1 ; plan 'xy' (le long de z), 'xz' (le long de y), 'yz' (le long de x)."""
    def P(u, v, a):
        return Vector({'xy': (u, v, a), 'xz': (u, a, v), 'yz': (a, u, v)}[plan]) * mm
    b = [bm.verts.new(P(u, v, a0)) for u, v in pts]
    h = [bm.verts.new(P(u, v, a1)) for u, v in pts]
    n = len(pts)
    bm.faces.new(b); bm.faces.new(h)
    for k in range(n):
        bm.faces.new((b[k], b[(k + 1) % n], h[(k + 1) % n], h[k]))

def loft_bm(bm, etages):
    """Surface fermée passant par plusieurs contours (même nombre de points) : [(pts, z), ...]."""
    anneaux = [[bm.verts.new(Vector((u, v, z)) * mm) for u, v in pts] for pts, z in etages]
    n = len(anneaux[0])
    bm.faces.new(anneaux[0]); bm.faces.new(anneaux[-1])
    for a, b in zip(anneaux, anneaux[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))

def piece(nom, construire, m, c, parent=None):
    bm = bmesh.new(); construire(bm); return objet(nom, bm, m, c, parent)

def percer(cible, construire, op='DIFFERENCE'):
    bm = bmesh.new(); construire(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("_outil"); bm.to_mesh(me); bm.free()
    out = bpy.data.objects.new("_outil", me); racine_coll.objects.link(out)
    mod = cible.modifiers.new("b", 'BOOLEAN'); mod.operation = op; mod.solver = 'EXACT'; mod.object = out
    dg = bpy.context.evaluated_depsgraph_get(); dg.update()
    nouveau = bpy.data.meshes.new_from_object(cible.evaluated_get(dg))
    ancien = cible.data; cible.modifiers.remove(mod); cible.data = nouveau
    bpy.data.meshes.remove(ancien); bpy.data.objects.remove(out, do_unlink=True); bpy.data.meshes.remove(me)
    cible.data.name = cible.name

def biseau(o, l=2.0, seg=2):
    mod = o.modifiers.new("biseau", 'BEVEL'); mod.width = l * mm; mod.segments = seg
    mod.limit_method = 'ANGLE'

# ======================= P02a — Capot noir : dessus plat + pente latérale jusqu'au bandeau orange =======================
X_J, Y_J = JUPE_LX / 2, JUPE_LY / 2
# vertical à l'avant / arrière (dans le plan de la coque, devant les traverses du cadre), incliné sur les flancs
def capot_bm(bm):
    loft_bm(bm, [(contour_rond(JUPE_LX, JUPE_LY, JUPE_R, n=10), JUPE_Z1),
                 (contour_rond(JUPE_LX, CAPOT_LY, 20, n=10), Z_CADRE_HAUT),
                 (contour_rond(JUPE_LX, CAPOT_LY, 20, n=10), Z_CADRE_HAUT + CAPOT_EP)])
capot = piece("P02a_capot", capot_bm, M['capot'], "P02_capot_jupes")
percer(capot, lambda bm: loft_bm(bm, [(contour_rond(JUPE_LX - 2 * JUPE_EP, JUPE_LY - 2 * JUPE_EP, JUPE_R - 2, n=10), JUPE_Z1 - 1),
                                      (contour_rond(JUPE_LX - 2 * JUPE_EP, CAPOT_LY - 2 * JUPE_EP, 18, n=10), Z_CADRE_HAUT)]))
# dégagement des 4 bouts de longerons dans les coins arrondis du capot
for sx in (1, -1):
    for sy in (1, -1):
        percer(capot, lambda bm, sx=sx, sy=sy: boite_bm(bm, sx * 430, sx * 467.5, sy * 255, sy * 291, 185.5, 236))
def trous_capot(bm):
    cyl_bm(bm, (0, 0, 237), 40, 6)
    for sx in (1, -1):
        for sy in (1, -1):
            cyl_bm(bm, (sx * COL_X, sy * COL_Y, 237), 24, 6)
    for x in (-400, -200, 200, 400):
        for y in (-275, 275):
            cyl_bm(bm, (x, y, 237), 6.5, 6, seg=12)
percer(capot, trous_capot)

# ======================= P02b — Socle noir à rebord + coque orange =======================
def socle_bm(bm, d=0.0, ext=0.0):
    """d : retrait (épaisseur de paroi), ext : dépassement en z pour l'outil intérieur."""
    bas = contour_rond(L - 2 * SOCLE_RETRAIT - 2 * d, W - 2 * SOCLE_RETRAIT - 2 * d, SOCLE_R - d)
    haut = contour_rond(L - 2 * d, W - 2 * d, SOCLE_R - d)
    loft_bm(bm, [(bas, SOCLE_Z0 - ext), (haut, SOCLE_ZC), (haut, SOCLE_Z1 + ext)])
socle = piece("P02b_socle", socle_bm, M['socle'], "P02_capot_jupes")
percer(socle, lambda bm: socle_bm(bm, SOCLE_EP, 1))
biseau(socle, 2, 2)
coque = piece("P02b_coque", lambda bm: prisme_bm(bm, contour_rond(JUPE_LX, JUPE_LY, JUPE_R, n=10), JUPE_Z0, FENTE_Z0),
              M['caisse'], "P02_capot_jupes")
percer(coque, lambda bm: prisme_bm(bm, contour_rond(JUPE_LX - 2 * JUPE_EP, JUPE_LY - 2 * JUPE_EP, JUPE_R - JUPE_EP, n=10),
                                   JUPE_Z0 - 1, FENTE_Z0 + 1))
# logements des scanners dans les deux coins opposés (le corps du scanner descend sous la fente)
for s_ in (1, -1):
    percer(coque, lambda bm, s_=s_: boite_bm(bm, s_ * (LIDAR_X - LIDAR_D / 2 - 3), s_ * (X_J + 10),
                                              s_ * (LIDAR_Y - LIDAR_D / 2 - 3), s_ * (Y_J + 10), 122, FENTE_Z0 + 1))
# fenêtres capteur (nez avant / arrière), arrêts d'urgence Ø22,5 — une découpe par booléen
for d in [
    lambda bm: boite_bm(bm, X_J - 20, X_J + 20, -FEN_Y, FEN_Y, FEN_Z0, FEN_Z1),
    lambda bm: boite_bm(bm, -X_J - 20, -X_J + 20, -FEN_Y, FEN_Y, FEN_Z0, FEN_Z1),
    lambda bm: (cyl_bm(bm, (X_J, 200, 95), 22.5, 20, 'x'), cyl_bm(bm, (-X_J, -200, 95), 22.5, 20, 'x')),
]:
    percer(coque, d)
for o_ in (socle, coque, capot):   # ouvertures des flancs au droit des roues motrices
    percer(o_, lambda bm: cyl_bm(bm, (0, 0, ROUE_D / 2), ROUE_OUV_D, W + 40, 'y', seg=64))

# ======================= P02e — Bandeau noir en retrait au fond de la fente de balayage =======================
# placé derrière le trajet des rayons rasants des scanners (x = ±446 devant, y = ±298 sur les flancs)
def bandeau_bm(bm):
    for s_ in (1, -1):
        boite_bm(bm, s_ * 443.5, s_ * 444.5, -270, 270, FENTE_Z0, JUPE_Z1)          # avant / arrière
        boite_bm(bm, -280, 280, s_ * 292, s_ * 293, FENTE_Z0, JUPE_Z1)              # flancs (entre les castors)
bandeau = piece("P02e_bandeau_fente", bandeau_bm, M["caout"], "P02_capot_jupes")
percer(bandeau, lambda bm: cyl_bm(bm, (0, 0, ROUE_D / 2), ROUE_OUV_D + 10, W + 40, 'y', seg=64))

# ======================= P02c — Panneaux noirs avant / arrière (bord haut en chevron) =======================
YP = JUPE_LY / 2 - JUPE_R          # partie droite de la face
PROFIL_PAN = [(-YP, PAN_Z0), (YP, PAN_Z0), (YP, PAN_Z1), (FEN_Y + 75, PAN_Z1), (FEN_Y + 40, PAN_ZC),
              (-FEN_Y - 40, PAN_ZC), (-FEN_Y - 75, PAN_Z1), (-YP, PAN_Z1)]
for s_, nom in ((1, "avant"), (-1, "arriere")):
    pn = piece(f"P02c_panneau_{nom}", lambda bm, s_=s_: prisme_bm(bm, [(s_ * u, v) for u, v in PROFIL_PAN],
                                                                  s_ * X_J, s_ * (X_J + 2), 'yz'),
               M['socle'], "P02_capot_jupes")
    biseau(pn, 0.8, 1)
    # arrêt d'urgence ; grille 2 x 2 de voyants ; trou d'avertisseur ; capteur de luminosité
    percer(pn, lambda bm, s_=s_: (cyl_bm(bm, (s_ * X_J, s_ * 200, 95), 22.5, 20, 'x', seg=24),
                                  [cyl_bm(bm, (s_ * (X_J + 1), s_ * y, z), 7, 6, 'x', seg=16)
                                   for y in (-239, -221) for z in (82, 100)],
                                  cyl_bm(bm, (s_ * (X_J + 1), s_ * -170, 108), 5, 6, 'x', seg=12),
                                  cyl_bm(bm, (s_ * (X_J + 1), s_ * 120, 112), 4, 6, 'x', seg=12)))
    # vitre de la fenêtre capteur, en retrait dans le nez orange
    piece(f"P02c_vitre_{nom}", lambda bm, s_=s_: boite_bm(bm, s_ * (X_J - 4), s_ * (X_J - 2), -FEN_Y, FEN_Y, FEN_Z0, FEN_Z1),
          M['vitre'], "P02_capot_jupes")

# ======================= P02d — Numéro du robot sur les flancs =======================
for s_ in (1, -1):
    for txt, taille, z, nm in (("0001", 0.030, 0.140, "numero"), ("LMR Q3-600", 0.011, 0.118, "modele")):
        cu = bpy.data.curves.new(f"marquage_{nm}_{s_}", 'FONT'); cu.body = txt
        cu.size = taille; cu.extrude = 0.0004; cu.align_x = 'CENTER'
        t = bpy.data.objects.new(f"P02d_marquage_{nm}_{'gauche' if s_ > 0 else 'droit'}", cu)
        t.data.materials.append(M['blanc']); coll("P02_capot_jupes").objects.link(t); t.parent = q_root
        t.location = (-0.330, s_ * (Y_J * mm + 0.0004), z)
        t.rotation_euler = (math.pi / 2, 0, 0 if s_ < 0 else math.pi)

# ======================= P03 — Plateau de levage carré (mobile) =======================
PZ0 = Z_CADRE_HAUT + CAPOT_EP                      # 238 : dessous du plateau, dessus à 250
plateau = piece("P03_plateau_levage", lambda bm: prisme_bm(bm, contour_rond(PLAT_LX, PLAT_LY, PLAT_R, n=12),
                                                           PZ0, PZ0 + PLAT_EP), M['plateau'], "P03_P08_P11_levage", lev)
def trous_plateau(bm):
    cyl_bm(bm, (0, 0, PZ0 + PLAT_EP), 220, 16, seg=96)            # cuvette centrale Ø220, fond à 242
    for k in range(8):                                              # 8 taraudages M10 autour de la cuvette
        a = 2 * math.pi * k / 8 + math.pi / 8
        cyl_bm(bm, (165 * math.cos(a), 165 * math.sin(a), PZ0 + PLAT_EP - 2), 10, 6, seg=16)
    for sx in (1, -1):                                              # 4 taraudages près des bords
        for sy in (1, -1):
            cyl_bm(bm, (sx * 330, sy * 240, PZ0 + PLAT_EP - 2), 10, 6, seg=16)
            cyl_bm(bm, (sx * COL_X, sy * COL_Y, PZ0 + 3), 8.5, 6.2, seg=16)     # fixation des colonnes (dessous)
    boite_bm(bm, -400, -360, 20, 150, PZ0 - 1, PZ0 + PLAT_EP + 1)   # fente de préhension
    cyl_bm(bm, (0, 0, PZ0 + 3), 14, 6.2)                            # fixation de la vis (dessous)
percer(plateau, trous_plateau)
biseau(plateau, 3, 3)
piece("P03_fenetre_camera_haute", lambda bm: boite_bm(bm, -45, 45, -45, 45, PZ0 + 4, PZ0 + 4.8),
      M['noir'], "P03_P08_P11_levage", lev)
piece("P03_cadre_fenetre", lambda bm: (boite_bm(bm, -55, 55, 45, 55, PZ0 + 4, PZ0 + 5.5), boite_bm(bm, -55, 55, -55, -45, PZ0 + 4, PZ0 + 5.5),
                                       boite_bm(bm, 45, 55, -45, 45, PZ0 + 4, PZ0 + 5.5), boite_bm(bm, -55, -45, -45, 45, PZ0 + 4, PZ0 + 5.5)),
      M['gris'], "P03_P08_P11_levage", lev)

# ======================= P09 — Vis Tr20, P11 — Colonnes (mobiles) =======================
piece("P09_vis_Tr20x4", lambda bm: cyl_bm(bm, (0, 0, 238 - VIS_LG / 2), VIS_D, VIS_LG, seg=24),
      M['acier'], "P03_P08_P11_levage", lev)
for sx in (1, -1):
    for sy in (1, -1):
        tag = ("av" if sx > 0 else "ar") + ("G" if sy > 0 else "D")
        c = piece(f"P11_colonne_{tag}", lambda bm, sx=sx, sy=sy: (
                  cyl_bm(bm, (sx * COL_X, sy * COL_Y, 238 - COL_LG / 2 + 0.5), COL_D, COL_LG - 1, seg=24),
                  cyl_bm(bm, (sx * COL_X, sy * COL_Y, 238 - COL_LG + 0.5), COL_D - 2, 1, seg=24)),
                  M['acier'], "P03_P08_P11_levage", lev)

# ======================= P10 — Écrou tournant, poulies, courroie ; P08 — moteur de levage =======================
piece("P10_poulie_ecrou", lambda bm: cyl_bm(bm, (0, 0, 128), 64, 14, seg=48), M['alu'], "P03_P08_P11_levage")
p = coll("P03_P08_P11_levage").objects["P10_poulie_ecrou"]
percer(p, lambda bm: cyl_bm(bm, (0, 0, 128), 22, 20))
piece("P08_moteur_levage", lambda bm: (cyl_bm(bm, (110, 0, 156), 60, 40, seg=40),
                                       cyl_bm(bm, (110, 0, 128), 32, 14, seg=32),
                                       cyl_bm(bm, (110, 0, 137), 10, 4, seg=16)),
      M['moteur'], "P03_P08_P11_levage")
def courroie(bm):
    pts = []
    for (cx, r, a0, a1) in ((0, 33, 90, 270), (110, 17, -90, 90)):
        for k in range(17):
            a = math.radians(a0 + (a1 - a0) * k / 16)
            pts.append((cx + r * math.cos(a), r * math.sin(a)))
    prisme_bm(bm, pts, 123, 133)
cr = piece("P10_courroie", courroie, M['caout'], "P03_P08_P11_levage")
def int_courroie(bm):
    pts = []
    for (cx, r, a0, a1) in ((0, 31, 90, 270), (110, 15, -90, 90)):
        for k in range(17):
            a = math.radians(a0 + (a1 - a0) * k / 16)
            pts.append((cx + r * math.cos(a), r * math.sin(a)))
    prisme_bm(bm, pts, 120, 136)
percer(cr, int_courroie)

# ======================= P04, P05, P06 — Modules de traction (gauche / droite) =======================
for s, cote in ((1, "gauche"), (-1, "droit")):
    C = "SA1_traction_" + cote
    Y = lambda y: s * y
    # P06 platine haute 160 x 120 x 10 sous la traverse centrale (IF-01/IF-03)
    pl = piece(f"P06_platine_{cote}", lambda bm: boite_bm(bm, -80, 80, Y(112), Y(232), 176, 186), M['acier'], C)
    percer(pl, lambda bm: [cyl_bm(bm, (x, Y(y), 181), 13, 12, seg=16) for x in (-15, 15) for y in (165, 215)])
    # guides Ø16 + ressorts Ø30 (suspension GE-08)
    for yg in (145, 205):
        piece(f"P06_guide_{cote}_{yg}", lambda bm, yg=yg: cyl_bm(bm, (-65, Y(yg), 138), 16, 76, seg=20), M['acier'], C)
        piece(f"P06_ressort_{cote}_{yg}", lambda bm, yg=yg: [cyl_bm(bm, (-65, Y(yg), 139 + 4.5 * k), 30 - (k % 2) * 4, 3, seg=24)
                                                             for k in range(8)], M['jaune'], C)
    # chariot mobile + flasque verticale (porte le motoréducteur)
    piece(f"P06_chariot_{cote}", lambda bm: boite_bm(bm, -80, -45, Y(135), Y(222), 126, 136), M['acier'], C)
    fl = piece(f"P06_flasque_{cote}", lambda bm: boite_bm(bm, -80, 45, Y(222), Y(230), 50, 136), M['acier'], C)
    percer(fl, lambda bm: [cyl_bm(bm, (32 * math.cos(a), Y(226), 100 + 32 * math.sin(a)), 9, 12, 'y', seg=12)
                           for a in [k * math.pi / 3 for k in range(6)]])
    # P05 motoréducteur à renvoi d'angle, corps vers l'avant (+x)
    piece(f"P05_reducteur_{cote}", lambda bm: boite_bm(bm, -45, 45, Y(160), Y(222), 55, 145), M['moteur'], C)
    piece(f"P05_moteur_{cote}", lambda bm: (cyl_bm(bm, (115, Y(195), 100), 76, 140, 'x', seg=40),
                                           cyl_bm(bm, (190, Y(195), 100), 50, 10, 'x', seg=32)), M['moteur'], C)
    piece(f"P05_arbre_{cote}", lambda bm: cyl_bm(bm, (0, Y(232), 100), 40, 10, 'y', seg=32), M['acier'], C)
    # P04 roue motrice Ø200 x 50, bandage PU + moyeu alu
    rp = piece(f"P04_bandage_{cote}", lambda bm: cyl_bm(bm, (0, Y(260), 100), ROUE_D, ROUE_LG, 'y', seg=72), M['pu'], C)
    percer(rp, lambda bm: cyl_bm(bm, (0, Y(260), 100), 140, ROUE_LG + 2, 'y', seg=72))
    biseau(rp, 4, 2)
    piece(f"P04_moyeu_{cote}", lambda bm: (cyl_bm(bm, (0, Y(260), 100), 141, 40, 'y', seg=72),
                                          [cyl_bm(bm, (40 * math.cos(a), Y(281), 100 + 40 * math.sin(a)), 12, 3, 'y', seg=6)
                                           for a in [k * math.pi / 3 for k in range(6)]]), M['alu'], C)
    # enjoliveur noir visible dans l'ouverture du flanc (aspect du robot réel), avec repère orange
    ej = piece(f"P04_enjoliveur_{cote}", lambda bm: cyl_bm(bm, (0, Y(305), 100), 194, 38, 'y', seg=72), M['socle'], C)
    percer(ej, lambda bm: [cyl_bm(bm, (84 * math.cos(a), Y(324), 100 + 84 * math.sin(a)), 6, 6, 'y', seg=12)
                           for a in [k * math.pi / 8 for k in range(16)]])
    biseau(ej, 3, 2)
    piece(f"P04_repere_{cote}", lambda bm: boite_bm(bm, -6, 6, Y(324), Y(324.6), 160, 172), M['caisse'], C)

# ======================= P07 — Castors pivotants Ø125 (x4) =======================
def castor(bm, x, y):
    boite_bm(bm, x - 50, x + 50, y - 40, y + 40, 157, 165)            # platine de fixation
    cyl_bm(bm, (x, y, 148.5), 60, 17, seg=40)                         # couronne de pivot
    boite_bm(bm, x - 48, x + 22, y - 30, y + 30, 134, 140)            # pont de chape
    for sy in (1, -1):
        boite_bm(bm, x - 48, x - 28, y + sy * 24, y + sy * 30, 62.5, 134)   # flancs de chape
    cyl_bm(bm, (x - CAST_DEPORT, y, CAST_D / 2), 14, 62, 'y', seg=16)        # axe
for sx in (1, -1):
    for sy in (1, -1):
        tag = ("av" if sx > 0 else "ar") + ("G" if sy > 0 else "D")
        x, y = sx * CAST_X, sy * CAST_Y
        piece(f"P07_castor_{tag}_chape", lambda bm, x=x, y=y: castor(bm, x, y), M['acier'], "P07_castors")
        piece(f"P07_castor_{tag}_roue", lambda bm, x=x, y=y: cyl_bm(bm, (x - CAST_DEPORT, y, CAST_D / 2), CAST_D, CAST_LG, 'y', seg=48),
              M['pu'], "P07_castors")

# ======================= P12 — Batterie + berceau =======================
bx0, bx1 = BATT_X - BATT[0] / 2, BATT_X + BATT[0] / 2
batt = piece("P12_batterie", lambda bm: prisme_bm(bm, contour_rond(BATT[0], BATT[1], 5, cx=BATT_X), 44, 44 + BATT[2]),
             M['batt'], "P12_batterie")
for dy, m_ in ((30, M['rouge']), (-30, M['noir'])):      # bornes sur le dessus, côté avant
    piece(f"P12_borne_{'plus' if dy > 0 else 'moins'}", lambda bm, dy=dy: cyl_bm(bm, (bx1 - 40, dy, 44 + BATT[2] + 5), 12, 10, seg=20),
          m_, "P12_batterie")
def berceau(bm):
    YB = BATT[1] / 2 + 5
    boite_bm(bm, bx0 - 3, bx1 + 3, -YB, YB, 41, 44)                   # fond
    boite_bm(bm, bx0 - 3, bx0, -YB, YB, 44, 196)                      # paroi arrière
    boite_bm(bm, bx0 - 30, bx0 - 3, -YB, YB, 193, 196)                # aile sous la traverse arrière
    boite_bm(bm, bx1 + 10, bx1 + 13, -80, 80, 44, 196)                # paroi avant (étroite : accès latéral IF-05)
    boite_bm(bm, bx1 + 13, bx1 + 50, -80, 80, 193, 196)               # aile sous le renfort arrière
    boite_bm(bm, bx1 + 3, bx1 + 10, -80, 80, 41, 44)
piece("P12_berceau", berceau, M['acier'], "P12_batterie")

# ======================= P13 — Boîtier électronique =======================
ex0, ex1 = ELEC_X - ELEC[0] / 2, ELEC_X + ELEC[0] / 2
el = piece("P13_boitier_electronique", lambda bm: boite_bm(bm, ex0, ex1, -ELEC[1] / 2, ELEC[1] / 2, 84, 84 + ELEC[2]),
           M['alu'], "P13_electronique")
percer(el, lambda bm: boite_bm(bm, ex0 + 2, ex1 - 2, -ELEC[1] / 2 + 2, ELEC[1] / 2 - 2, 86, 82 + ELEC[2]))
def aeration(bm):
    for sy in (1, -1):
        for k in range(8):
            boite_bm(bm, ELEC_X - 60 + 8 * k * 2, ELEC_X - 56 + 8 * k * 2, sy * (ELEC[1] / 2 - 5), sy * (ELEC[1] / 2 + 5), 114, 154)
    for y in (60, 90, 120):
        cyl_bm(bm, (ex0, y, 134), 16, 10, 'x', seg=20)
percer(el, aeration)
def pattes_elec(bm):
    boite_bm(bm, ex0 - 3, ex0, -30, 30, 150, 196); boite_bm(bm, 180, ex0, -30, 30, 193, 196)
    boite_bm(bm, ex1, ex1 + 3, -30, 30, 150, 196); boite_bm(bm, ex1, 465, -30, 30, 193, 196)
piece("P13_pattes", pattes_elec, M['acier'], "P13_electronique")
for y in (60, 90, 120):
    piece(f"P13_connecteur_{y}", lambda bm, y=y: cyl_bm(bm, (ex0 - 6, y, 134), 18, 12, 'x', seg=20), M['noir'], "P13_electronique")

# ======================= P14 — Scanners laser de sécurité 270° (CDC EX-10), coins opposés =======================
# corps Ø44 (classe Hokuyo UST-10LX / SICK TiM, simplifié) sous une équerre fixée au longeron ;
# fenêtre optique dans la fente 160 -> 178, plan de balayage à LIDAR_Z ; 2 x 270° = 360° autour du robot
for s, nom in ((1, "avant_gauche"), (-1, "arriere_droit")):
    x, y = s * LIDAR_X, s * LIDAR_Y
    piece(f"P14_scanner_{nom}_corps", lambda bm, x=x, y=y: (cyl_bm(bm, (x, y, 143.5), LIDAR_D, 33, seg=40),
                                                           cyl_bm(bm, (x, y, 179.5), LIDAR_D, 3, seg=40)),
          M['noir'], "P14_scanners")
    piece(f"P14_scanner_{nom}_fenetre", lambda bm, x=x, y=y: cyl_bm(bm, (x, y, 169), LIDAR_D - 1, 18, seg=40),
          M['vitre'], "P14_scanners")
    piece(f"P14_scanner_{nom}_equerre", lambda bm, x=x, y=y, s=s: (
              boite_bm(bm, x - 22, x + 22, s * 276, s * 293, 181, 184),
              boite_bm(bm, x - s * 32, x + s * 2, s * 290, s * 293, 184, 215)), M['acier'], "P14_scanners")

# ======================= P14b — Caméras 3D d'obstacles derrière les fenêtres avant / arrière (comme le Q3-600D) =======================
for s_, nom in ((1, "avant"), (-1, "arriere")):
    piece(f"P14b_camera3D_{nom}_corps", lambda bm, s_=s_: boite_bm(bm, s_ * 445, s_ * (X_J - 5), -45, 45, FEN_Z0 + 2, FEN_Z1 - 3),
          M['noir'], "P14_scanners")
    piece(f"P14b_camera3D_{nom}_fenetre", lambda bm, s_=s_: boite_bm(bm, s_ * (X_J - 5), s_ * (X_J - 4.5), -38, 38, FEN_Z0 + 8, FEN_Z1 - 9),
          M['vitre'], "P14_scanners")

# ======================= P15 — Caméra QR (vers le sol) =======================
piece("P15_camera_QR", lambda bm: (boite_bm(bm, -25, 25, -100, -60, 146, 186),
                                   cyl_bm(bm, (0, -80, 141), 22, 10, seg=24)), M['noir'], "P15_camera")

# ======================= P16 — Arrêts d'urgence (panneau avant à droite, panneau arrière en miroir) =======================
for sx in (1, -1):
    x0, y0 = sx * (X_J + 2), 200 * sx
    nom = "avant" if sx > 0 else "arriere"
    piece(f"P16_AU_{nom}_collerette", lambda bm, x0=x0, y0=y0, sx=sx: cyl_bm(bm, (x0 + sx * 3, y0, 95), 44, 6, 'x', seg=40),
          M['noir'], "P16_arrets_urgence")
    piece(f"P16_AU_{nom}_champignon", lambda bm, x0=x0, y0=y0, sx=sx: (
              cyl_bm(bm, (x0 + sx * 9, y0, 95), 20, 6, 'x', seg=32),
              cyl_bm(bm, (x0 + sx * 15, y0, 95), 30 if sx < 0 else 27, 7, 'x', d2=27 if sx < 0 else 30, seg=40)),
          M['rouge'], "P16_arrets_urgence")
    piece(f"P16_AU_{nom}_corps", lambda bm, x0=x0, y0=y0, sx=sx: cyl_bm(bm, (x0 - sx * 17, y0, 95), 30, 30, 'x', seg=24),
          M['noir'], "P16_arrets_urgence")

# ======================= P18 — Voyants d'état (grille 2 x 2), P19 — Avertisseur =======================
piece("P18_voyants_etat", lambda bm: [cyl_bm(bm, (sx * (X_J + 1.5), sx * y, z), 6.5, 3, 'x', seg=16)
                                      for sx in (1, -1) for y in (-239, -221) for z in (82, 100)],
      M['gris'], "P18_P19_signalisation")
piece("P19_avertisseur", lambda bm: cyl_bm(bm, (X_J - 14, -170, 108), 28, 26, 'x', seg=24), M['noir'], "P18_P19_signalisation")

# ======================= Animation du levage (images 1 -> 48 -> 96) =======================
lev.animation_data_clear()
for f, z in ((1, 0.0), (48, COURSE * mm), (72, COURSE * mm), (120, 0.0)):
    lev.location.z = z; lev.keyframe_insert("location", index=2, frame=f)
lev.location.z = 0.0
sc.frame_start, sc.frame_end = 1, 120
sc.frame_set(1)

# masquer les fantômes de roue du script P01
if "P01_fantome_roue" in bpy.data.collections:
    for vl in bpy.context.view_layer.layer_collection.children:
        if vl.name == "P01_fantome_roue":
            vl.exclude = True

# ======================= Contrôles =======================
RHO = {'Q_alu': 2700, 'Q_acier': 7850, 'Q_coque_orange': 2700, 'Q_socle_noir': 2700, 'Q_capot_noir': 2700,
       'Q_plateau_noir': 2700, 'Q_caoutchouc': 1200}
def vol(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = o.evaluated_get(dg).to_mesh()
    bm = bmesh.new(); bm.from_mesh(me); v = abs(bm.calc_volume()); bm.free()
    o.evaluated_get(dg).to_mesh_clear()
    return v
masses = {}
for o in racine_coll.all_objects:
    if o.type == 'MESH' and o.data.materials and o.data.materials[0].name in RHO \
            and o.name.split("_")[0] in ("P02a", "P02b", "P02c", "P03", "P04", "P06", "P09", "P11", "P12", "P13"):
        k = o.name.split("_")[0]
        masses[k] = masses.get(k, 0) + vol(o) * RHO[o.data.materials[0].name]
p01 = 0.0
if "P01_cadre" in bpy.data.collections:
    for o in bpy.data.collections["P01_cadre"].objects:
        if o.type == 'MESH':
            p01 += vol(o) * 7850
print("Masses calculées (volume x masse volumique) :")
print(f"  P01 cadre : {p01:.2f} kg")
for k in sorted(masses):
    print(f"  {k} : {masses[k]:.2f} kg")

# interférences réelles : volume de l'intersection booléenne entre pièces voisines
def bbox(o):
    cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return [min(c[i] for c in cs) for i in range(3)], [max(c[i] for c in cs) for i in range(3)]
objs = [o for o in racine_coll.all_objects if o.type == 'MESH']
if "P01_cadre" in bpy.data.collections:
    objs += [o for o in bpy.data.collections["P01_cadre"].objects if o.type == 'MESH']
# assemblages voulus (pièces vissées / emmanchées l'une dans l'autre)
VOULU = [("P09", "P10_poulie"), ("P06_guide", "P06_ressort"), ("P06_guide", "P06_chariot"), ("P05_arbre", "P04"),
         ("P05_arbre", "P06_flasque"), ("P04_bandage", "P04_moyeu"), ("_chape", "_roue"), ("P13_boitier", "P13_pattes"),
         ("_corps", "_fenetre"), ("_corps", "_equerre"), ("P12_batterie", "P12_borne"), ("P08", "P10_courroie"), ("P10_poulie", "P10_courroie"),
         ("P16_AU", "P02"), ("P18_", "P02"), ("P19_", "P02"), ("P02b_socle", "P02b_coque"), ("P02c_panneau", "P02b_coque"),
         ("P02a_capot", "P02b_coque"), ("P02e_bandeau", "P02a_capot"), ("P04_enjoliveur", "P04_moyeu"), ("P04_repere", "P04_enjoliveur"),
         ("P03_fenetre", "P03_plateau"), ("P03_cadre", "P03_plateau"), ("P03_fenetre", "P03_cadre")]   # bandeau LED encastré dans la jupe
def voulu(a, b):
    return any((x in a and y in b) or (x in b and y in a) for x, y in VOULU)
def vol_inter(a, b):
    c = a.copy(); c.data = a.data.copy(); racine_coll.objects.link(c)
    for m in list(c.modifiers):
        c.modifiers.remove(m)
    md = c.modifiers.new("i", 'BOOLEAN'); md.operation = 'INTERSECT'; md.solver = 'EXACT'; md.object = b
    dg = bpy.context.evaluated_depsgraph_get(); dg.update()
    me = c.evaluated_get(dg).to_mesh(); bm = bmesh.new(); bm.from_mesh(me)
    v = abs(bm.calc_volume()); bm.free(); c.evaluated_get(dg).to_mesh_clear()
    d = c.data; bpy.data.objects.remove(c, do_unlink=True); bpy.data.meshes.remove(d)
    return v / mm ** 3
print("Interférences réelles (> 1 mm3) :")
nb = 0
for i, a in enumerate(objs):
    la, ha = bbox(a)
    for b in objs[i + 1:]:
        if a.name[:3] == "P01" and b.name[:3] == "P01" or voulu(a.name, b.name):
            continue
        lb, hb = bbox(b)
        if all(min(ha[k], hb[k]) - max(la[k], lb[k]) > 0.0005 for k in range(3)):
            v = vol_inter(a, b)
            if v > 1:
                nb += 1; print(f"  {a.name} / {b.name} : {v:.0f} mm3")
print("nombre :", nb)

# ======================= Balayage des castors pivotants (360°) =======================
# roue : rayon 38 + 62,5 et demi-largeur 20 -> ~103 mm, z 0-125 ; chape : 57 mm, z 125-157
print("Balayage des castors (pièces touchées, cm3) :")
mm=0.001
coll = racine_coll
objs2=[o for o in coll.all_objects if o.type=='MESH']+[o for o in bpy.data.collections["P01_cadre"].objects if o.type=='MESH']
def inter(cut, b):
    c=b.copy(); c.data=b.data.copy(); coll.objects.link(c)
    for m in list(c.modifiers): c.modifiers.remove(m)
    md=c.modifiers.new("i",'BOOLEAN'); md.operation='INTERSECT'; md.solver='EXACT'; md.object=cut
    dg=bpy.context.evaluated_depsgraph_get(); dg.update()
    me=c.evaluated_get(dg).to_mesh(); bm=bmesh.new(); bm.from_mesh(me); v=abs(bm.calc_volume()); bm.free()
    c.evaluated_get(dg).to_mesh_clear(); d=c.data; bpy.data.objects.remove(c,do_unlink=True); bpy.data.meshes.remove(d)
    return v/mm**3
for sx in (1,-1):
  for sy in (1,-1):
    tag=("av" if sx>0 else "ar")+("G" if sy>0 else "D"); x,y=sx*350,sy*260
    bm=bmesh.new()
    for (r,z0,z1) in ((103,0,125),(57,125,157)):
        res=bmesh.ops.create_cone(bm,cap_ends=True,segments=64,radius1=r*mm,radius2=r*mm,depth=(z1-z0)*mm)
        bmesh.ops.translate(bm,verts=res['verts'],vec=Vector((x,y,(z0+z1)/2))*mm)
    me=bpy.data.meshes.new("_bal"); bm.to_mesh(me); bm.free()
    cut=bpy.data.objects.new("_bal",me); coll.objects.link(cut)
    hits=[]
    for o in objs2:
        if f"castor_{tag}" in o.name: continue
        cs=[o.matrix_world@Vector(c) for c in o.bound_box]
        lo=[min(c[i] for c in cs)/mm for i in range(3)]; hi=[max(c[i] for c in cs)/mm for i in range(3)]
        if hi[0]<x-103 or lo[0]>x+103 or hi[1]<y-103 or lo[1]>y+103 or lo[2]>157: continue
        v=inter(cut,o)
        if v>1: hits.append(f"{o.name}:{v/1000:.0f}cm3")
    bpy.data.objects.remove(cut,do_unlink=True); bpy.data.meshes.remove(me)
    print("  ", tag, hits)
