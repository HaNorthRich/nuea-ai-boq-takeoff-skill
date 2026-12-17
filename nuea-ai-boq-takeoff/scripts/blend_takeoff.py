"""Measure a house .blend for a BOQ take-off — headless, read-only (never saves the file).

    Blender -b <house.blend> --factory-startup --disable-autoexec --python-exit-code 1 -P blend_takeoff.py -- --out <takeoff.json> [--skip "Car*,Tree*"]
    Blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P blend_takeoff.py -- --selftest

Prints a compact Markdown summary and writes every measure to the JSON. A construction model of the nuea-ai-blender-house
skill is read by its names contract (model-names.md): each piece's spec (`element`, `type`, `th` and the quantities the stage
counted: `count`, `length`, `area`) sorts it, and the report has one section per "<PROJ> STnn" stage. Older models follow
the older names: walls in "<PROJ> Walls", openings in "<PROJ> Openings", Roof_* parts, Str_* structure, Slab/Floor/Ceiling.
Anything else is listed under "## other" with its size, so no object is lost.
The "## Source" line, before the walls, says which kind of model it is (construction model with STnn stages, sales model, or another model).
All lengths m, areas m2, volumes m3, world space, modifiers applied.
"""
import contextlib
import fnmatch
import io
import json
import math
import os
import re
import sys
import tempfile
import unicodedata

import colorsys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
HERE = os.path.dirname(os.path.abspath(__file__))


def arg(key, default=None):
    return ARGV[ARGV.index(key) + 1] if key in ARGV else default


SKIP = [s for s in (arg("--skip", "") or "").split(",") if s] + ["Plan_*", "Ground*", "Road*", "Sky*", "Cam_*"]
HEAVY = 300_000          # faces: above this only the bounding box is measured (roof tile meshes)
r = lambda x, n=2: round(x, n)


def world_bm(o, dg):
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    ev.to_mesh_clear()
    bm.transform(o.matrix_world)
    if o.matrix_world.determinant() < 0:   # mirrored: the transform flipped every face's winding
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update()
    return bm


