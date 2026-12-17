"""Rows of the structure and the roof, from the stage pieces (make_qty.py runs these). Each rule takes the groups it
knows out of the pool and writes their rows; a group no rule takes becomes a ⚠ row of its own in make_qty, so a piece
is never lost. Sizes, bars and grades are read from the pieces, never chosen here."""
import re

from qty_book import EPS, clean, txt, up

STICK = 6.0                 # a steel section is sold in 6 m sticks when its spec gives no stock
STAGE_SEC = {"ST00": "prep", "ST01": "foot", "ST02": "foot", "ST03": "beam", "ST03b": "slab", "ST04": "slab", "ST05": "col",
             "ST06": "wall", "ST07": "roof", "ST08": "ceil", "ST09": "paint", "ST10": "paint", "ST13": "paint", "ST11": "floor",
             "ST12": "elec", "ST12b": "wire", "ST14": "open", "ST15": "deco", "ST16": "drain", "ST17": "san", "ST19": "out"}
CONCRETE = {"concrete"}
BARS = {"rebar", "ties", "stirrups", "rebar_row", "dowel"}
STEEL = {"steel", "steel_post", "steel_beam", "steel_frame", "steel_hanger", "rail", "angle", "batten"}


def sec_of(g, default="out"):
    return STAGE_SEC.get(g.st, default)


def take(pool, test):
    """The groups that pass test, taken out of the pool."""
    hit = [g for g in pool if test(g)]
    pool[:] = [g for g in pool if g not in hit]
    return hit


def keys(gs):
    return [g.key for g in gs]


def by(gs, f):
    out = {}
    for g in gs:
        out.setdefault(f(g), []).append(g)
    return out


def total_of(parts, unit=""):
    return " + ".join(txt(p) for p in parts if p) + (f" {unit}" if unit else "")


# ---- ground and concrete

