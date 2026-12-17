"""Rows of the walls, finishes, openings, fixtures, pipes, wires and the outdoor work (make_qty.py runs these after
qty_structure.py). Same contract: a rule takes the groups it knows; what is left becomes a ⚠ row."""
import re

from qty_book import ASK_LAB, EPS, clean, txt, up
from qty_structure import by, keys, long_stock, mm, sec_of, take

PRIMER = re.compile("รองพื้น")


def walls(bk, pool):
    bricks = take(pool, lambda g: g.el == "masonry")
    net = out = 0
    known = next((g.get("per_m2") for g in bricks if g.get("per_m2")), None)
    bags, bag_keys = {}, {}
    for g in bricks:
        a = sum(o.get("net_area_one_side") or 0 for o in g.xs) or g.m2()
        net += a
        out += sum((o.get("net_area_one_side") or 0) * (o.get("ext_frac") or 0) for o in g.xs)
        t = float(g.get("t") or max((o.get("thickness") or 0 for o in g.xs), default=0) or 0.1)
        per, waste = g.get("per_m2"), g.get("waste") or 0.05
        guess = ""
        if not per:   # bricks a m² by the size the product names, laid with 1 cm joints
            size = sorted(mm(g.th), reverse=True)
            per = known or (1e6 / ((size[0] + 10) * (size[-1] + 10)) if len(size) == 3 else 68)
            guess = "ก้อนเดียวกับผนังหลัก · " if known else "⚠ จำนวนก้อนต่อ ตร.ม. คิดจากขนาดก้อน รอยต่อ 1 ซม. · "
        aac = g.has("มวลเบา")
        hollow = not aac and g.has("กลวง|บล็อก")
        bk.material("wall", clean(g.th) or "อิฐมอญ", up(a * per * (1 + waste)), "ก้อน", f"{guess}ผนังสุทธิ {txt(a)} ตร.ม. × {txt(per)} ก้อน × {txt(1 + waste)}", [g.key],
                    buy=dict(kind="aac" if aac else "brick", mm=mm(g.th), **(dict(holes=True) if g.has(r"\d\s*รู|กลวง") else {})), form=None if aac or hollow else "อิฐมอญ", **bk.within("ก่อผนัง"))
        bags[aac] = bags.get(aac, 0) + a
        bag_keys.setdefault(aac, []).append(g.key)
        full = t >= 0.17
        if aac:
            size = min((0.075, 0.10, 0.125, 0.15, 0.20), key=lambda x: abs(x - t))
            item = [f"0.60 x {size:.3f} ม." if size in (0.075, 0.125) else f"0.60 x {size:.2f} ม."]
        else:
            item = ["อิฐกลวง" if hollow else "อิฐมอญ", "เต็มแผ่น" if full else "ครึ่งแผ่น"]
        bk.work("wall", f"ก่อผนัง{'อิฐมวลเบา' if aac else 'อิฐ'} หนา {txt(t * 100)} ซม.", a, "ตร.ม.", "2.3.1", item, [g.key])
    for aac, a in bags.items():
        bk.material("wall", "ปูนก่อมวลเบา ถุง 50 กก." if aac else "ปูนก่อสำเร็จรูป ถุง 50 กก.", up(a / (10 if aac else 1.5)), "ถุง",
                    f"⚠ {txt(a)} ตร.ม. ÷ {10 if aac else 1.5} ตร.ม./ถุง (อัตราประมาณ ดูฉลากสินค้า)", bag_keys[aac],
                    buy=dict(kind="aac_mortar" if aac else "mortar"), form=None if aac else "ปูนก่อสำเร็จรูป", **bk.within("ก่อผนัง"))
    stiff = take(pool, lambda g: g.st == "ST06" and g.el == "ladder")
    for g in stiff:
        roll = g.get("roll") or 30
        bk.material("wall", re.sub(r"\s*×\s*\d+ ม\.$", "", clean(g.th)) + f" ม้วน {txt(roll)} ม.", up(g.metres() * 1.05 / roll), "ม้วน", f"{txt(g.metres())} ม. × 1.05 ทาบ ÷ {txt(roll)}",
                    [g.key], buy=dict(kind="ladder", roll=roll), **bk.within("เสาเอ็นและคานทับหลัง"))
    tie = [r for r in bk.rows if r["sec"] == "wall" and r["label"].startswith("คอนกรีต")]
    if tie:   # the run of the posts and lintels: their long bars over the number of bars
        ks = tie[0]["keys"]
        bars = [g for g in bk.all if g.st == "ST06" and g.el == "rebar" and g.has("เอ็น|ทับหลัง")]
        n = next((int(m.group(1)) for g in bars for m in [re.search(r"(\d)\s*-\s*[RD]B", g.th)] if m), 2)
        run = sum(g.metres() for g in bars) / n or sum(g.m3() for g in bk.all if g.key in ks) / 0.01
        bk.work("wall", "เสาเอ็นและคานทับหลัง", run, "ม.", "2.3.1", ["ทับหลัง", "ครึ่งแผ่น"], ks + keys(bars) + keys(stiff), f"เหล็กยืนในโมเดล ÷ {n} เส้น")
    plaster(bk, pool, net, out)
    beads = take(pool, lambda g: g.el == "bead")
    for th, gs in by(beads, lambda g: re.split(r"\s*(?:มุมเสา|มุมผนัง|ขอบช่อง|ขอบโค้ง|\()", clean(g.th))[0]).items():
        # a corner bead is modelled as its two wings: half the strips is its run
        run = sum(g.total("length") or sum(g.runs()) / (2 if all((o.get("total_length") or 0) > 0 for o in g.xs) else 1) for g in gs)
        stock = gs[0].get("stock") or 2.0
        bk.material("wall", th, up(run * 1.05 / stock), "เส้น", f"แนวมุมเสา มุมผนัง ขอบช่องเปิด {txt(run)} ม. × 1.05 ÷ {txt(stock)} (โมเดลปั้นเซี้ยม 1 เส้นเป็น 2 ปีก)", keys(gs),
                    buy=dict(kind="bead"), **bk.within("ฉาบปูน"))
    for g in take(pool, lambda g: g.el == "membrane" and g.has("ลวดกรงไก่|กันร้าว")):
        bk.material("wall", clean(g.th), up(g.m2() * 1.05), "ตร.ม.", f"{txt(g.m2())} ตร.ม. × 1.05", [g.key], buy=dict(kind="chicken_wire"), **bk.within("ฉาบปูน"))


def plaster(bk, pool, net, out):
    coats = take(pool, lambda g: g.el == "plaster")
    for t, gs in by(coats, lambda g: round(float(re.sub(r"[^\d.]", "", str(g.get("t") or "")) or 0.015), 4)).items():
        a = sum(g.m2() for g in gs)
        kg = 5 + 1.2 * t * 1000
        bk.material("wall", f"ปูนฉาบสำเร็จรูป ถุง 50 กก. (ฉาบหนา {txt(t * 100)} ซม.)", up(a * kg / 50 * 1.10), "ถุง",
                    f"{txt(a)} ตร.ม. × {txt(kg)} กก./ตร.ม. (ตัวเลข TPI M200) ÷ 50 กก. × 1.10", keys(gs), buy=dict(kind="plaster"), form="ปูนฉาบสำเร็จรูป",
                    **bk.within("ฉาบปูน"))
    if not coats:
        return
    posts = [g for g in coats if g.has("เสา|คาน")]
    flat = [g for g in coats if g not in posts]
    a = sum(g.m2() for g in flat)
    faces = sum(g.m2() for g in flat if not g.has("ข้างช่อง"))   # plaster also runs over the stiffeners the brick leaves out
    ext = min(out / (2 * net) * faces if net else 0, a)
    if ext > EPS:
        bk.work("wall", "ฉาบปูนผนังภายนอก", ext, "ตร.ม.", "2.3.1.2", ["ผนังภายนอกอาคาร"], keys(flat), "หน้าผนังด้านนอกจากโมเดล")
    if a - ext > EPS:
        bk.work("wall", "ฉาบปูนผนังภายใน และข้างช่องเปิด", a - ext, "ตร.ม.", "2.3.1.2", ["ผนังภายในอาคาร"], keys(flat), f"ฉาบผนังทั้งหมด {txt(a)} ตร.ม. − ภายนอก")
    if posts:
        bk.work("wall", "ฉาบปูนเสาและคาน", sum(g.m2() for g in posts), "ตร.ม.", "2.3.1.2", ["(ภายนอก)", "เสา, คาน"], keys(posts))


