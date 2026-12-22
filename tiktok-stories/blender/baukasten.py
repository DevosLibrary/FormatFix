"""Block-Welt-Baukasten: rendert skurrile Szenen aus kurzen JSON-Beschreibungen.

  python3 baukasten.py szenen/bett.json --out bett.mp4            (pip install bpy)
  python3 baukasten.py szenen/bett.json --still 2.0 --out bild.png (ein Testbild bei 2,0 s)
  python3 baukasten.py szenen/bett.json --gpu --res 100 --samples 48 --out bett.mp4

Alles Animierbare ist entweder eine Zahl oder [[sekunde, wert], [sekunde, wert], ...].
Uebersicht aller Moeglichkeiten: ANLEITUNG.md
"""
import argparse, glob, json, math, os, random, shutil, subprocess, sys, tempfile
import bpy, bmesh
from mathutils import Vector

FPS = 24
CAM = None


def ffmpeg():
    """ffmpeg aus dem System, sonst das mitinstallierte aus imageio-ffmpeg."""
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


# ------------------------------------------------------------ Material/Mesh
def rgb(h):
    h = h.lstrip("#")
    return tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


_mats, _meshes = {}, {}


def mat(color, rough=0.38, emit=0.0, coat=0.35):
    k = (color, rough, emit, coat)
    if k not in _mats:
        m = bpy.data.materials.new(f"{color}_{emit}")
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        c = (*rgb(color), 1)
        b.inputs["Base Color"].default_value = c
        b.inputs["Roughness"].default_value = rough
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.2
        if emit:
            b.inputs["Emission Color"].default_value = c
            b.inputs["Emission Strength"].default_value = emit
        _mats[k] = m
    return _mats[k]


def neon(color, strength=4.0):
    return mat(color, 0.4, strength, 0.0)


def link(o, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    bpy.context.scene.collection.objects.link(o)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    return o


def node(loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    return link(bpy.data.objects.new("knoten", None), parent, loc, rot)


def box(size, loc, material, parent=None, r=None, rot=(0, 0, 0), nur_laengs=False):
    """Quader in echter Groesse mit rund gefasten Kanten (r = Radius)."""
    if r is None:
        r = min(0.06, min(size) * 0.22)
    k = (tuple(round(v, 3) for v in size), material.name, r, nur_laengs)
    if k not in _meshes:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=size, verts=bm.verts)
        if r > 0.004:
            ed = [e for e in bm.edges if not nur_laengs or abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-4]
            bmesh.ops.bevel(bm, geom=ed, offset=r, segments=3, profile=0.5, affect="EDGES")
            for f in bm.faces:
                f.smooth = True
            for e in bm.edges:
                e.smooth = e.calc_face_angle(0) < math.radians(40)
        me = bpy.data.meshes.new("quader")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material)
        _meshes[k] = me
    return link(bpy.data.objects.new("quader", _meshes[k]), parent, loc, rot)


def text(s, size, loc, material, parent=None, rot=(0, 0, 0), to_cam=False):
    cu = bpy.data.curves.new("text", "FONT")
    cu.body, cu.size, cu.extrude, cu.bevel_depth = str(s), size, 0.03 * size, 0.012 * size
    cu.align_x = cu.align_y = "CENTER"
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts", "Poppins-ExtraBold.ttf")
    if os.path.exists(f):
        cu.font = bpy.data.fonts.load(os.path.abspath(f), check_existing=True)
    cu.materials.append(material)
    o = link(bpy.data.objects.new("text", cu), parent, loc, rot)
    if to_cam:
        c = o.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = CAM, "TRACK_Z", "UP_Y"
    return o


# ------------------------------------------------------------ Animation
def keys(v):
    return [(float(t), float(x)) for t, x in v] if isinstance(v, (list, tuple)) else [(0.0, float(v))]


def anim(o, path, idx, v, fn=lambda x: x, linear=False):
    ks = keys(v)
    vec = getattr(o, path)
    if len(ks) == 1:
        vec[idx] = fn(ks[0][1])
        return
    for t, x in ks:
        vec[idx] = fn(x)
        o.keyframe_insert(path, index=idx, frame=t * FPS + 1)
    if linear:
        for fc in curves(o):
            if fc.data_path == path and fc.array_index == idx:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"


def curves(o):
    ad = o.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves"):
        return act.fcurves
    return act.layers[0].strips[0].channelbag(ad.action_slot).fcurves


def drive(o, path, idx, expr):
    d = o.driver_add(path, idx).driver
    d.type, d.expression = "SCRIPTED", expr


def wave(f, ph, amp, gate="1"):
    return f"sin(frame*{f:.4f}+{ph:.3f})*{amp:.3f}*{gate}"


class Path:
    """Weg am Boden: [[sek, x, y], ...]. Liefert Lauf-Takt passend zur Beinlaenge."""

    def __init__(self, pts):
        self.p = [tuple(map(float, q)) for q in pts]

    def apply(self, root, heading=None):
        for i in (0, 1):
            anim(root, "location", i, [[q[0], q[i + 1]] for q in self.p] if len(self.p) > 1 else self.p[0][i + 1],
                 linear=True)
        if heading is not None:
            root.rotation_euler[2] = math.radians(heading)
            return
        prev, first = 0.0, True
        for a, b in zip(self.p, self.p[1:]):
            if math.hypot(b[1] - a[1], b[2] - a[2]) < 0.01:
                continue
            h = math.atan2(-(b[1] - a[1]), b[2] - a[2])
            if not first:
                h = prev + (h - prev + math.pi) % (2 * math.pi) - math.pi
                root.rotation_euler[2] = prev
                root.keyframe_insert("rotation_euler", index=2, frame=a[0] * FPS - 5)
            root.rotation_euler[2] = h
            root.keyframe_insert("rotation_euler", index=2, frame=a[0] * FPS + (1 if first else 7))
            prev, first = h, False

    def gait(self, leg, amp):
        """-> (Frequenz, Gate-Ausdruck): Beine schwingen nur, solange gelaufen wird."""
        dist, t0, t1, dur = 0.0, None, 0.0, 0.0
        for a, b in zip(self.p, self.p[1:]):
            d = math.hypot(b[1] - a[1], b[2] - a[2])
            if d > 0.01:
                dist, dur = dist + d, dur + b[0] - a[0]
                t0 = a[0] if t0 is None else t0
                t1 = b[0]
        if not dist:
            return 0.0, "0"
        f = 2 * math.pi * (dist / dur / FPS) / (4 * max(leg, 0.2) * math.sin(amp))
        return f, f"min(1,max(0,(frame-{t0 * FPS:.0f})/5))*min(1,max(0,({t1 * FPS:.0f}-frame)/5))"