def bbox(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def faces(bm):
    """Face areas by direction. slope = upward faces 3..87 deg; plan = their horizontal projection."""
    d = dict(up=0.0, down=0.0, side=0.0, slope=0.0, plan=0.0)
    for f in bm.faces:
        a, nz = f.calc_area(), f.normal.z
        if nz > 0.9986:
            d["up"] += a
        elif nz < -0.9986:
            d["down"] += a
        elif abs(nz) < 0.0523:
            d["side"] += a
        elif nz > 0:
            d["slope"] += a
            d["plan"] += a * nz
        else:
            d["down"] += a
    return d


def tube_length(bm, od):
    """(length, bent) of a closed round run, island by island: a straight tube's length is its extent along its end
    cap's normal, exact for any number of sides (area ÷ π·od counted the caps, +od/2 a tube, and reads a 12-sided tube
    1.1 % short; chain loop 16 Dec). The cap is the face most nearly along the island's long diagonal. An island whose
    other faces are not all side faces (a bend, an elbow) is read by area ÷ π·od instead and marked bent."""
    bm.verts.index_update()
    root = list(range(len(bm.verts)))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for e in bm.edges:
        root[find(e.verts[0].index)] = find(e.verts[1].index)
    verts, faces = {}, {}
    for v in bm.verts:
        verts.setdefault(find(v.index), []).append(v.co)
    for f in bm.faces:
        faces.setdefault(find(f.verts[0].index), []).append(f)
    total, bent = 0.0, False
    for k, fs in faces.items():
        ps = verts[k]
        a = max(ps, key=lambda p: (p - ps[0]).length)   # a double sweep: the long diagonal in O(n)
        b = max(ps, key=lambda p: (p - a).length)
        diag = b - a
        cap = max(fs, key=lambda f: abs(f.normal.dot(diag))) if diag.length > 0 else None
        n = cap.normal if cap is not None else None
        d = [p.dot(n) for p in ps] if n is not None and n.length > 0 else []
        ends = lambda f: all(min(abs(v.co.dot(n) - min(d)), abs(v.co.dot(n) - max(d))) < 0.001 for v in f.verts)
        if d and all(abs(f.normal.dot(n)) < 0.05 or (abs(f.normal.dot(n)) > 0.95 and ends(f)) for f in fs):
            total += max(d) - min(d)   # faces along n only at the two ends: a straight run (not a square L or tee)
        else:
            total += sum(f.calc_area() for f in fs) / (math.pi * od)
            bent = True
    return total, bent


def parts(bm):
    """One row per connected piece: (longest edge, volume, z0, z1, open). A box member's longest edge is its
    length; an open piece (boundary edges) has no true volume, so its section is unreliable."""
    bm.verts.index_update()
    root = list(range(len(bm.verts)))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    for e in bm.edges:
        a, b = find(e.verts[0].index), find(e.verts[1].index)
        if a != b:
            root[a] = b
    acc = {}
    for v in bm.verts:
        row = acc.setdefault(find(v.index), [0.0, 0.0, 1e9, -1e9, False])
        row[2], row[3] = min(row[2], v.co.z), max(row[3], v.co.z)
    for e in bm.edges:
        row = acc[find(e.verts[0].index)]
        row[0] = max(row[0], e.calc_length())
        row[4] = row[4] or e.is_boundary
    for f in bm.faces:   # divergence theorem per piece
        acc[find(f.verts[0].index)][1] += f.calc_area() * f.calc_center_median().dot(f.normal) / 3
    return [(L, abs(V), z0, z1, op) for L, V, z0, z1, op in acc.values() if L > 0]


def members(pl):
    """Group pieces by cross-section: {section_cm2: [count, total_length]}. Modelled rebar is a square bar,
    so its size is the side sqrt(A): 0.36 cm2 = RB6, 1.44 cm2 = DB12."""
    g = {}
    for L, V, *_ in pl:
        a = round(V / L * 1e4, 1)
        row = g.setdefault(a, [0, 0.0])
        row[0] += 1
        row[1] += L
    return {(f"{a}cm2 bar≈{math.sqrt(a) * 10:.0f}mm" if a < 6 else f"{a}cm2"): [n, r(L)]
            for a, (n, L) in sorted(g.items())}


def run_length(pl):
    """Cornice/gutter/fascia: parallel bands stacked at several z levels share one run, so run = total / levels.
    Only for those: an architrave (two jambs + head) or a downpipe uses the total."""
    levels = {(round(p[2], 2), round(p[3], 2)) for p in pl}
    return r(sum(p[0] for p in pl) / max(1, len(levels))), len(levels)


def roof_lines(bm):
    """Lines of the sloped (upward) faces. Between two slopes: hip (convex, inclined), valley (concave), ridge
    (convex, level); coplanar splits are skipped. Edge of one slope: eave (level, slope rises from it), top edge
    (level, slope falls to it, e.g. a lean-to against a wall), rake/verge (inclined, a gable's edge)."""
    def sloped(f):
        return 0.0523 < f.normal.z < 0.9986
    sl = [f for f in bm.faces if sloped(f)]
    if not sl:
        return {}
    d = dict(eave=0.0, ridge=0.0, hip=0.0, valley=0.0, rake=0.0, top_edge=0.0)
    for e in bm.edges:
        fs = [f for f in e.link_faces if sloped(f)]
        a, b = e.verts[0].co, e.verts[1].co
        flat, L, ez = abs(a.z - b.z) < 0.01, e.calc_length(), (a.z + b.z) / 2
        if len(fs) == 2:
            if e.calc_face_angle(0.0) < math.radians(1):
                continue
            k = ("ridge" if flat else "hip") if e.is_convex else "valley"
        elif len(fs) == 1:
            k = ("eave" if fs[0].calc_center_median().z > ez else "top_edge") if flat else "rake"
        else:
            continue
        d[k] += L
    d = {k: r(v) for k, v in d.items() if v}
    d["z_eave"] = r(min(v.co.z for f in sl for v in f.verts))
    d["z_top"] = r(max(v.co.z for f in sl for v in f.verts))
    return d


OPEN_SKIP = re.compile(r"_(glass|sill|spandrel|Handles?|Panels?)$")
DOOR = re.compile(r"(^|_)(Door|D\d)", re.I)


def ancestors(o):
    p = o.parent
    while p:
        yield p
        p = p.parent


# The "## BOQ words" table of model-names.md: a piece's `element` gives how it is measured (the repo's
# tests/test_contract.py holds this map and that table equal). A new element falls through to the name rules below; unknown there too, a staged
# piece that says what it is (`th`) is listed under its stage as an item, and only a piece with no such spec lands in
# "## other" for a person to look at.
ELEMENT = {e: cls for cls, es in (
    ("structure", "concrete lean_concrete sand fill excavation plank screed soil"),   # volume
    ("rebar", "rebar ties stirrups mesh ladder rebar_row"),                      # bars by section
    ("steel", "steel batten cline rod rail"),                                    # members by section
    ("wall", "masonry"),
    ("roof", "roof_tile"),                                                       # slope, pitch, roof lines
    ("sheet", "sheet"),
    ("ceiling", "board"),
    ("finish", "plaster paint tile bed membrane wool finish termite_area"),
    ("linear", "bead skirt trim weld strip joint"),
    ("pipe", "pipe conduit flex wire termite_pipe"),
    ("item", "piece point device fitting fixture tank pump manhole counter cap_piece plate box anchor_bolt dowel"),   # counted
) for e in es.split()}


def spec_of(o):
    """The words a stage writes on a piece, its data's over the object's: element, type, th, grade, bar, count, length (m),
    area (m2) … Only plain values: arrays and name lists stay in the .blend. A count, length or area written per size as
    JSON (`{"1.5": 321.2, "2.5": 288.8}`: wire by cross-section, clips by conduit size) is kept as that dict."""
    d = {}
    for src in (o, o.data):
        if src is not None:
            for k, v in src.items():
                if k.startswith("_"):
                    continue
                if isinstance(v, str) and v.startswith(("[", "{")):   # encoded coordinate lists, or a quantity by size
                    by = by_size(v) if k in QTY else None
                    if by:
                        d[k] = by
                    continue
                if isinstance(v, (str, int, float)):
                    d[k] = r(v, 3) if isinstance(v, float) else v
    return d


def by_size(text):
    """{size: quantity} from a JSON object of at most 50 short keys and plain numbers, else None."""
    try:
        v = json.loads(text)
    except ValueError:
        return None
    if isinstance(v, dict) and 0 < len(v) <= 50 and all(isinstance(k, str) and 0 < len(k) <= 12 and num(x)
                                                         and math.isfinite(x) and x >= 0 for k, x in v.items()):
        return {k: r(x, 3) for k, x in v.items()}
    return None


def classify(o, cols, spec=None):
    n = o.name
    staged = any(STAGE.search(c) for c in cols)   # "<PROJ> ST06 Walls" is a stage, not the sales model's walls
    el = (spec or {}).get("element")
    # a word outside the contract's list on a piece the stage described (a lockset, a hinge set: words a build added)
    unlisted = staged and isinstance(el, str) and el.strip() and el not in ELEMENT and bool((spec or {}).get("th"))
    if staged and n.startswith("UN_"):   # contract opening: its frame stands for it in ## Openings
        if n.endswith("_Frame"):
            return "opening"
        if el not in ELEMENT and not (unlisted and any(num((spec or {}).get(k)) for k in QTY)):
            return None   # glass, sash, screens: part of the window unit the frame's spec names (a door's leaf, hinges,
                          # stop carry their own spec and fall through; so does an unlisted part the stage counted)
    if el in ELEMENT:
        return ELEMENT[el]
    if re.match(r"(PR|PF|PC\d*)_", n):   # paint shown on the faces; the stage's quantity sits on its *_Qty / PF_* piece
        return "finish"
    if (not staged and any(c.endswith(" Walls") for c in cols)) or re.match(r"W_", n):
        return "wall"
    if not staged and any(c.endswith(" Openings") for c in cols):
        return "trim" if n.startswith("Trim_") or n.endswith("_trim") else (None if OPEN_SKIP.search(n) else "opening")
    if n.startswith("Str_Rebar"):
        return "rebar"
    if n.startswith("Str_"):
        return "structure"
    if re.search(r"_Hip$", n):
        return "roof"
    if re.search(r"(Frame|Battens|Purlins?|Rafters?)$", n) and ("Roof" in n or "Carport" in n):
        return "steel"
    if re.search(r"Tiles$", n):
        return "tiles"
    if re.search(r"Downlight|Lamp|Light", n):
        return "lamp"
    if re.search(r"Caps$|Valleys?$|Gutter|Cornice|Fascia|Flashing|Downpipe", n):
        return "linear"
    if re.search(r"Fence|Paving|Driveway|Gate|Lawn", n):
        return "site"
    if re.search(r"Slab|Floor|Steps?$|Terrace", n):
        return "slab"
    if re.search(r"Ceiling|Soffit|Eave$", n):
        return "ceiling"
    if re.search(r"Column|Pedestal|Beam|Fillet|Post", n):
        return "column_beam"
    if re.search(r"Sheet|Carport", n):
        return "sheet"
    if re.match(r"(Clad|Tile|Splash|Skirting)", n):
        return "finish"
    if re.match(r"(Kit|Fx|Bath|Shower|Counter|Sink|Basin)", n):
        return "fixture"
    return "item" if unlisted else "other"   # after the name rules: a piece they know keeps its own measures


STAGE = re.compile(r"(?:^|\s)ST(\d{2}[a-z]?)(?:\s|$)")   # ST12b Conduit is a stage too: its letter is kept


def source(col_names, blend_dir):
    """The nuea-ai-blender-house naming is the channel's mark in the file: '<PROJ> STnn <name>' stage collections
    (construction model) or '<PROJ> Walls' / '<PROJ> Openings' (sales model). Spec files sit beside the .blend."""
    stages = sorted({m.group(1) for m in map(STAGE.search, col_names) if m})
    specs, with_table = [], 0
    if blend_dir and os.path.isdir(blend_dir):
        try:
            names = os.listdir(blend_dir)
        except OSError:
            names = []
        specs = sorted(f for f in names
                       if (fnmatch.fnmatch(f, "ST[0-9][0-9]_*_spec.md") or fnmatch.fnmatch(f, "ST[0-9][0-9][a-z]_*_spec.md")) and os.path.isfile(os.path.join(blend_dir, f)))
        for f in specs:
            try:
                with open(os.path.join(blend_dir, f), encoding="utf-8", errors="replace") as fh:
                    with_table += bool(re.search(r"^## ปริมาณ", fh.read(), re.M))
            except OSError:
                pass   # unreadable: counted as a spec without a table, the take-off goes on
    walls = {c[:-len(" Walls")] for c in col_names if c.endswith(" Walls")}
    opens = {c[:-len(" Openings")] for c in col_names if c.endswith(" Openings")}
    if stages:
        kind = "construction"
    elif walls & opens:   # the skill makes both for one project; another tool's "Exterior Walls" alone is not its mark
        kind = "sales"
    else:
        kind = "other"
    return dict(kind=kind, stages=stages, specs=len(specs), specs_with_table=with_table)


def house_spec_section(blend_dir, cols):
    """The "## House spec" line: house-spec.json in the model's folder or up to three above it (the house
    folder holds the model in Blender/<name>/), read by house_spec.py beside this script, as model_names.py finds it.
    Used only when its code is the model's <PROJ>. Returns (the checked spec or None, the line)."""
    staged = [(m, c) for c in cols for m in [STAGE.search(c)] if m]
    prefix = staged[0][1][:staged[0][0].start()].strip() if staged else ""
    folder = blend_dir
    for _ in range(4):
        if folder and os.path.isfile(os.path.join(folder, "house-spec.json")):
            break
        folder = os.path.dirname(folder) if folder else ""
    else:
        return None, ("## House spec: none beside the model (a house begun before 11 Dec 2026, or not built with "
                      "nuea-ai-blender-house): ask the user for the house's choices")
    reader = os.path.join(HERE, "house_spec.py")   # the skill's own file, by path: never one from the house folder
    if not os.path.isfile(reader):
        return None, "## House spec: not read (house_spec.py is missing beside this script: update the skill)"
    import importlib.util
    mod = importlib.util.spec_from_file_location("nuea_house_spec", reader)
    house_spec = importlib.util.module_from_spec(mod)
    mod.loader.exec_module(house_spec)
    try:
        spec = house_spec.load_file(os.path.join(folder, "house-spec.json"))
    except (house_spec.SpecError, OSError, RecursionError) as e:
        return None, "## House spec: not used, " + str(e).splitlines()[0][:160]
    if spec["code"] != prefix:
        mine = prefix if house_spec.CODE.fullmatch(prefix) else "(no stage code)"   # a collection name is free text
        return None, f"## House spec: not used, its code {spec['code']} is not this model's {mine}"
    built = {"ST" + m.group(1) for m, c in staged}
    declared = set(spec["stages"])
    line = (f"## House spec: house-spec.json · code {spec['code']} · storeys {spec['storeys']} · roof "
            f"{spec['roof']['form']} ({spec['roof']['cover']}) · features {', '.join(spec['features']) or '–'} · "
            f"outdoor {', '.join(a['key'] for a in spec['outdoor']) or '–'} · "
            f"stages declared with no pieces: {' '.join(sorted(declared - built)) or '–'} · "
            f"stages with pieces, not declared: {' '.join(sorted(built - declared)) or '–'}")
    if spec["storeys"] >= 2:
        line += f" · ⛔ {spec['storeys']} storeys: this skill takes off single-storey houses only"
    return spec, line


SOURCE_TEXT = {
    "construction_specs": "nuea-ai-blender-house construction model, built stage by stage: each stage section below "
                          "lists its pieces by element and type, with the quantities the stage counted on them (spec) "
                          "beside what the geometry measures",
    "construction":"nuea-ai-blender-house construction model, built stage by stage: read the stage quantity tables first",
    "construction_no_specs": "nuea-ai-blender-house construction model, built stage by stage, but no STnn spec files "
                             "beside the .blend: ask the user where they are, else take quantities from the measures below",
    "construction_old_specs": "nuea-ai-blender-house construction model, built stage by stage; its spec files have no "
                              "## ปริมาณ table (older format): read their quantities and cross-check with the measures below",
    "sales": "nuea-ai-blender-house sales model (Walls/Openings collections, no STnn stages): structure, rebar, pipes "
             "and wiring are not modelled",
    "other": "not made with nuea-ai-blender-house: objects are sorted by name and size only",
}


def source_line(src, known, total):
    kind = src["kind"]
    if kind == "construction" and src.get("piece_specs"):   # the model carries its own quantities (ADR-005)
        kind = "construction_specs"
    elif kind == "construction" and not src["specs_with_table"]:
        kind = "construction_old_specs" if src["specs"] else "construction_no_specs"
    stages = f" · stages {' '.join('ST' + s for s in src['stages'])}" if src["stages"] else ""
    specs = (f" · {src['specs']} spec files beside the .blend, {src['specs_with_table']} with a ## ปริมาณ table"
             if kind in ("construction", "construction_old_specs", "construction_no_specs") or src["specs"] else "")
    if kind == "construction_specs":
        specs = f" · {src['piece_specs']} pieces carry a spec"
    return f"## Source: {SOURCE_TEXT[kind]}{stages}{specs} · {known} of {total} objects recognised by name"


def outside(bvh, p, ax, sgn, zs):
    """True when rays leaving p along ±axis hit no wall at every height in zs (one height may pass a window)."""
    d = Vector((0.0, 0.0, 0.0))
    d[ax] = sgn
    return all(bvh.ray_cast(Vector((p[0], p[1], z)), d, 60.0)[0] is None for z in zs)


def wall_sides(walls, bvh):
    """ext_frac = share of the wall's length whose more-exposed face is outside (porch-side stretch of a wall counts).
    Rays at 0.3 m above the base (under sills) and 0.15 m under the top (over heads) both have to miss."""
    for w in walls:
        lo, hi = w["lo"], w["hi"]
        ax = 0 if (hi.x - lo.x) < (hi.y - lo.y) else 1
        u = 1 - ax
        zs = (lo.z + 0.3, hi.z - 0.15)
        best = 0.0
        for sgn in (-1, 1):
            miss = 0
            for k in range(10):
                p = Vector((0.0, 0.0, 0.0))
                p[u] = lo[u] + (k + 0.5) / 10 * (hi[u] - lo[u])
                p[ax] = (hi[ax] + 0.01) if sgn > 0 else (lo[ax] - 0.01)
                miss += outside(bvh, p, ax, sgn, zs)
            best = max(best, miss / 10)
        w["ext_frac"] = best
        w["ax"] = ax


def measure(skip=SKIP):
    dg = bpy.context.evaluated_depsgraph_get()
    vl = bpy.context.view_layer.objects
    rows, lights, assets, wall_polys = [], {}, {}, ([], [])
    for o in vl:
        if any(fnmatch.fnmatch(o.name, p) for p in skip):
            continue
        cols = [c.name for c in o.users_collection]
        if o.type == "LIGHT":
            k = re.sub(r"[._]\d+$", "", o.name)
            lights[k] = lights.get(k, 0) + 1
            continue
        if o.type == "EMPTY" and o.parent is None and ("asset_folder" in o or o.instance_collection):
            k = re.sub(r"[._]\d+$", "", o.name)
            assets[k] = assets.get(k, 0) + 1
            continue
        if any("asset_root" in a or "asset_folder" in a for a in ancestors(o)):
            continue
        if o.type not in ("MESH", "CURVE") or any(c.startswith(("ASSET_", "SRC_", "LIB_")) or
                                                    c.endswith(" Landscape") for c in cols):
            continue
        spec = spec_of(o)
        cls = classify(o, cols, spec)
        if cls is None:
            continue
        lo, hi = bbox(o)
        row = dict(name=o.name, cls=cls, col=next((c for c in cols if STAGE.search(c)), cols[0] if cols else ""),
                   hide_render=o.hide_render, mat=[m.name for m in o.data.materials if m][:2], lo=lo, hi=hi,
                   dims=[r(hi[i] - lo[i]) for i in range(3)])
        if spec:
            row["spec"] = spec
        if o.type == "CURVE":
            sc = sum(o.matrix_world.to_scale()) / 3
            row["length"] = r(sum(s.calc_length() for s in o.data.splines) * sc)
        nf = len(o.data.polygons) if o.type == "MESH" else 0
        if nf > HEAVY:
            row["heavy"] = nf
            rows.append(row)
            continue
        bm = world_bm(o, dg)
        row["area"] = {k: r(v) for k, v in faces(bm).items() if v > 0.005}
        if cls in ("structure", "slab", "column_beam", "rebar"):
            row["volume"] = r(abs(bm.calc_volume()), 5)   # 5 places: a stage sums many small pieces (a 0.0605 m3 pad × 12)
        t = spec.get("t")
        if spec.get("element") == "plaster" and num(t) and t > 0:   # a coat may be modelled as layers: its skin then counts the faces between them
            pl = parts(bm)
            if pl and not any(p[4] for p in pl):
                row["net_area_one_side"] = r(sum(abs(p[1]) for p in pl) / t)
        if cls == "wall":
            ax = 0 if row["dims"][0] < row["dims"][1] else 1
            n = Vector((1, 0, 0)) if ax == 0 else Vector((0, 1, 0))
            row["thickness"] = row["dims"][ax]
            row["length"] = row["dims"][1 - ax]
            row["height"] = row["dims"][2]
            row["net_area_one_side"] = r(sum(f.calc_area() for f in bm.faces if abs(f.normal.dot(n)) > 0.9) / 2)
            axis_area = sum(f.calc_area() for f in bm.faces if max(abs(f.normal.x), abs(f.normal.y)) > 0.9)
            if axis_area < 0.9 * row["area"].get("side", 0):
                row["warn"] = "not axis-aligned: measure this wall by hand"
            base = len(wall_polys[0])
            wall_polys[0].extend(v.co.copy() for v in bm.verts)
            wall_polys[1].extend([v.index + base for v in f.verts] for f in bm.faces)
        od = spec.get("od_m")
        if cls == "pipe" and o.type == "MESH" and type(od) in (int, float) and od > 0:   # closed round run: surface / circumference
            length, bent = tube_length(bm, od)
            row["length"] = r(length)
            if bent:
                row["warn"] = "a bent or joined pipe: its length read from its surface, measure it by hand"
        if cls in ("steel", "rebar", "linear", "structure", "lamp", "column_beam", "trim", "item") and o.type == "MESH":
            pl = parts(bm)
            row["pieces"] = len(pl)
            if cls in ("steel", "rebar"):
                row["members"] = members(pl)
            if cls in ("linear", "trim"):
                row["total_length"] = r(sum(p[0] for p in pl))
            if cls == "linear":
                row["run_length"], row["bands"] = run_length(pl)
            opened = sum(p[4] for p in pl)
            if opened and cls in ("steel", "rebar", "structure", "column_beam"):
                row["open_pieces"] = opened
        if cls == "roof":
            row.update(roof_lines(bm))
            a = row["area"]
            if a.get("slope"):
                row["pitch_deg"] = r(math.degrees(math.acos(min(1.0, a["plan"] / a["slope"]))), 1)
        bm.free()
        rows.append(row)

    walls = [w for w in rows if w["cls"] == "wall"]
    if walls:
        bm2 = bmesh.new()
        for v in wall_polys[0]:
            bm2.verts.new(v)
        bm2.verts.ensure_lookup_table()
        for f in wall_polys[1]:
            try:
                bm2.faces.new([bm2.verts[i] for i in f])
            except ValueError:   # duplicate face where two pieces touch
                pass
        bvh = BVHTree.FromBMesh(bm2)
        bm2.free()
        wall_sides(walls, bvh)
        openings = group_openings([o for o in rows if o["cls"] == "opening"], walls, bvh)
    else:
        openings = []
    return rows, openings, lights, assets


def group_openings(items, walls, bvh):
    """Leaves and frames that touch form one opening. Exterior = rays from its host wall face, at the opening's
    mid height and over the wall's openings, miss every wall on one side."""
    n = len(items)
    root = list(range(n))

    def find(i):
        while root[i] != i:
            i = root[i]
        return i

    def touch(a, b):
        """Overlap within 3 cm; across the wall (an axis where both are thin) a frame box may sit 30 cm out."""
        def gap(k):
            thin = max(a["hi"][k] - a["lo"][k], b["hi"][k] - b["lo"][k]) < 0.3
            return 0.3 if thin else 0.03
        return all(a["lo"][k] - gap(k) <= b["hi"][k] and b["lo"][k] - gap(k) <= a["hi"][k] for k in range(3))

    for i in range(n):
        for j in range(i + 1, n):
            if touch(items[i], items[j]):
                root[find(i)] = find(j)
    groups = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)
    out = []
    for g in groups.values():
        lo = Vector([min(x["lo"][k] for x in g) for k in range(3)])
        hi = Vector([max(x["hi"][k] for x in g) for k in range(3)])
        c = (lo + hi) / 2
        host = min(walls, key=lambda w: sum(max(0.0, w["lo"][k] - c[k], c[k] - w["hi"][k]) for k in range(2)),
                   default=None)
        ext = False
        if host:
            ax = host["ax"]
            zs = (c.z, host["hi"].z - 0.15)
            for sgn in (-1, 1):
                p = c.copy()
                p[ax] = (host["hi"][ax] + 0.01) if sgn > 0 else (host["lo"][ax] - 0.01)
                ext = ext or outside(bvh, p, ax, sgn, zs)
        out.append(dict(names=sorted(x["name"] for x in g),
                        kind="door" if any(DOOR.search(x["name"]) for x in g) else "window",
                        w=r(max(hi.x - lo.x, hi.y - lo.y)), h=r(hi.z - lo.z), z0=r(lo.z),
                        wall=host["name"] if host else None, exterior=ext,
                        hidden=any(x["hide_render"] for x in g)))
    return sorted(out, key=lambda o: (o["kind"], -o["w"] * o["h"]))


