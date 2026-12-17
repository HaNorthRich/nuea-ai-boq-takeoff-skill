"""Rows of a model that was not built stage by stage: a sales model of nuea-ai-blender-house, or a house from another
tool. It holds walls, openings, roof, floors and ceilings, so those are measured; structure, pipes and wires are not in
it, so they are reminder rows with no quantity. Every measured row is ⚠: the model does not name the products."""
import re

from qty_book import EPS, txt, up
from qty_finish import COUNTED, labour_of

SHAPE = "⚠ โมเดลขาย ไม่บอกวัสดุ ยืนยันกับแบบก่อนใช้"
NOT_IN_MODEL = (("foot", "งานฐานรากและตอม่อ"), ("beam", "งานคานคอดิน"), ("slab", "งานพื้นโครงสร้างและเหล็กเสริม"), ("col", "งานเสา ค.ส.ล."),
                ("drain", "งานท่อระบายน้ำและถังบำบัด"), ("water", "งานท่อประปา"), ("elec", "งานจุดไฟฟ้า สวิตช์ เต้ารับ ตู้ไฟ"), ("wire", "งานท่อและสายไฟ"))
# the parts a sales model builds a fixture from → the product it is, in the words qty_finish.COUNTED knows (first match wins)
PARTS = ((r"Kitchen.*(Tap|Faucet|Mixer)", "ก๊อกซิงก์"), (r"Sink", "ซิงก์สแตนเลส 1 หลุม"), (r"WC|Toilet|Cistern", "โถสุขภัณฑ์"), (r"Shower.*(Screen|Glass)|^Bath\w*_Screen", "ฉากกั้นอาบน้ำกระจกนิรภัย หนา 10 มม."),
         (r"Drain", "ตะแกรงกันกลิ่น"), (r"Shower", "ฝักบัว"), (r"Tap|Faucet|Mixer", "ก๊อกอ่างล้างหน้า"), (r"Basin", "อ่างล้างหน้า"), (r"Mirror", "กระจกเงา"))
COUNTER = r"(Counter|Kitchen|Vanity)\w*(Top|Base|Masonry|Cabinet|Counter)"


def face(o, *names):
    a = o.get("area") or {}
    return max((a.get(n) or 0 for n in names), default=0)