# ------------------------------------------------------------ Koerperteile
def face(parent, w, z, y, mood="neutral", s=1.0, talk=False):
    """Gesicht an der +Y-Seite eines beliebigen Objekts."""
    dark, white = mat("#15151c", 0.2), mat("#ffffff", 0.3)
    for sx in (-1, 1):
        x = sx * w * 0.24
        if mood == "sleep":
            box((0.13 * s, 0.03, 0.03 * s), (x, y, z), dark, parent, 0.008)
        elif mood == "shock":
            box((0.17 * s, 0.03, 0.2 * s), (x, y, z), white, parent, 0.012)
            box((0.06 * s, 0.03, 0.07 * s), (x, y + 0.015, z), dark, parent, 0.008)
        else:
            box((0.09 * s, 0.03, 0.14 * s), (x, y, z), dark, parent, 0.012)
            box((0.03 * s, 0.02, 0.04 * s), (x + 0.018 * s, y + 0.012, z + 0.035 * s), white, parent, 0.004)
        if mood == "angry":
            box((0.16 * s, 0.03, 0.035 * s), (x, y, z + 0.13 * s), dark, parent, 0.008, (0, sx * -0.4, 0))
        if mood == "sad":
            box((0.16 * s, 0.03, 0.035 * s), (x, y, z + 0.13 * s), dark, parent, 0.008, (0, sx * 0.4, 0))
            tear = box((0.06 * s, 0.03, 0.1 * s), (x, y + 0.01, z - 0.12 * s), neon("#4db8ff", 0.8), parent, 0.012)
            drive(tear, "location", 2, f"{z - 0.1 * s:.3f}-((frame*0.05+{sx * 0.25 + 1})%1)*{0.3 * s:.3f}")
    m = z - 0.18 * s
    if talk:
        o = box((0.2 * s, 0.03, 0.05 * s), (0, y, m - 0.02 * s), dark, parent, 0.008)
        drive(o, "scale", 2, "1+2*abs(sin(frame*0.55))")
    elif mood == "sad":
        box((0.13 * s, 0.03, 0.035 * s), (0, y, m), dark, parent, 0.008)
        for sx in (-1, 1):
            box((0.07 * s, 0.03, 0.035 * s), (sx * 0.08 * s, y, m - 0.02 * s), dark, parent, 0.008, (0, sx * 0.7, 0))
    elif mood == "shock":
        box((0.11 * s, 0.03, 0.13 * s), (0, y, m - 0.02 * s), dark, parent, 0.012)
    elif mood == "happy":
        box((0.17 * s, 0.03, 0.035 * s), (0, y, m - 0.02 * s), dark, parent, 0.008)
        for sx in (-1, 1):
            box((0.07 * s, 0.03, 0.035 * s), (sx * 0.1 * s, y, m), dark, parent, 0.008, (0, sx * -0.7, 0))
    else:
        box((0.13 * s, 0.03, 0.03 * s), (0, y, m), dark, parent, 0.008)


def chain(parent, z0, length, width, material, sway=0.0, n=10, ph=0.0):
    """Biegsamer, beliebig langer (animierbarer) Hals. Gibt den Endknoten zurueck."""
    cur = node((0, 0, z0), parent)
    for i in range(n):
        seg = box((width, width, 1), (0, 0, 0), material, cur, 0.06, nur_laengs=True)
        anim(seg, "scale", 2, length, lambda L: max(L, 0.02) / n * 1.12)
        anim(seg, "location", 2, length, lambda L: L / n / 2)
        nxt = node((0, 0, 0), cur)
        anim(nxt, "location", 2, length, lambda L: L / n)
        if sway:
            drive(nxt, "rotation_euler", 0, wave(0.09, ph - i * 0.35, sway / n))
            drive(nxt, "rotation_euler", 1, wave(0.13, ph * 2 - i * 0.45, sway / n))
        cur = nxt
    return cur


def limb(parent, loc, length, w, mats, foot=True):
    """Arm/Bein ab Gelenk nach unten, Laenge animierbar. mats = (oben, Ende)."""
    piv = node(loc, parent)
    seg = box((w, w, 1), (0, 0, 0), mats[0], piv, min(0.06, w * 0.25), nur_laengs=True)
    end = 0.14 if foot else 0.2
    anim(seg, "scale", 2, length, lambda L: max(L - end * 0.7, 0.01))
    anim(seg, "location", 2, length, lambda L: -(L - end * 0.7) / 2)
    e = box((w * 1.12, w * (1.5 if foot else 1.0), end), (0, w * 0.2 if foot else 0, 0), mats[1], piv)
    anim(e, "location", 2, length, lambda L: -L + end / 2)
    return piv


SHIRTS = ["#2f7bff", "#ff4d5e", "#1fc77a", "#ffc72e", "#9a55ff", "#28d3f0", "#ff8a2b", "#f4f4f8", "#ff4fa8"]
PANTS = ["#2b3350", "#24398a", "#5b4038", "#3d4660", "#4a4f68"]
SKINS = ["#ffd9b0", "#eab27c", "#c98a50", "#8f5a34", "#f6c492"]
HAIRS = ["#3b2314", "#17141c", "#a0522d", "#f0c070", "#d8562a", "#6b3e26", "#ff5fc4"]
NEONS = ["#19e3ff", "#ff3fb4", "#a45bff", "#3dffa2"]


