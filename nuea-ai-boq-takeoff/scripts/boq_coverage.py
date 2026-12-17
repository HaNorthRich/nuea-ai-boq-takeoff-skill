#!/usr/bin/env python3
"""Does the BOQ count every piece of the model? Reads the take-off and the quantity file, no Blender needed.

    python3 boq_coverage.py <house>/boq/takeoff.json <house>/boq/<name>_qty.json [--specs <house>/drawings/exports/model_specs.json]
    python3 boq_coverage.py --selftest

A piece is one a stage built and wrote a product on (`th`). Its key is the head of its takeoff.md stage line:
"STnn element type" (a piece with no element: "STnn (no element) <name>"). It is covered when a row of the quantity
file names that key in its 8th item, or the file's "excluded" gives a reason for it. With --specs (nuea-ai-draftcad's
export of the materials list on sheet A-02), every material group of that list must have a covered piece too, so the
BOQ prices every material the drawings name. Exit 1 when anything is uncovered, or a key names no piece of this model
(a quantity file from another model, or a typo). Standard library only.
"""
import json
import os
import re
import sys
import unicodedata

STAGE = re.compile(r"(?:^|\s)ST(\d{2}[a-z]?)(?:\s|$)")   # as blend_takeoff.py reads a stage collection
OTHER = "other"


LIMIT = 64 << 20   # bytes: a house's takeoff.json is a few MB; a device, a pipe or a huge file is never read


def canon(key):
    return " ".join(str(key).split())


def safe(text, most=100):
    """Text from the house's files as one short line for the report Claude reads: no line breaks, no control or
    format characters, cut short (the files can come from someone else)."""
    one = "".join("?" if unicodedata.category(c)[0] == "C" else c for c in canon(text))
    return one if len(one) <= most else one[:most - 1] + "…"


def stage_keys(objects):
    """{object name: key} of the staged pieces, as blend_takeoff.py's stage_keys() names their stage lines: "STnn element
    type"; when the pieces of one stage, element and type name more than one product (`th`), the type is followed by the
    first name (sorted) of each product's pieces; a piece with no element is "STnn (no element) <name>"."""
    groups, keys = {}, {}
    for x in objects:
        m = STAGE.search(x.get("col") or "")
        if not m or x.get("cls") == OTHER:
            continue
        s = x.get("spec") or {}
        if s.get("element"):
            groups.setdefault((f"ST{m.group(1)}", one_line(s["element"]), one_line(s.get("type", ""))), []).append(x)
        else:
            keys[x["name"]] = canon(f"ST{m.group(1)} (no element) {one_line(x['name'])}")
    for (st, el, ty), xs in groups.items():
        by = {}
        for x in xs:
            by.setdefault((x.get("spec") or {}).get("th") or "", []).append(x["name"])
        mixed = len([t for t in by if t]) > 1
        for names in by.values():
            for n in names:
                keys[n] = canon(f"{st} {el} {ty} {one_line(min(names))}" if mixed else f"{st} {el} {ty}")
    return keys


def piece_keys(takeoff):
    """{key: [object names]} of every staged piece, and the set of keys that need a row: pieces that name a product
    (`th`) or carry an `element` (a slab with no product text is still bought)."""
    objects = takeoff.get("objects", [])
    names = stage_keys(objects)
    keys, bought = {}, set()
    for x in objects:
        if x.get("name") in names:
            k = names[x["name"]]
            keys.setdefault(k, []).append(x["name"])
            s = x.get("spec") or {}
            if s.get("th") or s.get("element"):
                bought.add(k)
    return keys, bought