def rows(bk, takeoff):
    """Write the rows of a sales model; returns (floor area, how it was measured)."""
    objs = takeoff.get("objects", [])
    of = lambda *cls: [o for o in objs if o.get("cls") in cls and not o.get("hide_render")]
    named = lambda pat, *cls: [o for o in of("slab", "ceiling", "other", *cls) if re.search(pat, o["name"], re.I) and o.get("dims") and max(o["dims"][:2]) < 60]
    walls, slabs, ceils = of("wall"), named("Slab|Floor"), of("ceiling") or named("^Ceil")
    ceils += [o for o in named(r"^Ceil(ing)?[_ ]") if o not in ceils]
    outside = "Porch|Step|Stair|Terrace|Carport|Garage|Plinth|Canopy|Gallery|Plank|Bay"
    floors = [o for o in slabs if re.search("Floor", o["name"], re.I) and not re.search(outside, o["name"], re.I)]
    floors = floors or [o for o in slabs if re.match("Slab_", o["name"]) and not re.search(outside, o["name"], re.I)] or [o for o in slabs if re.search(r"(^|_)Slab$", o["name"])]
    porch = [o for o in slabs if re.search("Porch|Terrace", o["name"], re.I) and not re.search("Step", o["name"], re.I)]
    laid = [o for o in of("finish") if o.get("dims") and o["dims"][2] < 0.05]   # the tile sheets themselves: the floor, without the walls that stand on the slab
    if laid:
        porch = [o for o in laid if re.search(outside, o["name"], re.I)]
        floors = [o for o in laid if o not in porch]
    wet = [o for o in floors if re.search("Bath|WC|Toilet", o["name"], re.I)]
    net = sum(o.get("net_area_one_side") or 0 for o in walls)
    ext = sum((o.get("net_area_one_side") or 0) * (o.get("ext_frac") or 0) for o in walls)
    named_walls = [o for o in of("other") if re.search(r"(^|_)Walls?(_|$)", o["name"], re.I) and not re.search("Site|Fence", o["name"], re.I) and (o.get("dims") or [0, 0, 0])[2] > 2 and face(o, "side")]
    by_name = net <= EPS and bool(named_walls)
    if by_name:   # a model from another tool: its walls are known by their names only
        net = sum(o["area"]["side"] for o in named_walls) / 2
        ext = sum(o["area"]["side"] for o in named_walls if re.search("Exter|Outer", o["name"], re.I)) / 2
    if net <= EPS:
        bk.add("wall", "งานผนัง (อ่านผนังจากโมเดลนี้ไม่ได้)", None, "ตร.ม.", "⚠ ไม่มีชิ้นไหนเป็นผนังที่รู้จัก วัดจากแบบ หรือแยกผนังเป็นคอลเลกชัน Walls", [])
    if net > EPS:
        thick = "รู้จักผนังจากชื่อชิ้น ผิวสองด้าน ÷ 2" if by_name else "หนา " + ", ".join(sorted({f"{txt((o.get('thickness') or 0) * 100)} ซม." for o in walls}))
        bk.material("wall", "อิฐมอญ ก่อครึ่งแผ่น", up(net * 68 * 1.05), "ก้อน", f"ผนังสุทธิ {txt(net)} ตร.ม. ({thick}) × 68 ก้อน × 1.05", [], buy=dict(kind="brick", mm=[]), form="อิฐมอญ", flag=SHAPE, **bk.within("ก่อผนัง"))
        bk.material("wall", "ปูนก่อสำเร็จรูป ถุง 50 กก.", up(net / 1.5), "ถุง", f"{txt(net)} ตร.ม. ÷ 1.5 ตร.ม./ถุง", [], buy=dict(kind="mortar"), form="ปูนก่อสำเร็จรูป", flag=SHAPE, **bk.within("ก่อผนัง"))
        bk.work("wall", "ก่อผนังอิฐครึ่งแผ่น", net, "ตร.ม.", "2.3.1", ["อิฐมอญ", "ครึ่งแผ่น"], [])
        bk.material("wall", "ปูนฉาบสำเร็จรูป ถุง 50 กก. (ฉาบหนา 1.5 ซม.)", up(net * 2 * 23 / 50 * 1.10), "ถุง", f"สองด้าน {txt(net * 2)} ตร.ม. × 23 กก. ÷ 50 × 1.10 ยังไม่รวมเสาและข้างช่องเปิด", [], buy=dict(kind="plaster"),
                    form="ปูนฉาบสำเร็จรูป", flag=SHAPE, **bk.within("ฉาบปูน"))
        if ext > EPS:
            bk.work("wall", "ฉาบปูนผนังภายนอก", ext, "ตร.ม.", "2.3.1.2", ["ผนังภายนอกอาคาร"], [])
        bk.work("wall", "ฉาบปูนผนังภายใน", 2 * net - ext, "ตร.ม.", "2.3.1.2", ["ผนังภายในอาคาร"], [])
    roofing(bk, of)
    for group, label, grip in (([o for o in floors if o not in wet], "กระเบื้องปูพื้นภายใน", False), (wet, "กระเบื้องปูพื้นห้องน้ำ กันลื่น", True), (porch, "กระเบื้องปูพื้นเฉลียง กันลื่น", True)):
        a = sum(face(o, "up") for o in group)
        if a > 0.2:
            bk.material("floor", label, up(a * 1.05), "ตร.ม.", f"{txt(a)} ตร.ม. × 1.05", [], buy=dict(kind="floor_tile", size=[], box=None, grip=grip, gran=True), form="กระเบื้องพื้น (งบต่อ ตร.ม.)", guess="งบต่อ ตร.ม. โมเดลไม่บอกรุ่น",
                        flag=SHAPE, **bk.within("ปูกระเบื้อง"))
            bk.work("floor", f"ปู{label}", a, "ตร.ม.", "2.4.8", ['24" x 24"' if not grip else '12" x 12"'], [])
    clad = [o for o in of("finish") if o not in laid]
    for o in clad:
        a = face(o, "side", "up") / (2 if (o.get("area") or {}).get("side") else 1)
        if a > 0.2:
            bk.material("floor", f"ผิวตกแต่ง {o['name']}", up(a * 1.05), "ตร.ม.", f"{txt(a)} ตร.ม. × 1.05", [], buy=dict(kind="wall_tile", size=[], box=None, grip=False, gran=False), form="กระเบื้องผนัง (งบต่อ ตร.ม.)", guess="โมเดลบอกแค่ชื่อชิ้น", flag=SHAPE, **bk.ask)
    tiled = [o for o in of("fixture") if "Tile" in o["name"] and (o.get("area") or {}).get("side")]
    a = sum(o["area"]["side"] for o in tiled) / 2   # a sheet of tile: both faces are measured, one is laid
    if a > 0.2:
        bk.material("floor", "กระเบื้องผนังห้องน้ำ", up(a * 1.05), "ตร.ม.", f"{txt(a)} ตร.ม. × 1.05", [], buy=dict(kind="wall_tile", size=[300, 600], box=None, grip=False, gran=False), form="กระเบื้องผนัง (งบต่อ ตร.ม.)",
                    guess="งบต่อ ตร.ม. โมเดลไม่บอกรุ่น", flag=SHAPE, **bk.within("บุกระเบื้องผนังห้องน้ำ"))
        bk.work("floor", "บุกระเบื้องผนังห้องน้ำ", a, "ตร.ม.", "2.3.1.3", ["เซรามิค", '12" x 24"'], [])
    eaves = [o for o in ceils if re.search("Eave|Soffit", o["name"])]
    inside = sum(face(o, "down") for o in ceils if o not in eaves)
    if inside > EPS:
        bk.material("ceil", "แผ่นยิปซัมบอร์ด 9 มม. 1.20 × 2.40 ม.", up(inside / 2.88 * 1.05), "แผ่น", f"ฝ้า {txt(inside)} ตร.ม. ÷ 2.88 × 1.05", [], buy=dict(kind="gypsum", area=2.88, words="9 มม."), flag=SHAPE, **bk.within("ติดตั้งฝ้าเพดาน"))
        bk.work("ceil", "ติดตั้งฝ้าเพดานยิปซัม (รวมโครงคร่าวและฉาบรอยต่อ)", inside, "ตร.ม.", "2.2.3", ["ยิบซั่ม"], [])
    foot = sum(face(o, "up") for o in slabs if o["name"] == "Slab") or sum(face(o, "up") for o in floors)
    soffit = sum(face(o, "down") if "Soffit" in o["name"] else max(face(o, "down") - foot, 0) for o in eaves[:1])
    if soffit > EPS:
        bk.material("ceil", "ฝ้าชายคาไฟเบอร์ซีเมนต์", up(soffit * 1.05), "ตร.ม.", f"{txt(soffit)} ตร.ม. × 1.05 (ใต้ชายคา หักพื้นที่ตัวบ้าน)", [], form="ฝ้าสมาร์ทบอร์ด ภายนอก", flag=SHAPE, labour=None, work=bk.ask["work"])
    if net > EPS:
        for name, a, kind, form in (("สีรองพื้นปูนใหม่ 5 แกลลอน", 2 * net, "primer", "สีรองพื้น TOA 4 Seasons Advance 5 แกลลอน สีขาว"), ("สีทาภายใน 2.5 แกลลอน", 2 * net - ext, "paint_in", "สีน้ำกึ่งเงา ภายใน TOA 4 Seasons 2.5 แกลลอน"),
                                    ("สีทาภายนอก 2.5 แกลลอน", ext, "paint_out", "สีน้ำกึ่งเงา ภายนอก TOA 4 Seasons 2.5 แกลลอน"), ("สีทาฝ้าเพดาน 5 แกลลอน", inside + soffit, "paint_ceil", "สีทาฝ้าเพดาน TOA 4 Seasons Advance 5 แกลลอน")):
            cover = 175 if kind == "primer" else 87.5 if kind == "paint_ceil" else 43.75
            if a > EPS:
                bk.material("paint", name, up(a / cover), "ถัง", f"{txt(a)} ตร.ม. ÷ {txt(cover)} ตร.ม./ถัง", [], buy=dict(kind=kind, litres=18.925 if "5 แกลลอน" in name and "2.5" not in name else 9.46, words=name), form=form, flag=SHAPE,
                            **bk.within("ทาสี (รองพื้น 1 + ทับหน้า 2 เที่ยว)"))
        bk.work("paint", "ทาสีผนังภายในและฝ้า (รองพื้น 1 + ทับหน้า 2 เที่ยว)", 2 * net - ext + inside, "ตร.ม.", "2.8.1", ["ภายใน น้อยกว่า"], [])
        if ext + soffit > EPS:
            bk.work("paint", "ทาสีภายนอก (รองพื้น 1 + ทับหน้า 2 เที่ยว)", ext + soffit, "ตร.ม.", "2.8.1", ["ภายนอก น้อยกว่า"], [])
    opened(bk, takeoff)
    things(bk, of)
    for sec, name in NOT_IN_MODEL:
        bk.add(sec, f"{name} (โมเดลนี้ไม่มี หรือไม่บอกชนิดชิ้น)", None, "งาน", "⚠ ถอดจากแบบก่อสร้าง หรือปั้นโมเดลแบบทีละขั้นด้วย nuea-ai-blender-house แล้วถอดใหม่", [])
    skipped = [o["name"] for o in of("other")]
    if skipped:
        bk.notes.append(f"ชิ้นในโมเดลที่ไม่นับเป็นงานก่อสร้าง {len(skipped)} ชิ้น เช่น " + " ".join(re.sub(r"[\s=+@]", "", n)[:30] for n in skipped[:10]))
    a = sum(face(o, "up") for o in floors + porch) or foot
    return round(a, 2), "พื้นปูผิวในห้องและเฉลียง"


