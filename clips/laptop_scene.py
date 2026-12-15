"""
Photoreal render of the ANVIL laptop opening (clip 1), built and rendered with Blender (bpy).

Run with uv (downloads Blender's Python module the first time):
  uv run --no-project --python 3.11 --with bpy --with pillow python -I laptop_scene.py ^
      --hdri  <lebombo_4k.hdr> --wood <folder with wood_table_001_*_2k.jpg> ^
      --screens <folder with screen_001.png ... screen_064.png> --out <frames folder>

The screen frames come from laptop.html (the boot animation, captured flat).
"""

import argparse
import math
import os
import random

import bpy  # must come before bmesh/mathutils when bpy is used as a module
import bmesh
from mathutils import Quaternion, Vector
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--hdri", required=True)
ap.add_argument("--wood", required=True)
ap.add_argument("--screens", required=True)
ap.add_argument("--logo", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "mark.png"))
ap.add_argument("--out", required=True)
ap.add_argument("--frames", default="1-240", help="e.g. 1-240, or 1,60,120")
ap.add_argument("--scale", type=int, default=100, help="resolution percent of 1920x1080")
ap.add_argument("--samples", type=int, default=256)
ap.add_argument("--hdri-rot", type=float, default=120.0)
ap.add_argument("--exposure", type=float, default=0.0)
ap.add_argument("--screen-nits", type=float, default=3.0, help="screen emission strength")
ap.add_argument("--fstop", type=float, default=5.6)
ap.add_argument("--shift", type=float, default=-0.16, help="lens shift; negative puts the laptop right of centre")
ap.add_argument("--no-denoise", action="store_true")
ap.add_argument("--save", default="")
args = ap.parse_args()
for _k in ("hdri", "wood", "screens", "logo", "out"):
    setattr(args, _k, os.path.abspath(getattr(args, _k)))

os.makedirs(args.out, exist_ok=True)
TEX_DIR = os.path.join(args.out, "_tex")
os.makedirs(TEX_DIR, exist_ok=True)

# ---------------------------------------------------------------- timing
FPS = 30
DUR = 8.0
NF = int(DUR * FPS)            # frames 1..NF
POWER_T = 3.2                   # screen turns on (seconds)
POWER_F = int(round(POWER_T * FPS)) + 1
OPEN_DEG = 108.0


def t_of(f):
    return (f - 1) / FPS


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def seg(t, a, b):
    return clamp((t - a) / (b - a))


def lerp(a, b, k):
    return a + (b - a) * k


def inout(k):
    return 4 * k ** 3 if k < 0.5 else 1 - (-2 * k + 2) ** 3 / 2


def lid_angle(t):
    """Lifts gently, overshoots a little on the hinge, settles."""
    over = 1.022
    if t < 3.25:
        k = lerp(0, over, inout(seg(t, 0.8, 3.25)))
    else:
        k = lerp(over, 1.0, inout(seg(t, 3.25, 3.95)))
    return OPEN_DEG * k


# ---------------------------------------------------------------- dimensions (metres)
W, D = 0.356, 0.248             # base footprint
T = 0.0105                      # base thickness
Z0 = 0.0012                     # rubber feet lift the base off the desk
TOP = Z0 + T
H = 0.2404                      # lid height
LT = 0.0052                     # lid thickness
PIVOT = Vector((0.0, D / 2 - 0.0035, TOP + 0.0010))

# keyboard
KW = 0.284
PAD = 0.0022
GAP = 0.0019
U = (KW - 2 * PAD + GAP) / 15
ROW_F = [0.62, 1, 1, 1, 1, 1]
KH = 2 * PAD + U * sum(ROW_F) - GAP
KY1 = D / 2 - 0.021
KY0 = KY1 - KH
KX0, KX1 = -KW / 2, KW / 2
WELL_DEPTH = 0.0009

# trackpad
TPW, TPH = 0.152, 0.094
TPY1 = KY0 - 0.0135
TPY0 = TPY1 - TPH

# display inside the lid
BZ_SIDE, BZ_TOP, BZ_CHIN = 0.0065, 0.0095, 0.0165
SW = W - 2 * BZ_SIDE
SH = H - BZ_TOP - BZ_CHIN

# ---------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, NF
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
coll = scene.collection
cutters = bpy.data.collections.new("Cutters")
coll.children.link(cutters)