def ceilings(bk, pool):
    boards = take(pool, lambda g: g.el == "board" and (g.st == "ST08" or g.has("ฝ้า|ยิปซัม|สมาร์ทบอร์ด")))
    for th, gs in by(boards, lambda g: clean(g.th)).items():
        a = sum(g.m2() for g in gs)
        size = mm(th)
        sheet = gs[0].get("sheet") or next((x * y / 1e6 if x > 100 else x * y / 1e6 for x, y in [tuple(sorted(size, reverse=True)[:2])] if x * y > 1e5), 0) if len(size) >= 2 else 0
        sheet = sheet or 2.88
        w = 1 + (gs[0].get("waste") or 0.05)
        kind = "gypsum_mr" if "กันชื้น" in th else "gypsum" if "ยิปซัม" in th else "fc_batten" if "ระแนง" in th else "fc_board"
        bk.material("ceil", th, up(a / sheet * w), "แผ่น", f"{txt(a)} ตร.ม. ÷ {txt(sheet)} ตร.ม./แผ่น × {txt(w)}", keys(gs),
                    buy=dict(kind=kind, size=size, stock=max(size) / 1000) if kind == "fc_batten" else dict(kind=kind, area=sheet, words=th), **bk.within("ติดตั้งฝ้าเพดาน"))
    if boards:
        gyp = [g for g in boards if g.has("ยิปซัม")]
        for gs, name, near in ((gyp, "ติดตั้งฝ้าเพดานยิปซัม (รวมโครงคร่าวและฉาบรอยต่อ)", False), ([g for g in boards if g not in gyp], "ติดตั้งฝ้าไฟเบอร์ซีเมนต์ (รวมโครงคร่าว)", True)):
            if gs:
                bk.work("ceil", name, sum(g.m2() for g in gs), "ตร.ม.", "2.2.3", ["ยิบซั่ม"], keys(gs), near=near)
    for g in take(pool, lambda g: g.st == "ST08" and g.el in ("cline", "steel")):
        stock = g.get("stock") or 4.0
        m = g.metres()
        bk.material("ceil", clean(g.th), up(m * 1.05 / stock), "เส้น", f"{txt(m)} ม. × 1.05 ÷ {txt(stock)}", [g.key], buy=dict(kind="cline" if g.el == "cline" else "wall_angle", stock=stock),
                    **bk.within("ติดตั้งฝ้าเพดาน"))
    for g in take(pool, lambda g: g.el == "rod" and g.st == "ST08"):
        n = g.total("count") or sum(o.get("pieces") or 0 for o in g.xs)
        bk.material("ceil", clean(g.th), up(n) if n else up(g.metres()), "เส้น" if n else "ม.", f"รวม {txt(g.metres())} ม.", [g.key], buy=dict(kind="hanger", words=clean(g.th)), **bk.within("ติดตั้งฝ้าเพดาน"))
    for g in take(pool, lambda g: g.el == "joint" and g.has("ฉาบเรียบ|เทป")):
        m = g.metres()
        mesh = g.has("ไฟเบอร์|สมาร์ทบอร์ด")
        bk.material("ceil", "เทปตาข่ายปิดรอยต่อไฟเบอร์ซีเมนต์ ม้วน 75 ม." if mesh else "เทปกระดาษปิดรอยต่อยิปซัม ม้วน 75 ม.", up(m * 1.05 / 75), "ม้วน", f"รอยต่อ {txt(m)} ม.", [g.key],
                    buy=dict(kind="joint_tape", words="ไฟเบอร์ซีเมนต์" if mesh else "ยิปซัม"), **bk.within("ติดตั้งฝ้าเพดาน"))
        bk.material("ceil", "ปูนฉาบรอยต่อไฟเบอร์ซีเมนต์" if mesh else "ปูนฉาบรอยต่อยิปซัม", up(m / 60), "ถุง", f"⚠ รอยต่อ {txt(m)} ม. ประมาณ 60 ม. ต่อถุง ดูอัตราบนถุง", [g.key],
                    buy=dict(kind="joint_compound", words="ไฟเบอร์ซีเมนต์" if mesh else "ยิปซัม"), **bk.within("ติดตั้งฝ้าเพดาน"))
    for g in take(pool, lambda g: g.el == "joint" and g.has("โพลียูรีเทน|PU|ซีลแลนท์|ซิลิโคน")):
        bk.material("ceil", "ยาแนวโพลียูรีเทน หลอด 300 มล.", up(g.metres() / 12), "หลอด", f"ร่อง 5 มม. {txt(g.metres())} ม. ÷ 12 ม./หลอด", [g.key], buy=dict(kind="pu_sealant"), **bk.within("ติดตั้งฝ้าเพดาน"))
    for g in take(pool, lambda g: g.el == "wool" or g.has("ฉนวนใยแก้ว")):
        bk.material("ceil", clean(g.th), up(g.m2()), "ตร.ม.", f"ปูบนฝ้า {txt(g.m2())} ตร.ม.", [g.key], buy=dict(kind="wool", words=clean(g.th)), **bk.rate("2.1.10", "ฉนวนใยแก้ว", near=True))
    for g in take(pool, lambda g: g.has("ช่องเซอร์วิส")):
        bk.material("ceil", clean(g.th), up(g.count()), "ชุด", "นับจากโมเดล", [g.key], buy=dict(kind="hatch", words=clean(g.th)), **bk.third)
    for g in take(pool, lambda g: g.st == "ST08" and g.el == "piece"):
        kind = "dry_screw" if g.has("สกรู") else "spring" if g.has("สปริง") else "cline_clip" if g.has("clip|ตัวล็อค") else "hanger_head" if g.has("ฉาก|หัวโครง") else None
        if not kind:
            pool.append(g)   # not a part this rule knows: it gets the row that says so
            continue
        bk.material("ceil", clean(g.th), up(g.count()), "ตัว", "นับจากโมเดล", [g.key], buy=dict(kind=kind), **bk.within("ติดตั้งฝ้าเพดาน"))


# ---- paint

def litres(th):
    m = re.search(r"(\d+(?:\.\d+)?)\s*(ลิตร|แกลลอน|แกลอน)", th)
    return (float(m.group(1)) * (1 if m.group(2) == "ลิตร" else 3.785)) if m else 0