def person(root, a, rng, path):
    """Figur mit frei verlaengerbarem Hals, Armen, Beinen, Kopf. Blickt nach +Y."""
    skin = mat(a.get("haut", rng.choice(SKINS)), 0.5)
    shirt = mat(a.get("shirt", rng.choice(SHIRTS)))
    pants = mat(a.get("hose", rng.choice(PANTS)))
    hair = mat(a.get("haare", rng.choice(HAIRS)), 0.5)
    shoe = mat("#f2f3f8")
    pose, ph = a.get("pose", "stand"), rng.uniform(0, 6)
    leg, arm = a.get("beine", 0.72), a.get("arme", 0.74)
    leg0 = max(x for _, x in keys(leg))
    body = node((0, 0, 0), root)
    anim(body, "location", 2, 0.12 if pose == "sit" else leg)
    box((0.8, 0.44, 0.74), (0, 0, 0.37), shirt, body, 0.07)
    box((0.3, 0.03, 0.1), (0, 0.225, 0.5), neon(rng.choice(NEONS), 1.6), body)  # Leuchtstreifen
    neck = a.get("hals", 0.06)
    tip = chain(body, 0.72, neck, 0.24, skin, a.get("schwanken", 0.5 if max(x for _, x in keys(neck)) > 0.5 else 0),
                n=14 if max(x for _, x in keys(neck)) > 0.5 else 1, ph=ph)
    head = node((0, 0, 0), tip)
    for i in range(3):
        anim(head, "scale", i, a.get("kopf", 1))
    box((0.56, 0.54, 0.54), (0, 0, 0.27), skin, head, 0.075)
    box((0.62, 0.6, 0.18), (0, -0.01, 0.54), hair, head, 0.06)
    box((0.62, 0.16, 0.42), (0, -0.24, 0.36), hair, head, 0.05)
    box((0.3, 0.12, 0.12), (rng.choice((-.14, .14)), 0.26, 0.5), hair, head, 0.04)
    face(head, 0.56, 0.29, 0.272, a.get("laune", rng.choice(["neutral", "happy", "happy"])),
         talk=a.get("spricht", False))
    amp = 0.55
    f, gate = path.gait(leg0, amp)
    for i, sx in enumerate((-1, 1)):
        sh = limb(body, (sx * 0.54, 0, 0.68), arm, 0.25, (shirt, skin), foot=False)
        hip = limb(body, (sx * 0.2, 0, 0.02), leg, 0.33, (pants, shoe))
        p = ph + i * math.pi
        if pose == "sit":
            hip.rotation_euler[0], sh.rotation_euler[0] = math.radians(88), math.radians(35)
        elif pose == "panik":
            sh.rotation_euler[1] = sx * -0.35
            drive(sh, "rotation_euler", 0, "2.9+" + wave(0.9, p, 0.35))
        elif pose == "winken" and sx > 0:
            sh.rotation_euler[0] = 0
            drive(sh, "rotation_euler", 1, "-2.6+" + wave(0.5, 0, 0.35))
        elif pose != "schlaf":
            drive(sh, "rotation_euler", 0, wave(f, p, amp, gate) if f else wave(0.06, p, 0.05))
        if f and pose != "sit":
            drive(hip, "rotation_euler", 0, wave(f, p + math.pi, amp, gate))
    if "zahl" in a:
        text(a["zahl"], 0.55, (0, 0.95, 0.75) if pose == "schlaf" else (0, 0, 1.05), neon("#ffffff", 3), head, to_cam=True)
    return body


# ------------------------------------------------------------ Dinge (Blick nach +Y, Boden = z 0)
def _bett(p, a, rng):
    wood, cloth = mat("#a8683c", 0.5), mat(a.get("farbe", "#3a6bff"), 0.7)
    box((1.7, 2.7, 0.28), (0, 0, 0.2), wood, p, 0.06)
    box((1.6, 2.5, 0.28), (0, 0, 0.46), mat("#fbfbff", 0.7), p, 0.09)
    box((1.8, 0.16, 1.25), (0, -1.38, 0.68), wood, p, 0.06)
    box((1.8, 0.14, 0.7), (0, 1.36, 0.42), wood, p, 0.06)
    box((1.55, 0.05, 0.05), (0, -1.29, 1.18), neon("#ff3fb4", 3), p)
    box((1.05, 0.55, 0.18), (0, -0.98, 0.66), mat("#ffffff", 0.8), p, 0.08)
    if a.get("mitfahrer"):
        d = box((1.62, 1.6, 0.52), (0, 0.45, 0.72), cloth, p, 0.14)
        box((1.64, 0.3, 0.54), (0, -0.28, 0.73), mat("#ffffff", 0.7), p, 0.12)
        drive(d, "scale", 2, "1+sin(frame*0.12)*0.05")
    return dict(w=1.5, l=2.4, h=0.72, face=(1.7, 0.53, 1.44), lie=(0, 0.45, 0.62))


def _kuehlschrank(p, a, rng):
    m, grip = mat(a.get("farbe", "#d9f3ff"), 0.25), mat("#5b6b80", 0.2)
    door = node((-0.55, 0.3, 0), p)
    if "tuer" in a:  # Tuer offen: Winkel in Grad, animierbar
        box((1.1, 0.75, 2.1), (0, -0.1, 1.05), m, p, 0.08)
        box((0.92, 0.04, 1.85), (0, 0.27, 1.05), neon("#fff6d8", 2.5), p, 0.01)
        for z in (0.55, 0.95, 1.35, 1.72):
            box((0.92, 0.16, 0.04), (0, 0.34, z), mat("#9fb4c8"), p)
        for x, z, c in ((-0.25, 0.66, "#ff4d5e"), (0.2, 1.05, "#1fc77a"), (-0.1, 1.45, "#ffc72e")):
            box((0.16, 0.12, 0.2), (x, 0.36, z), mat(c), p)
        anim(door, "rotation_euler", 2, a["tuer"], math.radians)
        box((1.1, 0.12, 2.1), (0.55, 0.13, 1.05), m, door, 0.05)
        box((0.07, 0.09, 0.42), (0.98, 0.23, 1.1), grip, door)
        return dict(w=0.9, l=0.7, h=2.1, face=None)
    box((1.1, 0.95, 2.1), (0, 0, 1.05), m, p, 0.1)
    box((1.0, 0.03, 0.025), (0, 0.48, 1.3), mat("#5b6b80"), p)
    for z in (0.95, 1.72):
        box((0.07, 0.09, 0.42), (0.46, 0.51, z), grip, p)
    box((0.9, 0.03, 0.05), (0, 0.48, 0.12), neon("#19e3ff", 4), p)
    return dict(w=0.9, l=0.7, h=2.1, face=(0.95, 1.72, 0.49))


def _sofa(p, a, rng):
    m = mat(a.get("farbe", "#ff5a7a"), 0.7)
    box((2.4, 1.0, 0.45), (0, 0, 0.32), m, p, 0.12)
    box((2.4, 0.32, 1.1), (0, -0.45, 0.65), m, p, 0.13)
    for sx in (-1, 1):
        box((0.32, 1.05, 0.75), (sx * 1.15, 0, 0.45), m, p, 0.12)
    return dict(w=2.1, l=0.8, h=0.55, face=(1.5, 0.95, -0.285))


def _klo(p, a, rng):
    m = mat("#ffffff", 0.15, coat=0.8)
    box((0.55, 0.6, 0.45), (0, 0, 0.22), m, p, 0.14)
    box((0.75, 0.9, 0.16), (0, 0.05, 0.5), m, p, 0.07)
    box((0.8, 0.3, 0.75), (0, -0.48, 0.85), m, p, 0.08)
    box((0.5, 0.04, 0.05), (0, -0.32, 1.1), neon("#3dffa2", 3), p)
    return dict(w=0.6, l=0.6, h=0.6, face=(0.55, 0.3, 0.31))