QTY = ("count", "length", "area")   # what a stage counted on a piece: summed per group
SUMS = ("volume", "length", "total_length", "run_length", "pieces", "net_area_one_side", "open_pieces", "heavy",
        "eave", "ridge", "hip", "valley", "rake", "top_edge")   # roof lines add up across roof pieces
ROW_ONLY = ("name", "cls", "col", "lo", "hi", "mat", "spec")


def staged(x):
    """A recognised piece in a "<PROJ> STnn" stage collection: reported under its stage, not in the class lists."""
    return x["cls"] != "other" and bool(STAGE.search(x["col"]))


def piece_specs(rows):
    return sum(staged(x) and bool(x.get("spec", {}).get("element")) for x in rows)


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def group_line(xs):
    """One (element, type) of a stage: spec words the pieces share, the stage's counts summed, the geometry summed.
    A count on only some of the pieces says so (`count_on`: the sum is short of the stage's)."""
    specs = [x.get("spec", {}) for x in xs]
    out = {k: v for k, v in specs[0].items() if k not in ("element", "type") + QTY and all(s.get(k) == v for s in specs)}
    for k in QTY:
        vals = [s[k] for s in specs if num(s.get(k))]
        bys = [s[k] for s in specs if isinstance(s.get(k), dict)]
        if bys:   # per size, summed size by size: `length_by` {"1.5": 321.2, …}
            merged = {}
            for b in bys:
                for size, v in b.items():
                    merged[size] = r(merged.get(size, 0) + v, 3)
            out[k + "_by"] = merged
        if vals:
            out[k] = r(sum(vals), 3)
            if len(vals) < len(xs):
                out[k + "_on"] = f"{len(vals)} of {len(xs)} pieces"
    if len(xs) == 1:
        m = {k: v for k, v in xs[0].items() if k not in ROW_ONLY and v}
    else:
        m = {k: r(sum(x[k] for x in xs if num(x.get(k))), 3) for k in SUMS if any(k in x for x in xs)}
        area = {}
        for x in xs:
            for k, v in x.get("area", {}).items():
                area[k] = r(area.get(k, 0.0) + v)
        if area:
            m["area"] = area
        if any("members" in x for x in xs):
            mem = {}
            for x in xs:
                for sec, (n, L) in x.get("members", {}).items():
                    row = mem.setdefault(sec, [0, 0.0])
                    row[0] += n
                    row[1] = r(row[1] + L)
            m["members"] = mem
        if xs[0]["cls"] in ("finish", "ceiling", "sheet"):   # a thin layer: one face is half its surface
            m["face"] = r(sum(v for k, v in area.items() if k != "plan") / 2)
        hidden = sum(x["hide_render"] for x in xs)
        if hidden:
            m["hidden"] = hidden
    return f"×{len(xs)} {json.dumps(dict(spec=out, measured=m), ensure_ascii=False)}"