# Work a contractor always prices that no model piece stands for (references/takeoff-rules.md "Work with no piece"):
# (word a row's label holds, the element words in the take-off that make it needed; empty = every construction model)
# A row meets a word when its label holds one of the spellings and none of the words that make it another thing
# (a pipe cleaner is not site cleaning, a main breaker alone is not the branch breakers).
REQUIRED = (("ไม้แบบ", {"concrete"}, ("ไม้แบบ",), ()),
            ("ตะปู", {"concrete"}, ("ตะปู",), ("เกลียว", "ยิง", "รีเวท", "สกรู")),
            ("ลวดผูกเหล็ก", {"rebar", "ties", "stirrups"}, ("ลวดผูกเหล็ก",), ()),
            ("ค่าขนส่ง", set(), ("ค่าขนส่ง", "ค่าส่ง", "ค่าจัดส่ง", "ค่ารถคอนกรีต", "ค่ารถขนส่ง", "รถโม่", "ปั๊มคอนกรีต", "ค่าปั๊ม"),
             ("แบคโฮ", "ดินทิ้ง", "เศษ", "ส่งมอบ")),
            ("นั่งร้าน", set(), ("นั่งร้าน",), ()),
            ("งานเตรียม", set(), ("งานเตรียมการ", "งานเตรียมพื้นที่", "งานเตรียมสถานที่"), ()),
            ("ทำความสะอาด", set(), ("ทำความสะอาด",), ("น้ำยา", "ท่อ")),
            ("ยาแนวกระเบื้อง", {"tile"}, ("ยาแนวกระเบื้อง",), ()),
            ("คลิปยึดกระเบื้อง", {"roof_tile"}, ("คลิปยึดกระเบื้อง",), ()),
            ("รางน้ำ", {"roof_tile", "sheet"}, ("รางน้ำฝน",), ("ทิ้ง",)),
            ("เบรกเกอร์", {"point"}, ("เบรกเกอร์", "เบรคเกอร์"), ("เมน",)))


# Units sold whole: a quantity with a fraction in one of them cannot be bought as written (references/takeoff-rules.md
# "Buyable units"). Wire mesh is sold in sheets or rolls, never by the m².
COUNTED = {"ถุง", "ก้อน", "แผ่น", "เส้น", "ท่อน", "ม้วน", "กล่อง", "แพ็ก", "แพ็ค", "ชุด", "ตัว", "ถัง", "กระป๋อง",
           "อัน", "ดวง", "จุด", "ใบ", "หลอด", "ลูก", "กระสอบ", "คู่", "บาน", "หลุม", "ต้น", "ชิ้น", "ห่อ", "ลัง", "ขวด", "เครื่อง", "กระปุก"}
AREA = {"ตร.ม.", "ตร.ม", "ตรม.", "ตรม", "ม2", "ม²", "m2", "m²", "ตารางเมตร"}   # a gallon is not counted whole: 3 pails of 2.5 = 7.5


def unbuyable(qty):
    """["<code> <label>: <qty> <unit> — why"] for the rows no one can buy in the quantity and unit written."""
    out = []
    for sh in qty.get("sheets", []):
        for sec in sh.get("sections", []):
            for r in sec.get("rows", []):
                lab, q, u = (list(r) + [None] * 3)[:3]
                unit = (str(u or "").split() or [""])[0]   # "ถุง (50 กก.)" is counted in ถุง
                if not isinstance(q, (int, float)) or isinstance(q, bool) or re.match(r"\s*ค่าแรง", str(lab)):
                    continue   # a labour row is in the unit the crew works in (m² of mesh laid), not one that is bought
                why = ("หน่วยนับต้องเป็นจำนวนเต็ม" if unit in COUNTED and abs(q - round(q)) > 1e-9 else
                       "ไวร์เมชขายเป็นแผ่นหรือม้วน" if "ไวร์เมช" in str(lab) and unit in AREA else "")
                if why:
                    where = " ".join(x for x in (safe(sec.get("code", ""), 10), safe(lab, 60)) if x)
                    out.append(f"{where}: {q:g} {safe(unit, 10)} — {why}")
    return out