def paint(bk, pool):
    floor = [g for g in pool if g.el == "paint" and g.has("พื้นคอนกรีต|ทาพื้น")]
    steel = [g for g in pool if g.el == "paint" and g.has("กันสนิม|สีน้ำมัน")]
    coats = take(pool, lambda g: (g.el == "paint" or g.el == "" and re.match(r"(PR|PF|PC\d*)_", g.name)) and g not in floor + steel)
    show = [g for g in coats if g.el == ""]          # the second coat drawn on the faces: no quantity of its own
    real = [g for g in coats if g.el == "paint"]
    product = lambda g: re.sub(r"\s*(\(.*|·.*)$", "", clean(g.th)).strip() or "สีทาผนัง"
    finish = 0
    for name, gs in by(real, product).items():
        area = sum(g.m2() for g in gs)
        first = all(PRIMER.search(g.th) for g in gs)
        need = sum(g.m2() * (g.get("coats") or (1 if PRIMER.search(g.th) else 2)) for g in gs) / 10   # 10 m² a litre and coat
        pail = litres(name) or next((x for x in (3.785, 9.46) if need <= x), 18.925)   # no size said: the smallest can that does it
        pails, how = 0, []
        for g in gs:
            a, per, n = g.m2(), g.get("per_bucket"), g.get("coats") or (1 if PRIMER.search(g.th) else 2)
            cover = per * 2 if per else pail * 10          # m² one pail covers in one coat: a spec's figure is for two coats
            pails += a * n / cover
            how.append(f"{txt(a)} ตร.ม. × {n} เที่ยว ÷ {txt(cover)}")
        ks = keys(gs) + [g.key for g in show if g.th and product(g) == name]
        kind = "primer" if first else "paint_out" if re.search("ภายนอก|shield", name, re.I) else "paint_ceil" if "ฝ้า" in name else "paint_in"
        unit_l = "5 แกลลอน" if pail > 15 else "2.5 แกลลอน" if pail > 5 else "1 แกลลอน"
        form = {"primer": "สีรองพื้น TOA 4 Seasons Advance 5 แกลลอน สีขาว", "paint_ceil": "สีทาฝ้าเพดาน TOA 4 Seasons Advance 5 แกลลอน",
                "paint_in": "สีน้ำกึ่งเงา ภายใน TOA 4 Seasons 2.5 แกลลอน", "paint_out": "สีน้ำกึ่งเงา ภายนอก TOA 4 Seasons 2.5 แกลลอน"}[kind]
        bk.material("paint", name + ("" if litres(name) else f" ถัง {unit_l}"), up(pails), "ถัง", " + ".join(how) + " ตร.ม./ถัง/เที่ยว", ks,
                    buy=dict(kind=kind, litres=pail, words=name), form=form if f" {unit_l}" in form else None, guess="ฟอร์มเป็นสี TOA 4 Seasons" if f" {unit_l}" in form else "", **bk.within("ทาสี (รองพื้น 1 + ทับหน้า 2 เที่ยว)"))
        finish += area
    for g in show:
        if not g.th:
            pass   # a face with no product is display: takeoff.md lists it, nobody buys it
    top = [g for g in real if not PRIMER.search(g.th)]
    for gs, words, name in (([g for g in top if g.has("ฝ้า") and not g.has("ภายนอก|ชายคา")], ["ภายใน น้อยกว่า"], "ทาสีฝ้าเพดาน"),
                            ([g for g in top if not g.has("ฝ้า") and not g.has("ภายนอก")], ["ภายใน น้อยกว่า"], "ทาสีผนังภายใน"),
                            ([g for g in top if g.has("ภายนอก|ชายคา")], ["ภายนอก น้อยกว่า"], "ทาสีภายนอก")):
        if gs:
            bk.work("paint", f"{name} (รองพื้น 1 + ทับหน้า 2 เที่ยว)", sum(g.m2() for g in gs), "ตร.ม.", "2.8.1", words, keys(gs),
                    "อัตรานี้รวมนั่งร้านสูงไม่เกิน 4 ม.")
    for g in take(pool, lambda g: g in steel):
        a = g.m2()
        base, top = g.has("กันสนิม|เรดออกไซด์"), g.has("ทับหน้า|สีน้ำมัน")
        n, cover = g.get("coats") or (1 if base else 2), g.get("per_bucket") or 35
        if base and not top:
            bk.material(sec_of(g), clean(g.th), up(a * n / cover), "แกลลอน", f"⚠ {txt(a)} ตร.ม. × {n} เที่ยว ÷ {txt(cover)} ตร.ม./แกลลอน", [g.key], buy=dict(kind="rust_primer"), form="สีรองพื้นกันสนิม (สีแดง)", **bk.within("ทาสีเหล็ก"))
        else:
            bk.material(sec_of(g), clean(g.th), 1, "ชุด", f"⚠ {txt(a)} ตร.ม. สีกันสนิม 1 + สีทับหน้า กระป๋องเล็กสุดที่พอ" if base else f"⚠ {txt(a)} ตร.ม. กระป๋องเล็กสุดที่พอ", [g.key], buy=dict(kind="oil_paint", m2=round(a, 2)), **bk.within("ทาสีเหล็ก"))
        if top or not any(h is not g and h.st == g.st and h.has("ทับหน้า|สีน้ำมัน") for h in steel):   # the rate covers the primer and both top coats
            bk.work(sec_of(g), "ทาสีเหล็ก", a, "ตร.ม.", "2.8.3", ["กันสนิม", "น้อยกว่า 5,000"], [g.key])
    for g in take(pool, lambda g: g in floor):
        bk.material(sec_of(g), clean(g.th), up(g.m2() * 2 / 30), "แกลลอน", f"{txt(g.m2())} ตร.ม. × 2 เที่ยว ÷ 30 ตร.ม./แกลลอน", [g.key], buy=dict(kind="floor_paint"), **bk.third)


# ---- floors and tiles

TILE_KEYS = {"tile", "floor_tile"}


def tiles(bk, pool):
    bed = take(pool, lambda g: g.el == "bed")
    laid = take(pool, lambda g: g.el in TILE_KEYS)
    shown = [g for g in laid if g.th and not g.total("area") and not g.total("cartons") and any(
        h is not g and h.total("area") and clean(h.th) == clean(g.th) for h in laid)]
    glue = grout = 0
    gkeys, bkeys = [], keys(bed)
    for g in laid:
        if g in shown:   # an older build: the drawn tiles and, on another piece, the same product with its figures
            continue
        a, box = g.m2(), g.get("box")
        cart = g.total("cartons") or (up(g.total("need") / box) if g.total("need") and box else None)
        twins = [h.key for h in shown if clean(h.th) == clean(g.th)]
        name = re.sub(r"\s*\([^()]*\)\s*$", "", clean(g.th)) or "กระเบื้อง"
        where = re.search(r"\(([^()]*)\)\s*$", clean(g.th))
        label = f"{g.ty} {name}" + (f" ({where.group(1)[:50]})" if where else "")
        said = re.search(r"\d\s*[×x]\s*[\d.]+(?:\s*[×x]\s*[\d.]+)*\s*(?:มม|ซม)", g.th)   # mm() has turned these into mm; metres or no unit it leaves as written
        size = mm(g.th) if said else [x if x >= 130 else x * 1000 if x < 10 else x * 10 for x in mm(g.th)]
        wall = g.ty.startswith("P") or g.has("ผนัง")
        spc = g.has("SPC|กระเบื้องยาง|ไม้ลามิเนต")
        owner = "ลูกค้า" if "BY OWNER" in g.th else None
        buy = dict(kind="spc" if spc else "wall_tile" if wall else "floor_tile", size=size[:2], box=box, grip=g.has("กันลื่น"), gran=g.has("แกรนิตโต้"))
        if cart:
            row = bk.material("floor", label, up(cart), "กล่อง", f"ปูจริง {txt(a)} ตร.ม. · ใช้ {txt(g.total('need') or 0)} แผ่น กล่องละ {txt(box or 0)} แผ่น", [g.key] + twins, buy=buy,
                              form=None if spc else "กระเบื้องผนัง (งบต่อ ตร.ม.)" if wall else "กระเบื้องพื้น (งบต่อ ตร.ม.)",
                              per=(box or 1) * (g.get("sheet") or (size[0] * size[1] / 1e6 if len(size) > 1 else 0.36)), **bk.within("ปูกระเบื้อง"))
        else:
            row = bk.material("floor", label, up(a * 1.05), "ตร.ม.", f"{txt(a)} ตร.ม. × 1.05 ตัดเสีย", [g.key] + twins, buy=buy,
                              form=None if spc else "กระเบื้องผนัง (งบต่อ ตร.ม.)" if wall else "กระเบื้องพื้น (งบต่อ ตร.ม.)", **bk.within("ปูกระเบื้อง"))
        if owner:
            row["owner"] = owner
        long = max(size[:2] or [600])
        if spc:
            bk.work("floor", f"ปูพื้น {g.ty} SPC", a, "ตร.ม.", "2.4.16.2", ["เข้าลิ้น ทุกขนาด"], [g.key], near=True)
        elif wall:
            bk.work("floor", f"ปูกระเบื้องผนัง {g.ty}", a, "ตร.ม.", "2.3.1.3", ["แกรนิตโต้" if g.has("แกรนิตโต้") else "เซรามิค", '12" x 24"' if long >= 450 else '12" x 12"'], [g.key])
        else:
            bk.work("floor", f"ปูกระเบื้องพื้น {g.ty}", a, "ตร.ม.", "2.4.8", ['24" x 24"' if long >= 550 else '18" x 18"' if long >= 440 else '12" x 12"'], [g.key], near=not g.has("แกรนิตโต้"))
        if not spc:
            glue += g.total("adh_bags") or a / 2.5
            grout += g.total("grout_kg") or a / 3
            gkeys.append(g.key)
    if gkeys:
        words = next((clean(g.th) for g in bed if re.search(r"\d+\s*กก", g.th)), "ปูนกาวซีเมนต์ ถุง 20 กก.")
        bk.material("floor", words, up(glue), "ถุง", f"ตามพื้นที่ปู {txt(glue)} ถุง (2.5 ตร.ม./ถุง หรือค่าที่โมเดลเขียนไว้)", bkeys or gkeys, buy=dict(kind="tile_glue", words=words), form="ปูนกาว", **bk.within("ปูกระเบื้อง"))
        bk.material("floor", "ยาแนวกระเบื้อง ถุง 1 กก.", up(grout), "ถุง", f"{txt(grout)} กก.", gkeys, buy=dict(kind="grout"), form="ยาแนว", **bk.within("ปูกระเบื้อง"))
    for g in take(pool, lambda g: g.el == "" and re.match(r"TL_", g.name)):
        if g.th:
            pool.append(g)