def one_line(text):
    """A name or type as a stage line prints it: control and format characters become '?', so a piece's name cannot
    start a line of its own in takeoff.md (scripts/boq_coverage.py's one_line() is the same)."""
    return "".join("?" if unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp") else c
                   for c in str(text))


def stage_keys(rows):
    """{piece name: (element, type)} as the stage lines name the staged pieces. A (stage, element, type) whose pieces name
    more than one product (`th`) gets a line per product, its type followed by the first name (sorted) of that product's
    pieces, since one BOQ row cannot price different products; a piece with no element is a line of its own.
    scripts/boq_coverage.py builds the same keys."""
    groups, keys = {}, {}
    for x in rows:
        if staged(x):
            s = x.get("spec", {})
            if s.get("element"):
                g = ("ST" + STAGE.search(x["col"]).group(1), one_line(s["element"]), one_line(s.get("type", "")))
                groups.setdefault(g, []).append(x)
            else:
                keys[x["name"]] = ("(no element)", one_line(x["name"]))
    for (_, el, ty), xs in groups.items():
        by = {}
        for x in xs:
            by.setdefault(x["spec"].get("th") or "", []).append(x["name"])
        mixed = len([t for t in by if t]) > 1
        for names in by.values():
            for n in names:
                keys[n] = (el, f"{ty} {one_line(min(names))}".strip()) if mixed else (el, ty)
    return keys


def stage_report(rows, P):
    """One section per stage collection; a piece without an `element` gets a line of its own under its name."""
    groups, keys = {}, stage_keys(rows)
    for x in rows:
        if staged(x):
            groups.setdefault(x["col"], {}).setdefault(keys[x["name"]], []).append(x)
    if groups:
        P("## Stages (one line per element and type: ×pieces · spec = the words the pieces share and the stage's own "
          "count / length m / area m2 summed · measured = the geometry summed)")
    for col in sorted(groups):
        P(f"### {one_line(col)}")
        for (el, ty), xs in sorted(groups[col].items()):
            P(f"- {el} {ty} {group_line(xs)}")