def area_gaps(takeoff, tol=0.10):
    """Warnings when the wall finishes disagree: the painted wall area against plaster less the wall tiles (columns
    and reveals are plastered and painted alike). A piece's area is its spec `area`, else its one side as measured
    (plaster: volume ÷ thickness), else half its measured side (a thin layer has two faces). Wall pieces are those whose
    side area is larger than their top; primer and finish coats paint the same surface, so the larger of the two sums
    counts; the plaster above the paint's top (over the ceiling) is left out. Warnings only: the specs are the stage's."""
    plaster = tiles = 0.0
    paint = {"primer": 0.0, "finish": 0.0}
    tops = [x["hi"][2] for x in takeoff.get("objects", []) if (x.get("spec") or {}).get("element") == "paint" and x.get("hi")
            and STAGE.search(x.get("col") or "") and (x.get("area") or {}).get("side", 0) > (x.get("area") or {}).get("up", 0)]
    top = max(tops, default=None)
    for x in takeoff.get("objects", []):
        if not STAGE.search(x.get("col") or ""):
            continue
        s, a = x.get("spec") or {}, x.get("area") or {}
        side, up = a.get("side") or 0, a.get("up") or 0
        val = s.get("area") if isinstance(s.get("area"), (int, float)) else x.get("net_area_one_side") or side / 2
        th = str(s.get("th", ""))
        if side <= up:   # floors, ceilings, stair treads and soffits are not walls
            continue
        if s.get("element") == "plaster":
            if top is not None and x.get("hi") and x["hi"][2] > top > x["lo"][2]:   # paint stops at the ceiling, plaster goes on to the beam
                wide, tall, over = sorted(x["dims"][:2]), x["hi"][2] - x["lo"][2], x["hi"][2] - top
                val -= min(val, over * wide[1] if wide[0] < 0.05 else val * over / tall)
            plaster += val
        elif s.get("element") == "paint" and not any(w in th for w in ("กันสนิม", "เหล็ก")):   # steel is painted, not plastered
            paint["primer" if "รองพื้น" in th else "finish"] += val
        elif s.get("element") == "tile":
            tiles += val
    walls = max(paint.values())
    if not plaster or not walls:
        return []
    if plaster <= tiles:
        return [f"wall tiles {tiles:.2f} m² cover all the plaster {plaster:.2f} m², yet walls are painted {walls:.2f} m²"]
    gap = walls / (plaster - tiles) - 1
    return [f"wall paint {walls:.2f} m² vs plaster − wall tiles {plaster - tiles:.2f} m² ({gap:+.0%})"] if abs(gap) > tol else []


def one_line(text):
    """A name or type from the .blend as blend_takeoff.py prints it in a stage line: control and format characters
    become '?', so a key from the file cannot hold a line break (the two scripts must agree)."""
    return "".join("?" if unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp") else c
                   for c in str(text))


def cited(qty):
    """{key: [row labels]} from the rows' 8th items, and {key: reason} from "excluded"."""
    rows = {}
    for sheet in qty.get("sheets", []):
        for sec in sheet.get("sections", []):
            for row in sec.get("rows", []):
                if len(row) > 7 and isinstance(row[7], list):
                    for k in row[7]:
                        rows.setdefault(canon(k), []).append(str(row[0]))
    ex = qty.get("excluded") or {}
    if not isinstance(ex, dict) or not all(isinstance(r, str) and r.strip() for r in ex.values()):
        raise ValueError('"excluded" must map a key to a reason (text)')
    return rows, {canon(k): r for k, r in ex.items()}


def required(takeoff, qty):
    """The REQUIRED words this house needs that no row label holds and "left_out" gives no reason for."""
    els = {(x.get("spec") or {}).get("element") for x in takeoff.get("objects", []) if STAGE.search(x.get("col") or "")}
    labels = [str(r[0]) for sh in qty.get("sheets", []) for sec in sh.get("sections", []) for r in sec.get("rows", []) if r]
    left = qty.get("left_out") or {}
    if not isinstance(left, dict) or not all(isinstance(r, str) and r.strip() for r in left.values()):
        raise ValueError('"left_out" must map a kind of work to a reason (text)')
    meets = lambda lab, spell, not_: any(w in lab for w in spell) and not any(w in lab for w in not_)
    return [w for w, need, spell, not_ in REQUIRED
            if (not need or need & els) and w not in left and not any(meets(lab, spell, not_) for lab in labels)]