def floors(bk, pool):
    for g in take(pool, lambda g: g.el == "screed"):
        a = g.total("area") or sum((o.get("area") or {}).get("up", 0) for o in g.xs)
        bk.material("floor", clean(g.th), round(a, 2), "ตร.ม.", f"ปริมาตรในโมเดล {txt(g.m3())} ลบ.ม.", [g.key], form="งานปรับพื้นก่อนปูกระเบื้อง")
    for g in take(pool, lambda g: g.el in ("membrane", "sealer") or g.has("กันซึม")):
        a, bag = g.m2(), g.get("bag")
        if g.has("เคลือบใส"):
            bk.material(sec_of(g), clean(g.th), up(a * 2 / 30), "แกลลอน", f"{txt(a)} ตร.ม. × 2 เที่ยว ÷ 30 ตร.ม./แกลลอน", [g.key], buy=dict(kind="clear_coat"), **bk.third)
        else:
            n = g.total("bags") or (a * (g.get("kg_m2") or 1.5) / (bag or 20))
            bk.material("floor", clean(g.th), up(n), "ชุด", f"{txt(a)} ตร.ม. × {txt(g.get('kg_m2') or 1.5)} กก./ตร.ม. ÷ {txt(bag or 20)} กก.", [g.key], buy=dict(kind="waterproof", words=clean(g.th)), **bk.third)
    for g in take(pool, lambda g: g.el == "joint" and g.has("เมช")):
        bk.material("floor", clean(g.th), up(g.total("rolls") or g.metres() * 1.05 / 10), "ม้วน", f"มุมผนังและพื้น {txt(g.metres())} ม.", [g.key], buy=dict(kind="fibre_mesh"), labour=0, work="ค่าแรงรวมในแถว กันซึม")
    for g in take(pool, lambda g: g.el == "skirt"):
        m = g.metres()
        tiled = g.has("กระเบื้อง|แกรนิตโต้")
        if tiled:
            bk.work("floor", f"ติดบัวพื้นกระเบื้อง", m, "ม.", "2.4.17", ["เซรามิค"], [g.key], "กระเบื้องบัวตัดจากกระเบื้องพื้น นับในกล่องแล้ว")
            continue
        stock = g.get("stock") or next((float(x) / (1 if float(x) < 10 else 100) for x in re.findall(r"(?:ยาว\s*|× )(\d+(?:\.\d+)?)\s*(?:ม\.|ซม)", g.th)), 2.4)
        wood = g.has("WPC|ไม้")
        bk.material("floor", clean(g.th), up(m * 1.05 / stock), "เส้น", f"{txt(m)} ม. × 1.05 ÷ {txt(stock)}", [g.key], buy=dict(kind="skirting", stock=stock, words=clean(g.th)), form="บัวขอบพื้น", per=stock, **bk.within("ติดบัวพื้น"))
        bk.work("floor", "ติดบัวพื้น", m, "ม.", "2.4.17", ["ไม้สำเร็จรูป"] if wood else ["พี วี ซี"], [g.key])
    for g in take(pool, lambda g: g.el == "trim" and g.st in ("ST11", "ST18")):
        m, stock = g.metres(), g.get("stock")
        name = "ติดจมูกบันได" if g.has("จมูก") else "ติดคิ้วตัวจบพื้น"
        bk.material("floor", clean(g.th), up(m * 1.05 / stock) if stock else up(g.total("pieces") or g.count()), "เส้น", f"{txt(m)} ม." + (f" × 1.05 ÷ {txt(stock)}" if stock else ""), [g.key],
                    buy=dict(kind="nosing" if g.has("จมูก") else "t_trim", stock=stock, words=clean(g.th)), **bk.within(name))
        bk.work("floor", name, m, "ม.", "2.4.17", ["สแตนเลส"], [g.key], near=True)
    for g in take(pool, lambda g: g.st == "ST15" and g.el in ("trim", "board")):
        m = g.metres()
        bk.material("deco", clean(g.th), round(m, 2) if m > 0.1 else up(g.count()), "ม." if m > 0.1 else "ชุด", "ความยาวแนวในโมเดล", [g.key], flag="⚠ งานปั้นหรือหล่อสำเร็จ ให้ผู้รับเหมาเสนอราคา",
                    why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", **bk.ask)


# ---- openings

def wh(g):
    """(width, height) in metres of one opening, from its spec or the product's words."""
    if g.get("unit_w") and g.get("unit_h"):
        return g.get("unit_w"), g.get("unit_h")
    s = [x for x in mm(re.sub(r"หน้า \d.*", "", g.th)) if x > 30]
    if len(s) >= 2:
        return (s[0] / 100, s[1] / 100) if s[0] < 400 else (s[0] / 1000, s[1] / 1000)
    d = [sorted(o["dims"]) for o in g.xs if o.get("dims")]
    return (round(d[0][1], 2), round(d[0][2], 2)) if d else (0.9, 2.0)


def openings(bk, pool):
    for g in take(pool, lambda g: g.has("ซิลิโคน") and g.metres() > 1):
        bk.material("open", clean(g.th), up(g.metres() / 12), "หลอด", f"แนวยา {txt(g.metres())} ม. ÷ 12 ม./หลอด", [g.key], buy=dict(kind="silicone"), labour=0, work="ค่าแรงรวมในแถว ประตูและหน้าต่าง")
    units = take(pool, lambda g: g.st == "ST14" or g.el in ("alu", "frame"))
    for g in units:
        n = up(g.count())
        w, h = wh(g)
        area = w * h
        words = clean(g.th)
        alu = g.has("อะลูมิเนียม|อลูมิเนียม") and g.has("หน้าต่าง|ประตู|บาน")
        sized = words if re.search(r"\d\s*×\s*\d", words) else f"{words} {txt(w * 100)} × {txt(h * 100)} ซม."
        if alu:
            win = g.has("หน้าต่าง")
            bk.material("open", sized, n, "ชุด", f"{txt(area)} ตร.ม./ชุด นับจากโมเดล", [g.key], buy=dict(kind="alu_window" if win else "alu_door", m2=round(area, 3), words=words),
                        **bk.rate("2.5.2", "วงกบหน้าต่าง" if win else "วงกบประตู", per=area, near=True, how=f"× {txt(area)} ตร.ม."))
        elif g.has("วงกบ"):
            bk.material("open", sized, n, "ชุด", "นับจากโมเดล", [g.key], buy=dict(kind="door_frame", words=words),
                        form=next((f for f in (f"วงกบ WPC {w:.2f}×{h:.2f} ม.",) if "WPC" in words and f in bk.rates.forms), None),
                        **bk.rate("2.5.2", "วงกบประตู", per=area, how=f"× {txt(area)} ตร.ม."))
        elif g.has("^ประตู|บานประตู"):
            bk.material("open", sized, n, "บาน", "นับจากโมเดล", [g.key], buy=dict(kind="door", words=words),
                        form=next((f for f in (f"ประตู UPVC {w:.2f}×{h:.2f} ม.",) if re.search("u?PVC", words, re.I) and f in bk.rates.forms), None),
                        **bk.rate("2.5.3", "บานสำเร็จรูป", per=area, how=f"× {txt(area)} ตร.ม. (รวมบานพับ กลอน มือจับ)"))
        elif g.has("บานพับ"):
            bk.material("open", words, n, "แพ็ก" if "แพ็ก" in g.th else "ชุด", "นับจากโมเดล", [g.key], buy=dict(kind="hinge", words=words), form="บานพับประตู 4 นิ้ว", labour=0, work="ค่าแรงรวมในแถว บานประตู")
        elif g.has("มือจับ|ลูกบิด|กุญแจ"):
            knob = g.has("ลูกบิด")
            bk.material("open", words, n, "ชุด", "นับจากโมเดล", [g.key], buy=dict(kind="knob" if knob else "lever", key=g.has("กุญแจ")), form="ลูกบิดประตูห้องน้ำ" if knob else "มือจับประตูเขาควาย",
                        labour=0, work="ค่าแรงรวมในแถว บานประตู")
        elif g.has("กันชน"):
            bk.material("open", words, n, "ตัว", "นับจากโมเดล", [g.key], buy=dict(kind="door_stop"), **bk.rate("2.5.4", "ที่ยึดประตู"))
        else:
            pool.append(g)


# ---- fixtures, devices and everything counted: (pattern, unit, what to search, form line, labour)

def _r(item, *words, **kw):
    return ("rate", item, words, kw)


COUNTED = [
    (r"^จุดเครื่องดูดควัน", "ชุด", "outlet", None, _r("4.53", "Duplex Receptacle 2P + G", "2P + G|")),
    (r"^จุดปั๊มน้ำ", "ชุด", "outlet_wp", None, _r("4.53", "(WP)")),
    (r"^จุด.*สวิตช์ตัดตอน", "ชุด", "cut_switch", None, _r("4.53", "Single Switch 1 Gang", near=True)),
    (r"^จุด(แอร์|ต่อ|เครื่องทำน้ำอุ่น)", "ชุด", "blank_plate", None, _r("4.53", "Single Switch 1 Gang", near=True)),
    (r"ชักโครก|โถสุขภัณฑ์", "ชุด", "wc", "โถสุขภัณฑ์พร้อมอุปกรณ์ (งบ รุ่นระบุภายหลัง)", _r("2.6.1", "ส้วมนั่งราบ")),
    (r"ก๊อก.*อ่าง|ก๊อกน้ำเย็นอ่าง", "ชุด", "basin_tap", None, ("in", "อ่างล้างหน้า (ครบชุด)")),
    (r"อ่างล้างหน้า", "ชุด", "basin", "อ่างล้างหน้าพร้อมอุปกรณ์ (งบ รุ่นระบุภายหลัง)", _r("2.6.6", "อ่างล้างหน้า")),
    (r"กระจกเงา", "ชุด", "mirror", "กระจกเงา", _r("2.6.20", "กระจกเงา")),
    (r"สายฉีดชำระ|สายชำระ", "ชุด", "bidet", "ชุดสายชำระ", _r("2.6.27", "สายชำระ")),
    (r"สต๊?็?อปวาล์ว|Stop valve", "ตัว", "stop_valve", "สต็อปวาล์วสองทาง 1/2 นิ้ว", _r("2.6.26", "สต๊อปวาล์ว")),
    (r"วาล์วฝักบัว", "ชุด", "shower_valve", "วาล์วฝักบัว", _r("2.6.26", "สต๊อปวาล์ว", near=True)),
    (r"ฝักบัว(?!.*มากับ)(?!.*ตู้)", "ชุด", "shower", "ฝักบัว (งบ รุ่นระบุภายหลัง)", _r("2.6.27", "สายชำระ", near=True)),
    (r"^เครื่องทำน้ำอุ่น", "เครื่อง", "heater", None, ("ask",)),
    (r"ตะแกรงกันกลิ่น", "ชุด", "floor_drain", "ตะแกรงกันกลิ่น 2 นิ้ว", _r("2.6.25", "ตะแกรง")),
    (r"ก๊อกล้างพื้น|ก๊อกน้ำล้างพื้น", "ชุด", "floor_tap", None, _r("3.11", "ก็อกสนาม")),
    (r"ก๊อกสนาม", "ชุด", "garden_tap", "ก๊อกสนาม SANWA 1/2 นิ้ว มีหางปลาต่อสายยาง", _r("3.11", "ก็อกสนาม")),
    (r"ก๊อกซิ?้?ง[กค]์", "ชุด", "sink_tap", None, ("in", "ซิงก์ (พร้อมก๊อก)")),
    (r"ซิ?้?ง[กค]์", "ชุด", "sink", None, _r("2.6.31", "1 หลุม")),
    (r"ที่วางสบู่", "ชุด", "soap", None, _r("2.6.17", "ชั้นวางของ", near=True)),
    (r"ราวแขวนผ้า", "ชุด", "towel", "ราวแขวนผ้า", _r("2.6.19", "ราวแขวนผ้า")),
    (r"กระดาษชำระ", "ชุด", "paper", "ที่ใส่กระดาษชำระ", _r("2.6.13", "กระดาษชำระ")),
    (r"ฉากกั้นอาบน้ำ", "ชุด", "screen", None, ("ask",)),
    (r"^โคม(?!ดาวน์ไลท์).*(กันน้ำ|IP)", "ชุด", "wet_lamp", None, _r("4.58", 'dia 4" - 6"', near=True)),
    (r"ดาวน์ไลท์|โคมไฟ", "ชุด", "downlight", None, _r("4.58", 'dia 4" - 6"')),
    (r"สวิตช์", "ชุด", "switch", None, _r("4.53", "Single Switch 1 Gang")),
    (r"หน้ากากปิด|จุดแอร์|จุดต่อเครื่อง|จุดเครื่องทำน้ำอุ่น", "ชุด", "blank_plate", None, _r("4.53", "Single Switch 1 Gang", near=True)),
    (r"^หน้ากาก", "อัน", "plate_cover", None, ("in", "ติดตั้งสวิตช์และเต้ารับ")),
    (r"เต้ารับ.*(กันน้ำ|IP)|จุดปั๊มน้ำ", "ชุด", "outlet_wp", None, _r("4.53", "(WP)")),
    (r"เต้ารับโทรทัศน์", "ชุด", "tv_outlet", None, _r("4.53", "T.V.")),
    (r"เต้ารับโทรศัพท์", "ชุด", "tel_outlet", None, _r("4.53", "Telephone")),
    (r"เต้ารับ|ปลั๊ก|เครื่องดูดควัน", "ชุด", "outlet", None, _r("4.53", "Duplex Receptacle 2P + G", "2P + G|")),
    (r"ตู้(คอนซูมเมอร์|ควบคุมไฟ|โหลด)", "ชุด", "consumer_unit", None, ("ask",)),
    (r"เบรกเกอร์", "ตัว", "breaker", None, ("ask",)),
    (r"แอร์", "เครื่อง", "aircon", None, ("ask",)),
    (r"บ่อตรวจหลักดิน|บ่อกราวด์", "ชุด", "earth_pit", None, ("third",)),
    (r"หลักดิน", "ชุด", "earth_rod", None, ("third",)),
    (r"บล็อกฝัง|กล่องพัก(?!น้ำ)", "ใบ", "box", None, ("in", "ติดตั้งสวิตช์และเต้ารับ")),
    (r"คอนเนคเตอร์", "ตัว", "connector", None, ("in", "เดินท่อร้อยสาย")),
    (r"แผงยึดมิเตอร์", "ชุด", "meter_board", None, ("third",)),
    (r"เช็ควาล์ว", "ตัว", "check_valve", None, _r("3.12", 'Dia 1"')),
    (r"ประตูน้ำ", "ตัว", "gate_valve", "ประตูน้ำ Gate Valve ทองเหลือง 1 นิ้ว", _r("3.12", 'Dia 1"')),
    (r"P-?trap", "ตัว", "p_trap", "P-Trap สแตนเลส 2 นิ้ว", ("third",)),
    (r"AAV|เติมอากาศ", "ตัว", "aav", None, ("third",)),
    (r"FCO|ที่เปิดล้างท่อ", "ชุด", "cleanout", "FCO 4 นิ้ว", _r("3.14", 'Dia 4"')),
    (r"ข้อต่ออ่อน", "ชุด", "flex_joint", "ข้อต่ออ่อนยาง แหวนรัดสแตนเลส 4 นิ้ว", _r("3.15", 'Dia 4"')),
    (r"ถังบำบัด", "ถัง", "septic", "ถังบำบัดน้ำเสียสำเร็จรูป 1000 ลิตรต่อวัน", ("ask",)),
    (r"ถังดักไขมัน", "ถัง", "grease", None, ("ask",)),
    (r"ถังเก็บน้ำ", "ถัง", "water_tank", "ถังเก็บน้ำบนดิน DOS 1000 ลิตร", ("ask",)),
    (r"ปั๊มน้ำ", "เครื่อง", "pump", "เครื่องสูบน้ำอัตโนมัติ 250 วัตต์", ("ask",)),
    (r"ชั้นวางของ", "ชุด", "shelf", None, _r("2.6.17", "ชั้นวางของ")),
    (r"ราวม่าน", "ชุด", "curtain_rail", None, _r("2.6.19", "ราวแขวนผ้า", near=True)),
    (r"^น็อต|^โบลต์", "ตัว", "bolt", None, ("in", "ประกอบติดตั้งเหล็กรูปพรรณ")),
    (r"^ฉากเหล็ก.*ระแนง", "ตัว", "hanger_head", None, ("in", "ติดตั้งไม้พื้นและระแนง")),
    (r"^คลิป.*ไม้พื้น", "ตัว", "deck_clip", None, ("in", "ติดตั้งไม้พื้นและระแนง")),
    (r"หัวรับสาย", "ชุด", "weatherhead", None, ("third",)),
]
SAME = {"stop_valve", "gate_valve", "outlet", "blank_plate"}   # one product the stages list by where it goes: one row
NOT_OURS = re.compile(r"การประปา|การไฟฟ้า|ที่มากับ|มากับเครื่อง")
TWINS = ((r"คอยล์ร้อน", r"^(?!.*(?:คอยล์ร้อน|จุด|หน้ากาก|ขาแขวน)).*แอร์", "ขายเป็นชุดเดียวกับเครื่องในบ้าน"),   # (this piece, when the model also has, why it is no row)
         (r"^น็อต.*J-?bolt", r"^J-?bolt.*น็อต", "มากับ J-bolt"))
GONE = re.compile(r"^(งาน)?(สกัด|กรีด|เจาะ)")


def labour_of(bk, how):
    if how[0] == "rate":
        words = [w.rstrip("|") for w in how[2]]
        if how[1] == "4.53" and len(words) == 2:   # the plain duplex line, not its weatherproof twin
            rate = [r for r in bk.rates.lines if r[0] == "4.53" and r[2].strip() == "Duplex Receptacle 2P + G"][0]
            return dict(labour=float(rate[4]), work=f"ค่าแรง ว480 ข้อ 4.53 Duplex Receptacle 2P + G {txt(float(rate[4]))} บาท/ชุด")
        return bk.rate(how[1], *words, **how[3])
    if how[0] == "in":
        return dict(labour=0, work=f"ค่าแรงรวมในแถว {how[1]}")
    return dict(bk.third if how[0] == "third" else bk.ask)


def counted(bk, pool):
    merged = {}
    for g in list(pool):
        if g.el in ("pipe", "flex", "wire", "fitting", "concrete") or g.el == "conduit" and not g.has("^หัวรับ") or not g.th or g.st == "ST19" and g.get("stock"):
            continue
        twin = next((why for test, other, why in TWINS if g.has(test) and any(h.has(other) and h is not g for h in bk.all)), None)
        if twin:
            bk.skip(g, twin)
            pool.remove(g)
            continue
        if NOT_OURS.search(g.th):
            bk.skip(g, "ไม่อยู่ในงานก่อสร้าง: " + ("มากับเครื่องทำน้ำอุ่น" if "มากับ" in g.th else "หน่วยงานสาธารณูปโภคติดตั้ง"))
            if "มากับ" in g.th and g.has("ฝักบัว"):
                bk.notes.append("ฝักบัวอาบน้ำมากับเครื่องทำน้ำอุ่น จึงไม่มีแถวของตัวเอง")
            pool.remove(g)
            continue
        head = re.sub(r"\([^()]*\)", " ", g.th)   # บล็อกฝัง (สวิตช์ เต้ารับ) is a box: what stands before the brackets names the thing
        hit = next((c for c in COUNTED if re.search(c[0], g.th if c[0].startswith("^จุด") else head, re.I)), None) or next((c for c in COUNTED if re.search(c[0], g.th, re.I)), None)
        if not hit or GONE.search(g.th):
            continue
        _, unit, kind, form, how = hit
        sec = {"ST12": "elec", "ST12b": "wire", "ST16": "tank" if kind in ("septic", "grease", "water_tank", "pump") else "water" if kind in ("gate_valve", "check_valve") else "drain",
               "ST18": "earth" if "earth" in kind else "ceil" if kind == "hatch" else "elec"}.get(g.st, sec_of(g))
        if "earth" in kind:
            sec = "earth"
        if kind in ("heater", "aircon") and sec == "elec":
            sec = "san" if kind == "heater" else "elec"
        extra = {}
        if form and "(งบ" in form:
            extra["guess"] = "งบต่อชุด ไม่ใช่ราคาของรุ่นใดรุ่นหนึ่ง"
        amp = re.search(r"(\d+)\s*A\b", g.th)
        pool.remove(g)
        if kind in SAME and (sec, kind) in merged:
            row = merged[sec, kind]
            row["note"] += f" + {clean(g.th)} {txt(g.count())}"
            row["q"] += up(g.count())
            row["keys"].append(g.key)
            if g.count() > row["most"]:   # named after the pieces there are most of
                row.update(label=clean(g.th), most=g.count())
            continue
        name, boxed = clean(g.th), kind == "blank_plate" and any(h.el == "box" and h.has("บล็อกฝัง") for h in bk.all)
        if boxed:   # the model counts the buried box of these points with the others
            name = "หน้ากากปิดบล็อก 2×4 (จุดแอร์ จุดต่อเครื่อง)"
        row = bk.material(sec, name, up(g.count()), unit, (f"{clean(g.th)} {txt(g.count())}" if boxed else "นับจากโมเดล" + (f" {txt(g.count())}" if kind in SAME else "")), [g.key],
                          buy=dict(kind=kind, words=name if boxed else clean(g.th), amp=int(amp.group(1)) if amp else None), form=form, **extra, **labour_of(bk, how))
        merged[sec, kind] = row
        row["most"] = g.count()
    for g in take(pool, lambda g: g.has("เคาน์เตอร์") and not g.has("^ขา|^กระเบื้อง")):
        m = g.total("length") or max((max(o["dims"][:2]) for o in g.xs if o.get("dims")), default=0)
        legs = take(pool, lambda h: h.has("^ขาเคาน์เตอร์|^กระเบื้อง.*เคาน์เตอร์ครัว" if g.has("ครัว") else "^กระเบื้อง.*เคาน์เตอร์(ห้องน้ำ|อ่าง)"))   # its legs and its tiled top are in the price per metre
        bk.material("san", clean(g.th), round(m, 2), "ม.", "ความยาวเคาน์เตอร์", [g.key] + keys(legs), form="เคาน์เตอร์ครัว" if g.has("ครัว") else "เคาน์เตอร์ห้องน้ำ", **bk.third)
    for g in take(pool, lambda g: g.el == "manhole" or g.has("บ่อพัก")):
        bk.material("tank", clean(g.th), up(g.count()), "บ่อ", "นับจากโมเดล", [g.key], why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง (หล่อในที่)", **bk.ask)


# ---- pipes and wires

def inch(g):
    m = re.search(r'(\d+\s+)?(\d+)/(\d+)\s*(?:นิ้ว|")|(\d+(?:\.\d+)?)\s*(?:นิ้ว|")', g.th) or re.match(r"(\d+\s+)?(\d+)/(\d+)$", str(g.get("size") or ""))
    if m and m.group(3):
        return float(m.group(1) or 0) + float(m.group(2)) / float(m.group(3)), f"{(m.group(1) or '').strip()} {m.group(2)}/{m.group(3)}".strip()
    v = (m.group(4) if m and m.lastindex and m.lastindex >= 4 else None) or (str(g.get("size")) if re.match(r"^\d+(\.\d+)?$", str(g.get("size") or "")) else None)
    return (float(v), v) if v else (0, "")


def water(g):
    return g.get("system") == "CW" or g.ty.startswith("CW") or g.has("น้ำดี|ประปา|13.5")


def pipes(bk, pool):
    runs = take(pool, lambda g: g.el == "pipe")
    for (wet, size, kind), gs in by(runs, lambda g: (water(g), inch(g), "ใยหิน" if g.has("ใยหิน") else "PVC")).items():
        sec = "water" if wet else "drain"
        m, (n, word) = sum(g.metres() for g in gs), size
        name = re.sub(r"\s*\((?:น้ำดี|โสโครก|น้ำทิ้ง|อากาศ)\)", "", clean(gs[0].th))
        use = " ".join(dict.fromkeys(x for g in gs for x in re.findall(r"\((น้ำดี|โสโครก|น้ำทิ้ง|อากาศ)\)", g.th)))
        cls = "13.5" if wet else "8.5"
        form = f"ท่อ PVC ชั้น {cls} ขนาด {word} นิ้ว"
        asb = kind == "ใยหิน"
        bk.material(sec, f"{name} ยาว 4 ม." + (f" ({use})" if use else ""), up(m * 1.05 / 4), "เส้น", f"{txt(m)} ม. × 1.05 ÷ 4", keys(gs), buy=dict(kind="asbestos" if asb else "pvc", cls=cls, inch=word),
                    form="ท่อใยหิน 8 นิ้ว" if asb and n == 8 else form if form in bk.rates.forms else None, **bk.within("เดินท่อ"))
        dia = f'Dia {word}"'
        item = "3.8" if wet else "3.7"
        lines = [r for r in bk.rates.lines if r[0] == item and r[2].strip() == dia]
        if lines:
            bk.add(sec, f"ค่าแรงเดินท่อ {word} นิ้ว ({'ประปา' if wet else 'ระบายน้ำ'})", round(m, 2), "ม.", "ความยาวในโมเดล", keys(gs), labour=float(lines[0][4]), work=f"ค่าแรง ว480 ข้อ {item} {dia} {lines[0][4]} บาท/ม.")
        else:
            bk.work(sec, f"เดินท่อ {word or ''} นิ้ว ({kind})", m, "ม.", "3.7", ['Dia 4"'], keys(gs), near=True)
    for g in take(pool, lambda g: g.el == "fitting"):
        wet = water(g)
        bk.material("water" if wet else "drain", f"{clean(g.th)} ({'ประปา' if wet else 'ระบายน้ำ'})", up(g.count()), "ตัว", "นับจากโมเดล", [g.key],
                    buy=dict(kind="pvc_fitting", wet=wet, words=clean(g.th), ty=g.ty), labour=None, work="ค่าแรง ว480 หมายเหตุข้อ 3.7/3.8: 30% ของค่าวัสดุ", pct=True)
    if runs:
        wet = [g for g in runs if water(g)] or runs
        bk.material("water" if water(wet[0]) else "drain", "น้ำยาประสานท่อ PVC กระป๋อง 100 กรัม", up(sum(g.metres() for g in runs) / 60), "กระป๋อง", "⚠ ประมาณ 60 ม. ต่อกระป๋อง", keys(runs), buy=dict(kind="pvc_glue"), **bk.within("เดินท่อ"))


DIA = {"1/2": 20, "3/4": 25, "1": 32, "20": 20, "25": 25, "32": 32, "16": 15}


def wires(bk, pool):
    soft = take(pool, lambda g: g.el == "flex" or g.el == "conduit" and g.metres() > EPS and g.has("ลูกฟูก|ท่ออ่อน"))
    tubes = take(pool, lambda g: g.el == "conduit" and g.metres() > EPS and not g.sizes("length") and not g.sizes("count") and g.has("ท่อ") and not GONE.search(g.th) and not g.has("^หัว"))
    for th, gs in by(tubes, lambda g: clean(re.sub(r"\s*ยาว.*$", "", g.th))).items():
        dia = next((v for k, v in DIA.items() if gs[0].ty == k), None) or next((int(x) for x in re.findall(r"(\d{2})\s*มม", th)), 20)
        stock = next((float(x) for x in re.findall(r"(?:ยาว|ท่อนละ)\s*(\d+(?:\.\d+)?)\s*ม\.", gs[0].th)), 2.92)
        emt = gs[0].has("EMT")
        th = re.sub(r"\s*ท่อนละ\s*[\d.]+\s*ม\.", "", th)
        m = sum(g.metres() for g in gs)
        bk.material("wire", f"{th} ยาว {txt(stock)} ม.", up(m * 1.05 / stock), "เส้น", f"{txt(m)} ม. × 1.05 ÷ {txt(stock)}", keys(gs), buy=dict(kind="emt", mm=dia, stock=stock) if emt else dict(kind="conduit", mm=dia, white=gs[0].has("ขาว"), stock=stock), **bk.within("เดินท่อร้อยสาย"))
        bk.work("wire", f"เดินท่อร้อยสาย {dia} มม.", m, "ม.", "4.44", [f"dia {dia} mm."], keys(gs), near=emt)
    for g in soft:
        m = g.metres()
        bk.material("wire", f"{clean(re.sub(r'(ม้วน|—|จาก).*$', '', g.th))} ม้วน 50 ม.", up(m * 1.05 / 50), "ม้วน", f"{txt(m)} ม. × 1.05 ÷ 50", [g.key], buy=dict(kind="flex"), **bk.within("เดินท่ออ่อน"))
        bk.work("wire", "เดินท่ออ่อน", m, "ม.", "4.42", ["dia 20 mm."], [g.key])
    cable = []   # (mm², metres, key, words)
    for g in take(pool, lambda g: g.el == "wire" or g.el == "conduit" and g.metres() + sum(g.sizes("length").values()) > EPS and g.has("สายไฟ|สาย THW")):
        for s, m in (g.sizes("length") or {next(iter(re.findall(r"(\d+(?:\.\d+)?)\s*ตร\.มม", g.th) + re.findall(r"W?G?(\d+(?:\.\d+)?)$", g.ty)), "2.5"): g.metres()}).items():
            cable.append((float(s), m, g.key, "สีเขียว" if g.has("เขียว|สายดิน") else ""))
    for (s, green), cs in sorted(by(cable, lambda c: (c[0], c[3])).items()):
        m, ks = sum(c[1] for c in cs), [c[2] for c in cs]
        name = f"สายไฟ THW (IEC 01) 1 × {txt(s)} ตร.มม.{' ' + green + ' (สายดิน)' if green else ''}"
        if s <= 4:
            bk.material("wire", f"{name} ม้วน 100 ม.", up(m / 100), "ม้วน", f"{txt(m)} ม. ÷ 100", ks, buy=dict(kind="thw", sq=s, roll=100, hue="เขียว" if green else None), **bk.within("ร้อยสายไฟ"))
        else:
            bk.material("wire", name, up(m), "ม.", f"{txt(m)} ม.", ks, buy=dict(kind="thw", sq=s, roll=1, hue="เขียว" if green else None), **bk.within("ร้อยสายไฟ"))
        bk.work("wire", f"ร้อยสายไฟ THW {txt(s)} ตร.มม.{' ' + green if green else ''}", m, "ม.", "4.2", [f"THW {txt(s)} sq.mm."], ks)
    for g in take(pool, lambda g: g.has("กิ๊บจับท่อ|คลิปจับท่อ|ตัวยึดท่อ")):
        for s, n in (g.sizes("count") or {"20": g.count()}).items():
            bk.material("wire", f"คลิปจับท่อร้อยสาย {s} มม.", up(n), "ตัว", "นับจากโมเดล", [g.key], buy=dict(kind="clip", mm=int(float(s))), **bk.within("เดินท่อร้อยสาย"))
    for g in take(pool, lambda g: g.has("RG6|สายนำสัญญาณ")):
        bk.material("wire", clean(re.sub(r"\(.*?\)", "", g.th)), up(g.metres()), "ม.", f"{txt(g.metres())} ม.", [g.key], buy=dict(kind="coax"), **bk.third)
    for g in take(pool, lambda g: GONE.search(g.th)):
        n = g.total("length")
        bk.add("wire", f"ค่าแรง{re.sub('^งาน', '', clean(g.th))}", round(n, 2) if n else up(g.count()), "ม." if n else "จุด", "นับจากโมเดล", [g.key], labour=None, work=ASK_LAB)


PREFIX = {"L": (10, "แสงสว่าง"), "S": (16, "เต้ารับ"), "P": (16, "ปั๊มน้ำ"), "A": (20, "แอร์"), "H": (32, "เครื่องทำน้ำอุ่น"), "W": (32, "เครื่องทำน้ำอุ่น")}


def circuits(bk, pool):
    """Branch breakers: one per circuit the conduit runs name (L1, S2, A1 …), unless the model has breakers of its own."""
    own = sum(r["q"] or 0 for r in bk.rows if (r["buy"] or {}).get("kind") in ("breaker", "rcbo") and not re.search("เมน|main", r["label"], re.I))   # the main is no branch
    names = set()
    for g in bk.all:
        if g.st in ("ST12b", "ST12"):
            for s in g.specs:
                names |= {m.group(1) for part in re.split(r"[+,\s]", str(s.get("circuits") or "")) for m in [re.fullmatch(r"([A-Z]\d+)[a-z]?", part)] if m}
    panel = [g.key for g in bk.all if g.has("ตู้(คอนซูมเมอร์|ควบคุมไฟ|โหลด)")]
    points = [g for g in bk.all if g.st == "ST12"]
    if own:
        if len(names) > own:
            bk.add("elec", "เบรกเกอร์ลูกย่อยของวงจรที่เหลือ (ตามตารางโหลด)", len(names) - own, "ตัว", f"⚠ ท่อร้อยสายในโมเดลมี {len(names)} วงจร ({' '.join(sorted(names))}) แต่โมเดลมีเบรกเกอร์ {txt(own)} ตัว ดูขนาดในตารางโหลด",
                   panel or keys(points[:1]), why="⚠ สืบราคาจากร้านค้าเองเมื่อรู้ขนาด", **bk.within("ติดตั้งตู้ไฟ"))
        return
    if names and panel:
        for (amp, use), cs in by(sorted(names), lambda c: PREFIX.get(c[0], (16, "วงจรอื่น"))).items():
            leak = amp == 32
            bk.material("elec", f"เบรกเกอร์ลูกย่อย {'RCBO ' if leak else ''}{amp}A ({use})", len(cs), "ตัว", f"วงจร {' '.join(cs)} จากท่อร้อยสายในโมเดล", panel, flag="⚠ ขนาดแอมป์ให้ช่างไฟยืนยันตามตารางโหลด",
                        buy=dict(kind="rcbo" if leak else "breaker", amp=amp), **bk.within("ติดตั้งตู้ไฟ"))
    elif points and (panel or any(g.has("ดาวน์ไลท์|เต้ารับ") for g in points)):
        bk.add("elec", "เบรกเกอร์ลูกย่อย (ตามตารางโหลด)", None, "ตัว", "⚠ โมเดลไม่บอกจำนวนวงจร ดูตารางโหลดในแบบไฟฟ้า", panel or keys(points[:1]))


# ---- outdoor pieces and boards sold by length

def outdoor(bk, pool):
    for g in take(pool, lambda g: g.el == "soil" or g.has("ดินผสมปลูก|ดินปลูก")):
        bk.material("out", clean(re.sub(r"\(.*?\)", "", g.th)), up(g.m3(), 0.1), "ลบ.ม.", f"{txt(g.m3())} ลบ.ม.", [g.key], why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", **bk.rate("1.4", "ขนจากกองใกล้อาคาร", near=True))
    for g in take(pool, lambda g: g.el == "board" and g.st == "ST19" and g.has("ไฟเบอร์ซีเมนต์|สมาร์ทบอร์ด")):
        size = [x * 1000 if x < 10 else x for x in mm(g.th)]
        sheet = g.get("sheet") or (round(size[0] * size[1] / 1e6, 3) if len(size) >= 2 else 2.88)
        bk.material("out", clean(g.th), up(g.total("count") or g.m2() * 1.05 / sheet), "แผ่น", f"{txt(g.m2())} ตร.ม. แผ่นละ {txt(sheet)} ตร.ม.", [g.key], buy=dict(kind="fc_board", area=sheet, words=clean(g.th)), **bk.within("กรุแผ่นไฟเบอร์ซีเมนต์"))
        bk.work("out", "กรุแผ่นไฟเบอร์ซีเมนต์", g.m2(), "ตร.ม.", "2.3.2.8", ["มีการตัดต่อ"], [g.key], near=True)
    wood = take(pool, lambda g: g.el in ("piece", "deck", "joist", "fin", "cladding", "trim", "rail") and g.st == "ST19" and g.has("ไม้|WPC|ระแนง|ตง|อะ?ลูมิเนียม") and not g.has("^คลิป|^สกรู|^ฉาก|^เหล็ก|^พุก")
                or g.el == "batten" and g.has("WPC|ไม้เทียม"))
    for g in wood:
        said = g.get("stock") or short_len(g.th)
        stock = said or 3.0
        n = g.total("count") if g.total("count") and (said or not g.total("length")) else g.metres() * 1.05 / stock   # short arms are cut from whole sticks
        deck, alu = g.has("ไม้พื้น"), g.has("อะ?ลูมิเนียม")
        size = mm(g.th)
        bk.material(sec_of(g), clean(g.th), up(n), "แผ่น" if deck or g.has("ไฟเบอร์ซีเมนต์") else "เส้น", f"ยาวเส้นละ {txt(stock)} ม." + (f" · รวม {txt(g.metres())} ม." if g.total("length") else "") + (f" · {txt(g.m2())} ตร.ม." if g.total("area") else ""), [g.key],
                    buy=dict(kind="alu_tube" if alu else "wpc_deck" if deck else "fc_batten" if g.has("ไฟเบอร์ซีเมนต์") else "wpc_batten", size=size, stock=stock), **bk.within("ติดตั้งไม้พื้นและระแนง"))
    if wood:
        a = 0
        for g in wood:
            face = sorted(mm(g.th)[:2] or [100])[-1] / 1000
            face = face * 10 if face < 0.02 else face
            a += g.total("area") or g.metres() * face if not g.has("ตง") else 0
        bk.work("out", "ติดตั้งไม้พื้นและระแนง", a, "ตร.ม.", "2.4.16.2", ["ไม่เข้าลิ้น"], keys(wood), "หน้าไม้รวม", near=True)
        for fields, name, kind in ((("anchors",), "พุกพลาสติกพร้อมสกรู ยึดโครงกับผนัง", "wall_plug"), (("screws", "rail_screws"), "สกรูยึดไม้และระแนง", "screw"), (("beam_bolts", "bolts"), "โบลต์พร้อมน็อต M10", "bolt")):
            src = [g for g in bk.all if g.st == "ST19" and any(g.total(f) for f in fields)]
            if src:
                bk.material("out", name, up(sum(g.total(f) or 0 for g in src for f in fields)), "ตัว", "จำนวนที่โมเดลเขียนไว้ ขนาดให้ช่างยืนยัน", keys(src), buy=dict(kind=kind), **bk.within("ติดตั้งไม้พื้นและระแนง"))


def short_len(th):
    m = re.search(r"ยาว\s*(\d+(?:\.\d+)?)\s*ม\.", th) or re.search(r"×\s*(\d{3})\s*(?:×|ซม)", th)
    v = float(m.group(1)) if m else 0
    return v / 100 if v > 20 else v


RULES = (walls, ceilings, openings, paint, tiles, floors, pipes, wires, counted, circuits, outdoor)