def earth(bk, pool):
    digs = take(pool, lambda g: g.el == "excavation")
    if digs:
        vol, deep = sum(g.m3() for g in digs), max(o["dims"][2] for g in digs for o in g.xs if o.get("dims"))
        bands = (("มากกว่า 100", vol > 100, 121), ("ตั้งแต่ 25 - 100", 25 <= vol <= 100, 153), ("น้อยกว่า 25", vol < 25, 181))
        depth = "มากกว่า 100" if deep <= 1.0 + EPS else "ตั้งแต่ 25 - 100" if deep <= 1.5 + EPS else "น้อยกว่า 25"
        words = max((w for w, yes, _ in bands if yes or w == depth), key=lambda w: next(r for x, _, r in bands if x == w))
        for sec, gs in by(digs, sec_of).items():   # the dearer of the two lines the total volume and the depth point at
            bk.work(sec, f"ขุดดินและถมคืน ({bk.name(sec)})", sum(g.m3() for g in gs), "ลบ.ม.", "1.3.1", [words], keys(gs),
                    f"ปริมาตรหลุมในโมเดล · ขุดทั้งบ้าน {txt(vol)} ลบ.ม. ลึกสุด {txt(deep)} ม.")
    sand = take(pool, lambda g: g.el == "sand")
    if sand:
        net = sum(g.m3() for g in sand)
        bk.material(sec_of(sand[0]), "ทรายหยาบรองพื้น (ซื้อครั้งเดียว)", up(net, 0.5), "ลบ.ม.",
                    f"ทรายอัดแน่นในโมเดล {txt(net)} ลบ.ม. ปัดขึ้นขั้น 0.5", keys(sand), form="ทรายหยาบ", **bk.within("เททรายรองพื้น"))
        bk.work(sec_of(sand[0]), "เททรายรองพื้น", net, "ลบ.ม.", "1.5", ["ใส่ทรายรองก้นหลุม"], keys(sand))
    fill = take(pool, lambda g: g.el == "fill")
    if fill:
        net = sum(g.m3() for g in fill)
        bk.material("slab", "ดินถม (ซื้อ เผื่อยุบตัว)", up(net * 1.25, 0.5), "ลบ.ม.",
                    f"⚠ ปริมาตรหลังบดอัด {txt(net)} ลบ.ม. × 1.25 ค่าเผื่อยุบตัว ปรับตามดินจริงและระดับดินเดิม", keys(fill),
                    why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", **bk.within("ถมดินบดอัดใต้พื้น"))
        bk.work("slab", "ถมดินบดอัดใต้พื้น", net, "ลบ.ม.", "1.4", ["ขนจากกองใกล้อาคาร"], keys(fill))


def grade(g):
    m = re.search(r"St\.?\s*(\d{3})|(\d{3})\s*ksc", str(g.get("grade") or g.th), re.I)
    return (m.group(1) or m.group(2)) if m else ""


def concrete(bk, pool):
    lean = take(pool, lambda g: g.el == "lean_concrete")
    for sec, gs in by(lean, sec_of).items():
        net = sum(g.m3() for g in gs)
        bk.material(sec, f"คอนกรีตหยาบรองพื้น ({bk.name(sec)})", up(net, 0.5), "ลบ.ม.", f"ในโมเดล {txt(net)} ลบ.ม. ปัดขึ้นขั้น 0.5",
                    keys(gs), form="คอนกรีตหยาบ", **bk.rate("1.7", f"อาคาร{'หลายชั้น' if bk.storeys > 1 else 'ชั้นเดียว'}"))
    pours = take(pool, lambda g: g.el in CONCRETE)
    floors = "หลายชั้น" if bk.storeys > 1 else "ชั้นเดียว"
    for (sec, gr, wall), gs in by(pours, lambda g: (sec_of(g), grade(g), g.st == "ST06")).items():
        net = sum(g.m3() for g in gs)
        if net <= EPS:
            pool.extend(gs)   # no volume to read: left for the ⚠ row
            continue
        if sec == "drain":
            sec = "tank"   # pads under the tank and the pump
        words = " · ".join(dict.fromkeys(re.sub(r"^คอนกรีต", "", clean(g.th)) for g in gs if g.th))[:90]
        name = f"St.{gr} ksc" if gr else "(กำลังอัดตามแบบ)"
        line = dict(form="คอนกรีต St.240 ksc")
        if not gr:
            line["guess"] = "แบบในโมเดลไม่บอกกำลังอัด ใช้บรรทัด St.240"
        elif gr != "240":
            line["guess"] = f"ฟอร์มไม่มี St.{gr} ใช้บรรทัด St.240"
        n, big = sum(len(g.xs) for g in gs), max(g.largest() for g in gs)
        small = (net < 0.5 - EPS or wall) and big < 0.5
        flag = "⚠ ให้วิศวกรยืนยันว่ากำลังอัดเป็นทรงกระบอกหรือลูกบาศก์" if gr else "⚠ กำลังอัดต้องดูจากแบบ"
        if small and (net < 0.5 - EPS or n * big + EPS >= net):   # poured a little at a time against the brick, or a pad: mixed on site
            times = f" · {n} ครั้ง ใหญ่สุด {txt(up(big, 0.001))}" if net >= 0.5 - EPS else ""
            if "guess" not in line:
                line["guess"] = "ผสมเองหน้างาน ใช้ราคาคอนกรีตผสมเสร็จ"
            bk.material(sec, f"คอนกรีตผสมเอง {name} ({bk.name(sec)})", max(round(net, 3), 0.01), "ลบ.ม.", f"{words}{times}", keys(gs),
                        flag=flag, **line, **bk.rate("1.6.2", "กรณีผสมเอง", f"อาคาร{floors}"))
        else:
            bk.material(sec, f"คอนกรีตผสมเสร็จ {name} ({bk.name(sec)})", up(net, 0.5), "ลบ.ม.",
                        f"{words} · ในโมเดล {txt(net)} ลบ.ม. ปัดขึ้นขั้น 0.5", keys(gs), flag=flag, **line, **bk.rate("1.7", f"อาคาร{floors}"))
    forms(bk, [g for g in pours if g.m3() > EPS])


def forms(bk, pours):
    """Formwork by section: the stage's own figure, else the vertical faces of the pour."""
    area = {}
    for g in pours:
        if g.has("ไม่ใช้แบบ|หล่อชนอิฐ"):
            continue
        for o, s in zip(g.xs, g.specs):
            a = next((s[f] for f in ("form", "formwork") if isinstance(s.get(f), (int, float))), None)
            if a is None and g.st == "ST06":
                continue   # posts and lintels are cast against the brick
            if a is None:
                a, d = (o.get("area") or {}).get("side", 0), o.get("dims") or [0, 0, 0]
                if d[2] < 0.35 and d[0] * d[1] > 2:   # a slab modelled in panels: only its outer edge is boarded
                    a = min(a, 2 * (d[0] + d[1]) * d[2])
            sec = "tank" if sec_of(g) == "drain" else sec_of(g)
            area.setdefault(sec, [0, []])
            area[sec][0] += a
            area[sec][1].append(g.key)
    for sec, (a, ks) in area.items():
        if a > 0.05:
            bk.material(sec, f"ไม้แบบ ({bk.name(sec)})", round(a, 2), "ตร.ม.", "ผิวข้างของคอนกรีตในโมเดล หรือพื้นที่แบบที่ขั้นนั้นเขียนไว้", ks,
                        form="ไม้แบบ", **bk.rate("1.8.1", "น้อยกว่า 5,000"))
    total = sum(a for a, _ in area.values() if a > 0.05)
    if total:
        first = next(s for s, (a, _) in area.items() if a > 0.05)
        bk.material(first, "ตะปู งานไม้แบบ (ซื้อครั้งเดียว)", up(total * 0.25), "กก.", f"0.25 กก. ต่อไม้แบบ 1 ตร.ม. × {txt(total)} ตร.ม.",
                    [k for _, ks in area.values() for k in ks], buy=dict(kind="nail"), form="ตะปู", labour=0, work="ค่าแรงรวมในแถว ไม้แบบ")


# ---- bars, mesh, plates

def bar_of(g):
    m = re.search(r"\b(RB|DB)\s*(\d+)", f"{g.get('bar') or ''} {g.th}")
    return (m.group(1), int(m.group(2))) if m else None


def rebar(bk, pool):
    bars = take(pool, lambda g: g.el in BARS and bar_of(g) and g.metres() > EPS)
    heavy = {}
    for (sec, bar), gs in sorted(by(bars, lambda g: (sec_of(g), bar_of(g))).items(), key=lambda x: (list(STAGE_SEC.values()).index(x[0][0]), x[0][1])):
        kind, d = bar
        kg = d * d * 0.00617
        cut = {g.key: 1.10 if g.el in ("rebar", "rebar_row") and g.span() > 5 else 1.05 for g in gs}   # a bar over half a stick wastes more
        need = sum(g.metres() * cut[g.key] for g in gs)
        grade_ = "SD40" if kind == "DB" else "SR24"
        word = "เหล็กข้ออ้อย" if kind == "DB" else "เหล็กเส้นกลม"
        parts = " + ".join(f"{txt(g.metres())}×{cut[g.key]:.2f}" for g in gs)
        form = next((f for f in bk.rates.forms if f.startswith(f"{word} {kind}{d} ")), None)
        bk.material(sec, f"{word} {kind}{d} {grade_} ยาว 10 ม. ({bk.name(sec)})", up(need / 10), "เส้น",
                    f"{parts} = {txt(need)} ม. ÷ 10", keys(gs), buy=dict(kind="bar", d=d, deformed=kind == "DB"), form=form,
                    flag="⚠ ตรวจแผนตัดเหล็ก (มีท่อนยาวเกินครึ่งเส้น)" if 1.10 in cut.values() else "",
                    **bk.within(f"ตัด ดัด ผูกเหล็ก ({bk.name(sec)})"))
        heavy.setdefault(sec, []).append((d, sum(g.metres() for g in gs) * kg, gs))
    for sec, hs in heavy.items():
        for small in (True, False):
            part = [h for h in hs if (h[0] < 10) == small]
            if part:
                item = ("1.10.1", ["น้อยกว่า 10 มม."]) if small else ("1.10.2", ["10 - 16 มม."])
                bk.work(sec, f"ตัด ดัด ผูกเหล็ก Ø {'น้อยกว่า 10' if small else '10 - 16'} มม. ({bk.name(sec)})", sum(h[1] for h in part), "กก.",
                        item[0], item[1], [k for h in part for k in keys(h[2])], "น้ำหนักสุทธิในโมเดล (ไม่รวมเศษตัด)", near=any(h[0] > 16 for h in part), per=0.001, how="ต่อ กก.")   # the list ends at 16 mm
    tons = sum(h[1] for hs in heavy.values() for h in hs) / 1000
    if tons:
        first = next(iter(heavy))
        bk.material(first, "ลวดผูกเหล็ก (ซื้อครั้งเดียว)", up(tons * 18), "กก.", f"18 กก. ต่อเหล็ก 1 ตัน × {txt(tons)} ตัน",
                    [k for hs in heavy.values() for h in hs for k in keys(h[2])], buy=dict(kind="tie_wire"), form="ลวดผูกเหล็ก",
                    **bk.within("ตัด ดัด ผูกเหล็ก"))
    glue = [g for g in bars if g.has("อีพ็อกซี่")]
    if glue:
        holes = sum(g.count() for g in glue)
        bk.material(sec_of(glue[0]), "อีพ็อกซี่เสียบเหล็ก หลอด 300 มล.", up(holes / 20), "หลอด", f"⚠ {txt(holes)} รู ประมาณ 20 รูต่อหลอด ดูอัตราบนหลอด",
                    keys(glue), buy=dict(kind="epoxy"), **bk.ask)


def mesh(bk, pool):
    nets = take(pool, lambda g: g.el == "mesh")
    for bar, gs in by(nets, lambda g: str(g.get("bar") or clean(g.th))).items():
        area = sum(g.m2() for g in gs)
        wire, grid = (float(m.group(1)) if m else None for m in (re.search(r"(\d+(?:\.\d+)?)\s*มม", bar), re.search(r"@\s*(0?\.\d+)", bar)))
        four = wire == 4 and grid == 0.2
        bk.material(sec_of(gs[0]), f"ไวร์เมช {re.sub(r'(?i)wire mesh', '', bar).strip()} ม้วน 2 × 50 ม. (ซื้อครั้งเดียว)", up(area * 1.10 / 100), "ม้วน",
                    f"ปู {txt(area)} ตร.ม. × 1.10 ทาบ ÷ 100 ตร.ม./ม้วน", keys(gs), buy=dict(kind="mesh", wire=wire, grid=grid),
                    form="ตะแกรงเหล็ก Wire mesh 4 มม. @0.20 ม้วน 2×50 ม." if four else None, **bk.within("วางไวร์เมช"))
        bk.work(sec_of(gs[0]), "วางไวร์เมช", area, "ตร.ม.", "1.10.4", ["Wire mesh"], keys(gs))


def mm(th):
    """The sizes a product's words give, in millimetres: "200 × 200 × 10 มม.", "5×5×0.23 ซม."."""
    m = re.search(r"L?\s*(\d+(?:\.\d+)?)\s*[×x]\s*(\d+(?:\.\d+)?)(?:\s*[×x]\s*(\d+(?:\.\d+)?))?(?:\s*[×x]\s*(\d+(?:\.\d+)?))?\s*(มม|ซม)?", th)
    if not m:
        return []
    k = 10 if m.group(5) == "ซม" else 1
    return [round(float(x) * k, 2) for x in m.groups()[:4] if x]


def plates(bk, pool):
    for (sec, th), gs in by(take(pool, lambda g: g.el in ("plate", "steel_plate") and len(mm(g.th)) == 3), lambda g: (sec_of(g), clean(g.th))).items():
        a, b, t = mm(th)
        kg = a * b * t * 0.00785 / 1000
        bk.material(sec, f"{re.sub('^เพลท(?!เหล็ก)', 'เพลทเหล็ก', th)} ({bk.name(sec)})", up(sum(g.count() for g in gs)), "แผ่น",
                    f"แผ่นละ {txt(round(kg, 3))} กก.", keys(gs), buy=dict(kind="plate", mm=t, kg=round(kg, 4)),
                    **bk.rate("1.11.3", "E60", per=kg, how=f"× {txt(round(kg, 3))} กก./แผ่น"))
    for g in take(pool, lambda g: g.el == "anchor_bolt"):
        bk.material(sec_of(g), f"{clean(g.th)}{'' if 'M1' in g.th or not g.get('bar') else ' ' + str(g.get('bar'))}", up(g.count()), "ตัว", "นับจากโมเดล", [g.key],
                    buy=dict(kind="chem_bolt" if g.has("เคมี") else "j_bolt", words=f"{clean(g.th)} {g.get('bar') or ''}"), **bk.third)


def ground_misc(bk, pool):
    for g in take(pool, lambda g: g.el == "plank"):
        a = sum((o.get("area") or {}).get("up", 0) for o in g.xs)
        bk.material("slab", clean(g.th), round(a or g.m2(), 2), "ตร.ม.", " · ".join(x for x in (f"{txt(g.count())} แผ่น", str(g.get("to_order") or "")) if x),
                    [g.key], form="แผ่นพื้นสำเร็จรูป รับน้ำหนักไม่น้อยกว่า 200 กก./ตร.ม.", flag="⚠ ความยาวและจำนวนลวดให้โรงงานยืนยัน", **bk.ask)
    worms = take(pool, lambda g: g.st == "ST03b" or g.has("ปลวก"))
    if worms:
        a = sum(g.m2() for g in worms if g.el in ("termite_area", "area", "finish"))
        told = a > EPS
        if not told:   # only pipes: the floors, and a tenth more for the walls on them
            a = bk.area * 1.10
        pipe = sum(g.metres() for g in worms if g.el in ("termite_pipe", "pipe"))
        if a > EPS:
            bk.material("slab", "งานระบบท่อป้องกันปลวก (ท่อ หัวฉีด และน้ำยา)", round(a, 2), "ตร.ม.",
                        ("" if told else "⚠ โมเดลไม่บอกพื้นที่ คิดจากพื้นที่ใช้สอย × 1.10 · ") + "พื้นที่ใต้อาคาร" + (f" · ท่อในโมเดล {txt(pipe)} ม. หัวอัดน้ำยารวมในราคาระบบ" if pipe else ""), keys(worms), form="งานกำจัดปลวก")
        else:
            bk.material("slab", "ท่อระบบป้องกันปลวก พร้อมน้ำยา", round(pipe, 2) or 1, "ม." if pipe else "งาน", "ความยาวท่อในโมเดล โมเดลไม่บอกพื้นที่", keys(worms),
                        why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", **bk.ask)
    for g in take(pool, lambda g: g.has("พลาสติก PE|กันชื้น") and g.el == "membrane"):
        bk.material("slab", clean(g.th), up(g.m2() * 1.10), "ตร.ม.", f"{txt(g.m2())} ตร.ม. × 1.10 ทาบ", [g.key], buy=dict(kind="pe_sheet"), **bk.ask)


# ---- steel sections and the roof

def profile(th):
    """(word, sizes in mm, label) of a steel section named in a product's words, or None."""
    for pat, word in ((r"เหล็กกล่อง", "เหล็กกล่อง"), (r"เหล็กฉาก", "เหล็กฉาก"), (r"(?:\bC|ตัวซี|ประกบ C?)\s*(?=\d)", "เหล็กตัวซี")):
        m = re.search(pat, th)
        if m:
            size = mm(th[m.end():] if word != "เหล็กตัวซี" else th[m.start():])
            if len(size) >= 2:
                galv = " กัลวาไนซ์" if "กัลวาไนซ์" in th else ""
                return word, tuple(size), f"{word}{galv} {' × '.join(txt(x) for x in size)} มม."
    return None


def kg_m(word, size):
    if word == "เหล็กฉาก":
        a, b, t = size if len(size) == 3 else (size[0], size[0], size[1])
        return (a + b - t) * t * 0.00785
    if word == "เหล็กกล่อง" and len(size) == 3:
        a, b, t = size
        return (2 * (a + b) - 4 * t) * t * 0.00785
    if word == "เหล็กตัวซี" and len(size) == 4:
        a, b, c, t = size
        return (a + 2 * b + 2 * c - 4 * t) * t * 0.00785
    return 0


def short_piece(th):
    m = re.search(r"ยาว\s*(\d+(?:\.\d+)?)\s*(ซม|ม)\.", th)
    return float(m.group(1)) / (100 if m.group(2) == "ซม" else 1) if m else 0


def sections(bk, pool):
    """Steel sections by profile: sticks to buy, then one labour row a section by weight."""
    def is_section(g):
        return profile(g.th) and not (g.el == "steel" and g.st == "ST08") and (
            g.el in STEEL or g.el in ("piece", "joist") and (g.get("kg") or g.has(r"^เหล็ก(กล่อง|ฉาก)")))
    steel = take(pool, is_section)
    weight = {}
    for (sec, (word, size, label)), gs in by(steel, lambda g: ("roof" if g.st == "ST06" else sec_of(g), profile(g.th))).items():
        each, runs = 0, []
        for g in gs:
            part = short_piece(g.th) if g.total("length") is None and not any(o.get("members") for o in g.xs) else 0
            if g.el == "piece" and g.total("length") is None and short_piece(g.th) and short_piece(g.th) < 1:
                part = short_piece(g.th)
            r = [part] * int(g.count()) if part else g.runs()
            if g.total("length") is not None and not any(o.get("members") for o in g.xs):
                n = max(int(g.total("count") or 1), 1)
                r = [g.total("length") / n] * n
            runs += r
            each += sum(r)
        spec_kg = [g.total("kg") for g in gs]
        unit_kg = next((g.get("kg_m") / max(g.get("pieces") or 1, 1) for g in gs if g.get("kg_m")), None) or kg_m(word, size)
        kg = sum(spec_kg) if all(spec_kg) else each * unit_kg
        stock = next((g.get("stock") for g in gs if g.get("stock")), STICK)
        need = sum(x * (1.10 if 3 < x <= stock else 1.05) for x in runs)
        form = next((f for f in bk.rates.forms if f.startswith(f"{word} {'×'.join(txt(x) for x in size)} ") or
                     word == "เหล็กตัวซี" and f.startswith("เหล็กตัวซี") and size[:2] == (100, 50) and size[-1] in (2.3,)), None)
        what = " · ".join(dict.fromkeys(w for w in (re.split(r"\s*(?:2C|เหล็ก|C \d)", clean(g.th))[0] for g in gs) if w)) or "เหล็กในโมเดล"
        bk.material(sec, f"{label} ยาว {txt(stock)} ม. ({bk.name(sec)})", up(need / stock), "เส้น",
                    f"{what if len(what) <= 80 else what[:what.rfind(' · ', 0, 80)]} · {txt(each)} ม. เผื่อตัด 5-10% = {txt(need)} ม. ÷ {txt(stock)}", keys(gs),
                    buy=dict(kind="section", word=word, size=list(size), kg=round(unit_kg * stock, 3), stock=stock), form=form,
                    flag="⚠ วิศวกรยืนยันขนาดเหล็กโครงหลังคา" if sec == "roof" else "",
                    **bk.within(f"ประกอบติดตั้งเหล็กรูปพรรณ ({bk.name(sec)})"))
        weight.setdefault(sec, [0, [], 0])
        weight[sec][0] += kg
        weight[sec][1] += keys(gs)
        weight[sec][2] += sum(g.skin() for g in gs if g.el != "rail")
    welds = take(pool, lambda g: g.el == "weld")
    for sec, (kg, ks, skin) in weight.items():
        roof = sec == "roof"
        bk.work(sec, f"ประกอบติดตั้งเหล็กรูปพรรณ ({bk.name(sec)})", kg, "กก.", "1.11.1" if roof else "1.11.3", ["โครงหลังคาทั่วไป"] if roof else ["E60"],
                ks + [g.key for g in welds if (sec_of(g) == sec) or len(weight) == 1], "น้ำหนักสุทธิในโมเดล · อัตรานี้รวมลวดเชื่อมแล้ว จึงไม่มีแถวลวดเชื่อม")
        if roof and skin > 1:
            bk.material(sec, "สีรองพื้นกันสนิม โครงหลังคาเหล็ก 2 เที่ยว", up(skin * 2 / 35), "แกลลอน", f"⚠ ผิวเหล็กในโมเดล {txt(skin)} ตร.ม. × 2 ÷ 35 ตร.ม./แกลลอน",
                        ks, buy=dict(kind="rust_primer"), form="สีรองพื้นกันสนิม (สีแดง)", **bk.within("ทาสีกันสนิมโครงหลังคา"))
            bk.work(sec, "ทาสีกันสนิมโครงหลังคา", skin, "ตร.ม.", "2.8.3", ["กันสนิม", "น้อยกว่า 5,000"], ks)
    left = [g for g in welds if not any(g.key in r["keys"] for r in bk.rows if r["keys"])]
    for g in left:
        bk.skip(g, "รอยเชื่อม รวมในค่าแรงประกอบเหล็ก")


def long_stock(bk, g, label, buy, form=None, unit="แผ่น", **kw):
    """Boards, rails and strips sold in a fixed length and butted along a run: whole pieces for every run."""
    stock = g.get("stock") or 3.0
    runs = [r for r in g.runs()]
    n = sum(up(r / stock) for r in runs)
    return bk.material(sec_of(g), label, n, unit, f"{len(runs)} แนว รวม {txt(sum(runs))} ม. ปัดเต็มแผ่นทุกแนว (ยาว {txt(stock)} ม.)", [g.key], buy=buy, form=form, **kw)


def roof(bk, pool):
    tiles = take(pool, lambda g: g.el in ("roof_tile", "tile") and g.get("per_m2") and g.st == "ST07")
    area = 0
    for g in tiles:
        a, per, waste = g.total("area") or sum((o.get("area") or {}).get("slope", 0) for o in g.xs), g.get("per_m2"), g.get("waste") or 0.05
        area += a
        bk.material("roof", clean(g.th), up(a * per * (1 + waste), 10), "แผ่น", f"ผืนหลังคา {txt(a)} ตร.ม. × {txt(per)} แผ่น × {txt(1 + waste)} ปัดขึ้นหลักสิบ",
                    [g.key], buy=dict(kind="roof_tile"), form="กระเบื้องหลังคาคอนกรีต ซีแพคโมเนีย 33×42 ซม.", **bk.within("มุงกระเบื้องหลังคา"))
        bk.material("roof", "คลิปยึดกระเบื้องหลังคา", up(up(a * per * (1 + waste), 10) / 3), "ตัว", "ประมาณ 1 ใน 3 ของจำนวนกระเบื้อง", [g.key],
                    form="ขอยึดกระเบื้องหลังคา", **bk.within("มุงกระเบื้องหลังคา"))
    modelled = [g for g in pool if re.search(r"^RF_.*Tiles", g.name)]
    if not tiles and modelled:   # an older build: the laid tiles carry no product
        g = modelled[0]
        area = sum((o.get("area") or {}).get("slope", 0) or (o.get("area") or {}).get("down", 0) for o in g.xs)
        bk.material("roof", "กระเบื้องหลังคาคอนกรีต 33 × 42 ซม. (รุ่นตามแบบ)", up(area * 10.5 * 1.05, 10), "แผ่น", f"⚠ ผิวกระเบื้องในโมเดล {txt(area)} ตร.ม. × 10.5 × 1.05 โมเดลไม่บอกรุ่น",
                    [g.key], buy=dict(kind="roof_tile"), form="กระเบื้องหลังคาคอนกรีต ซีแพคโมเนีย 33×42 ซม.", **bk.within("มุงกระเบื้องหลังคา"))
        bk.material("roof", "คลิปยึดกระเบื้องหลังคา", up(up(area * 10.5 * 1.05, 10) / 3), "ตัว", "ประมาณ 1 ใน 3 ของจำนวนกระเบื้อง", [g.key],
                    form="ขอยึดกระเบื้องหลังคา", **bk.within("มุงกระเบื้องหลังคา"))
        tiles = [g]
    take(pool, lambda g: g in modelled)
    if tiles:
        bk.work("roof", "มุงกระเบื้องหลังคา", area, "ตร.ม.", "2.1.3", ["ทรงปั้นหยา"], keys(tiles), "ผืนหลังคาจริงตามความลาด")
    for (th, stock), gs in by(take(pool, lambda g: g.el == "batten" and not g.has("WPC|ไม้เทียม")), lambda g: (re.split(r"\s*(?:แบ่งระยะ|×\s*\d+(?:\.\d+)?\s*ม\.)", clean(g.th))[0], g.get("stock") or 4.0)).items():
        runs = [r for g in gs for r in g.runs()]
        bk.material("roof", f"{th} ยาว {txt(stock)} ม.", up(sum(runs) * 1.05 / stock), "เส้น", f"{len(runs)} แถว {txt(sum(runs))} ม. × 1.05 ÷ {txt(stock)}", keys(gs),
                    buy=dict(kind="purlin", mm=(mm(th) or [0])[0] or next((float(x) for x in re.findall(r"(\d\.\d+)\s*มม", th)), None), stock=stock), **bk.within("ติดตั้งแปหลังคา"))
        bk.work("roof", "ติดตั้งแปหลังคา", area or sum(g.m2() for g in gs), "ตร.ม.", "2.1.10", ["แปสำเร็จรูป"], keys(gs), "คิดตามผืนหลังคา")
    caps = take(pool, lambda g: g.el == "cap_piece")
    rails = [g for g in pool if g.el == "rail"]
    if tiles and not caps:   # no caps in the model yet: the ridge and the hips of the frame carry them
        spine = [g for g in bk.all if g.st == "ST07" and g.el == "steel" and g.has("อกไก่|ตะเข้สัน") and not g.has("ดั้ง")]
        line = sum(sum(g.runs()) / (g.get("pieces") or 1 if isinstance(g.get("pieces"), (int, float)) else 1) for g in spine)
        if line > EPS:
            bk.material("roof", "ครอบสันโค้ง (ครอบกระเบื้องหลังคา)", up(line * 3.3 * 1.03), "แผ่น", f"⚠ โมเดลไม่มีครอบ คิดจากอกไก่และตะเข้สัน {txt(line)} ม. × 3.3 × 1.03 ยังไม่รวมครอบปลายและสามทาง", keys(tiles),
                        buy=dict(kind="cap", shape="สัน"), form="ครอบสันโค้ง ซีแพคโมเนีย", **bk.within("ติดตั้งครอบสันและตะเข้สัน"))
            bk.work("roof", "ติดตั้งครอบสันและตะเข้สัน", line, "ม.", "2.1.3", ["ครอบสันโค้ง"], keys(tiles), "ความยาวสันและตะเข้สัน")
    if caps:
        for g in caps:
            ridge = g.ty.endswith("ridge") or g.has("สันโค้ง")
            n = g.count()
            bk.material("roof", f"{clean(g.th)} (ครอบกระเบื้องหลังคา)", up(n * 1.03) if ridge else up(n), "แผ่น", f"นับจากโมเดล {txt(n)}" + (" × 1.03 แตกเสีย" if ridge else ""),
                        [g.key], buy=dict(kind="cap", shape="สัน" if ridge else next((w for w in ("หางมน", "สามทาง", "สองทาง") if w in g.th), "")),
                        form="ครอบสันโค้ง ซีแพคโมเนีย" if ridge else "ครอบข้าง / ครอบปิดจั่ว / ครอบปิดปลายสัน ซีแพคโมเนีย",
                        guess="" if ridge else "ฟอร์มไม่มีครอบชนิดนี้ ใช้บรรทัดครอบปิดปลายสัน", **bk.within("ติดตั้งครอบสันและตะเข้สัน"))
        screws = sum(s.get("screws", 0) for g in caps for s in g.specs if isinstance(s.get("screws", 0), (int, float)))
        if screws:
            bk.material("roof", "สกรูยึดครอบกระเบื้อง", up(screws), "ตัว", "ตามจำนวนครอบในโมเดล", keys(caps), buy=dict(kind="cap_screw"), **bk.within("ติดตั้งครอบสันและตะเข้สัน"))
        run = sum(sum(g.runs()) for g in rails) or sum(g.count() for g in caps if g.ty.endswith("ridge") or g.has("สันโค้ง")) / 3.3
        bk.work("roof", "ติดตั้งครอบสันและตะเข้สัน", run, "ม.", "2.1.3", ["ครอบสันโค้ง"], keys(caps), "ความยาวสันและตะเข้สัน")
    for g in take(pool, lambda g: g.st == "ST07" and g.el in ("rail", "strip")):
        long_stock(bk, g, clean(re.sub(r"\(ข้างละแถบ\)|\d+ ม\./ท่อน", "", g.th)) + f" ยาว {txt(g.get('stock') or 3)} ม.", None, unit="เส้น" if g.el == "rail" else "แผ่น",
                   why="⚠ ไทวัสดุไม่มี สืบราคาจากร้านค้าเอง (ร้านขายเป็นชุดดรายเทค)", **bk.within("ติดตั้งครอบสันและตะเข้สัน"))
    for g in take(pool, lambda g: g.st == "ST07" and g.has("เชิงชาย") and g.el in ("board", "fascia")):
        long_stock(bk, g, clean(g.th), dict(kind="fascia", stock=g.get("stock"), **(dict(inch=6) if g.has(r"6 นิ้ว|15 ×") else {})), **bk.within("ติดตั้งไม้เชิงชาย"))
        bk.work("roof", "ติดตั้งไม้เชิงชาย", sum(g.runs()), "ม.", "2.1.10", ["แผ่นเดียว"], [g.key])
    for g in take(pool, lambda g: g.st == "ST07" and g.has("กันนก")):
        long_stock(bk, g, clean(g.th), dict(kind="bird_stop", stock=g.get("stock")), **bk.within("ติดตั้งไม้ปิดกันนก"))
        bk.work("roof", "ติดตั้งไม้ปิดกันนก", sum(g.runs()), "ม.", "2.1.10", ["ปิดนก"], [g.key])
    for g in take(pool, lambda g: g.el == "sheet" or g.has("เมทัลชีท")):
        a = g.total("area") or sum(o["dims"][0] * o["dims"][1] for o in g.xs if o.get("dims"))   # the ribs and the foam double its faces: the plan it covers
        foam = g.has("PU")
        bk.material("roof", clean(g.th), up(a * 1.05), "ตร.ม.", f"{txt(a)} ตร.ม. × 1.05 ทาบ", [g.key], form="แผ่นเมทัลชีท 0.35 มม. สีขาว กรุฉนวน PU โฟม 1 นิ้ว" if foam else None,
                    **({} if foam else dict(why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง (โรงรีดตัดตามความยาว)")), **bk.ask)
    for pat, name, form in ((r"รางน้ำฝน|ราง.*ไวนิล", None, "รางน้ำฝนไวนิล"), (r"รางตะเข้|ตะเข้ราง", "แผ่นรางตะเข้ พร้อมติดตั้ง", "ตะเข้ราง สแตนเลส/สังกะสี พร้อมติดตั้ง"), (r"เฟรชชิ่ง|flashing", None, "เฟรชชิ่ง")):
        hit = take(pool, lambda g: g.has(pat) and g.el not in STEEL)
        if hit:
            m = sum(g.metres() for g in hit)
            bk.material("roof", name or clean(hit[0].th), round(m, 2), "ม.", "ความยาวในโมเดล", keys(hit), form=form)
    for g in take(pool, lambda g: g.el == "foam" or g.has("PU Foam|แผ่นสะท้อน")):
        bk.skip(g, "ฉนวนติดมากับแผ่นหลังคา รวมในราคาแผ่น")
    for g in take(pool, lambda g: g.st == "ST07" and g.el == "piece"):
        n = up(g.count())
        if g.has("สกรู"):
            bk.material("roof", clean(g.th), n, "ตัว", "นับจากโมเดล", [g.key], buy=dict(kind="wing_screw" if g.has("ปีก") else "screw", mm=float((re.findall(r"(\d+)\s*มม", g.th) or [0])[0])),
                        **bk.within("ติดตั้งไม้เชิงชาย"))
        elif g.has("Dry Tech|ครอบ"):
            bk.material("roof", clean(g.th), n, "ตัว", "นับจากโมเดล", [g.key], why="⚠ ไทวัสดุไม่มี สืบราคาจากร้านค้าเอง (ร้านขายเป็นชุดดรายเทค)", **bk.within("ติดตั้งครอบสันและตะเข้สัน"))
        else:
            pool.append(g)


RULES = (earth, concrete, rebar, mesh, plates, ground_misc, sections, roof)