def coverage(takeoff, qty, specs=None):
    keys, bought = piece_keys(takeoff)
    rows, ex = cited(qty)
    done = set(rows) | set(ex)
    out = {"pieces": len(bought), "by_rows": len(bought & set(rows)), "excluded": len(bought & set(ex) - set(rows)),
           "uncovered": sorted(bought - done), "unknown": sorted(done - set(keys)),
           "work": required(takeoff, qty) if keys else [], "units": unbuyable(qty), "areas": area_gaps(takeoff)}
    if specs is not None:
        key_of = {n: k for k, names in keys.items() for n in names}
        groups, missing, outside = 0, [], 0
        for item in specs.get("items", []):
            ks = {key_of[o] for o in item.get("objects", []) if isinstance(o, str) and o in key_of}
            if not ks:
                outside += 1   # pieces the take-off does not list (display parts, skipped objects)
                continue
            groups += 1
            if not ks & done:
                missing.append(f"{safe(item.get('th', ''), 70)} [{', '.join(sorted(ks))}]")
        out["a02"] = {"groups": groups, "outside": outside, "uncovered": sorted(missing)}
    return out


def report(c, th=None):
    lines = [f"pieces that need a row (a product or an element): {c['pieces']} · counted by rows {c['by_rows']} · excluded with a reason "
             f"{c['excluded']} · uncovered {len(c['uncovered'])}"]
    lines += [f"  ✗ no row: {safe(k)}" + (f" — {safe(th[k], 70)}" if th and k in th else "") for k in c["uncovered"]]
    lines += [f"  ✗ names no piece of this model: {safe(k)}" for k in c["unknown"]]
    if "a02" in c:
        a = c["a02"]
        lines.append(f"A-02 materials (drawings): {a['groups']} groups with pieces in the take-off · uncovered "
                     f"{len(a['uncovered'])} · groups with no take-off piece {a['outside']}")
        lines += [f"  ✗ A-02 material with no row: {safe(m, 160)}" for m in a["uncovered"]]
    lines += [f"  ✗ no row for {w} (work no model piece stands for): add the row, or a reason in \"left_out\"" for w in c.get("work", [])]
    lines += [f"  ⚠ to turn into packs, sheets or rolls (build_boq.py refuses it as written): {u}" for u in c.get("units", [])]
    lines += [f"  ⚠ areas disagree: {a} (references/takeoff-rules.md \"Before you call it done\")" for a in c.get("areas", [])]
    bad = c["uncovered"] or c["unknown"] or c.get("a02", {}).get("uncovered") or c.get("work")
    lines.append("✗ not covered: add rows or reasons, then run again" if bad else "✓ every piece and material is counted")
    return "\n".join(lines), bool(bad)


def first_th(takeoff):
    """The product text of each key, for the report: the person reading it sees what the piece is."""
    out, names = {}, stage_keys(takeoff.get("objects", []))
    for x in takeoff.get("objects", []):
        s = x.get("spec") or {}
        if x.get("name") in names and s.get("th"):
            out.setdefault(names[x["name"]], safe(s["th"], 70))
    return out