def roofing(bk, of):
    laid, shell, sheet = of("tiles") or [o for o in of("other") if re.search("roof.*tile", o["name"], re.I)], of("roof"), of("sheet")
    a = sum(face(o, "slope") for o in laid) or sum(face(o, "slope") for o in shell)
    if a > EPS:
        bk.material("roof", "กระเบื้องหลังคาคอนกรีต 33 × 42 ซม.", up(a * 10.5 * 1.05, 10), "แผ่น", f"ผืนหลังคา {txt(a)} ตร.ม. × 10.5 × 1.05", [], buy=dict(kind="roof_tile"), form="กระเบื้องหลังคาคอนกรีต ซีแพคโมเนีย 33×42 ซม.", flag=SHAPE,
                    **bk.within("มุงกระเบื้องหลังคา"))
        bk.work("roof", "มุงกระเบื้องหลังคา", a, "ตร.ม.", "2.1.3", ["ทรงปั้นหยา"], [])
        line = sum(o.get("length") or 0 for o in of("linear") if "Caps" in o["name"]) or sum((o.get("ridge") or 0) + (o.get("hip") or 0) for o in shell)
        if line > EPS:
            bk.material("roof", "ครอบสันโค้งกระเบื้องหลังคา", up(line * 3.3 * 1.03), "แผ่น", f"สันและตะเข้ {txt(line)} ม. × 3.3 × 1.03", [], buy=dict(kind="cap", shape="สัน"), form="ครอบสันโค้ง ซีแพคโมเนีย", flag=SHAPE, **bk.within("ติดตั้งครอบสันและตะเข้สัน"))
            bk.work("roof", "ติดตั้งครอบสันและตะเข้สัน", line, "ม.", "2.1.3", ["ครอบสันโค้ง"], [])
        bk.material("roof", "แปสำเร็จรูป ยาว 4 ม.", up(a / 0.33 * 1.05 / 4), "เส้น", f"ผืนหลังคา {txt(a)} ตร.ม. ÷ ระยะแป 0.33 ม. × 1.05 ÷ 4", [], buy=dict(kind="purlin", mm=None, stock=4.0), flag=SHAPE, **bk.within("ติดตั้งแปหลังคา"))
        bk.work("roof", "ติดตั้งแปหลังคา", a, "ตร.ม.", "2.1.10", ["แปสำเร็จรูป"], [])
    for o in sheet:
        s = face(o, "slope", "up", "down")
        bk.material("roof", f"แผ่นหลังคาเมทัลชีท ({o['name']})", up(s * 1.05), "ตร.ม.", f"{txt(s)} ตร.ม. × 1.05 ทาบ", [], form="แผ่นเมทัลชีท 0.35 มม. สีขาว กรุฉนวน PU โฟม 1 นิ้ว", flag=SHAPE, **bk.third)
    metres = {}
    for o in of("steel"):
        if re.search("Batten|Purlin", o["name"]) and a > EPS:
            continue
        for k, v in (o.get("members") or {}).items():
            metres[k.split(" ")[0]] = metres.get(k.split(" ")[0], 0) + v[1]
    for sec, m in sorted(metres.items()):
        bk.material("roof", f"เหล็กโครงหลังคา หน้าตัดรวมนอก {sec.replace('cm2', ' ตร.ซม.')} ยาว 6 ม.", up(m * 1.05 / 6), "เส้น", f"{txt(m)} ม. × 1.05 ÷ 6", [], flag="⚠ โมเดลขายไม่บอกความหนาเหล็ก วิศวกรเลือกขนาด",
                    why="⚠ สืบราคาจากร้านค้าเอง หลังวิศวกรเลือกขนาด", **bk.ask)
    for o in of("linear"):
        m = o.get("run_length") or o.get("total_length") or o.get("length") or 0
        hit = next(((lab, form) for pat, lab, form in (("Gutter", "รางน้ำฝน", "รางน้ำฝนไวนิล"), ("Downpipe", "ท่อระบายน้ำฝน", None), ("Valley", "ตะเข้ราง พร้อมติดตั้ง", "ตะเข้ราง สแตนเลส/สังกะสี พร้อมติดตั้ง"), ("Flashing", "เฟรชชิ่ง", "เฟรชชิ่ง"),
                                                       ("Cornice", "บัวปูนปั้น", None)) if pat in o["name"]), None)
        if "Fascia" in o["name"] and m > EPS:
            bk.material("roof", f"ไม้เชิงชาย 20 ซม. ยาว 4 ม. ({o['name']})", up(m * 1.05 / 4), "เส้น", f"{txt(m)} ม. × 1.05 ÷ 4", [], buy=dict(kind="fascia", stock=4.0), flag=SHAPE, **bk.within("ติดตั้งไม้เชิงชาย"))
            bk.work("roof", f"ติดตั้งไม้เชิงชาย ({o['name']})", m, "ม.", "2.1.10", ["แผ่นเดียว"], [])
        if hit and m > EPS:
            bk.material("deco" if "บัว" in hit[0] else "roof", f"{hit[0]} ({o['name']})", round(m, 2), "ม.", "ความยาวในโมเดล", [], form=hit[1], flag=SHAPE, **({} if hit[1] else dict(why="⚠ สืบราคาจากร้านค้าเอง", **bk.ask)))