def _haus(p, a, rng):
    m = mat(a.get("farbe", "#ffb35c"))
    box((3.4, 3.0, 2.8), (0, 0, 1.4), m, p, 0.1)
    roof = mat("#d8434e")
    for i in range(4):
        box((3.9 - i * 0.95, 3.4, 0.4), (0, 0, 2.95 + i * 0.36), roof, p, 0.08)
    box((0.8, 0.1, 1.2), (0, 1.5, 0.62), mat("#6d3f28"), p)
    for sx in (-1, 1):
        box((0.8, 0.08, 0.8), (sx * 0.95, 1.5, 1.85), neon("#ffd98a", 1.5), p)
        box((0.3, 0.06, 0.34), (sx * 0.95, 1.55, 1.85), mat("#15151c"), p)
    box((3.5, 0.06, 0.06), (0, 1.52, 2.62), neon("#19e3ff", 4), p)
    return dict(w=2.6, l=2.2, h=4.3, face=None if not a.get("gesicht") else (3.2, 1.9, 1.62))


def _auto(p, a, rng):
    paint, black = mat(a.get("farbe", rng.choice(SHIRTS)), 0.18, coat=1.0), mat("#14151d", 0.6)
    box((1.9, 4.2, 0.75), (0, 0, 0.75), paint, p, 0.16)
    box((1.65, 2.2, 0.7), (0, -0.25, 1.4), mat("#1b2a48", 0.08, coat=1.0), p, 0.16)
    box((1.68, 1.8, 0.12), (0, -0.25, 1.75), paint, p, 0.05)
    if not a.get("beine"):
        for sx in (-1, 1):
            for y in (-1.3, 1.3):
                box((0.28, 0.78, 0.78), (sx * 0.9, y, 0.4), black, p, 0.13)
    for sx in (-1, 1):
        box((0.4, 0.06, 0.2), (sx * 0.62, 2.1, 0.85), neon("#fff3c4", 4), p)
        box((0.45, 0.06, 0.12), (sx * 0.62, -2.1, 0.85), neon("#ff2f4a", 3), p)
    box((1.6, 3.4, 0.05), (0, 0, 0.36), neon("#a45bff", 2.5), p)  # Unterbodenlicht
    return dict(w=1.6, l=3.0, h=1.8, face=None)


def _banane(p, a, rng):
    y = mat(a.get("farbe", "#ffd92e"))
    for i in range(7):
        t = (i - 3) / 3
        box((0.62 - abs(t) * 0.2, 0.62 - abs(t) * 0.2, 0.46), (0, -0.55 * t * t + 0.2, 0.3 + i * 0.36), y, p, 0.12,
            (0.4 * t, 0, 0))
    box((0.2, 0.2, 0.3), (0, -0.45, 2.75), mat("#6b4a1e"), p, 0.05, (0.5, 0, 0))
    return dict(w=0.35, l=0.3, h=2.7, face=(0.6, 1.5, 0.53))


def _stuhl(p, a, rng):
    m = mat(a.get("farbe", "#c98a50"), 0.5)
    box((0.95, 0.9, 0.16), (0, 0, 0.12), m, p)
    box((0.95, 0.16, 1.15), (0, -0.4, 0.72), m, p, 0.06)
    if a.get("haare"):
        h = mat(a["haare"], 0.5)
        box((1.0, 0.24, 0.2), (0, -0.4, 1.32), h, p, 0.06)
        box((0.4, 0.1, 0.16), (0.18, -0.3, 1.2), h, p, 0.04)
    return dict(w=0.85, l=0.6, h=0.2, top=1.45, face=(0.75, 0.88, -0.31))


def _lampe(p, a, rng):
    box((0.7, 0.7, 0.12), (0, 0, 0.08), mat("#2a2f4a", 0.3), p)
    box((0.1, 0.1, 1.5), (0, 0, 0.8), mat("#2a2f4a", 0.3), p)
    box((0.85, 0.85, 0.7), (0, 0, 1.75), neon(a.get("farbe", "#ffcf7a"), 1.6), p, 0.12)
    return dict(w=0.5, l=0.5, h=2.1, face=(0.75, 1.82, 0.435))


def _tisch(p, a, rng):
    m = mat(a.get("farbe", "#e0a060"), 0.45)
    box((2.0, 1.2, 0.34), (0, 0, 0.18), m, p, 0.07)
    return dict(w=1.8, l=1.25, h=0.35, face=(0.9, 0.23, 0.61))


def _toaster(p, a, rng):
    box((0.9, 0.55, 0.65), (0, 0, 0.33), mat(a.get("farbe", "#ff6b6b"), 0.2), p, 0.12)
    for y in (-0.12, 0.12):
        t = box((0.55, 0.12, 0.45), (0, y, 0.72), mat("#d9964a", 0.8), p, 0.05)
        drive(t, "location", 2, f"0.62+0.22*abs(sin(frame*0.16+{y * 5}))")
    return dict(w=0.6, l=0.4, h=0.7, face=(0.55, 0.42, 0.29))


def _fernseher(p, a, rng):
    box((1.9, 0.35, 1.25), (0, 0, 0.72), mat("#20243c", 0.25), p, 0.08)
    box((1.68, 0.04, 1.03), (0, 0.17, 0.74), neon(a.get("farbe", "#2f8cff"), 0.9), p, 0.03)
    return dict(w=1.3, l=0.3, h=1.35, face=(1.0, 0.85, 0.2))


def _schrank(p, a, rng):
    m = mat(a.get("farbe", "#a8683c"), 0.45)
    box((1.8, 0.8, 2.7), (0, 0, 1.36), m, p, 0.08)
    box((0.03, 0.03, 2.5), (0, 0.4, 1.36), mat("#5e3820"), p)
    for sx in (-1, 1):
        box((0.07, 0.1, 0.35), (sx * 0.14, 0.43, 1.3), mat("#ffd36b", 0.2), p)
    return dict(w=1.6, l=0.7, h=2.7, face=(1.5, 2.1, 0.41))


def _matte(p, a, rng):
    box((2.4, 1.6, 0.12), (0, 0, 0.06), mat(a.get("farbe", "#b0733f"), 0.9), p, 0.05)
    up = node((0, 0.12, 0.12), p, (math.radians(90), 0, 0))
    face(up, 0.8, 0.0, 0.0, a.get("laune", "sad"), 1.6)
    if a.get("haare"):
        box((1.0, 0.2, 0.2), (0, -0.62, 0.16), mat(a["haare"], 0.5), p, 0.06)
    return dict(w=2, l=1, h=0.12, face=None)


def _pfuetze(p, a, rng):
    for sz, loc in (((1.9, 1.3, 0.02), (0, 0, -0.012)), ((1.2, 0.9, 0.02), (0.8, 0.5, -0.014)), ((1.0, 0.85, 0.02), (-0.8, -0.4, -0.016))):
        box(sz, loc, mat("#4db8ff", 0.03, coat=1.0), p, 0.4, nur_laengs=True)
    return dict(w=1, l=1, h=0.05, face=None)