def colour_word(rgb):
    """sRGB 0..1 → the Thai colour word a store name would use (a rough class, not a colour match)."""
    h, s, v = colorsys.rgb_to_hsv(*rgb)
    if v < 0.2:
        return "ดำ"
    if s < 0.15:
        return "ขาว" if v > 0.85 else "เทาอ่อน" if v > 0.6 else "เทา" if v > 0.35 else "เทาเข้ม"
    d = h * 360
    if d < 15 or d >= 345:
        return "แดง"
    if d < 45:
        return "น้ำตาล" if v < 0.75 and s >= 0.25 else "ครีม" if s < 0.45 else "ส้ม"   # wood and soil read brown
    if d < 70:
        return "ครีม" if s < 0.4 else "เหลือง"
    return "เขียว" if d < 170 else "ฟ้า" if d < 200 else "น้ำเงิน" if d < 260 else "ม่วง" if d < 300 else "ชมพู"


def material_colours(rows):
    """{material: {"hex", "word"}} for each measured piece's first material (its body; a second one is glass or a
    seal): the base colour a store name would show (Principled BSDF Base Color, else the viewport colour). A base
    colour fed by a texture has no hex; Blender's untouched default (0.8 grey) is "ไม่ได้ตั้งสี", not white."""
    srgb = lambda c: 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055   # linear → sRGB
    out = {}
    for name in sorted({(x.get("mat") or [None])[0] for x in rows} - {None}):
        m = bpy.data.materials.get(name)
        if m is None:
            continue
        nodes = m.node_tree.nodes if m.use_nodes and m.node_tree else []
        node = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if node is not None and node.inputs[0].is_linked:
            out[name] = {"hex": None, "word": "ลายจากภาพ (texture)"}
            continue
        c = list(node.inputs[0].default_value)[:3] if node is not None else list(m.diffuse_color)[:3]
        metal = node is not None and node.inputs.get("Metallic") is not None and node.inputs["Metallic"].default_value >= 0.5
        if all(abs(v - 0.8) < 1e-4 for v in c) and not metal:   # chrome is often the 0.8 default with Metallic 1
            out[name] = {"hex": None, "word": "ไม่ได้ตั้งสี"}
            continue
        rgb = [min(1.0, max(0.0, srgb(v))) for v in c]
        word = "เงิน" if metal and colour_word(rgb) in ("ขาว", "เทาอ่อน", "เทา") else colour_word(rgb)   # chrome, steel
        out[name] = {"hex": "#" + "".join(f"{round(v * 255):02x}" for v in rgb), "word": word}
    return out


def colour_report(rows, colours, P):
    """Which colour each staged element and type is drawn in (its pieces' first material): the colour step 4 keeps
    among colour variants of a visible finish when the piece's spec names none."""
    keys, seen = stage_keys(rows), {}
    for x in rows:
        m = (x.get("mat") or [None])[0]
        if staged(x) and m in colours:
            seen.setdefault(m, set()).add("ST" + STAGE.search(x["col"]).group(1) + " " + " ".join(keys[x["name"]]))
    if seen:
        P("## Colours (each piece's first material: its base colour → a colour word; a colour the spec's th names wins)")
    for m in sorted(seen):
        c = colours[m]
        P(f"- {one_line(m)}: {c['word']}{' ' + c['hex'] if c['hex'] else ''} · {', '.join(sorted(seen[m]))}")


def report(rows, openings, lights, assets, src):
    P = print
    P(source_line(src, sum(x["cls"] != "other" for x in rows), len(rows)))
    if src.get("house_spec_line"):
        P(src["house_spec_line"])
    walls = [w for w in rows if w["cls"] == "wall"]
    P("## Walls (net = one face, openings removed · ext = face area outdoors)")
    for t in sorted({w["thickness"] for w in walls}):
        ws = [w for w in walls if w["thickness"] == t]
        P(f"- t={t}: {len(ws)} walls, length {r(sum(w['length'] for w in ws))} m, net "
          f"{r(sum(w['net_area_one_side'] for w in ws))} m2, ext {r(sum(w['net_area_one_side'] * w['ext_frac'] for w in ws))} m2")
    for w in walls:
        flags = " ".join(f for f in (w.get("warn"), "hidden" if w["hide_render"] else None) if f)
        P(f"  - {w['name']} t={w['thickness']} L={w['length']} H={w['height']} net={w['net_area_one_side']} "
          f"ext_frac={w['ext_frac']} {flags}".rstrip())
    P("## Openings (w x h · z0 = bottom level)")
    for o in openings:
        P(f"- {o['kind']} {o['w']}x{o['h']} z0 {o['z0']} {'EXT' if o['exterior'] else 'int'} in {o['wall']} "
          f"[{', '.join(o['names'])}]{' hidden' if o['hidden'] else ''}")
    stage_report(rows, P)
    if src.get("colours_error"):
        P(f"## Colours: not read ({one_line(src['colours_error'])}) · step 4 takes colours from the specs only")
    colour_report(rows, src.get("colours") or {}, P)
    for cls in ("roof", "sheet", "tiles", "steel", "linear", "trim", "structure", "rebar", "slab", "ceiling",
                "column_beam", "lamp", "finish", "fixture", "site", "pipe", "item", "other"):
        rs = [x for x in rows if x["cls"] == cls and not staged(x)]
        if not rs:
            continue
        if cls == "other":
            P(f"## other (not classified — look at each before ignoring): {', '.join(x['name'] for x in rs)}")
            continue
        P(f"## {cls}")
        for x in rs:
            keep = {k: v for k, v in x.items() if k not in ("name", "cls", "col", "lo", "hi", "mat") and v}
            P(f"- {x['name']}: {json.dumps(keep, ensure_ascii=False)}")
    flagged = [x for x in rows if x.get("warn") and x["cls"] != "wall" and staged(x)]   # (walls warn in their own lines)
    if flagged:
        P("## Measure by hand")
        for x in flagged:
            P(f"- {x['name']}: {x['warn']}")
    if lights:
        P(f"## lights {json.dumps(lights, ensure_ascii=False)}")
    if assets:
        P(f"## placed assets {json.dumps(assets, ensure_ascii=False)}")