# ---------------------------------------------------------------- geometry helpers
def rrect(x0, y0, x1, y1, r, seg=12):
    """Rounded rectangle, CCW. r may be one radius or (bl, br, tr, tl)."""
    rs = r if isinstance(r, (tuple, list)) else (r, r, r, r)
    corners = [
        (x0 + rs[0], y0 + rs[0], rs[0], 180, 270),
        (x1 - rs[1], y0 + rs[1], rs[1], 270, 360),
        (x1 - rs[2], y1 - rs[2], rs[2], 0, 90),
        (x0 + rs[3], y1 - rs[3], rs[3], 90, 180),
    ]
    pts = []
    for cx, cy, rr, a0, a1 in corners:
        if rr <= 0:
            pts.append((cx, cy))
            continue
        for i in range(seg + 1):
            a = math.radians(lerp(a0, a1, i / seg))
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def prism_bm(pts, z0, z1, bm=None):
    bm = bm or bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for x, y in pts]
    top = [bm.verts.new((x, y, z1)) for x, y in pts]
    n = len(pts)
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    return bm


def box_bm(x0, y0, z0, x1, y1, z1, bm=None):
    return prism_bm([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, bm)


def to_obj(name, bm, mats=(), parent=None, smooth=False, collection=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    (collection or coll).objects.link(ob)
    if parent:
        ob.parent = parent
    return ob


def bevel(ob, width, segments=4, angle=40):
    m = ob.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = segments
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(angle)
    return m


def weighted(ob):
    m = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    m.keep_sharp = True
    m.weight = 100
    return m


def cutter(name, bm, mat):
    ob = to_obj(name, bm, [mat], collection=cutters)
    ob.hide_render = True
    ob.display_type = "WIRE"
    return ob


# ---------------------------------------------------------------- material helpers
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    return m, nt, bsdf


def setin(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def simple(name, color, metallic=0.0, rough=0.5, spec=0.5, coat=0.0, coat_rough=0.05):
    m, nt, b = new_mat(name)
    setin(b, "Base Color", (*color, 1))
    setin(b, "Metallic", metallic)
    setin(b, "Roughness", rough)
    setin(b, "Specular IOR Level", spec)
    setin(b, "Coat Weight", coat)
    setin(b, "Coat Roughness", coat_rough)
    return m, nt, b


def link(nt, a, b):
    nt.links.new(a, b)


def node(nt, kind, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def math_node(nt, op, a=None, b=None):
    n = node(nt, "ShaderNodeMath", operation=op)
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            link(nt, v, n.inputs[i])
    return n.outputs[0]


def top_mask(nt, thresh=0.95, sign=1):
    """1 where the object-space normal points along +Z (sign=1) or -Z (sign=-1)."""
    tc = node(nt, "ShaderNodeTexCoord")
    sep = node(nt, "ShaderNodeSeparateXYZ")
    link(nt, tc.outputs["Normal"], sep.inputs[0])
    z = sep.outputs["Z"] if sign > 0 else math_node(nt, "MULTIPLY", sep.outputs["Z"], -1.0)
    return math_node(nt, "GREATER_THAN", z, thresh), tc


def planar_image(nt, tc, image, x0, y0, sx, sy, extension="CLIP", noncolor=True):
    """Image projected in object XY: u = (x - x0)/sx, v = (y - y0)/sy (negative s flips)."""
    mp = node(nt, "ShaderNodeMapping", vector_type="POINT")
    mp.inputs["Scale"].default_value = (1 / sx, 1 / sy, 1)
    mp.inputs["Location"].default_value = (-x0 / sx, -y0 / sy, 0)
    link(nt, tc.outputs["Object"], mp.inputs["Vector"])
    tex = node(nt, "ShaderNodeTexImage", image=image, extension=extension, interpolation="Cubic")
    if noncolor:
        image.colorspace_settings.name = "Non-Color"
    link(nt, mp.outputs[0], tex.inputs["Vector"])
    return tex


def micro_bump(nt, bsdf, scale=2600, strength=0.025):
    tc = node(nt, "ShaderNodeTexCoord")
    nz = node(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 4
    link(nt, tc.outputs["Object"], nz.inputs["Vector"])
    bp = node(nt, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = 0.0002
    link(nt, nz.outputs["Fac"], bp.inputs["Height"])
    link(nt, bp.outputs["Normal"], bsdf.inputs["Normal"])
    return bp


ALU = (0.70, 0.725, 0.715)

# ---------------------------------------------------------------- textures drawn with PIL
FONT = "C:/Windows/Fonts/segoeui.ttf"
FONT_SYM = "C:/Windows/Fonts/seguisym.ttf"

ROWS = [
    ["Esc", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "Del", ("", 1, "power")],
    ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", ("Backspace", 2, "r")],
    [("Tab", 1.5), "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", ("\\", 1.5)],
    [("Caps", 1.75), "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", ("Enter", 2.25, "r")],
    [("Shift", 2.25), "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", ("Shift", 2.75, "r")],
    ["Ctrl", "Fn", ("\u229E", 1), "Alt", ("", 6), "Alt", "Ctrl", "ARROWS"],
]


def key_rects():
    """(x0, y0, x1, y1, label, align, fn_row)."""
    out = []
    ytop = KY1 - PAD
    for ri, row in enumerate(ROWS):
        rh = ROW_F[ri] * U
        units = sum((k[1] if isinstance(k, tuple) else (3 if k == "ARROWS" else 1)) for k in row)
        sc = 15 / units
        x = KX0 + PAD
        y1, y0 = ytop, ytop - rh + GAP
        for k in row:
            if k == "ARROWS":
                w = U * sc
                half = (rh - GAP) / 2 - GAP / 4
                out.append((x, y0, x + w - GAP, y0 + half, "\u25C0", "c", False))
                out.append((x + w, y1 - half, x + 2 * w - GAP, y1, "\u25B2", "c", False))
                out.append((x + w, y0, x + 2 * w - GAP, y0 + half, "\u25BC", "c", False))
                out.append((x + 2 * w, y0, x + 3 * w - GAP, y0 + half, "\u25B6", "c", False))
                x += 3 * w
                continue
            label, n, align = (k + ("",))[:3] if isinstance(k, tuple) else (k, 1, "")
            if not align:
                align = "c" if len(label) <= 1 or ri == 0 else "l"
            w = n * U * sc
            out.append((x, y0, x + w - GAP, y1, label, align, ri == 0))
            x += w
        ytop -= rh
    return out


KEYS = key_rects()


def draw_labels(path):
    pxm = 4096 / KW
    wpx, hpx = 4096, int(round(KH * pxm))
    im = Image.new("L", (wpx, hpx), 0)
    dr = ImageDraw.Draw(im)
    big = ImageFont.truetype(FONT, int(0.0027 * pxm))
    small = ImageFont.truetype(FONT, int(0.0019 * pxm))
    fn = ImageFont.truetype(FONT, int(0.00165 * pxm))
    sym = ImageFont.truetype(FONT_SYM, int(0.0022 * pxm))

    def P(x, y):
        return ((x - KX0) * pxm, (KY1 - y) * pxm)

    for x0, y0, x1, y1, label, align, fnrow in KEYS:
        if not label:
            continue
        f = fn if fnrow else (sym if label in "\u25C0\u25B2\u25BC\u25B6\u229E" else (big if len(label) == 1 else small))
        m = 0.0013
        if align == "c":
            dr.text(P((x0 + x1) / 2, (y0 + y1) / 2), label, font=f, fill=255, anchor="mm")
        elif align == "l":
            dr.text(P(x0 + m, y0 + m), label, font=f, fill=255, anchor="ld")
        else:
            dr.text(P(x1 - m, y0 + m), label, font=f, fill=255, anchor="rd")
    im.save(path)


def draw_deck(path):
    """Speaker grille holes on the top case, in base XY."""
    pxm = 4096 / W
    wpx, hpx = 4096, int(round(D * pxm))
    im = Image.new("L", (wpx, hpx), 0)
    dr = ImageDraw.Draw(im)
    pitch, rad = 0.00105, 0.00036
    for side in (-1, 1):
        gx0 = KW / 2 + 0.0085
        gx1 = gx0 + 0.0175
        xa, xb = (gx0, gx1) if side > 0 else (-gx1, -gx0)
        y = KY0 + 0.002
        row = 0
        while y < KY1 - 0.002:
            x = xa + (pitch / 2 if row % 2 else 0)
            while x < xb:
                cx, cy = (x + W / 2) * pxm, (D / 2 - y) * pxm
                r = rad * pxm
                dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
                x += pitch
            y += pitch * 0.866
            row += 1
    im.save(path)


labels_png = os.path.join(TEX_DIR, "key_labels.png")
deck_png = os.path.join(TEX_DIR, "deck_holes.png")
draw_labels(labels_png)
draw_deck(deck_png)

# ---------------------------------------------------------------- animated values
anim = []  # (socket, fn(t)) keyed per frame


def animate(sock, fn):
    anim.append((sock, fn))


def backlight(t):
    return inout(seg(t, POWER_T + 0.25, POWER_T + 1.1))


# ---------------------------------------------------------------- materials
# aluminium for the base, with speaker holes
m_base, nt, b = simple("Aluminium base", ALU, metallic=1.0, rough=0.32)
mask_top, tc = top_mask(nt)
holes_img = bpy.data.images.load(deck_png)
holes = planar_image(nt, tc, holes_img, -W / 2, -D / 2, W, D)
hm = math_node(nt, "MULTIPLY", holes.outputs["Color"], mask_top)
mix_c = node(nt, "ShaderNodeMix", data_type="RGBA")
link(nt, hm, mix_c.inputs["Factor"])
mix_c.inputs["A"].default_value = (*ALU, 1)
mix_c.inputs["B"].default_value = (0.015, 0.016, 0.016, 1)
link(nt, mix_c.outputs["Result"], b.inputs["Base Color"])
link(nt, math_node(nt, "ADD", math_node(nt, "MULTIPLY", hm, 0.35), 0.32), b.inputs["Roughness"])
bp = micro_bump(nt, b)
hb = node(nt, "ShaderNodeBump")
hb.inputs["Strength"].default_value = 0.6
hb.inputs["Distance"].default_value = 0.0004
link(nt, math_node(nt, "MULTIPLY", hm, -1.0), hb.inputs["Height"])
link(nt, bp.outputs["Normal"], hb.inputs["Normal"])
link(nt, hb.outputs["Normal"], b.inputs["Normal"])

# aluminium for the lid, with the Skevia mark inlaid (polished) on the back
m_lid, nt, b = simple("Aluminium lid", ALU, metallic=1.0, rough=0.32)
mask_back, tc = top_mask(nt)
logo_img = bpy.data.images.load(os.path.abspath(args.logo))
LS = 0.036
LW = LS * 573 / 689
logo = planar_image(nt, tc, logo_img, LW / 2, -H / 2 + LS / 2, -LW, -LS)
lm = math_node(nt, "MULTIPLY", logo.outputs["Alpha"], mask_back)
link(nt, math_node(nt, "ADD", math_node(nt, "MULTIPLY", lm, -0.26), 0.32), b.inputs["Roughness"])
mix_l = node(nt, "ShaderNodeMix", data_type="RGBA")
link(nt, lm, mix_l.inputs["Factor"])
mix_l.inputs["A"].default_value = (*ALU, 1)
mix_l.inputs["B"].default_value = (0.86, 0.88, 0.87, 1)
link(nt, mix_l.outputs["Result"], b.inputs["Base Color"])
micro_bump(nt, b)

# trackpad: glass-like, finer finish
m_pad, nt, b = simple("Trackpad", (0.66, 0.68, 0.675), metallic=0.75, rough=0.42)
micro_bump(nt, b, scale=5000, strength=0.012)

# black keyboard well; glows faintly around the keys once the backlight is on
m_well, nt, b = simple("Keyboard well", (0.008, 0.008, 0.009), rough=0.7)
setin(b, "Emission Color", (0.75, 0.88, 1.0, 1))
animate(b.inputs["Emission Strength"], lambda t: 0.03 * backlight(t))

# keycaps with printed, backlit labels
m_keys, nt, b = simple("Keycaps", (0.028, 0.03, 0.03), rough=0.48, spec=0.35)
mask_up, tc = top_mask(nt, 0.9)
lab_img = bpy.data.images.load(labels_png)
lab = planar_image(nt, tc, lab_img, KX0, KY0, KW, KH)
lmask = math_node(nt, "MULTIPLY", lab.outputs["Color"], mask_up)
mix_k = node(nt, "ShaderNodeMix", data_type="RGBA")
link(nt, lmask, mix_k.inputs["Factor"])
mix_k.inputs["A"].default_value = (0.028, 0.03, 0.03, 1)
mix_k.inputs["B"].default_value = (0.42, 0.44, 0.44, 1)
link(nt, mix_k.outputs["Result"], b.inputs["Base Color"])
setin(b, "Emission Color", (0.78, 0.9, 1.0, 1))
emis = node(nt, "ShaderNodeMath", operation="MULTIPLY")
link(nt, lmask, emis.inputs[0])
link(nt, emis.outputs[0], b.inputs["Emission Strength"])
animate(emis.inputs[1], lambda t: 2.2 * backlight(t))
micro_bump(nt, b, scale=3000, strength=0.05)

def smudges(nt, bsdf, lo=0.02, hi=0.1):
    """Faint fingerprints and wipe marks: patchy roughness on glass."""
    tc = node(nt, "ShaderNodeTexCoord")
    nz = node(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 22
    nz.inputs["Detail"].default_value = 6
    nz.inputs["Roughness"].default_value = 0.6
    link(nt, tc.outputs["Object"], nz.inputs["Vector"])
    mr = node(nt, "ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.5
    mr.inputs["From Max"].default_value = 0.72
    mr.inputs["To Min"].default_value = lo
    mr.inputs["To Max"].default_value = hi
    link(nt, nz.outputs["Fac"], mr.inputs["Value"])
    link(nt, mr.outputs["Result"], bsdf.inputs["Roughness"])


m_port = simple("Port", (0.012, 0.012, 0.013), rough=0.55)[0]
m_glass, nt, b = simple("Bezel glass", (0.003, 0.003, 0.004), rough=0.025, spec=0.5)
smudges(nt, b)
m_hinge = simple("Hinge", (0.05, 0.055, 0.055), metallic=0.8, rough=0.35)[0]
m_print = simple("Bezel print", (0.11, 0.115, 0.115), rough=0.4)[0]
m_lens = simple("Lens", (0.01, 0.015, 0.03), rough=0.02, spec=1.0)[0]
m_rubber = simple("Rubber", (0.02, 0.02, 0.02), rough=0.8)[0]

# the display: an image sequence of the boot animation, behind glass
m_screen, nt, b = simple("Display", (0.0, 0.0, 0.0), rough=0.0, spec=0.55)
first = os.path.join(os.path.abspath(args.screens), "screen_001.png")
seq = bpy.data.images.load(first)
seq.source = "SEQUENCE"
tex = node(nt, "ShaderNodeTexImage", image=seq, interpolation="Linear", extension="EXTEND")
tex.image_user.frame_duration = 64
tex.image_user.frame_start = POWER_F
tex.image_user.frame_offset = 0
tex.image_user.use_auto_refresh = True
tex.image_user.use_cyclic = False
link(nt, tex.outputs["Color"], b.inputs["Emission Color"])
setin(b, "Emission Strength", args.screen_nits)
smudges(nt, b, 0.0, 0.018)

# desk
m_desk, nt, b = simple("Desk", (0.5, 0.4, 0.3), rough=0.5, coat=0.25, coat_rough=0.18)
tc = node(nt, "ShaderNodeTexCoord")
mp = node(nt, "ShaderNodeMapping", vector_type="POINT")
mp.inputs["Scale"].default_value = (0.55, 0.55, 0.55)
mp.inputs["Rotation"].default_value = (0, 0, math.radians(90))
link(nt, tc.outputs["Object"], mp.inputs["Vector"])


def wood_map(suffix, noncolor):
    path = os.path.join(args.wood, f"wood_table_001_{suffix}_2k.jpg")
    img = bpy.data.images.load(path)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    t = node(nt, "ShaderNodeTexImage", image=img, interpolation="Cubic")
    link(nt, mp.outputs[0], t.inputs["Vector"])
    return t


link(nt, wood_map("diff", False).outputs["Color"], b.inputs["Base Color"])
link(nt, wood_map("rough", True).outputs["Color"], b.inputs["Roughness"])
nm = node(nt, "ShaderNodeNormalMap")
nm.inputs["Strength"].default_value = 0.6
link(nt, wood_map("nor_gl", True).outputs["Color"], nm.inputs["Color"])
link(nt, nm.outputs["Normal"], b.inputs["Normal"])

m_ceramic = simple("Ceramic", (0.86, 0.85, 0.82), rough=0.12, coat=0.6, coat_rough=0.03)[0]
m_coffee = simple("Coffee", (0.035, 0.016, 0.007), rough=0.04, spec=0.6)[0]

# ---------------------------------------------------------------- base
base_pts = rrect(-W / 2, -D / 2, W / 2, D / 2, 0.013, 14)
base = to_obj("Base", prism_bm(base_pts, Z0, TOP), [m_base, m_well, m_port], smooth=True)
bevel(base, 0.0019, 5)

# cut-outs: keyboard well, trackpad groove, finger notch, ports
cutter("cut well", prism_bm(rrect(KX0, KY0, KX1, KY1, 0.004, 8), TOP - WELL_DEPTH, TOP + 0.01), m_well)
cutter("cut pad", prism_bm(rrect(-TPW / 2 - 0.0004, TPY0 - 0.0004, TPW / 2 + 0.0004, TPY1 + 0.0004, 0.0074, 10),
                           TOP - 0.0014, TOP + 0.01), m_port)


def uv_sphere_bm(cx, cy, cz, rx, ry, rz, nu=32, nv=16):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=nu, v_segments=nv, radius=1.0)
    for v in bm.verts:
        v.co = Vector((cx + v.co.x * rx, cy + v.co.y * ry, cz + v.co.z * rz))
    return bm


cutter("cut notch", uv_sphere_bm(0, -D / 2 - 0.001, TOP + 0.0005, 0.034, 0.0075, 0.0034), m_base)


def port_bm(y, w, h, depth=0.007, r=None):
    r = h / 2 if r is None else r
    bm = bmesh.new()
    pts = rrect(-w / 2, -h / 2, w / 2, h / 2, r, 8)
    # profile in the YZ plane, extruded along X into the right-hand side
    bot = [bm.verts.new((W / 2 - depth, y + px, Z0 + T / 2 + pz)) for px, pz in pts]
    top = [bm.verts.new((W / 2 + 0.002, y + px, Z0 + T / 2 + pz)) for px, pz in pts]
    n = len(pts)
    bm.faces.new(bot)
    bm.faces.new(list(reversed(top)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[j], bot[i], top[i], top[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


cutter("cut usb1", port_bm(0.052, 0.0086, 0.0028), m_port)
cutter("cut usb2", port_bm(0.068, 0.0086, 0.0028), m_port)
cutter("cut jack", port_bm(0.030, 0.0036, 0.0036), m_port)

boo = base.modifiers.new("Cuts", "BOOLEAN")
boo.operation = "DIFFERENCE"
boo.operand_type = "COLLECTION"
boo.collection = cutters
try:
    boo.solver = "EXACT"
except TypeError:
    boo.solver = "MANIFOLD"
try:
    boo.material_mode = "TRANSFER"
except (AttributeError, TypeError):
    pass
weighted(base)

# rubber feet
for fx in (-W / 2 + 0.03, W / 2 - 0.03):
    for fy in (-D / 2 + 0.025, D / 2 - 0.025):
        to_obj("Foot", prism_bm(rrect(fx - 0.018, fy - 0.003, fx + 0.018, fy + 0.003, 0.003, 6), 0.0, Z0 + 0.0005),
               [m_rubber], smooth=True)

# trackpad slab
pad = to_obj("Trackpad", prism_bm(rrect(-TPW / 2, TPY0, TPW / 2, TPY1, 0.007, 10), TOP - 0.0013, TOP - 0.00012),
             [m_pad], smooth=True)
bevel(pad, 0.0005, 3)
weighted(pad)

# keycaps
kb = bmesh.new()
for x0, y0, x1, y1, *_ in KEYS:
    before = set(kb.edges)
    box_bm(x0, y0, TOP - WELL_DEPTH, x1, y1, TOP + 0.00032, kb)
    new_edges = [e for e in kb.edges if e not in before]
    bmesh.ops.bevel(kb, geom=new_edges, offset=0.0006, segments=3, profile=0.5, affect="EDGES")
keys = to_obj("Keycaps", kb, [m_keys], smooth=True)
weighted(keys)


# hinge barrel
hb = bmesh.new()
bmesh.ops.create_cone(hb, cap_ends=True, segments=40, radius1=T * 0.48, radius2=T * 0.48, depth=0.25)
for v in hb.verts:
    x, y, z = v.co
    v.co = Vector((z, D / 2 - 0.0028 + y, Z0 + T * 0.5 + x))
to_obj("Hinge", hb, [m_hinge], smooth=True)

# ---------------------------------------------------------------- lid (closed pose is local; rotates about X)
pivot = bpy.data.objects.new("Lid pivot", None)
coll.objects.link(pivot)
pivot.location = PIVOT

lid_pts = rrect(-W / 2, -H, W / 2, 0, (0.011, 0.011, 0.004, 0.004), 14)
lid = to_obj("Lid", prism_bm(lid_pts, 0, LT), [m_lid], parent=pivot, smooth=True)
bevel(lid, 0.0016, 5)
weighted(lid)


def flat_face(name, pts, z, mat, parent, uv=None):
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, z)) for x, y in pts]
    f = bm.faces.new(vs)
    bm.normal_update()
    if f.normal.z > 0:
        bmesh.ops.reverse_faces(bm, faces=[f])
    if uv:
        layer = bm.loops.layers.uv.new("UVMap")
        for loop in f.loops:
            loop[layer].uv = uv(loop.vert.co.x, loop.vert.co.y)
    return to_obj(name, bm, [mat], parent=parent)


ins = 0.0017
flat_face("Bezel", rrect(-W / 2 + ins, -H + ins, W / 2 - ins, -ins, (0.0095, 0.0095, 0.0025, 0.0025), 12),
          -0.00008, m_glass, pivot)
dy0, dy1 = -BZ_CHIN, -H + BZ_TOP   # bottom and top of the picture (top is further from the hinge)
flat_face("Display", [(-SW / 2, dy1), (SW / 2, dy1), (SW / 2, dy0), (-SW / 2, dy0)], -0.00016, m_screen, pivot,
          uv=lambda x, y: ((x + SW / 2) / SW, (y - dy0) / (dy1 - dy0)))

# webcam
cam_y = -H + BZ_TOP / 2
for r, z, mat in ((0.0013, -0.00012, m_glass), (0.00075, -0.00018, m_lens)):
    flat_face("Webcam", rrect(-r, cam_y - r, r, cam_y + r, r, 8), z, mat, pivot)
flat_face("Webcam light", rrect(0.0042 - 0.0003, cam_y - 0.0003, 0.0042 + 0.0003, cam_y + 0.0003, 0.0003, 4),
          -0.00012, m_print, pivot)

# "SKEVIA" printed on the chin
txt = bpy.data.curves.new("Chin text", "FONT")
txt.body = "SKEVIA"
txt.font = bpy.data.fonts.load("C:/Windows/Fonts/segoeuib.ttf")
txt.size = 0.0029
txt.space_character = 1.9
txt.align_x = "CENTER"
txt.align_y = "CENTER"
txt.materials.append(m_print)
txt_ob = bpy.data.objects.new("Chin text", txt)
coll.objects.link(txt_ob)
txt_ob.parent = pivot
txt_ob.location = (0, -BZ_CHIN / 2 - 0.0004, -0.00013)
txt_ob.rotation_euler = (math.pi, 0, 0)

# ---------------------------------------------------------------- desk and props
desk = bmesh.new()
box_bm(-1.6, -0.9, -0.03, 1.6, 1.1, 0.0, desk)
to_obj("Desk", desk, [m_desk])


def lathe(profile, steps=72):
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in profile]
    es = [bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
    bmesh.ops.spin(bm, geom=vs + es, cent=(0, 0, 0), axis=(0, 0, 1), angle=math.tau, steps=steps, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


mug_profile = [(0.0, 0.0), (0.036, 0.0), (0.0405, 0.0015), (0.0415, 0.004), (0.0420, 0.05), (0.0420, 0.092),
               (0.0412, 0.0950), (0.0390, 0.0950), (0.0382, 0.092), (0.0380, 0.05), (0.0375, 0.012),
               (0.034, 0.0085), (0.0, 0.0080)]
mug = to_obj("Mug", lathe(mug_profile), [m_ceramic], smooth=True)

hb = bmesh.new()
R, r, x_c = 0.026, 0.0048, 0.0355
NU, NV = 36, 18
rings = []
for i in range(NU + 1):
    u = math.radians(lerp(-80, 80, i / NU))
    c = Vector((x_c + R * math.cos(u), 0, 0.05 + R * math.sin(u)))
    tan = Vector((-math.sin(u), 0, math.cos(u)))
    nrm = Vector((math.cos(u), 0, math.sin(u)))
    side = Vector((0, 1, 0))
    rings.append([hb.verts.new(c + r * (math.cos(v) * nrm + 0.8 * math.sin(v) * side))
                  for v in (math.tau * j / NV for j in range(NV))])
for i in range(NU):
    for j in range(NV):
        k = (j + 1) % NV
        hb.faces.new((rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j]))
bmesh.ops.recalc_face_normals(hb, faces=hb.faces)
handle = to_obj("Mug handle", hb, [m_ceramic], smooth=True, parent=mug)
cb = bmesh.new()
bmesh.ops.create_circle(cb, cap_ends=True, segments=64, radius=0.0379)
for v in cb.verts:
    v.co.z = 0.074
to_obj("Coffee", cb, [m_coffee], parent=mug, smooth=True)
mug.location = (0.34, 0.31, 0)
mug.rotation_euler = (0, 0, math.radians(-150))

# ---------------------------------------------------------------- world
world = bpy.data.worlds.new("Room")
scene.world = world
world.use_nodes = True
wn = world.node_tree
bg = wn.nodes.get("Background")
env = wn.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(os.path.abspath(args.hdri))
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Rotation"].default_value = (0, 0, math.radians(args.hdri_rot))
wn.links.new(wtc.outputs["Generated"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs[0], env.inputs["Vector"])
wn.links.new(env.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.0

# ---------------------------------------------------------------- camera: slow handheld push-in
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 40
cam_data.sensor_width = 36
cam_data.clip_start = 0.01
cam_data.dof.use_dof = True
cam_data.dof.aperture_fstop = args.fstop
cam_data.shift_x = args.shift
cam_data.dof.aperture_blades = 7
cam = bpy.data.objects.new("Camera", cam_data)
coll.objects.link(cam)
scene.camera = cam
cam.rotation_mode = "QUATERNION"
focus = bpy.data.objects.new("Focus", None)
coll.objects.link(focus)
cam_data.dof.focus_object = focus

rng = random.Random(7)


def shake(n, amp, f_lo=0.12, f_hi=1.1):
    waves = [(rng.uniform(f_lo, f_hi), rng.uniform(0, math.tau), rng.uniform(0.5, 1.0)) for _ in range(n)]
    norm = sum(w[2] for w in waves)
    return lambda t: amp * sum(a * math.sin(math.tau * f * t + p) for f, p, a in waves) / norm * 1.6


sx, sy, sz = shake(5, 0.0022), shake(5, 0.0016), shake(5, 0.0018)
tx, tz = shake(4, 0.0012), shake(4, 0.0012)
roll = shake(4, math.radians(0.35))


def camera_at(t):
    c = inout(seg(t, 0.0, DUR))
    rise = inout(seg(t, 0.3, 3.3))
    target = Vector((lerp(0.0, 0.0, rise), lerp(-0.01, 0.035, rise), lerp(0.015, 0.098, rise)))
    az = math.radians(lerp(33, 21, c))
    el = math.radians(lerp(33, 17, c))
    dist = lerp(0.96, 0.885, c)
    pos = target + dist * Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    pos += Vector((sx(t), sy(t), sz(t)))
    aim = target + Vector((tx(t), 0, tz(t)))
    q = (aim - pos).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), roll(t))
    # pull focus with the lid: lid top when closed, centre of the screen once it stands up
    a = -math.radians(lid_angle(t))
    yl = -H * 0.47
    focus_pt = PIVOT + Vector((0.0, yl * math.cos(a), yl * math.sin(a)))
    return pos, q, focus_pt


for f in range(1, NF + 2):
    t = t_of(f)
    pos, q, fp = camera_at(t)
    cam.location = pos
    cam.rotation_quaternion = q
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_quaternion", frame=f)
    focus.location = fp
    focus.keyframe_insert("location", frame=f)
    pivot.rotation_euler = (-math.radians(lid_angle(t)), 0, 0)
    pivot.keyframe_insert("rotation_euler", frame=f)
    for sock, fn in anim:
        sock.default_value = fn(t)
        sock.keyframe_insert("default_value", frame=f)

# ---------------------------------------------------------------- render settings
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.refresh_devices()
for d in prefs.devices:
    d.use = d.type == "OPTIX"
scene.cycles.device = "GPU"
scene.cycles.samples = args.samples
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.008
scene.cycles.use_denoising = not args.no_denoise
scene.cycles.filter_width = 1.2
scene.cycles.denoiser = "OPENIMAGEDENOISE"
if hasattr(scene.cycles, "denoising_use_gpu"):
    scene.cycles.denoising_use_gpu = True
scene.cycles.use_animated_seed = True
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.cycles.blur_glossy = 0.5
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.5
scene.render.use_persistent_data = True
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.resolution_percentage = args.scale
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_depth = "16"
scene.view_settings.view_transform = "AgX"
for look in ("AgX - Medium High Contrast", "AgX - Base Contrast", "None"):
    try:
        scene.view_settings.look = look
        break
    except TypeError:
        continue
scene.view_settings.exposure = args.exposure

if args.save:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save))

# ---------------------------------------------------------------- render
if "-" in args.frames and "," not in args.frames:
    a, b_ = (int(x) for x in args.frames.split("-"))
    frames = range(a, b_ + 1)
else:
    frames = [int(x) for x in args.frames.split(",")]

for f in frames:
    path = os.path.join(args.out, f"frame_{f:04d}.png")
    if os.path.exists(path) and args.scale == 100:
        continue
    scene.frame_set(f)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("rendered", f, flush=True)