def _zettel(p, a, rng):
    box((1.5, 0.05, 1.3), (0, 0, 1.5), mat("#fff6c9", 0.7), p, 0.02)
    lines = a.get("text", "").split("|")
    for i, t in enumerate(lines):
        text(t, 0.24, (0, 0.05, 1.5 + (len(lines) - 1) * 0.16 - i * 0.32), mat("#1c1f33"), p, (math.pi / 2, 0, math.pi))
    return dict(w=1, l=0.1, h=2.2, face=None)


DINGE = dict(stuhl=_stuhl, lampe=_lampe, tisch=_tisch, toaster=_toaster, fernseher=_fernseher, schrank=_schrank,
             matte=_matte, pfuetze=_pfuetze, zettel=_zettel, bett=_bett, kuehlschrank=_kuehlschrank, sofa=_sofa, klo=_klo, haus=_haus, auto=_auto, banane=_banane)


def thing(root, a, rng, path):
    """Beliebiges Ding, auf Wunsch mit Beinen, Armen, Gesicht und Mitfahrer."""
    body = node((0, 0, 0), root)
    info = DINGE[a["ding"]](body, a, rng)
    leg = a.get("beine", 0)
    legmax = max(x for _, x in keys(leg))
    skin, shoe = mat(a.get("haut", "#ffd9b0"), 0.5), mat(a.get("schuhe", "#ff3f5f"))
    if legmax > 0:
        anim(body, "location", 2, leg)
        amp = 0.45
        f, gate = path.gait(legmax, amp)
        four = info["l"] > 1.2
        w = a.get("beindicke", 0.24)
        for i, sx in enumerate((-1, 1)):
            for j, sy in enumerate((-1, 1) if four else (0,)):
                hip = limb(body, (sx * info["w"] * 0.4, sy * info["l"] * 0.42, 0.12), 1, w, (skin, shoe))
                # Beine (ab 0,12 m im Koerper) wachsen mit dem Aufstehen
                for ch in hip.children:
                    ch.animation_data_clear()
                up, foot = hip.children
                anim(up, "scale", 2, leg, lambda L: max(L + 0.02, 0.01))
                anim(up, "location", 2, leg, lambda L: -(L + 0.02) / 2)
                anim(foot, "location", 2, leg, lambda L: -(L + 0.12) + 0.07)
                if f:
                    drive(hip, "rotation_euler", 0, wave(f, (i + j) * math.pi, amp, gate))
        if f:
            drive(body, "rotation_euler", 1, wave(f, 0.5, 0.045, gate))
            drive(body, "rotation_euler", 0, wave(f * 2, 0, 0.02, gate))
    if a.get("arme"):
        for i, sx in enumerate((-1, 1)):
            sh = limb(body, (sx * (info["w"] / 2 + 0.24), 0, info["h"] * 0.6), a["arme"], 0.2, (skin, skin), False)
            sh.rotation_euler[1] = sx * -0.25
            drive(sh, "rotation_euler", 0, wave(0.25, i * math.pi, 0.5))
    if a.get("gesicht") and info["face"]:
        w, z, y = info["face"]
        face(body, w, z, y, a["gesicht"], a.get("gesichtgroesse", 1.0 if w < 0.7 else 1.45), a.get("spricht", False))
    m = a.get("mitfahrer")
    if m:
        still = Path([[0, 0, 0]])
        if "lie" in info and m.get("pose", "schlaf") == "schlaf":
            m = dict(m, pose="schlaf", laune=m.get("laune", "sleep"))
            # auf dem Ruecken: Kopf zum Kissen, Gesicht nach oben
            lie = node((info["lie"][0], info["lie"][1], info["lie"][2]), body, (math.radians(72), 0, 0))
            person(lie, dict(m, beine=0.5), rng, still)
            for i in range(3 if m["laune"] == "sleep" else 0):  # Zzz
                z = text("Z", 0.35 + i * 0.13, (0.5 + i * 0.25, -1.0, 1.4 + i * 0.45), neon("#19e3ff", 3), body,
                         to_cam=True)
                drive(z, "location", 2, f"{1.4 + i * 0.45}+sin(frame*0.12-{i})*0.12")
        else:
            person(node((0, 0.05, info["h"]), body), dict(m, pose=m.get("pose", "sit")), rng, still)
    if a.get("zittern"):
        drive(body, "rotation_euler", 1, f"sin(frame*1.4)*{a['zittern']}")
    if a.get("schild"):
        text(a["schild"], 0.5, (0, 0, info.get("top", info["h"]) + 0.55), neon("#ffffff", 3), body, to_cam=True)
    return body


# ------------------------------------------------------------ Stadt
WALLS = ["#ff9fb0", "#8fe3c4", "#ffc78a", "#8ab8ff", "#ffe58a", "#c9a4f2", "#ff9479", "#f3ead6"]