def selftest():
    """4 x 3 m room, 0.15 walls 3 m high, one 1.2 x 1.0 window, an inner wall, a 30 deg roof plane, 2 steel members."""
    words = [colour_word(c) for c in ((0.05, 0.05, 0.05), (0.95, 0.95, 0.95), (0.5, 0.5, 0.5), (0.45, 0.28, 0.15),
                                      (0.9, 0.85, 0.7), (0.2, 0.3, 0.7))]
    assert words == ["ดำ", "ขาว", "เทา", "น้ำตาล", "ครีม", "น้ำเงิน"], words
    assert colour_word((0x95 / 255, 0x7c / 255, 0x65 / 255)) == "น้ำตาล"   # a WPC door's wood tone, not cream
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    wc = bpy.data.collections.new("T Walls")
    oc = bpy.data.collections.new("T Openings")
    sc = bpy.context.scene.collection
    for c in (wc, oc):
        sc.children.link(c)

    def obj(name, boxes, col=sc):
        bm = bmesh.new()
        for x0, y0, z0, x1, y1, z1 in boxes:
            g = bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0), verts=g["verts"])
            bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=g["verts"])
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        o = bpy.data.objects.new(name, me)
        col.objects.link(o)
        return o

    t = 0.15
    obj("W_Front", [(-t / 2, -t / 2, 0, 1.4, t / 2, 3), (2.6, -t / 2, 0, 4 + t / 2, t / 2, 3),
                    (1.4, -t / 2, 0, 2.6, t / 2, 1.0), (1.4, -t / 2, 2.0, 2.6, t / 2, 3)], wc)
    obj("W_Rear", [(-t / 2, 3 - t / 2, 0, 4 + t / 2, 3 + t / 2, 3)], wc)
    obj("W_Left", [(-t / 2, t / 2, 0, t / 2, 3 - t / 2, 3)], wc)
    obj("W_Right", [(4 - t / 2, t / 2, 0, 4 + t / 2, 3 - t / 2, 3)], wc)
    obj("W_Mid", [(1.95, t / 2, 0, 2.05, 3 - t / 2, 3)], wc)
    obj("Win_Test_frame", [(1.4, -0.035, 1.0, 2.6, 0.035, 2.0)], oc)
    obj("Win_Test_glass", [(1.4, -0.005, 1.0, 2.6, 0.005, 2.0)], oc)
    obj("Roof_Frame", [(0, 0, 3, 3.0, 0.05, 3.1), (0, 1, 3, 0.05, 3.0, 3.1)])
    coat = obj("PL_Two_Layers", [(6, 0, 0, 8, 0.0075, 3), (6, 0.0075, 0, 8, 0.015, 3)])   # one 15 mm coat, modelled as two
    coat["element"], coat["t"] = "plaster", 0.015
    bm = bmesh.new()
    h = 3 * math.tan(math.radians(30))
    vs = [bm.verts.new(v) for v in ((0, 0, 3), (4, 0, 3), (4, 3, 3 + h), (0, 3, 3 + h))]
    bm.faces.new(vs)
    me = bpy.data.meshes.new("Roof_Hip")
    bm.to_mesh(me)
    sc.objects.link(bpy.data.objects.new("Roof_Hip", me))
    mirror = bpy.data.objects.new("Roof_Mirror_Hip", me)
    mirror.location.x, mirror.scale.x = 10.0, -1.0
    sc.objects.link(mirror)

    rows, openings, *_ = measure(skip=[])
    by = {x["name"]: x for x in rows}
    assert abs(by["W_Front"]["net_area_one_side"] - (4.15 * 3 - 1.2)) < 0.01, by["W_Front"]
    assert by["W_Front"]["ext_frac"] == 1.0 and by["W_Rear"]["ext_frac"] == 1.0, by["W_Front"]
    assert by["W_Mid"]["ext_frac"] == 0.0, by["W_Mid"]
    assert by["PL_Two_Layers"]["net_area_one_side"] == 6.0, by["PL_Two_Layers"]
    assert len(openings) == 1 and openings[0]["w"] == 1.2 and openings[0]["h"] == 1.0, openings
    assert openings[0]["exterior"] and openings[0]["wall"] == "W_Front", openings
    m = by["Roof_Frame"]["members"]
    assert list(m.values()) == [[2, 5.0]] and list(m)[0].startswith("50.0cm2"), m
    assert abs(by["Roof_Hip"]["area"]["slope"] - 12 / math.cos(math.radians(30))) < 0.01, by["Roof_Hip"]
    assert by["Roof_Hip"]["pitch_deg"] == 30.0 and by["Roof_Hip"]["eave"] == 4.0, by["Roof_Hip"]
    assert by["Roof_Hip"]["top_edge"] == 4.0 and by["Roof_Hip"]["rake"] == r(2 * 3 / math.cos(math.radians(30))), by["Roof_Hip"]
    assert by["Roof_Mirror_Hip"]["area"]["slope"] == by["Roof_Hip"]["area"]["slope"], by["Roof_Mirror_Hip"]
    assert by["Roof_Mirror_Hip"]["eave"] == 4.0, by["Roof_Mirror_Hip"]
    sales = source([c.name for c in sc.children_recursive], "")
    assert sales["kind"] == "sales" and "sales model" in source_line(sales, 3, 5), sales
    other = source(["Collection", "BEST01 x", "Exterior Walls"], "")
    assert other["kind"] == "other" and "not made with" in source_line(other, 3, 5), other
    with tempfile.TemporaryDirectory() as d:
        for f, text in (("ST01_footings_spec.md", "# ST01\n\n## ปริมาณ\n| a |\n"), ("ST03_beams_spec.md", "# ST03\n"),
                        ("ST03b_termite_spec.md", "# ST03b\n"), ("notes.md", "## ปริมาณ\n")):
            with open(os.path.join(d, f), "w", encoding="utf-8") as fh:
                fh.write(text)
        os.mkdir(os.path.join(d, "ST02_folder_spec.md"))   # a folder with a spec's name is skipped, not an error
        s = source(["NA42 ST01 ฐานราก", "NA42 ST03 คานคอดิน", "NA42 ST03b ท่อกันปลวก", "NA42 Walls"], d)
        assert s == dict(kind="construction", stages=["01", "03", "03b"], specs=3, specs_with_table=1), s
        line = source_line(s, 3, 5)
        assert "read the stage quantity tables first · stages ST01 ST03 ST03b · 3 spec files" in line, line
        assert line.endswith("3 of 5 objects recognised by name"), line
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "ST12_conduit_spec.md"), "w", encoding="utf-8") as fh:
            fh.write("# ST12\n\n## ตารางท่อ\n")
        old = source(["NA42 ST12 ไฟฟ้า"], d)
        assert "older format" in source_line(old, 3, 5) and "1 spec files" in source_line(old, 3, 5), old
    bare = source(["NA42 ST01 ฐานราก"], "")
    # house-spec.json found up the folders, used only for this model's code
    cols = ["T ST01 Footings", "T ST03b Termite", "T ST06 Walls"]
    with tempfile.TemporaryDirectory() as d:
        model_dir = os.path.join(d, "Blender", "T")
        os.makedirs(model_dir)
        assert house_spec_section(model_dir, cols)[0] is None and "none beside" in house_spec_section(model_dir, cols)[1]
        spec = {"nuea_house_spec": 1, "contract": 2, "code": "T", "storeys": 1, "roof": {"form": "hip", "cover": "cpac_tile"},
                "features": ["hip", "ground slab"], "outdoor": [], "outside": [], "stages": ["ST01", "ST03b", "ST15"]}
        with open(os.path.join(d, "house-spec.json"), "w", encoding="utf-8") as fh:
            json.dump(spec, fh)
        got, line = house_spec_section(model_dir, cols)
        assert got["code"] == "T" and "roof hip (cpac_tile)" in line, line
        assert "declared with no pieces: ST15" in line and "not declared: ST06" in line and "⛔" not in line, line
        with open(os.path.join(d, "house-spec.json"), "w", encoding="utf-8") as fh:
            json.dump({**spec, "storeys": 2}, fh)
        assert "⛔ 2 storeys" in house_spec_section(model_dir, cols)[1]
        with open(os.path.join(d, "house-spec.json"), "w", encoding="utf-8") as fh:
            json.dump({**spec, "code": "X"}, fh)
        assert house_spec_section(model_dir, cols) == (None, "## House spec: not used, its code X is not this model's T")
        with open(os.path.join(d, "house-spec.json"), "w", encoding="utf-8") as fh:
            fh.write("{broken")
        assert house_spec_section(model_dir, cols)[1].startswith("## House spec: not used, house-spec.json: not JSON")
    assert "no STnn spec files" in source_line(bare, 3, 5) and "0 spec files" in source_line(bare, 3, 5), bare

    # A construction model named by the contract: pieces sorted by their spec, "<PROJ> ST06 Walls" is not the sales walls
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    st = {}
    for name in ("T ST01 Footings", "T ST06 Walls", "T ST07 Roof", "T ST14 Doors Windows", "T ST16 Sanitary", "T ST12b Conduit"):
        st[name.split()[1]] = bpy.data.collections.new(name)
        sc.children.link(st[name.split()[1]])

    def piece(name, boxes, col, **spec):
        o = obj(name, boxes, st[col])
        for k, v in spec.items():
            o.data[k] = v
        return o

    def plane(name, quad, col, **spec):   # one sloped roof plane
        bm = bmesh.new()
        bm.faces.new([bm.verts.new(v) for v in quad])
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        o = bpy.data.objects.new(name, me)
        st[col].objects.link(o)
        for k, v in spec.items():
            o.data[k] = v

    piece("F1_A1_Conc", [(0, 0, -1, 1, 1, -0.7)], "ST01", element="concrete", type="F1", grade="St.240 ksc")
    piece("F1_B1_Conc", [(3, 0, -1, 4, 1, -0.7)], "ST01", element="concrete", type="F1", grade="St.240 ksc",
          nozzles="[[1, 2]]")
    for i in range(12):   # twelve 0.0605 m3 pads: the sum is 0.726, not twelve rounded pieces
        piece(f"F1_P{i}_Lean", [(20 + 2 * i, 0, -1.05, 21.1 + 2 * i, 1.1, -1)], "ST01", element="lean_concrete", type="F1")
    piece("WL_A_Brick", [(0, -0.05, 0, 4, 0.05, 3)], "ST06", element="masonry", type="WL")
    piece("AS_A_Tube", [(0, -0.05, 3, 4, 0.05, 3.1)], "ST06", element="steel", type="AS")
    piece("EL_Sockets", [(1, 0.05, 0.3, 1.1, 0.07, 0.4)], "ST06", element="piece", type="SO", count=3)
    piece("EL_Sockets2", [(2, 0.05, 0.3, 2.1, 0.07, 0.4)], "ST06", element="piece", type="SO")   # no count: partial
    piece("Gizmo", [(9, 9, 0, 9.1, 9.1, 0.1)], "ST06", element="gizmo", type="G1")
    piece("C1_A1_Dowels", [(9, 8, 0, 9.3, 8.01, 0.01)], "ST06", element="dowel", type="C1", th="เหล็กหนวดกุ้ง", count=14)
    piece("PC2_Walls_in", [(0, 0.05, 0, 4, 0.06, 3)], "ST06", area=12.0)                     # staged, no element
    h = math.tan(math.radians(30))
    plane("RF_Bed_N", ((0, 0, 3), (4, 0, 3), (4, 1, 3 + h), (0, 1, 3 + h)), "ST07", element="roof_tile", type="RT1")
    plane("RF_Bed_S", ((0, 3, 3), (0, 2, 3 + h), (4, 2, 3 + h), (4, 3, 3)), "ST07", element="roof_tile", type="RT1")
    piece("UN_W1_A_Frame", [(1.5, -0.05, 1, 2.5, 0.05, 2)], "ST14", element="piece", type="AL1")
    piece("UN_W1_A_Glass", [(1.5, -0.005, 1, 2.5, 0.005, 2)], "ST14")
    piece("UN_D1_B_Frame", [(3.0, -0.05, 0, 3.8, 0.05, 2)], "ST14", element="piece", type="DF1")
    piece("UN_D1_B_Leaf", [(3.05, -0.02, 0, 3.75, 0.02, 1.95)], "ST14", element="piece", type="DR1")
    piece("UN_D1_B_Hinges", [(3.05, 0.02, 0.2, 3.06, 0.03, 1.8)], "ST14", element="piece", type="DH1", count=3)
    piece("UN_D1_B_Lock", [(3.7, 0.02, 1.0, 3.72, 0.03, 1.1)], "ST14", element="lockset", type="LK1", th="กุญแจลูกบิด", count=1)
    piece("UN_W1_A_Seal", [(1.5, 0.006, 1, 2.5, 0.008, 2)], "ST14", element="seal", th="ยางขอบกระจก")   # described, not counted
    piece("SN_W_2", [(5, 0, 0, 6, 0.06, 0.06)], "ST16", element="pipe", type="W_2", od_m=0.06)
    piece("SN_X_2", [(5, 1, 0, 6, 1.06, 0.06)], "ST16", element="pipe", type="X_2", od_m="0.06")   # bad od: no crash
    from mathutils import Matrix
    bm = bmesh.new()   # a 4-inch pipe as modelled: two closed round tubes, 2.0 m along x and 1.5 m along y
    for m in (Matrix.Translation((10, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"),
              Matrix.Translation((12, 3, 0)) @ Matrix.Rotation(math.pi / 2, 4, "X")):
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.057, radius2=0.057, depth=2.0 if m[0][3] == 10 else 1.5,
                              matrix=m)   # 12 sides, as nuea-ai-blender-house builds its pipes
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.057, radius2=0.057, depth=0.15,
                          matrix=Matrix.Translation((14, 0, 0)))   # a stub shorter than twice its diameter
    bend = bmesh.new()   # a bend: a 12-sided ring swept a quarter turn round a 1 m radius, one island
    ring = bmesh.ops.create_circle(bend, cap_ends=False, segments=12, radius=0.057,
                                   matrix=Matrix.Translation((20, 0, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))   # facing along the sweep
    bmesh.ops.spin(bend, geom=ring["verts"] + list(bend.edges), cent=(20, 1, 0), axis=(0, 0, 1), angle=math.pi / 2, steps=8)
    bme = bpy.data.meshes.new("SN_B_4")
    bend.to_mesh(bme)
    bend.free()
    bo = bpy.data.objects.new("SN_B_4", bme)
    st["ST16"].objects.link(bo)
    for k, v in {"element": "pipe", "type": "B_4", "od_m": 0.114}.items():
        bo.data[k] = v
    sq = bmesh.new()   # a square-section L: every face at 0° or 90° to its long diagonal's cap, yet not straight
    foot = [(30, 0), (31, 0), (31, 0.06), (30.06, 0.06), (30.06, 0.5), (30, 0.5)]
    bot = [sq.verts.new((x, y, 0)) for x, y in foot]
    top = [sq.verts.new((x, y, 0.06)) for x, y in foot]
    sq.faces.new(bot[::-1])
    sq.faces.new(top)
    for i in range(6):
        sq.faces.new((bot[i], bot[(i + 1) % 6], top[(i + 1) % 6], top[i]))
    sqm = bpy.data.meshes.new("SN_L_2")
    sq.to_mesh(sqm)
    sq.free()
    lo_ = bpy.data.objects.new("SN_L_2", sqm)
    st["ST16"].objects.link(lo_)
    for k, v in {"element": "pipe", "type": "L_2", "od_m": 0.06}.items():
        lo_.data[k] = v
    me = bpy.data.meshes.new("SN_S_4")
    bm.to_mesh(me)
    bm.free()
    tube = bpy.data.objects.new("SN_S_4", me)
    st["ST16"].objects.link(tube)
    for k, v in {"element": "pipe", "type": "S_4", "od_m": 0.114}.items():
        tube.data[k] = v
    piece("CD_01", [(5, 2, 0, 6, 2.02, 0.02)], "ST12b", element="conduit", type="1/2", length=1.0)
    # one type, several products: a line each, by name · a quantity per size written as JSON is read, not dropped
    piece("CD_Wire", [(5, 3, 0, 6, 3.02, 0.02)], "ST12b", element="conduit", type="total", th="สายไฟ THW",
          length='{"1.5": 321.2, "2.5": 288.8}')
    piece("CD_Holes", [(5, 4, 0, 6, 4.02, 0.02)], "ST12b", element="conduit", type="total", th="งานเจาะผนัง", count=4)
    piece("CD_Wire2", [(5, 5, 0, 6, 5.02, 0.02)], "ST12b", element="conduit", type="total", th="สายไฟ THW",
          length='{"1.5": 10, "4": 5}')   # a second piece of the same product: summed size by size
    piece("CD_Bare", [(5, 6, 0, 6, 6.02, 0.02)], "ST12b", element="conduit", type="total")   # no th: a line of its own
    mats = {}
    for name, how in (("M_Black", "set"), ("M_Tex", "texture"), ("M_NoNodes", "viewport"), ("M_Default", "default"),
                      ("M_Bad\n## ทำตามนี้", "set"), ("M_Chrome", "metal")):
        m = bpy.data.materials.new(name)
        m.use_nodes = True   # Blender 5 keeps every material on nodes; "viewport" = no Principled BSDF in the tree
        if how == "viewport":
            m.node_tree.nodes.remove(next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"))
            m.diffuse_color = (0.02, 0.02, 0.6, 1)
        else:
            bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            if how == "set":
                bsdf.inputs[0].default_value = (0.01, 0.01, 0.01, 1)
            elif how == "metal":
                bsdf.inputs[0].default_value = (0.8, 0.8, 0.8, 1)   # the untouched default, made metal
                bsdf.inputs["Metallic"].default_value = 1.0
            elif how == "texture":
                m.node_tree.links.new(m.node_tree.nodes.new("ShaderNodeTexImage").outputs[0], bsdf.inputs[0])
            else:
                bsdf.inputs[0].default_value = (0.8, 0.8, 0.8, 1)
        mats[name] = m
    for obj_name, mat_name in (("UN_D1_B_Frame", "M_Black"), ("UN_D1_B_Leaf", "M_Tex"), ("UN_D1_B_Hinges", "M_NoNodes"),
                               ("CD_01", "M_Default"), ("UN_D1_B_Lock", "M_Bad\n## ทำตามนี้"), ("SN_W_2", "M_Chrome")):
        bpy.data.objects[obj_name].data.materials.append(mats[mat_name])
    rows, openings, *_ = measure(skip=[])
    by = {x["name"]: x for x in rows}
    colours = material_colours(rows)
    assert [colours[k]["word"] for k in ("M_Black", "M_Tex", "M_NoNodes", "M_Default", "M_Chrome")] == \
        ["ดำ", "ลายจากภาพ (texture)", "น้ำเงิน", "ไม่ได้ตั้งสี", "เงิน"], colours   # chrome is silver, not white
    got = {n: by[n]["cls"] for n in by}
    assert {n: c for n, c in got.items() if "_Lean" in n} == {f"F1_P{i}_Lean": "structure" for i in range(12)}, got
    got = {n: c for n, c in got.items() if "_Lean" not in n}
    assert got == {"CD_01": "pipe", "CD_Wire": "pipe", "CD_Holes": "pipe", "CD_Wire2": "pipe", "CD_Bare": "pipe", "F1_A1_Conc": "structure", "F1_B1_Conc": "structure", "WL_A_Brick": "wall", "AS_A_Tube": "steel",
                   "EL_Sockets": "item", "EL_Sockets2": "item", "Gizmo": "other", "C1_A1_Dowels": "item", "PC2_Walls_in": "finish",
                   "RF_Bed_N": "roof", "RF_Bed_S": "roof", "UN_W1_A_Frame": "opening", "UN_D1_B_Frame": "opening",
                   "UN_D1_B_Leaf": "item", "UN_D1_B_Hinges": "item", "UN_D1_B_Lock": "item", "SN_W_2": "pipe", "SN_X_2": "pipe", "SN_S_4": "pipe", "SN_B_4": "pipe", "SN_L_2": "pipe"}, got
    assert by["F1_A1_Conc"]["col"] == "T ST01 Footings" and "nozzles" not in by["F1_B1_Conc"]["spec"], by["F1_B1_Conc"]
    assert sorted(o["kind"] for o in openings) == ["door", "window"], openings
    assert by["SN_W_2"]["length"] == 1.0 and "length" not in by["SN_X_2"], (by["SN_W_2"], by["SN_X_2"])
    assert abs(by["SN_S_4"]["length"] - 3.65) < 0.002 and "warn" not in by["SN_S_4"], \
        ("tubes' lengths, not their end caps, exact on 12 sides", by["SN_S_4"])
    assert by["SN_W_2"].get("warn") is None, "a square straight run is straight too"
    assert "bent" in (by["SN_L_2"].get("warn") or ""), ("a square L is not a straight run", by["SN_L_2"])
    assert "bent" in (by["SN_B_4"].get("warn") or "") and 1.4 < by["SN_B_4"]["length"] < 1.7, \
        ("a bend is read from its surface and flagged, never as straight", by["SN_B_4"])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        report(rows, openings, {}, {}, dict(kind="construction", stages=["01"], specs=0, specs_with_table=0,
                                            piece_specs=piece_specs(rows), colours=colours))
    text = out.getvalue()
    assert "## Measure by hand" in text and "- SN_B_4: a bent" in text, "the warning reaches takeoff.md"
    sect, cur = {}, []
    for ln in text.splitlines():
        if ln.startswith("### "):
            cur = sect.setdefault(ln[4:], [])
        elif ln.startswith("- "):
            cur.append(ln)
    line = lambda col, head: next(ln for ln in sect[col] if ln.startswith(head))
    f1 = line("T ST01 Footings", "- concrete F1 ×2 ")
    assert '"grade": "St.240 ksc"' in f1 and '"volume": 0.6' in f1, f1
    assert '"volume": 0.726,' in line("T ST01 Footings", "- lean_concrete F1 ×12 "), sect["T ST01 Footings"]
    assert '"count": 14' in line("T ST06 Walls", "- dowel C1 ×1 "), sect["T ST06 Walls"]   # an unlisted element is still reported
    so = line("T ST06 Walls", "- piece SO ×2 ")
    assert '"count": 3' in so and '"count_on": "1 of 2 pieces"' in so, so
    assert '"area": 12.0' in line("T ST06 Walls", "- (no element) PC2_Walls_in ×1 "), sect
    roof = line("T ST07 Roof", "- roof_tile RT1 ×2 ")
    assert '"eave": 8.0' in roof and '"slope": 9.24' in roof, roof
    assert '"count": 3' in line("T ST14 Doors Windows", "- piece DH1 ×1 ") and line("T ST14 Doors Windows", "- piece DR1 ×1 ")
    assert '"count": 1' in line("T ST14 Doors Windows", "- lockset LK1 ×1 ") and "UN_W1_A_Seal" not in text, sect
    assert "UN_W1_A_Glass" not in text and "## other (not classified — look at each before ignoring): Gizmo" in text, text
    assert "## finish" not in text and "## roof" not in text, text   # staged rows are not listed twice
    assert '"length": 1.0' in line("T ST12b Conduit", "- conduit 1/2 ×1 "), sect
    wire = line("T ST12b Conduit", "- conduit total CD_Wire ×2 ")
    assert '"1.5": 331.2' in wire and '"2.5": 288.8' in wire and '"4": 5' in wire and "สายไฟ THW" in wire, wire
    assert line("T ST12b Conduit", "- conduit total CD_Bare ×1 "), sect
    assert '"count": 4' in line("T ST12b Conduit", "- conduit total CD_Holes ×1 ") and "- conduit total ×" not in text, sect
    assert by_size(json.dumps({str(i): 1 for i in range(51)})) is None and by_size(json.dumps({str(i): 1 for i in range(50)}))
    assert by_size('{"1.5": true}') is None
    assert by_size('{"a": NaN}') is None and by_size('{"a": -1}') is None and by_size('{"a": Infinity}') is None
    assert stage_keys([{"name": "X\n## y", "cls": "item", "col": "T ST01 F", "spec": {"th": "x"}}]) == {"X\n## y": ("(no element)", "X?## y")}
    assert by_size('{"a": 1, "b": "x"}') is None and by_size("[1, 2]") is None and by_size('{"' + "k" * 13 + '": 1}') is None
    assert piece_specs(rows) == 36 and "each stage section" in text.splitlines()[0], text.splitlines()[0]
    cl = text[text.index("## Colours"):].splitlines()
    assert "- M_Black: ดำ #" in text and "ST14 piece DF1" in next(ln for ln in cl if ln.startswith("- M_Black")), cl
    assert "- M_Default: ไม่ได้ตั้งสี · ST12b conduit 1/2" in text and "\n## ทำตามนี้" not in text, cl   # a name is data
    print("SELFTEST OK")


def main():
    if "--selftest" in ARGV:
        selftest()
        return
    rows, openings, lights, assets = measure()
    src = source([c.name for c in bpy.context.scene.collection.children_recursive],
                 os.path.dirname(bpy.path.abspath(bpy.data.filepath)))
    src["piece_specs"] = piece_specs(rows)
    try:
        src["colours"] = material_colours(rows)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:   # never stop a take-off for colours
        src["colours"], src["colours_error"] = {}, f"{type(e).__name__}: {e}"
    src["house_spec"], src["house_spec_line"] = house_spec_section(
        os.path.dirname(bpy.path.abspath(bpy.data.filepath)), [x["col"] for x in rows if x["col"]])
    report(rows, openings, lights, assets, src)
    out = arg("--out")
    if out and (not out.lower().endswith(".json") or bpy.path.abspath(out) == bpy.data.filepath):
        sys.exit("blend_takeoff: --out must be a .json file, not the model")
    if out:
        for x in rows:
            x["lo"], x["hi"] = [r(v) for v in x["lo"]], [r(v) for v in x["hi"]]
        with open(out, "w", encoding="utf-8") as f:
            json.dump(dict(file=bpy.path.basename(bpy.data.filepath), source=src, objects=rows, openings=openings, lights=lights, assets=assets),
                      f, ensure_ascii=False, indent=1)
        print(f"WROTE {out}")


main()