def opened(bk, takeoff):
    sizes = {}
    for o in takeoff.get("openings", []):
        if not o.get("hidden"):
            k = (o.get("kind"), bool(o.get("exterior")), round(o["w"], 2), round(o["h"], 2))
            sizes.setdefault(k, []).append(o["names"][0])
    for (kind, ext, w, h), names in sorted(sizes.items(), key=str):
        door = kind == "door"
        big = door and w > 1.25
        label = f"{'ประตูบานเลื่อนหรือบานคู่' if big else 'ประตูบานเปิด พร้อมวงกบและอุปกรณ์' if door else 'หน้าต่างอะลูมิเนียม'} {txt(w * 100)} × {txt(h * 100)} ซม. ({'ภายนอก' if ext else 'ภายใน'})"
        area = w * h
        alu = big or not door
        wide = "0.70" if w <= 0.81 else "0.90"
        price = dict(buy=dict(kind="alu_door" if door else "alu_window", m2=round(area, 3), words=label)) if alu else dict(form=f"ประตู UPVC {wide}×2.00 ม.", guess=f"ราคาประตู uPVC {wide} × 2.00 ม. โมเดลไม่บอกวัสดุบาน ยังไม่รวมมือจับ")
        bk.material("open", label, len(names), "ชุด", f"{', '.join(n[:24] for n in names[:4])}", [], **price, flag=SHAPE,
                    **(bk.rate("2.5.2", "วงกบหน้าต่าง" if not door else "วงกบประตู", per=area, near=True, how=f"× {txt(area)} ตร.ม.") if alu else
                       bk.rate("2.5.3", "บานสำเร็จรูป", per=area, how=f"× {txt(area)} ตร.ม.")))