def building(side, y, w, h, edge, rng, lit):
    d, fx = 7, side * edge
    box((d, w, h), (side * (edge + d / 2), y, h / 2), mat(rng.choice(WALLS), 0.6), None, 0.12)
    trim, glow = mat("#fdfdff"), neon(rng.choice(NEONS), 2.2 + 2 * lit)
    box((d + 0.4, w + 0.1, 0.4), (side * (edge + d / 2), y, h + 0.1), trim, None, 0.1)
    if rng.random() < 0.5:
        box((0.08, w * 0.94, 0.08), (fx - side * 0.24, y, h - 0.15), glow)
    glass = mat("#27406e", 0.08, coat=1.0)
    # Laden
    box((0.14, w * 0.62, 2.1), (fx, y - w * 0.1, 1.35), neon("#ffdfa0", 0.5 + lit) if rng.random() < 0.5 else glass)
    box((0.14, 1.1, 2.3), (fx, y + w * 0.36, 1.2), mat("#7a4a30"))
    col = rng.choice(SHIRTS)
    n = max(4, int(w * 0.9 / 0.7))
    for i in range(n):  # gestreifte Markise
        box((1.3, w * 0.9 / n, 0.12), (fx - side * 0.6, y - w * 0.45 + (i + 0.5) * w * 0.9 / n, 2.95),
            mat(col if i % 2 else "#ffffff", 0.6), None, 0.02, (0, side * 0.3, 0))
    if rng.random() < 0.55:  # Neonschild
        word = rng.choice(["CAFE", "KIOSK", "PIZZA", "HOTEL", "BAR", "EIS", "DÖNER", "24H", "KINO"])
        box((0.12, 0.42 * len(word) + 0.5, 0.95), (fx - side * 0.12, y, 3.75), mat("#1c1f33"), None, 0.05)
        text(word, 0.62, (fx - side * 0.22, y, 3.75), glow, None, (math.pi / 2, 0, -side * math.pi / 2))
    bays = max(2, int(w // 2.4))
    for f in range(int((h - 4.6) // 2.7)):
        for b in range(bays):
            wy, z = y - w / 2 + (b + 0.5) * w / bays, 5.6 + f * 2.7
            box((0.16, 1.3, 1.7), (fx, wy, z), trim, None, 0.04)
            box((0.2, 1.02, 1.42), (fx, wy, z),
                neon("#ffb04a", 0.8 + lit) if rng.random() < 0.1 + 0.4 * lit else glass, None, 0.02)
            box((0.34, 1.45, 0.12), (fx - side * 0.1, wy, z - 0.92), trim, None, 0.03)


def street(sc, rng, lit):
    plaza, L = sc.get("ort", "platz") == "platz", sc.get("laenge", 75)
    edge = 7.0
    box((300, 300, 0.2), (0, 60, -0.3), mat("#6fd65a", 0.9, coat=0), None, 0)
    if plaza:
        a, b = mat("#f0d9b5", 0.45), mat("#e4c69b", 0.45)
        for i, x in enumerate(range(-6, 8, 2)):
            for y in range(-14, L, 2):
                box((1.97, 1.97, 0.2), (x, y, -0.1), a if (i + y // 2) % 2 else b, None, 0.03)
    else:
        box((8.4, L + 40, 0.2), (0, L / 2, -0.14), mat("#4a5068", 0.4), None, 0)
        for y in range(-14, L, 5):
            box((0.18, 2.4, 0.02), (0, y, -0.035), mat("#ffffff"), None, 0)
        for s in (-1, 1):
            box((3.0, L + 40, 0.3), (s * 5.6, L / 2, -0.1), mat("#d9dcea", 0.6), None, 0.05)
    for s in (-1, 1):
        y = -14.0
        while y < L:
            w = rng.uniform(6.5, 9.5)
            building(s, y + w / 2, w - 0.1, rng.choice([7.5, 10.2, 10.2, 12.9, 15.6]), edge, rng, lit)
            y += w
        for y in range(-8, L, 11):
            box((0.9, 0.9, 0.5), (s * 5.7, y + 5, 0.25), mat("#fdfdff"))
            box((0.26, 0.26, 1.6), (s * 5.7, y + 5, 1.1), mat("#8a5530", 0.7))
            g = mat(rng.choice(["#35c95a", "#4fdc6a", "#27b35a"]), 0.6)
            box((1.7, 1.7, 1.3), (s * 5.7, y + 5, 2.4), g, None, 0.25)
            box((1.1, 1.1, 0.9), (s * 5.65, y + 5, 3.3), g, None, 0.2)
            pole = mat("#2a2f4a", 0.3)
            box((0.14, 0.14, 4.0), (s * 5.5, y, 2.0), pole)
            box((0.42, 0.42, 0.55), (s * 5.5, y, 4.2), neon("#ffe2a8", 3 + 4 * lit), None, 0.1)
            box((0.17, 0.17, 0.5), (s * 5.5, y, 1.2), neon(rng.choice(NEONS), 3))
    for i in range(9):  # Strassenende: Haeuserzeile und Huegel
        h = rng.uniform(8, 17)
        box((6, 6, h), (-24 + i * 6, L + 12, h / 2), mat(rng.choice(WALLS), 0.6), None, 0.12)
        for k in range(int(h // 3)):
            for dx in (-1.4, 1.4):
                box((1.2, 0.2, 1.6), (-24 + i * 6 + dx, L + 8.95, 2 + k * 3), neon("#ffb04a", 0.6 + lit) if rng.random() < 0.1 + 0.4 * lit else mat("#27406e", 0.08, coat=1.0))
    if lit:  # Lichterketten
        for y in range(2, L, 11):
            for i in range(12):
                t = (i + 0.5) / 6 - 1
                box((1.19, 0.025, 0.025), (t * 6.9, y, 5.1 + 1.3 * t * t), mat("#20243c"), None, 0, (0, -math.atan(2.6 * t / 6.9), 0))
            for i in range(13):
                t = i / 12 * 2 - 1
                box((0.13, 0.13, 0.17), (t * 6.9, y, 5.0 + 1.3 * t * t), neon(NEONS[i % 4], 5), None, 0.04)


def room(sc, rng):
    """Zimmer oder Kueche ohne Decke und Vorderwand; Rueckwand bei y=5.5, Seiten bei x=+-3.8."""
    kitchen = sc["ort"] == "kueche"
    wall = mat(sc.get("wand", "#57c7b8" if kitchen else "#6f7fe0"), 0.8, coat=0.0)
    if kitchen:
        a, b = mat("#f4f4f8", 0.25), mat("#8fb8c9", 0.25)
        for x in range(-4, 4):
            for y in range(-6, 6):
                box((0.98, 0.98, 0.2), (x + 0.5, y + 0.5, -0.1), a if (x + y) % 2 else b, None, 0.02)
    else:
        for i in range(16):
            box((0.48, 12, 0.2), (-3.75 + i * 0.5, 0, -0.1), mat(rng.choice(["#c98a55", "#bd7f4b", "#d39660"]), 0.4), None, 0.02)
        box((3.6, 2.8, 0.06), (0, 0.4, 0.03), mat("#ff7fb0", 0.9, coat=0), None, 0.025)
    trim = mat("#fdfdff")
    box((8, 0.3, 5), (0, 5.65, 2.5), wall)
    for sx in (-1, 1):
        box((0.3, 12, 5), (sx * 3.95, -0.3, 2.5), wall)
        box((0.08, 12, 0.3), (sx * 3.78, -0.3, 0.15), trim)
        box((0.06, 11, 0.06), (sx * 3.77, -0.3, 4.6), neon("#ff3fb4" if sx > 0 else "#19e3ff", 3))
    box((7.6, 0.08, 0.3), (0, 5.48, 0.15), trim)
    # Fenster mit Nachthimmel
    wx = sc.get("fenster", 1.9)
    box((2.1, 0.12, 2.0), (wx, 5.46, 2.9), trim)
    box((1.85, 0.12, 1.75), (wx, 5.43, 2.9), neon("#1a2470", 0.8), None, 0.01)
    box((0.5, 0.06, 0.5), (wx + 0.4, 5.36, 3.25), neon("#fff0c2", 1.4), None, 0.1)
    for dx, dz in ((-0.6, 0.5), (-0.3, -0.3), (0.1, 0.65), (0.65, -0.5), (-0.7, -0.6)):
        box((0.05, 0.05, 0.05), (wx + dx, 5.36, 2.9 + dz), neon("#ffffff", 3), None, 0)
    box((0.08, 0.1, 1.8), (wx, 5.36, 2.9), trim)
    box((1.9, 0.1, 0.08), (wx, 5.36, 2.9), trim)
    if kitchen:
        for i in range(3):
            x = -3.1 + i * 1.25
            box((1.2, 0.95, 1.1), (x, 4.95, 0.55), mat("#ff8f6b", 0.4), None, 0.06)
            box((0.4, 0.06, 0.06), (x, 4.44, 0.85), mat("#5b6b80", 0.2))
            box((1.2, 0.6, 0.9), (x, 5.15, 3.0), mat("#ffb35c", 0.4), None, 0.06)
        box((3.9, 1.0, 0.1), (-1.85, 4.93, 1.15), mat("#fdfdff", 0.2))
    else:
        box((1.2, 0.06, 1.5), (-2.0, 5.46, 2.9), mat("#1c1f33"), None, 0.02)
        text("ZZZ", 0.5, (-2.0, 5.4, 2.9), neon("#3dffa2", 2.5), None, (math.pi / 2, 0, 0))
    li = bpy.data.lights.new("Raumlicht", "AREA")
    li.energy, li.size, li.color = sc.get("licht", 260), 3.0, rgb("#ffd9a8")
    link(bpy.data.objects.new("Raumlicht", li), None, (0.5, -1.0, 5.2))


def night_sky(rng, lit, mond):
    """Funkelnde Sterne und ein Block-Mond weit hinter der Stadt."""
    def at(az, el, d=220):
        az, el = math.radians(az), math.radians(el)
        return d * math.sin(az) * math.cos(el), d * math.cos(az) * math.cos(el), d * math.sin(el)
    for i in range(260 if lit == 1 else 50):
        size = rng.choice([0.35, 0.35, 0.5, 0.5, 0.75, 1.1])
        st = box((size,) * 3, at(rng.uniform(-60, 60), rng.uniform(9, 75)),
                 neon(rng.choice(["#ffffff", "#ffffff", "#cfe4ff", "#ffe9c4"]), 3 if lit == 1 else 1.2), None, 0,
                 (0.6, 0.6, rng.uniform(0, 3)))
        if i % 3 == 0:
            for k in range(3):
                drive(st, "scale", k, f"0.75+sin(frame*{rng.uniform(.15, .4):.2f}+{i})*0.45")
    if lit == 1:
        m = node(at(*mond), None, (math.radians(mond[1]), 0, math.radians(-mond[0])))
        box((23, 23, 23), (0, 11, 0), neon("#fff0c2", 0.95), m, 5)
        for x, z, d in ((-4.5, 4, 5), (4.5, 5.5, 2.6), (3.6, -3.4, 6), (-5.2, -5, 3)):
            box((d, 0.8, d), (x, -0.4, z), neon("#d2ab68", 0.62), m, 0.35)


ZEITEN = {  # Horizont, Zenit, Himmelsstaerke, Sonnenfarbe, Sonnenstaerke, Neon-Anteil
    "tag": ("#e4f5ff", "#4aa0ff", 1.0, "#fff1d8", 3.6, 0.0),
    "abend": ("#ff9d8a", "#5b45c8", 0.6, "#ffb27a", 1.9, 0.6),
    "nacht": ("#4a4fc0", "#141a5c", 1.0, "#a8b8ff", 1.2, 1.0),
}


def build(sc):
    global CAM
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _mats.clear(), _meshes.clear()
    s = bpy.context.scene
    s.render.fps = FPS
    rng = random.Random(sc.get("seed", 1))
    hor, zen, sky, sunc, sune, lit = ZEITEN[sc.get("zeit", "tag")]
    w = s.world = bpy.data.worlds.new("Himmel")
    w.use_nodes = True
    nt = w.node_tree
    tc, sep, ramp = (nt.nodes.new(n) for n in ("ShaderNodeTexCoord", "ShaderNodeSeparateXYZ", "ShaderNodeValToRGB"))
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs[0])
    e = ramp.color_ramp.elements
    e[0].color, e[1].color, e[1].position = (*rgb(hor), 1), (*rgb(zen), 1), 0.6
    nt.links.new(ramp.outputs[0], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = sky
    sun = bpy.data.lights.new("Sonne", "SUN")
    sun.energy, sun.color, sun.angle = sune, rgb(sunc), 0.05
    link(bpy.data.objects.new("Sonne", sun), None, (0, 0, 0), (math.radians(52), 0, math.radians(-12)))

    k = sc.get("kamera", {})
    cd = bpy.data.cameras.new("Kamera")
    cd.lens = k.get("brennweite", 26)
    CAM = link(bpy.data.objects.new("Kamera", cd))
    s.camera = CAM
    ziel = node()
    for o, pts in ((CAM, k.get("weg", [[0, 0, -6, 2.6]])), (ziel, k.get("blick", [[0, 0, 10, 2]]))):
        for i in range(3):
            anim(o, "location", i, [[p[0], p[i + 1]] for p in pts] if len(pts) > 1 else pts[0][i + 1])
    c = CAM.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = ziel, "TRACK_NEGATIVE_Z", "UP_Y"
    hand = node()  # leichte Handkamera-Bewegung
    CAM.parent = hand
    h = k.get("handkamera", 0.025)
    for i, (f1, f2) in enumerate(((0.11, 0.27), (0.07, 0.19), (0.13, 0.31))):
        drive(hand, "location", i, f"{h}*(sin(frame*{f1}+{i})+0.6*sin(frame*{f2}+{i * 2}))")

    cd.clip_end = 1000
    innen = sc.get("ort") in ("zimmer", "kueche")
    (room(sc, rng) if innen else street(sc, rng, lit))
    if lit and not innen:
        night_sky(random.Random(sc.get("seed", 1)), lit, sc.get("mond", [9, 31]))
    pub = sc.get("publikum")  # Moebel im Kreis, alle schauen zur Mitte
    if pub:
        mx, my = pub["mitte"]
        for i in range(pub["anzahl"]):
            w = math.radians(pub.get("winkel", [0, 360])[0] + (i + 0.5) / pub["anzahl"] * (
                pub.get("winkel", [0, 360])[1] - pub.get("winkel", [0, 360])[0]))
            r = rng.uniform(*pub["radius"]) + (i % 2) * pub.get("reihe", 0)
            sc.setdefault("_mehr", []).append(dict(
                ding=pub["dinge"][i % len(pub["dinge"])], bei=[mx + r * math.sin(w), my + r * math.cos(w)],
                richtung=math.degrees(-w) + 180, beine=0.8, gesicht=rng.choice(pub.get("laune", ["neutral"])),
                zittern=pub.get("zittern", 0), farbe=rng.choice(SHIRTS + WALLS)))
    rollen = sc.get("rollen", {})
    voll = lambda d: dict(rollen.get(d.get("rolle"), {}), **d)
    for a in sc.get("figuren", []) + sc.pop("_mehr", []):
        a = voll(a)
        if a.get("mitfahrer"):
            a["mitfahrer"] = voll(a["mitfahrer"])
        path = Path(a.get("weg", [[0, *a.get("bei", [0, 0])]]))
        root = node()
        path.apply(root, a.get("richtung", None if len(path.p) > 1 else 180))
        for i in range(3):
            anim(root, "scale", i, a.get("groesse", 1))
        root.location[2] = a.get("hoehe", 0)
        (thing if "ding" in a else person)(root, a, rng, path)
    # Passanten: Werte als [min, max] werden pro Person gewuerfelt
    cr = sc.get("passanten", {})
    y0, y1 = cr.get("bereich", [4, 45])
    placed = []
    for i in range(cr.get("anzahl", 0)):
        for _ in range(60):  # Abstand halten
            x, y = rng.uniform(-4.8, 4.8), rng.uniform(y0, y1)
            if abs(x) > cr.get("mitte_frei", 0) and all(math.hypot(x - p, y - q) > 1.5 for p, q in placed):
                break
        placed.append((x, y))
        d = {key: round(rng.uniform(*v), 2) if isinstance(v, list) else v
             for key, v in cr.items() if key not in ("anzahl", "bereich", "mitte_frei", "steht", "zahl")}
        if "zahl" in cr:
            d["zahl"] = rng.choice(cr["zahl"])
        dirn = rng.choice((-1, -1, 1))
        T = sc["sekunden"]
        path = Path([[0, x, y]] if rng.random() < cr.get("steht", 0.2)
                    else [[0, x, y], [T + 1, x, y + dirn * rng.uniform(0.9, 1.5) * (T + 1)]])
        root = node()
        path.apply(root, rng.uniform(140, 220) if len(path.p) == 1 else None)
        person(root, d, rng, path)
    return s


# ------------------------------------------------------------ Rendern
GLOW = ("split[a][b];[b]curves=all='0/0 0.66/0 1/1',gblur=sigma={s}[g];"
        "[a][g]blend=all_mode=screen:all_opacity=0.55,vignette=PI/8,crop=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p")


def setup(s, a, sc):
    r = s.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1080, 1920, a.res
    r.use_persistent_data = True
    r.image_settings.file_format = "PNG"
    if sc.get("zeit", "tag") == "tag":  # knallig
        s.view_settings.view_transform = "Standard"
        s.view_settings.look = "Medium High Contrast"
    else:  # Neonfarben laufen weich aus statt auszubrennen
        s.view_settings.view_transform = "AgX"
        s.view_settings.look = "AgX - Punchy"
        s.view_settings.exposure = 0.75
    if a.engine == "EEVEE":
        r.engine = "BLENDER_EEVEE"
        return
    r.engine = "CYCLES"
    c = s.cycles
    c.samples, c.use_denoising, c.max_bounces, c.diffuse_bounces, c.glossy_bounces = a.samples, True, 4, 2, 2
    c.sample_clamp_indirect = 4
    if a.samples <= 16:  # Vorschau: schneller Entrauscher
        c.denoising_quality = c.denoising_prefilter = "FAST"
    if a.gpu:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                pr.compute_device_type = t
                pr.get_devices()
            except TypeError:
                continue
            if any(d.type == t for d in pr.devices):
                for d in pr.devices:
                    d.use = d.type == t
                c.device, c.denoising_use_gpu = "GPU", True
                print("GPU:", t)
                return
        sys.exit("Keine passende Grafikkarte gefunden - ohne --gpu starten.")


def render(sc, a, out, still=None):
    s = build(sc)
    setup(s, a, sc)
    if a.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.blend))
    glow = GLOW.format(s=round(16 * a.res / 100, 1))
    with tempfile.TemporaryDirectory() as tmp:
        s.render.filepath = os.path.join(tmp, "f_")
        s.frame_start, s.frame_end = 1, int(math.ceil(sc["sekunden"] * FPS))
        if still is not None:
            s.frame_start = s.frame_end = int(still * FPS) + 1
        bpy.ops.render.render(animation=True)
        if still is not None:
            src = ["-i", glob.glob(tmp + "/f_*.png")[0], "-frames:v", "1"]
            enc, glow = [], glow.replace("yuv420p", "rgb24")
        else:
            src = ["-framerate", str(FPS), "-i", tmp + "/f_%04d.png"]
            enc = ["-c:v", "libx264", "-crf", "15", "-preset", "slow"]
        # erst fertig schreiben, dann umbenennen: ein Abbruch hinterlaesst keinen halben Clip
        part = os.path.join(os.path.dirname(out), "_teil_" + os.path.basename(out))
        subprocess.run([ffmpeg(), "-v", "error", "-y", *src, "-vf", "format=gbrp," + glow, *enc, part], check=True)
        os.replace(part, out)
    print("fertig:", out, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("szene", help="Szene aus szenen/ oder ganze Folge aus folgen/")
    ap.add_argument("--out", required=True, help="Datei; bei einer Folge der Ordner fuer die Clips")
    ap.add_argument("--still", type=float, help="nur ein Bild bei dieser Sekunde (Folge: Anteil 0-1 je Szene)")
    ap.add_argument("--nur", type=int, nargs="+", help="Folge: nur diese Szenennummern")
    ap.add_argument("--res", type=int, default=50, help="Prozent von 1080x1920")
    ap.add_argument("--samples", type=int, default=8)
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--engine", choices=["CYCLES", "EEVEE"], default="CYCLES")
    ap.add_argument("--blend", help="Szene zusaetzlich als .blend speichern")
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    d = json.load(open(a.szene, encoding="utf-8"))
    if "scenes" not in d:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        return render(d, a, a.out, a.still)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    from render import build_timeline
    zeiten = build_timeline(d["scenes"], 1, d.get("tempo", 1.0))[1]
    os.makedirs(a.out, exist_ok=True)
    for i, (sc, (t0, t1)) in enumerate(zip(d["scenes"], zeiten), 1):
        out = os.path.join(a.out, f"{i:02d}." + ("mp4" if a.still is None else "png"))
        if (a.nur and i not in a.nur) or (not a.nur and os.path.exists(out)):
            continue
        dauer = t1 - t0 + (0.6 if i == len(zeiten) else 0)
        spec = dict(d.get("standard", {}), **sc["szene"], sekunden=dauer, rollen=d.get("rollen", {}))
        spec.setdefault("seed", i)
        print(f"Szene {i}/{len(zeiten)}: {dauer:.1f} s", flush=True)
        render(spec, a, out, None if a.still is None else a.still * dauer)


if __name__ == "__main__":
    main()