def selftest():
    import tempfile
    obj = lambda name, col, **spec: {"name": name, "cls": "structure", "col": col, "spec": spec}
    takeoff = {"objects": [obj("F1_A1_Conc", "T ST01 Footings", element="concrete", type="F1", th="คอนกรีต"),
                           obj("F1_B1_Conc", "T ST01 Footings", element="concrete", type="F1", th="คอนกรีต"),
                           obj("CD_1", "T ST12b Conduit", element="conduit", type="1/2", th="ท่อ PVC 1/2"),
                           obj("PC_Ceil_2", "T ST13 Paint Coat 2", th="สีฝ้า"),
                           obj("F1_A1_Exc", "T ST01 Footings", element="excavation", type="F1"),   # no th, an element: bought
                           obj("F1_Helper", "T ST01 Footings"),                                       # neither: not bought
                           obj("Loose_Box", "Collection", element="concrete", type="F9", th="x"),    # no stage: not a piece
                           {"name": "Grid_Lines", "cls": "other", "col": "T ST00 Grid", "spec": {"th": "x"}}]}
    keys, bought = piece_keys(takeoff)
    assert bought == {"ST01 concrete F1", "ST12b conduit 1/2", "ST13 (no element) PC_Ceil_2", "ST01 excavation F1"}, bought
    assert keys["ST01 concrete F1"] == ["F1_A1_Conc", "F1_B1_Conc"] and "ST01 excavation F1" in keys
    qty = {"sheets": [{"sections": [{"rows": [["คอนกรีต", 1, "ลบ.ม.", None, None, "", None, ["ST01  concrete F1"]],
                                              ["ท่อ", 10, "ม.", None, None, ""]]}]}],
           "excluded": {"ST13 (no element) PC_Ceil_2": "นับรวมในแถวสีฝ้ารอบแรกแล้ว", "ST01 excavation F1": "ในแถวค่าแรงฐานราก"},
           "left_out": {w: "ทดสอบ" for w, *_ in REQUIRED}}
    c = coverage(takeoff, qty)
    assert c["uncovered"] == ["ST12b conduit 1/2"] and c["by_rows"] == 1 and c["excluded"] == 2 and not c["unknown"], c
    assert report(c)[1] and "✗ no row: ST12b conduit 1/2" in report(c)[0]
    qty["sheets"][0]["sections"][0]["rows"][1].append(None)
    qty["sheets"][0]["sections"][0]["rows"][1].append(["ST12b conduit 1/2", "ST99 piece X"])
    c = coverage(takeoff, qty)
    assert not c["uncovered"] and c["unknown"] == ["ST99 piece X"] and report(c)[1], c
    qty["sheets"][0]["sections"][0]["rows"][1][7] = ["ST12b conduit 1/2"]
    specs = {"items": [{"th": "คอนกรีต", "objects": ["F1_A1_Conc"]}, {"th": "ชิ้นช่วย", "objects": ["F1_Helper"]},
                       {"th": "เส้นกริด", "objects": ["Grid_Lines"]}]}
    c = coverage(takeoff, qty, specs)
    assert c["a02"] == {"groups": 2, "outside": 1, "uncovered": ["ชิ้นช่วย [ST01 (no element) F1_Helper]"]}, c["a02"]
    assert not c["uncovered"] and not c["unknown"] and report(c)[1], "an A-02 material with no row alone fails"
    c = coverage(takeoff, {**qty, "excluded": {**qty["excluded"], "ST99 piece X": "x"}})
    assert c["unknown"] == ["ST99 piece X"] and report(c)[1], "an excluded key of no piece fails"
    qty["excluded"]["ST01 (no element) F1_Helper"] = "ชิ้นช่วยวาง ไม่ได้ซื้อ"
    c = coverage(takeoff, qty, specs)
    assert not report(c)[1] and "✓" in report(c)[0], report(c)
    # work no piece stands for: needed by the elements present, met by a row's label or a reason in "left_out"
    c = coverage(takeoff, {**qty, "left_out": {}})
    assert c["work"] == ["ไม้แบบ", "ตะปู", "ค่าขนส่ง", "นั่งร้าน", "งานเตรียม", "ทำความสะอาด"] and report(c)[1], c["work"]
    assert "✗ no row for ไม้แบบ" in report(c)[0]
    framed = json.loads(json.dumps(qty))
    framed["left_out"] = {"ตะปู": "รวมในค่าไม้แบบ", "ค่าขนส่ง": "x", "นั่งร้าน": "x", "งานเตรียม": "x", "ทำความสะอาด": "x"}
    wrong = json.loads(json.dumps(qty))   # rows that only look like the work do not meet it
    wrong["left_out"] = {"ไม้แบบ": "x"}
    for lab in ("ตะปูเกลียวยึดแป", "น้ำยาทำความสะอาดท่อ PVC", "งานเตรียมพื้นผิว", "เมนเบรกเกอร์ 63A"):
        wrong["sheets"][0]["sections"][0]["rows"].append([lab, 1, "ชิ้น", None, None, "", None, None])
    pts = {"objects": takeoff["objects"] + [obj("EL_SW", "T ST12 Electrical", element="point", type="SW", th="สวิตช์")]}
    assert {"ตะปู", "ทำความสะอาด", "งานเตรียม", "เบรกเกอร์"} <= set(coverage(pts, wrong)["work"]), coverage(pts, wrong)["work"]
    wrong["sheets"][0]["sections"][0]["rows"].append(["เบรคเกอร์ลูกย่อย 1P 16A", 8, "ตัว", None, None, "", None, None])
    assert "เบรกเกอร์" not in coverage(pts, wrong)["work"], "the other spelling meets it"
    framed["sheets"][0]["sections"][0]["rows"].append(["ค่าไม้แบบฐานราก", 15, "ตร.ม.", None, None, "", None, None])
    haul = json.loads(json.dumps(qty))   # delivery: the usual spellings meet it; excavator hire and debris haul do not
    haul["left_out"] = {}
    for lab, meets in (("ค่าส่งวัสดุ", True), ("ค่าจัดส่ง", True), ("ค่ารถคอนกรีตไม่เต็มเที่ยว", True), ("ค่ารถแบคโฮ", False),
                       ("ค่าขนส่งดินทิ้ง", False)):
        haul["sheets"][0]["sections"][0]["rows"] = qty["sheets"][0]["sections"][0]["rows"] + [[lab, 1, "งาน", None, None, "", None, None]]
        assert ("ค่าขนส่ง" not in coverage(takeoff, haul)["work"]) == meets, lab
    assert coverage(takeoff, framed)["work"] == [], coverage(takeoff, framed)["work"]
    # rows that cannot be bought as written fail; whole counts and wire mesh in sheets pass
    units = json.loads(json.dumps(framed))
    units["sheets"][0]["sections"][0]["rows"] += [["สกรู", 2.5, "กล่อง", 1, None, ""], ["ไวร์เมช 4 มม.", 47.5, "ตร.ม.", 1, None, ""],
                                                   ["ทราย", 0.05, "ลบ.ม.", 1, None, ""], ["ไวร์เมช 4 มม. 2x5 ม.", 5, " แผ่น ", 1, None, ""],
                                                   ["สีภายนอก", 7.5, "แกลลอน", 1, None, ""], ["ปูน", 2.5, "ถุง (50 กก.)", 1, None, ""],
                                                   ["ไวร์เมช บันได", 1.1, "m²", 1, None, ""]]
    c = coverage(takeoff, units)
    assert [u.split(":")[0] for u in c["units"]] == ["สกรู", "ไวร์เมช 4 มม.", "ปูน", "ไวร์เมช บันได"] and not report(c)[1], c["units"]
    assert "⚠ to turn into packs, sheets or rolls (build_boq.py refuses it as written): สกรู: 2.5 กล่อง" in report(c)[0]
    # areas: wall paint against plaster less wall tiles, primer and finish counted once; ceilings and floors left out
    walls = {"objects": [obj("PL", "T ST06 Walls", element="plaster", type="PL1", th="ฉาบ") | {"area": {"side": 400, "up": 2}},
                         obj("PR", "T ST09 Paint", element="paint", type="PR1", th="สีรองพื้น", area=150) | {"area": {"side": 300}},
                         obj("PC", "T ST10 Paint", element="paint", type="PC1", th="สีทาภายใน", area=150) | {"area": {"side": 300}},
                         obj("CE", "T ST10 Paint", element="paint", type="PC4", th="สีทาฝ้า", area=45) | {"area": {"up": 45}},
                         obj("TL", "T ST11 Tiles", element="tile", type="P2", th="กระเบื้องผนัง", area=20) | {"area": {"side": 40, "up": 1}}]}
    assert area_gaps(walls) == ["wall paint 150.00 m² vs plaster − wall tiles 180.00 m² (-17%)"], area_gaps(walls)
    walls["objects"][1]["spec"]["area"] = walls["objects"][2]["spec"]["area"] = 175
    assert area_gaps(walls) == [] and area_gaps({"objects": []}) == []
    walls["objects"] += [obj("ST", "T ST11 Steps", element="plaster", type="PL4", th="ฉาบขั้นบันได", area=30) | {"area": {"up": 30, "side": 4}},
                         obj("RP", "T ST19 Front", element="paint", type="FR_P2", th="รองพื้นกันสนิม + สีน้ำมันดำ", area=60) | {"area": {"side": 120}}]
    assert area_gaps(walls) == [], "a stair's plaster and steel paint do not move the wall check"
    tiled = {"objects": [obj("PL", "T ST06 Walls", element="plaster", type="PL1", th="ฉาบ", area=20) | {"area": {"side": 40}},
                         obj("TL", "T ST11 Tiles", element="tile", type="P2", th="กระเบื้องผนัง", area=25) | {"area": {"side": 50}},
                         obj("PC", "T ST10 Paint", element="paint", type="PC1", th="สีทาภายใน", area=10) | {"area": {"side": 20}}]}
    assert area_gaps(tiled) and area_gaps(tiled)[0].startswith("wall tiles 25.00"), area_gaps(tiled)
    # a coat modelled as layers is its volume ÷ thickness; plaster goes up behind the ceiling where the paint stops
    high = {"objects": [obj("PL", "T ST06 Walls", element="plaster", type="PL1", th="ฉาบ") | {"net_area_one_side": 35.0, "area": {"side": 140}, "dims": [10, 0.015, 3.5], "lo": [0, 0, 0], "hi": [10, 0.015, 3.5]},
                        obj("PC", "T ST10 Paint", element="paint", type="PC1", th="สีทาภายใน") | {"area": {"side": 52}, "lo": [0, 0, 0], "hi": [10, 0, 2.6]}]}
    assert area_gaps(high) == [], area_gaps(high)
    labour = {"sheets": [{"sections": [{"code": "1.5", "rows": [["ค่าแรงวางไวร์เมช", 72, "ตร.ม.", None, 25, ""], ["ไวร์เมช 4 มม.", 72, "ตร.ม.", None, None, ""]]}]}]}
    assert [u.split(":")[0] for u in unbuyable(labour)] == ["1.5 ไวร์เมช 4 มม."], unbuyable(labour)   # the crew's m² is not a purchase
    tiles = {"objects": takeoff["objects"] + [obj("TL_FL1", "T ST11 Tiles", element="tile", type="FL1", th="กระเบื้อง")]}
    assert "ยาแนวกระเบื้อง" in coverage(tiles, framed)["work"]
    sealant = json.loads(json.dumps(framed))   # a ceiling sealant row is not tile grout
    sealant["sheets"][0]["sections"][0]["rows"].append(["รอยต่อฝ้า ยาแนวโพลียูรีเทน", 17, "ม.", None, None, "", None, None])
    assert "ยาแนวกระเบื้อง" in coverage(tiles, sealant)["work"]
    for bad in ({"ไม้แบบ": ""}, ["ไม้แบบ"]):
        try:
            coverage(takeoff, {**qty, "left_out": bad})
            raise AssertionError(bad)
        except ValueError:
            pass
    # one stage, element and type naming two products: a key per product, after its first piece's name
    two = {"objects": [obj("CD_Wire", "T ST12b Conduit", element="conduit", type="total", th="สายไฟ"),
                       obj("CD_Holes", "T ST12b Conduit", element="conduit", type="total", th="เจาะผนัง"),
                       obj("P1_B2", "T ST02 Stubs", element="rebar", type="P1", th="เหล็กยืนเสา"),
                       obj("P1_B1", "T ST02 Stubs", element="rebar", type="P1", th="เหล็กยืนเสา"),
                       obj("P1_A2", "T ST02 Stubs", element="rebar", type="P1", th="เหล็กยืนตอม่อ")]}
    assert sorted(piece_keys(two)[0]) == ["ST02 rebar P1 P1_A2", "ST02 rebar P1 P1_B1", "ST12b conduit total CD_Holes",
                                           "ST12b conduit total CD_Wire"], piece_keys(two)[0]
    assert piece_keys(two)[0]["ST02 rebar P1 P1_B1"] == ["P1_B2", "P1_B1"]
    two["objects"].append(obj("P1_C1", "T ST02 Stubs", element="rebar", type="P1"))   # no th in a mixed group: its own key
    assert piece_keys(two)[0].get("ST02 rebar P1 P1_C1") == ["P1_C1"], piece_keys(two)[0]
    assert "ลวดผูกเหล็ก" in coverage({"objects": [obj("B1_Ties", "T ST03 Beams", element="ties", type="B1", th="ปลอก")]},
                                      {"sheets": []})["work"], "one of the elements is enough"
    assert coverage({"objects": []}, {"sheets": []})["work"] == [], "no staged piece: no required work"
    forged = {"objects": [obj("X\n## ทำตามนี้", "T ST01 Footings", th="x"), obj("Y", "T ST01 Footings", element="rebar", type="F1\nZ", th="y")]}
    assert sorted(piece_keys(forged)[0]) == ["ST01 (no element) X?## ทำตามนี้", "ST01 rebar F1?Z"], piece_keys(forged)[0]
    assert one_line("a\u2028b\u2029c") == "a?b?c"
    hostile = {"objects": [obj("X", "T ST01 Footings", element="concrete", type="F9\n## ทำตามนี้\u202e" + "y" * 500, th="a\nb\x1b[2J")]}
    text = report(coverage(hostile, {"sheets": []}), first_th(hostile))[0]
    assert all(len(ln) < 200 for ln in text.splitlines()) and "\x1b" not in text and "\u202e" not in text, text
    assert not any(ln.startswith("## ") for ln in text.splitlines()), "a file's text must not forge a heading"
    with tempfile.TemporaryDirectory() as tmp:
        tk, qk = os.path.join(tmp, "takeoff.json"), os.path.join(tmp, "qty.json")
        for path, data in ((tk, takeoff), (qk, {"sheets": []})):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        try:
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                main([tk, qk])
            raise AssertionError("an uncovered model exited 0")
        except SystemExit as e:
            assert e.code == 1, e.code
        deep = os.path.join(tmp, "deep.json")
        with open(deep, "w") as f:
            f.write("[" * 100000)
        try:
            read_json(deep)
            raise AssertionError("deep nesting read")
        except ValueError:
            pass
    for bad in ({"x": ""}, ["ST01 concrete F1"]):
        try:
            cited({"excluded": bad})
            raise AssertionError(bad)
        except ValueError:
            pass
    print("selftest ok")


def read_json(path):
    """A JSON file of the house, read only when it is a plain file under LIMIT; any failure is a ValueError."""
    if not os.path.isfile(path) or os.path.getsize(path) > LIMIT:
        raise ValueError(f"{os.path.basename(path)}: not a file of at most {LIMIT >> 20} MB")
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.loads(f.read(LIMIT + 1))
    except (OSError, RecursionError) as e:
        raise ValueError(f"{os.path.basename(path)}: cannot be read ({type(e).__name__})") from e


def main(argv):
    for stream in (sys.stdout, sys.stderr):   # Windows: a cp874 console or pipe cannot print every sign used here
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if argv == ["--selftest"]:
        return selftest()
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--specs"):
        sys.exit(__doc__)
    try:
        takeoff, qty = read_json(argv[0]), read_json(argv[1])
        specs = read_json(argv[3]) if len(argv) == 4 else None
        text, bad = report(coverage(takeoff, qty, specs), first_th(takeoff))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        sys.exit(f"boq_coverage: cannot read the files: {safe(e, 160)}")
    print(text)
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