def things(bk, of):
    lamps = sum(o.get("pieces") or 1 for o in of("lamp"))
    if lamps:
        bk.material("elec", "โคมไฟ (จากโคมในโมเดล)", lamps, "ชุด", "นับจากโมเดล ไม่ใช่ผังไฟฟ้า", [], buy=dict(kind="downlight", words="", amp=None), flag=SHAPE, **bk.rate("4.58", 'dia 4" - 6"'))
    vol = sum(o.get("volume") or 0 for o in of("column_beam"))
    if vol > 0.05:
        bk.material("deco", "เสาและคานตกแต่งที่เห็นในโมเดล (คอนกรีต)", round(vol, 2), "ลบ.ม.", "ปริมาตรรูปทรงภายนอก รวมผิวตกแต่ง", [], why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", flag=SHAPE, **bk.ask)
    fixtures(bk, [o for o in of("fixture") if "Tile" not in o["name"]])
    for o in of("site"):
        side, top = face(o, "side") / 2, face(o, "up")   # a fence is measured on one face, paving from above
        bk.material("out", f"งานรอบบ้าน ({o['name']})", round(max(side, top), 2) or 1, "ตร.ม.", "ผิวด้านเดียวในโมเดล" if side > top else "ผิวบนในโมเดล", [],
                    why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", flag=SHAPE, **bk.ask)


def fixtures(bk, objs):
    """One row per product, not per part: a WC modelled as a body, a seat, a base and a button is one WC."""
    sets, tops, rest = {}, {}, []
    for o in objs:
        room, part = o["name"].split("_")[0], re.sub(r"[_.\s]*\d+$", "", o["name"])
        label = next((lab for pat, lab in PARTS if re.search(pat, o["name"], re.I)), None)
        if label:
            parts = sets.setdefault(label, {}).setdefault(room, {})
            parts[part] = parts.get(part, 0) + 1
        elif re.search(COUNTER, o["name"], re.I):
            tops[room] = max(tops.get(room, 0), *(o.get("dims") or [0, 0])[:2])
        else:
            rest.append(o["name"])
    for label, rooms in sorted(sets.items()):
        _, unit, kind, form, how = next(c for c in COUNTED if re.search(c[0], label, re.I))
        n = sum(max(parts.values()) for parts in rooms.values())
        bk.material("san", label, n, unit, "นับจากชิ้นในโมเดล " + ", ".join(f"{r} {max(p.values())}" for r, p in sorted(rooms.items())), [], buy=dict(kind=kind, words=label, amp=None), form=form,
                    flag=SHAPE, **({"guess": "งบต่อชุด ไม่ใช่ราคาของรุ่นใดรุ่นหนึ่ง"} if form and "(งบ" in form else {}), **labour_of(bk, how))
    for room, m in sorted(tops.items()):
        form = "เคาน์เตอร์ครัว" if re.search("Kitchen", room, re.I) else "เคาน์เตอร์ห้องน้ำ"
        bk.material("san", f"{form} ({room})", round(m, 2), "ม.", "ความยาวในโมเดล", [], form=form, flag=SHAPE, **bk.third)
    if rest:
        bk.notes.append(f"เครื่องใช้ไฟฟ้า ของตกแต่ง และชิ้นประกอบที่ไม่นับเป็นงานก่อสร้าง {len(rest)} ชิ้น เช่น " + " ".join(re.sub(r"[\s=+@]", "", n)[:30] for n in rest[:10]))
