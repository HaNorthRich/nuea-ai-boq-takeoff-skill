"""make_qty.py --selftest: what the take-off program must never get wrong again. Small made-up pieces, no Blender, no net."""
import copy
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import boq_coverage as bc
import build_boq
import make_qty
import store_price
import store_rules

DAY = dt.date(2026, 12, 17)
HERE = os.path.dirname(os.path.abspath(__file__))


def on(found, day=DAY):
    """A search's answers with the day they were seen, as store_price.read_found gives them."""
    return {k: (p, day) for k, p in found.items()}


def piece(name, stage, element="", th="", **kw):
    """One staged piece; a key of SPEC goes to the stage's own words, the rest is what the take-off measured."""
    spec = {k: kw.pop(k) for k in list(kw) if k not in ("area_m2", "volume", "members", "dims", "pieces", "total_length", "cls", "net_area_one_side", "thickness", "ext_frac")}
    obj = {"name": name, "cls": kw.pop("cls", "structure"), "col": f"T {stage} X", "spec": dict(spec, element=element, th=th), "dims": kw.pop("dims", [1, 1, 0.1])}
    if "area_m2" in kw:
        obj["area"] = kw.pop("area_m2")
    return dict(obj, **kw)


def house(*extra):
    """A small construction model: a footing, a wall with its plaster and beads, a floor, a roof steel, a bathroom."""
    xs = [piece("F1_A1_Conc", "ST01", "concrete", "คอนกรีต 240 ksc", type="F1", volume=1.25, area_m2={"up": 2.5, "side": 5.0}),
          piece("F1_B1_Conc", "ST01", "concrete", "คอนกรีต 280 ksc แก้แบบ", type="F1", volume=0.25, area_m2={"up": 0.5, "side": 1.0}),
          piece("F1_A1_Bar", "ST01", "rebar", "เหล็กข้ออ้อย DB12 SD40", type="F1", length=44.0),
          piece("S1_Conc", "ST04", "concrete", "คอนกรีต 240 ksc", type="S1", volume=3.0, area_m2={"up": 30, "down": 30, "side": 2.2}),
          piece("WL_1", "ST06", "masonry", "อิฐมอญ 6.5×14×4 ซม.", type="W", net_area_one_side=20.0, thickness=0.07, ext_frac=0.5, cls="wall"),
          piece("PL_1", "ST06", "plaster", "ปูนฉาบ", type="PL1", t=0.015, net_area_one_side=40.0, area_m2={"side": 160}, cls="finish"),
          piece("SM_1", "ST06", "bead", "เซี้ยม PVC 1 ซม. ยาว 2 ม.", type="SM1", total_length=40.0),
          piece("RF_H1", "ST07", "steel", "ตะเข้สัน 2C ประกบ 100×50×20×2.3 มม.", type="HP", kg_m=8.12, stock=6.0, members={"10.3cm2": [1, 5.0]}, **{"pieces": 1}),
          piece("TL_1", "ST11", "tile", "กระเบื้องแกรนิตโต้ 60×60 ซม.", type="FL1", area=28.0, need=80, box=4),
          piece("FX_Wc", "ST17", "fixture", "ชักโครก 2 ชิ้น", type="wc", count=2, dims=[0.4, 0.8, 0.8]),
          piece("FX_Spray", "ST17", "fixture", "ชุดสายฉีดชำระ", type="spray", count=1),
          piece("EL_Box", "ST12", "box", "บล็อกฝัง 2×4 (สวิตช์ เต้ารับ)", type="B", count=5),
          piece("EL_SW", "ST12", "point", "สวิตช์ทางเดียว", type="SW", count=3)]
    next(x for x in xs if x["name"] == "RF_H1")["spec"]["pieces"] = 2
    return {"source": {"kind": "construction", "house_spec": {"storeys": 1}}, "objects": xs + list(extra), "openings": []}


def rows(qty):
    return {r[0]: r for s in qty["sheets"] for c in s["sections"] for r in c["rows"]}


def find(qty, pattern):
    hit = [r for lab, r in rows(qty).items() if re.search(pattern, lab)]
    assert len(hit) == 1, (pattern, [r[0] for r in hit])
    return hit[0]


def quantities():
    t = house()
    qty = make_qty.build(t)[0]
    build_boq.check(qty)
    # the same model gives the same file, and the order the pieces come in does not matter
    for seed in range(5):
        mixed = copy.deepcopy(t)
        random.Random(seed).shuffle(mixed["objects"])
        assert json.dumps(make_qty.build(mixed)[0]) == json.dumps(qty), "two runs on one model must give one file"
    assert not bc.report(bc.coverage(t, qty), bc.first_th(t))[1], "every piece has a row"
    assert find(qty, "^เซี้ยม")[1] == 11, "a bead is modelled as two wings: 40 m of strips is 20 m of bead"
    assert find(qty, "^เหล็กตัวซี")[1] == 2 and "10 ม." in find(qty, "^เหล็กตัวซี")[5], "two C's joined in one mesh are two sticks"
    assert "40 ตร.ม." in find(qty, "^ปูนฉาบ")[5], "plaster by its volume, not by the faces of its layers"
    assert find(qty, "^ชักโครก")[1] == 1 and "⚠" in find(qty, "^ชักโครก")[5], "bowl and cistern are one toilet"
    assert find(qty, "^บล็อกฝัง")[1:3] == [5, "ใบ"] and find(qty, "^สวิตช์")[1] == 3, "a box named after a switch is a box"
    for r in rows(qty).values():
        assert r[4] != 0 or r[5] and "ค่าแรง" in r[5], ("labour 0 says where it is", r)
        m = re.search(r"ค่าแรงรวมในแถว (ค่าแรง[^·(]+)", r[5] or "")
        assert not m or any(lab.startswith(m.group(1).strip()[:12]) for lab in rows(qty)), ("a labour row that is not there", r[0], m.group(1))
    # two toilets, two hoses: nothing to correct; three to one: asked, not changed
    two = house(piece("FX_Spray2", "ST17", "fixture", "ชุดสายฉีดชำระ", type="spray", count=1))
    assert find(make_qty.build(two)[0], "^ชักโครก")[1] == 2
    three = house()
    next(o for o in three["objects"] if o["name"] == "FX_Wc")["spec"]["count"] = 3
    r = find(make_qty.build(three)[0], "^ชักโครก")
    assert r[1] == 3 and make_qty.DOUBLE in r[5], r
    # a piece the rules do not know is a ⚠ row with its own words, never dropped
    odd = make_qty.build(house(piece("ZZ_1", "ST15", "gizmo", "ของที่ไม่มีใครรู้จัก", type="Z", count=4)))[0]
    r = find(odd, "ไม่มีใครรู้จัก")
    assert r[1] == 4 and make_qty.UNKNOWN in r[5] and r[7] == ["ST15 gizmo Z"], r
    # the two halves of an air conditioner are one purchase
    ac = make_qty.build(house(piece("EL_AC", "ST12", "piece", "แอร์ติดผนัง 12000 BTU", type="AC", count=1), piece("EL_CU", "ST12", "piece", "คอยล์ร้อนแอร์", type="CU", count=1)))[0]
    assert sum(1 for lab in rows(ac) if "แอร์" in lab) == 1 and "ST12 piece CU" in ac["excluded"]
    # the user's corrections stay through every run
    over = {"set": {"สวิตช์ทางเดียว": {"qty": 6, "price": 99, "note": "นับในแบบ"}}, "add": [{"section": "out", "label": "รั้ว", "qty": 30, "unit": "ม."}]}
    o = make_qty.build(t, {"overrides": over})[0]
    assert find(o, "^สวิตช์")[1] == 6 and find(o, "^สวิตช์")[3] == 99 and "นับในแบบ" in find(o, "^สวิตช์")[5] and find(o, "^รั้ว$")[1] == 30
    # a number the user confirms answers the question; what overrides.json does not know stops the run
    r = find(make_qty.build(three, {"overrides": {"set": {"ชักโครก 2 ชิ้น": {"qty": 3}}}})[0], "^ชักโครก")
    assert r[1] == 3 and make_qty.DOUBLE not in r[5], r
    for bad in ({"drop": {"ไม่มีแถวนี้": "x"}}, {"set": {"สวิตช์ทางเดียว": {"labor": 5}}}, {"sets": {}}, {"out_of_stock": "specs"}, {"out_of_stock": {"ไม่มีแถวนี้": "spec"}},
                {"add": [{"section": "roofs", "label": "x"}]}, {"add": [{"qty": 1}]}):
        try:
            make_qty.build(t, {"overrides": bad})
        except SystemExit as e:
            assert "overrides.json" in str(e), e
        else:
            raise AssertionError(f"must stop the run: {bad}")
    # two rows of one name: the name in the file finds one row, and that one alone
    twins = house(piece("TR_1", "ST11", "trim", "คิ้วตัวจบ", type="A", total_length=3.0), piece("TR_2", "ST11", "trim", "คิ้วตัวจบ", type="B", total_length=6.0), piece("TR_3", "ST13", "trim", "บัวพื้น PVC", type="C", total_length=6.0))
    names = [lab for lab in rows(make_qty.build(twins)[0]) if lab.startswith("คิ้วตัวจบ")]
    assert len(names) == 2 and names[1].endswith("]"), names
    o = rows(make_qty.build(twins, {"overrides": {"set": {names[1]: {"price": 7}}}})[0])
    assert o[names[1]][3] == 7 and o[names[0]][3] != 7
    # the model's own breakers are the breakers; without them one a circuit
    run = piece("EL_C1", "ST12b", "conduit", "ท่อร้อยสาย uPVC 20 มม.", type="20", total_length=10.0, circuits="L1 S1")
    panel = piece("EL_LP", "ST12", "piece", "ตู้คอนซูมเมอร์ 14 ช่อง", type="LP", count=1)
    cut = [lab for lab in rows(make_qty.build(house(run, panel))[0]) if "เบรกเกอร์" in lab]
    own = [lab for lab in rows(make_qty.build(house(run, panel, piece("EL_B", "ST12", "piece", "เบรกเกอร์ลูกย่อย 16A", type="B1", count=2)))[0]) if "เบรกเกอร์" in lab]
    assert len(cut) == 2 and own == ["เบรกเกอร์ลูกย่อย 16A"], (cut, own)
    few = make_qty.build(house(run, panel, piece("EL_B", "ST12", "piece", "เบรกเกอร์เครื่องทำน้ำอุ่น 32A", type="B1", count=1)))[0]
    assert find(few, "วงจรที่เหลือ")[1] == 1 and "L1 S1" in find(few, "วงจรที่เหลือ")[5], "two circuits, one breaker: the other one is said"
    main = make_qty.build(house(run, panel, piece("EL_M", "ST12", "piece", "เมนเบรกเกอร์ 2P 50A", type="M1", count=1), piece("EL_B", "ST12", "piece", "เบรกเกอร์ลูกย่อย 16A", type="B1", count=1)))[0]
    assert find(main, "วงจรที่เหลือ")[1] == 1, "the main breaker serves no circuit of its own"
    # a model still being built says what its total leaves out; a whole one does not
    assert any("ยังไม่ใช่ราคาทั้งหลัง" in n and "ฝ้าเพดาน" in n and "ผนัง" not in n for n in qty["notes"])
    # two toilets in two bathrooms beside one hose stay two; two parts of one toilet are one
    pair = house(piece("FX_Wc2", "ST17", "fixture", "ชักโครก 2 ชิ้น", type="wc", count=1, dims=[0.4, 0.8, 0.8]))
    next(x for x in pair["objects"] if x["name"] == "FX_Wc")["spec"]["count"] = 1
    for at, says in ((6.0, 2), (0.1, 1)):
        pair["objects"][-1].update(lo=[at, 0, 0], hi=[at + 0.4, 0.8, 0.8])
        next(x for x in pair["objects"] if x["name"] == "FX_Wc").update(lo=[0, 0, 0], hi=[0.4, 0.8, 0.8])
        assert find(make_qty.build(pair)[0], "^ชักโครก")[1] == says, at
    # what the house has is not on the list of what the price leaves out
    out_ = lambda q: next(n for n in q["notes"] if n.startswith("ไม่รวมในราคานี้"))
    assert "เครื่องปรับอากาศ" in out_(qty) and "เครื่องปรับอากาศ" not in out_(ac) and "ปลวก" in out_(qty)
    # wire is paid before the ceilings close and its buried boxes before the plaster, whichever stage holds them
    import instalments
    stage = lambda lab, *ks: instalments.row_stage(3, "งานท่อและสายไฟ", lab, list(ks))[0]
    assert (stage("สายไฟ THW 2.5", "ST12 wire W2.5"), stage("ค่าแรงร้อยสายไฟ THW 2.5", "ST12b conduit 20"), stage("กล่องพักสาย 4×4", "ST12b piece EL9"), stage("สวิตช์ทางเดียว", "ST12 piece SW")) == (5, 5, 4, 7)
    return len(rows(qty))


def sales():
    """A sales model: products by the parts' names, the floor from its tile sheet, not from the slab under the walls."""
    part = lambda name, cls, **kw: dict({"name": name, "cls": cls, "dims": [0.4, 0.4, 0.4], "spec": {}}, **kw)
    t = {"source": {"kind": "sales"}, "openings": [{"names": ["D1"], "kind": "door", "exterior": False, "w": 0.8, "h": 2.0}], "objects": [
        part("W_Front", "wall", net_area_one_side=30.0, ext_frac=1.0, thickness=0.1), part("Slab", "slab", area={"up": 50}, dims=[8, 6, 0.2]),
        part("Floor_Living", "finish", area={"up": 40}, dims=[8, 5, 0.01]), part("Bath1_WC_Body", "fixture"), part("Bath1_WC_Seat", "fixture"), part("Bath1_WC_Base", "fixture"),
        part("Bath2_WC_Body", "fixture"), part("Bath1_Basin", "fixture")]}
    qty = make_qty.build(t)[0]
    build_boq.check(qty)
    assert find(qty, "^โถสุขภัณฑ์")[1] == 2, "three parts of one toilet are one toilet"
    assert qty["floor_area"] == 40 and find(qty, "^กระเบื้องปูพื้นภายใน")[1] == 42
    assert all(r[1] is None for lab, r in rows(qty).items() if "โมเดลนี้ไม่มี" in lab), "what a sales model lacks is a reminder, not a number"


def convert():
    c = lambda how, name, price, q=10, unit="ชิ้น", sold="EACH": store_price.convert({"q": q, "unit": unit}, how, name, sold, price)
    near = lambda got, want: got is not None and abs(got[0] - want) < 0.01
    assert store_price.length("ท่อ 4 นิ้ว x 4 เมตร") == 4 and store_price.length("ยาว 10 ฟุต") == 3.048 and store_price.length("ขนาด 15 x 400 x 1.6 ซม.") == 4
    assert store_price.across("ไม้ 3/4 x 4 นิ้ว x 3 เมตร") == [4 * 2.54, 0.75 * 2.54]
    assert near(c(["len", 4.0], "ท่อ pvc 3 ม.", 90), 120) and near(c(["len", 4.0], "ท่อ pvc 4 ม.", 90), 90) and c(["len", 4.0], "ท่อ pvc", 90) is None
    assert near(c(["litre", 18.925], "สี 5 แกลลอน", 1000), 1000) and near(c(["gallon"], "น้ำยา 500 มล.", 100), 757)
    assert c(["pack"], "สกรู (แพ็ค 50 ตัว)", 30, q=96)[:3] == (30, 2, "แพ็ก")
    assert near(c(["frame", 70, 200], "วงกบ 80 x 200 ซม.", 480), 480 * 470 / 480)
    assert near(c(["m2", 2.88], "บอร์ด 120 x 240 x 0.4 ซม.", 117), 117)
    kg = store_price.steel_kg("เหล็กกล่อง", "เหล็กกล่อง 1 1/2 x 1 1/2 นิ้ว หนา 2 มม. 6 ม.")
    assert kg and c(["steel", "เหล็กกล่อง", kg * 1.01], "เหล็กกล่อง 1.1/2 x 1.1/2 นิ้ว หนา 2 มม. 6 ม.", 300)[3] == "", "the same section keeps its own price"
    assert store_price.out_of_scale(["len", 4.0], 600, 100) and not store_price.out_of_scale(["len", 4.0], 120, 100)


    # what a name gives beside the plain case: a quarter gallon, a pack's count on either side, a thickness, yards, a plank's own size
    assert near(c(["gallon"], "สีน้ำมัน 1/4 แกลลอน", 100), 400) and near(c(["litre", 9.46], "สี 2.5 แกลลอน", 946), 946)
    assert [store_price.pack_count(x, u) for x, u in (("สกรู (แพ็ก 50 ตัว)", ""), ("สกรู แพ็ค (100 ตัว)", ""), ("สกรู 100 ตัว/กล่อง", ""), ("สกรู", "EACH"), ("สกรู (แพ็ก)", ""), ("สกรู", "PACK"))] == [50, 100, 100, 1, None, None]
    assert c(["pack"], "สกรู (แพ็ก)", 95, q=480) is None, "a pack of unknown count never prices one screw"
    assert near(c(["roll_m2"], "ฉนวน 60 x 400 x 7.5 ซม.", 240), 100) and near(c(["box", None, 0.2233], "พื้น SPC 15 x 90 ซม. (กล่อง 10 แผ่น)", 135, unit="ตร.ม."), 100)
    assert near(c(["len", 75], "เทปตาข่าย 5 x 9,000 ซม.", 72), 60) and near(c(["len", 75], "ผ้าเทป 2.5 ซม. x 8 หลา (แพ็ก 3 ชิ้น)", 28), 28 * 75 / (8 * 0.9144 * 3))


def rules():
    """A size the row names is the size looked for; a size no rule can read is no rule, not the usual size."""
    r = lambda kind, words="", **kw: store_rules.rule(dict(kind=kind, words=words, unit="ชุด", **kw))
    fits = lambda q, name: all(re.search(m, name, re.I) for m in q["m"])
    mesh = "ไวร์เมช wmi รุ่น {} มม. (ตาห่าง 20 x 20 ซม.) ขนาด 2 x 50 เมตร"
    four = r("mesh", wire=4.0, grid=0.2)
    assert fits(four, mesh.format("4.0")) and not fits(four, mesh.format("3.4")) and r("mesh", wire=None, grid=None) is None
    assert fits(r("mesh", wire=6.0, grid=0.2), mesh.format("6.0")) and not fits(r("mesh", wire=6.0, grid=0.2), mesh.format("4.0"))
    assert fits(r("gypsum", "แผ่นยิปซัม 12 มม."), "แผ่นยิปซัม 12 มม. 120 x 240 ซม.") and not fits(r("gypsum", "แผ่นยิปซัม 12 มม."), "แผ่นยิปซัม 9 มม. 120 x 240 ซม.")
    assert fits(r("chem_bolt", "พุกเคมี M16"), "พุกเคมี m16 x 190 มม.") and not fits(r("chem_bolt", "พุกเคมี M16"), "พุกเคมี m12 x 160 มม.") and "M16" in r("j_bolt", "J-Bolt M16")["s"][1]
    assert r("screen", "ฉากกั้นอาบน้ำ 120 × 200 ซม.")["u"] == ["m2", 2.4] == r("screen", "ฉากกั้นอาบน้ำ กระจก 10 มม. 1.20 × 2.00 ม.")["u"] and r("mirror", "กระจกเงา 60 × 90 ซม.")["near"][2] == 5400 and r("towel", "ราวแขวนผ้า 45 ซม.")["near"][2] == 45
    brick = r("brick", mm=[60, 100, 200], holes=True)
    assert fits(brick, "อิฐมอญ 3 รู ขนาด 20 x 10 x 6 ซม.") and not fits(brick, "อิฐมอญ 4 รู ขนาด 17 x 6.5 x 6 ซม."), "another brick lays another number to the metre"
    assert fits(r("gate_valve", "ประตูน้ำ 3/4 นิ้ว"), "ประตูน้ำ 3/4 นิ้ว") and not fits(r("gate_valve", "ประตูน้ำ 3/4 นิ้ว"), "ประตูน้ำ 1 นิ้ว") and fits(r("gate_valve"), "ประตูน้ำ 1 นิ้ว")
    assert fits(r("consumer_unit", "ตู้คอนซูมเมอร์ 10 ช่อง"), "ตู้คอนซูมเมอร์ 10 ช่อง") and not fits(r("consumer_unit", "ตู้คอนซูมเมอร์ 10 ช่อง"), "ตู้คอนซูมเมอร์ 14 ช่อง")
    # inches and a Latin x are sizes too, and 6 ways is not 16
    assert fits(r("wool", "ฉนวนใยแก้วหนา 2 นิ้ว"), "ฉนวน 50 มม. 0.6 x 4 ม.") and not fits(r("wool", "ฉนวนใยแก้วหนา 2 นิ้ว"), "ฉนวน 75 มม. 0.6 x 4 ม.")
    assert fits(r("hinge", 'บานพับสเตนเลส 3"'), "บานพับสเตนเลส 3 x 2.5 นิ้ว") and not fits(r("hinge", 'บานพับสเตนเลส 3"'), "บานพับสเตนเลส 4 x 3 นิ้ว") and fits(r("hinge"), "บานพับสเตนเลส 4 x 3 นิ้ว")
    assert not fits(r("consumer_unit", "ตู้คอนซูมเมอร์ 6 ช่อง"), "ตู้คอนซูมเมอร์ 16 ช่อง") and r("screen", "ฉากกั้นอาบน้ำ 90x200 ซม.")["u"] == ["m2", 1.8]
    assert not fits(r("box", "กล่องพักสาย 4x4"), "กล่องพักสาย 2 x 4 นิ้ว") and fits(r("box", "กล่องพักสาย 4x4"), "กล่องพักสาย 4 x 4 นิ้ว")
    for plain in ("แผ่นเหล็กหัวเสา 160×160×6 มม. SS400", "ราวสแตนเลส SUS304", "ราวสแตนเลส SUS 304", "โคมไฟ ขั้ว E27", "เต้ารับไมโครเวฟ", "สาย Coaxial RG6", "เต้ารับคู่กันน้ำ IP44 สีขาว บนกล่องพักสาย TOP 4×4"):
        assert store_rules.maker(plain) is None and store_rules.models(plain) == [], plain
    # the maker and the model the row names: looked for, and said when the product is another's
    pump = r("pump", "ปั๊มน้ำ", label="ปั๊มน้ำอัตโนมัติ HITACHI WM-P200XX2 200 W")
    assert pump["t"] == ["ปั๊มน้ำอัตโนมัติ HITACHI", "ปั๊มน้ำอัตโนมัติ"] and re.search(pump["g"], "hitachi") and pump["e"] == "wmp200xx2"
    assert [store_rules.maker(x) and store_rules.maker(x)[1] for x in ("บัวพื้น WPC CROBERN 10 × 200", "ท่อ PVC ชั้น 8.5", "โคม LED 20W IP44", "ไม้เชิงชาย เอสซีจี", "โครงคร่าว CS C-Line", "TL_bath กระเบื้อง (SCG)")] == ["CROBERN", None, None, "เอสซีจี", "CS", None]
    assert [store_rules.models(x) for x in ("เหล็ก DB12 SD40", "ลูกบิด HAFELE 489.93.271", "สายไฟ THW 10 ตร.มม.", "โคม LED 20 W IP44")] == [[], ["48993271"], [], []]


def prices():
    """The plan, the store's answer, and the same answer read back from the saved list give one file."""
    t = house()
    found, ids = {}, {}
    while True:   # every store asked in turn, and none of them has it
        _, left, _ = make_qty.build(t, {"found": on(found)})
        if not left:
            break
        ids.update({k: r for s in left for k, r in s["r"]})
        found.update({k: None for s in left for k, _ in s["r"]})
    _, left, _ = make_qty.build(t)
    assert ids and all(re.fullmatch(r"[a-z_]+-[0-9a-f]{6}", k) for k in ids), list(ids)[:3]
    sw = next(k for k in ids if k.startswith("switch-"))
    found[sw] = ["60000001", "สวิตช์ทางเดียว", 60, 45, "EACH", "", 5, 30, 80, ""]
    qty, rest, lines = make_qty.build(t, {"found": on(found)})
    assert not rest and find(qty, "^สวิตช์")[3] == 45 and "#60000001" in find(qty, "^สวิตช์")[5] and "ลด 25%" in find(qty, "^สวิตช์")[5]
    assert not build_boq.unsearched(qty), "searched and not sold is not the same as not searched"
    saved = store_price.from_saved([[str(x) for x in ln] for ln in lines])
    again, rest, _ = make_qty.build(t, {"saved": saved})
    assert not rest and json.dumps(again) == json.dumps(qty), "saved prices give the file the search gave"
    assert len(store_price.from_saved([[str(x) for x in ln] for ln in lines], DAY + dt.timedelta(29))) == len(saved) and not store_price.from_saved([[str(x) for x in ln] for ln in lines], DAY + dt.timedelta(30))
    # the size the row needs is sold out: asked, not settled in silence, and not kept; the user's word settles it
    pu = next(k for k in ids if k.startswith("section-"))
    near = ["60000002", "เหล็กตัวซีมีขอบ 3.2 มม. มอก. ขนาด 100 x 50 x 20 มม. (+/-)", 0, 900, "EACH", "", 1, 900, 900, "n"]
    sold = ["60000003", "เหล็กตัวซีมีขอบ 2.3 มม. มอก. ขนาด 100 x 50 x 20 มม. (+/-)", 0, 600, "EACH", "", 1, 600, 600, "o"]
    steel = lambda **kw: make_qty.build(t, {"found": on(dict(found, **{pu: near + [sold]})), **kw})
    qty, rest, lines = steel()
    r = find(qty, "^เหล็กตัวซี")
    assert store_price.CHOOSE in r[5] and "#60000002" in r[5] and "#60000003 600" in r[5] and not any(ln[0] == pu for ln in lines), r
    r = find(steel(overrides={"out_of_stock": "spec"})[0], "^เหล็กตัวซี")
    assert r[3] == 600 and "ผู้ใช้เลือกราคาตามสเปก" in r[5] and store_price.CHOOSE not in r[5] and "ใกล้เคียง" not in r[5], r
    r = find(steel(overrides={"out_of_stock": {r[0]: "near"}})[0], "^เหล็กตัวซี")
    assert r[3] != 600 and "ผู้ใช้เลือกขนาดใกล้เคียงที่มีของ" in r[5] and store_price.CHOOSE not in r[5], r
    # a name that gives no size is an estimate without a doubt mark; one that gives another rating is a doubt
    for kind, words, name, flag, sure in (("j_bolt", "J-Bolt M12", "เจโบลท์", "s", True), ("j_bolt", "J-Bolt M12", "เจโบลท์ 3/8 นิ้ว", "s", False), ("outlet_wp", "IP44", "เต้ารับกันน้ำ", "s", False),
                                          ("mirror", "กระจกเงา 60 × 90 ซม.", "กระจกเงา", "z", True), ("downlight", "LED 20W", "ดาวน์ไลท์ LED", "z", False)):
        r = dict(label="x", q=1, unit="ตัว", price=None, labour=0, buy=dict(kind=kind, words=words, mm=140), why="", work="", flag="")
        store_price.settle(r, ["6", name, 0, 10, "EACH", "", 1, 10, 10, flag], DAY)
        assert r["why"].startswith("ราคาประมาณ") and ("⚠" not in r["why"]) == sure, r["why"]
    # the colour: what the row says, else what the model draws; a pipe's colour only tells the systems apart
    assert [store_rules.hue(*x) for x in (("door", "ประตู WPC สีไม้", "ขาว"), ("knob", "ลูกบิด", "เทาเข้ม"), ("knob", "ลูกบิด", None), ("pvc", "ท่อ", "ฟ้า"), ("paint_in", "สีทาภายใน", "ขาว"),
                                             ("roof_tile", "กระเบื้อง สีชาโดว์ เกรย์", "ดำ"))] == ["ไม้", "เทา", None, None, "ขาว", "เทา"]
    # a rule's name follows the product it looks for, not how the unit is turned into the row's
    rule = store_rules.rule(dict(kind="switch", words="สวิตช์", unit="ชุด"))
    assert store_price.key(dict(rule, u=["len", 9]), "switch") == store_price.key(rule, "switch") != store_price.key(dict(rule, n="x"), "switch")
    with tempfile.TemporaryDirectory() as tmp:
        left = left * 60   # long enough to be cut in pieces
        files = store_price.loader(left, tmp)
        assert all(os.path.exists(f) for f in files) and len({os.path.basename(f) for f in files}) == len(files)
        left = [s for s in left if s["at"] == store_rules.STORE1]
        files = [f for f in files if os.path.basename(f).startswith("search")]
        with open(files[0], encoding="utf-8") as fh:
            whole = json.load(fh)
        put = {}
        for p in files[1:]:
            with open(p, encoding="utf-8") as fh:
                js = fh.read()
            m = re.match(r"localStorage\.setItem\('(\w+)', (?:localStorage\.getItem\('\w+'\) \+ )?(\".*\")\); '", js, re.S)
            if m:
                put[m.group(1)] = put.get(m.group(1), "") + json.loads(m.group(2))
        assert len(files) > 5 and len(whole["nueaPlan"]) > 6000 and put == whole, "the small files hold what search.json holds"
        assert len(json.loads(whole["nueaPlan"])) == len(left)


def two_stores():
    """Bathroom goods are looked for at โฮมสุขภัณฑ์ first, a size no shelf of ไทวัสดุ has at โฮมสุขภัณฑ์ after it; --no-home asks ไทวัสดุ only."""
    ask = lambda kind, words, **kw: [s for s, _ in store_rules.shops(dict(kind=kind, words=words, unit="ชุด"), **kw)]
    one, two = store_rules.STORE1, store_rules.STORE2
    assert (ask("wc", "ชักโครก"), ask("water_tank", "ถังเก็บน้ำ"), ask("switch", "สวิตช์"), ask("wc", "ชักโครก", home=False)) == ([two, one], [one, two], [one], [one])
    assert [store_rules.models(x) for x in ("COTTO C13440 375 × 780", "DOS GT-05 (SN-30)", "STIEBEL ELTRON DE 35 3,500 วัตต์", "DOS 1000 ลิตร (SN-28)", "(A-12 ข้อ 1)")] == [["c13440"], ["gt05"], ["de35"], [], []]

    def why(kind, label, name, flags=""):
        r = dict(label=label, q=1, unit="ชุด", price=None, labour=0, buy=dict(kind=kind, words=label), why="", work="", flag="")
        rule = store_rules.rule(dict(r["buy"], unit="ชุด"), store_rules.HOME)
        assert store_price.settle(r, ["2422", name, 0, 890, "บาน", "", 1, 890, 890, flags], DAY, None, two, rule) and r["price"] == 890
        return build_boq.source(r["price"], r["why"]), r["why"]
    # the product's own page settles the size its name leaves out
    mirror = "กระจกเงามีกรอบ 60 × 90 ซม."
    assert why("mirror", mirror, "กระจกเงาพร้อมกรอบ ขนาด: 60 x 90 cm.", "z") == ("ร้าน", "กระจกเงาพร้อมกรอบ ขนาด: 60 x 90 cm. โฮมสุขภัณฑ์ #2422 890/บาน (17/12/69)")
    assert why("basin", "อ่างล้างหน้าแบบวางบนเคาน์เตอร์ 45 × 35 ซม.", "NASCO อ่างวางบนเคาน์เตอร์ ขนาด: 59 x 46 x 15 ซม.")[0] == "ใกล้เคียง", "no name gave a size, the page did"
    assert store_price.sides("ชักโครก 2 ชิ้น 375 × 780 × 785 มม.") == [78.5, 78] and store_price.sides("ชักโครก 2 ชิ้น") is None
    assert [store_price.sides(x) for x in ("Ø0.94 × 1.70 ม.", "750 x 500 x 220", "75 x 50 x 22")] == [[170, 94], [75, 50], [75, 50]]
    assert [why("mirror", mirror, "กระจก ขนาด: " + s, "z")[0] for s in ("50 x 90 cm.", "ไม่ระบุ")] == ["ใกล้เคียง", "ประมาณ"]
    assert "เกินหนึ่งในสาม" in why("mirror", mirror, "กระจก ขนาด: 30 x 30 cm.", "z")[1]
    # another model than the row names is an equivalent, the same one is the product itself
    assert [why("wc", "ชักโครก 2 ชิ้น COTTO C13440", n)[0] for n in ("COTTO.C-13440 สุขภัณฑ์สองชิ้น", "COTTO.C1234 สุขภัณฑ์สองชิ้น")] == ["ร้าน", "เทียบเท่า"]
    assert "ต่างจากแบบ: รุ่น" in why("wc", "ชักโครก 2 ชิ้น COTTO C13440", "COTTO.C1234")[1]
    # one store at a time: the second is asked only after the first said it has none, and a row keeps the form's price when neither has
    towel = lambda: dict(label="ราวแขวนผ้า 60 ซม.", q=1, unit="ชุด", price=63, labour=0, buy=dict(kind="towel", words="ราวแขวนผ้า 60 ซม."), why="ราคาสำรอง: 63", work="", flag="")
    found, asked = {}, []
    for pick in (None, None):
        bk = SimpleNamespace(rows=[towel()])
        left = make_qty.price(bk, {"found": on(found)})[0]
        assert len(left) == 1 and len(left[0]["r"]) == 1, left
        asked.append(left[0]["at"])
        found[left[0]["r"][0][0]] = pick
    bk = SimpleNamespace(rows=[towel()])
    assert make_qty.price(bk, {"found": on(found)})[0] == [] and asked == [two, one]
    assert bk.rows[0]["price"] == 63 and bk.rows[0]["why"] == "⚠ โฮมสุขภัณฑ์และไทวัสดุไม่มี (17/12/69) · ราคาสำรอง: 63", bk.rows[0]["why"]
    assert "รวมก๊อกแล้ว" in why("sink", "ซิงก์ 1 หลุม", "EVE ซิงค์1หลุม+ก๊อก")[1]


    # a row that names a maker is never "the product itself" from another's
    one_ = lambda kind, label, name: (lambda r: (store_price.settle(r, ["6", name, 0, 890, "EACH", "", 1, 890, 890, ""], DAY), build_boq.source(r["price"], r["why"])))(
        dict(label=label, q=1, unit="ชุด", price=None, labour=0, buy=dict(kind=kind, words=label), why="", work="", flag=""))[1]
    assert [one_("pump", "ปั๊มน้ำ HITACHI WM-P200XX2", n) for n in ("ปั๊มน้ำ MAZUMA 200 วัตต์", "ปั๊มน้ำ HITACHI รุ่น WT-P200", "ปั๊มน้ำ HITACHI รุ่น WM-P200XX2")] == ["เทียบเท่า", "เทียบเท่า", "ร้าน"]
    assert store_rules.has_model("gt05", "ถังดักไขมัน DOS GT-05") and not store_rules.has_model("gt05", "ถังดักไขมัน HERO DOS รุ่น SGT-05/BK") and not store_rules.has_model("gt05", "GT-051")
    assert one_("stop_valve", "สต๊อปวาล์ว 1/2 นิ้ว", "สต๊อปวาล์ว KASSA") == "ร้าน", "a row that names no maker takes any"
    # the nearest section, length or area worked into the row's is "near", a metre off a roll is not; each source is listed once
    for kind, kw, name, word in (("wpc_batten", dict(size=[100, 25], stock=3.0), "ระแนง WPC 10 x 300 x 2.5 ซม.", "ร้าน"), ("wpc_batten", dict(size=[100, 25], stock=3.0), "ระแนง WPC 5 x 300 x 2.5 ซม.", "ใกล้เคียง"), ("asbestos", dict(inch="8"), "ท่อซีเมนต์ 8 นิ้ว ยาว 3 เมตร", "ใกล้เคียง"), ("asbestos", dict(inch="8"), "ท่อซีเมนต์ 8 นิ้ว ยาว 4 เมตร", "ร้าน"), ("thw", dict(sq=10.0, roll=1), "สายไฟ THW 1 x 10 ตร.มม. ยาว 50 เมตร", "ร้าน")):
        r = dict(label="x", q=2, unit="เส้น", price=None, labour=0, buy=dict(kind=kind, words="", **kw), why="", work="", flag="")
        store_price.settle(r, ["6", name, 0, 890, "EACH", "", 1, 890, 890, ""], DAY)
        assert build_boq.source(r["price"], r["why"]) == word, (name, r["why"])
    assert len(set(build_boq.ORDER)) == len(build_boq.ORDER)
    # a sink whose price holds its tap: the tap's own row goes, with the reason
    sink = dict(label="ซิงก์ 1 หลุม", q=1, unit="ชุด", price=None, labour=0, buy=dict(kind="sink", words="ซิงก์ 1 หลุม"), why="", work="", note="", flag="", keys=["ST17 fixture sink"])
    tap = dict(sink, label="ก๊อกซิงก์", buy=dict(kind="sink_tap", words="ก๊อกซิงก์"), keys=["ST17 fixture tap"])
    for name, q, n, left_ in (("EVE ซิงค์1หลุม+ก๊อก", 1, 1, None), ("EVE ซิงค์1หลุม", 1, 2, 1), ("EVE ซิงค์1หลุม ไม่รวมก๊อก", 1, 2, 1), ("EVE ซิงค์1หลุม มีรูก๊อก", 1, 2, 1), ("EVE ซิงค์1หลุม พร้อมสะดือ ไม่รวมก๊อก", 1, 2, 1), ("EVE ซิงค์1หลุม พร้อมที่พักจาน มีรูก๊อก", 1, 2, 1), ("EVE ซิงค์1หลุม พร้อมก๊อก", 2, 2, 1), ("EVE ซิงค์1หลุม พร้อมชุดก๊อก", 1, 1, None)):
        tap["q"] = q
        bk, got = SimpleNamespace(rows=[dict(sink), dict(tap)], excluded={}), {}
        while True:
            left = make_qty.price(bk, {"found": on(got)})[0]
            if not left:
                break
            got.update({k: ["1", name, 0, 900, "ชุด", "", 1, 900, 900, ""] if k.startswith("sink-") else None for s in left for k, _ in s["r"]})
            bk = SimpleNamespace(rows=[dict(sink), dict(tap)], excluded={})
        assert len(bk.rows) == n and len(bk.excluded) == 2 - n and (n == 1 or bk.rows[1]["q"] == left_), (name, [(r["label"], r["q"]) for r in bk.rows])


def marked(text, size=900):
    """A search's answers as store_pick.js 'dump' gives them, a part a line."""
    cut = [text[i:i + size] for i in range(0, len(text), size)]
    out = []
    for i, part in enumerate(cut, 1):
        h = 0
        for ch in part:
            h = (h * 31 + ord(ch)) % 2 ** 32
        out.append(f"{part} #{i}/{len(cut)}:{h:08x}")
    return "\n".join(out) + "\n"


def copied():
    """The answers come through an agent's hands: a part copied wrong, missing or out of order stops the run and says which."""
    k = "switch-abcdef"
    pick = ["60000001", "สวิตช์ทางเดียว " * 8, 60, 45, "EACH", "", 5, 30, 80, ""]
    good = marked(json.dumps({"seen": "2026-12-17", k: pick, "brick-000000": None}, ensure_ascii=False), 60)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "found_1.txt")

        def read(text):
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            return store_price.read_found(path)
        assert read(good) == {k: (pick, DAY), "brick-000000": (None, DAY)} == read(good.replace("\n", "\r\n"))
        assert read(marked("{}")) == {}, "a search that stopped on its first page has no answers, and no error"
        lines = good.splitlines()
        assert len(lines) > 3
        for bad, says in ((good.replace("45", "46", 1), "บรรทัดที่"), ("\n".join(lines[:1] + lines[2:]), "บรรทัดที่ 2"), ("\n".join(lines[:-1]), "ส่วนจากทั้งหมด"),
                          (marked(json.dumps({k: pick})), "ไม่มีวันที่"), (marked(json.dumps({"seen": "2026-12-17", k: pick[:5]})), "ผิดรูป"), (marked(json.dumps({"seen": "2026-12-17", k: pick[:3] + [0] + pick[4:]})), "ผิดรูป")):
            try:
                read(bad)
            except SystemExit as e:
                assert says in str(e), (says, e)
            else:
                raise AssertionError(f"read as if nothing was wrong: {says}")


def console():
    """The whole command on a Windows console (cp874): it ends, and writes every file."""
    with tempfile.TemporaryDirectory() as tmp:
        t = os.path.join(tmp, "takeoff.json")
        with open(t, "w", encoding="utf-8") as fh:
            json.dump(house(), fh, ensure_ascii=False)
        done = subprocess.run([sys.executable, "-B", os.path.join(HERE, "make_qty.py"), t, "--out", os.path.join(tmp, "x_qty.json"), "--search", os.path.join(tmp, "search")],
                              capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp874"})
        assert done.returncode == 0 and os.path.exists(os.path.join(tmp, "search", "home.json")), done.stderr.decode("utf-8", "replace")[-400:]


def money():
    """Rules that decide a baht figure or a quantity, one line each."""
    build = lambda t, **o: make_qty.build(t, o)[0]
    over = lambda t, **o: build(t, overrides=o)
    t, sw = house(), "สวิตช์ทางเดียว"
    # the user's word: their labour, their price (never searched again), a row taken out, a thing the owner buys
    trap = house(piece("DR_P", "ST16", "piece", "P-trap", type="PT", count=2))
    assert find(over(trap, set={"P-trap": {"labour": 50}}), "^P-trap")[4] == 50, "M2 the user's labour, not 30 %"
    assert not any(k.startswith("switch-") for s in make_qty.build(t, {"overrides": {"set": {sw: {"price": 99}}}})[1] for k, _ in s["r"]), "M3 a user's price is not searched"
    o = over(t, drop={sw: "x"})
    assert sw not in rows(o) and o["excluded"]["ST12 point SW"] == "x", "M4 a dropped row is gone, with the reason"
    assert find(over(t, set={sw: {"owner": build_boq.CUSTOMER}}), "^สวิตช์")[6] == build_boq.CUSTOMER, "M5 the owner buys it"
    # the whole total, and 30 % labour on the price the row ends with, the store's and not the form's
    assert build(t)["rates"] == {"overhead": 0.05, "profit": 0.10, "vat": 0.07}, "M1 the rates of SKILL.md step 3"
    k = next(k for s in make_qty.build(trap)[1] for k, _ in s["r"] if k.startswith("p_trap-"))
    r = find(build(trap, found=on({k: ["6", "P-TRAP", 0, 250, "EACH", "", 1, 250, 250, ""]})), "^P-trap")
    assert r[3:5] == [250, 75], ("M8 30 % of the store's price", r)
    # two toilets joined in one mesh, metres apart, beside one hose: asked, never halved
    far = house()
    next(x for x in far["objects"] if x["name"] == "FX_Wc")["dims"] = [6, 0.8, 0.8]
    assert find(build(far), "^ชักโครก")[1] == 2, "M6 two bathrooms are two toilets"
    # usable floor: no wall tile in it; a box is priced by its tiles; tiles the owner buys cost the builder nothing
    wall = piece("TL_2", "ST11", "tile", "กระเบื้องบุผนัง 30 × 60 ซม.", type="P2", area=22.0)
    assert build(house(wall))["floor_area"] == 28, "M7 wall tile is no floor"
    assert find(build(t), "^FL1")[1:4] == [20, "กล่อง", 432], "F4 80 tiles ÷ 4 a box; 4 tiles × 0.36 m² × 300"
    mine = piece("TL_3", "ST11", "tile", "กระเบื้องลายไม้ 20 × 120 ซม. (BY OWNER)", type="FL9", area=5.0)
    assert find(build(house(mine)), "^FL9")[6] == build_boq.CUSTOMER, "F2 BY OWNER on the drawing"
    # a full-brick wall is paid as one; drinking water runs in class 13.5, drains in 8.5; the dearer digging line
    thick = piece("WL_2", "ST06", "masonry", "อิฐมอญ 6.5×14×4 ซม.", type="W2", net_area_one_side=10.0, thickness=0.2, cls="wall")
    assert find(build(house(thick)), "^ค่าแรงก่อผนังอิฐ หนา 20")[4] == 195, "F1 เต็มแผ่น"
    tube = lambda name, size, ty: piece(name, "ST16", "pipe", f"ท่อ PVC {size} นิ้ว", type=ty, length=8.0)
    q = build(house(tube("CW_1", "1/2", "CW1"), tube("DR_1", "2", "WW2")))
    assert "ท่อ PVC ชั้น 13.5 ขนาด 1/2 นิ้ว 53" in find(q, "^ท่อ PVC 1/2")[5] and "ท่อ PVC ชั้น 8.5 ขนาด 2 นิ้ว 179" in find(q, "^ท่อ PVC 2")[5], "F3 pipe class"
    dig = piece("EX_1", "ST01", "excavation", "ขุดดิน", type="EX", volume=20.0, dims=[5, 4, 1.0])
    assert find(build(house(dig)), "^ค่าแรงขุดดิน")[4] == 181, "C6 under 25 m³, though only 1 m deep"


def boxes():
    """A tile's box is priced by the tiles in it, whichever way the model writes the size; SPC by the unit its name gives."""
    for th, kind, price in (("กระเบื้องบุผนัง 30 × 60 ซม.", "P3", 594), ("กระเบื้องบุผนัง 600 × 600 มม.", "P3", 1188), ("กระเบื้องบุผนัง 0.30 × 0.30 ม.", "P3", 297),
                            ("กระเบื้องบุผนัง 10 × 30 ซม.", "P3", 99), ("กระเบื้องบุผนัง 60 × 60 หนา 9 มม.", "P3", 1188)):
        assert find(make_qty.build(house(piece("TL_4", "ST11", "tile", th, type=kind, area=4.0, need=46, box=11)))[0], "^P3")[3] == price, th
    small = make_qty.build(house(piece("TL_4", "ST11", "tile", "กระเบื้องบุผนัง 10 × 30 ซม.", type="P3", area=4.0, need=46, box=11)))[0]
    assert find(small, "^ค่าแรงปูกระเบื้องผนัง P3")[4] == 169, "a 10 × 30 tile is laid at the 12 inch rate, not at 184 for 12 × 24"
    spc = lambda name: store_price.convert({"q": 10, "unit": "ตร.ม."}, ["box", None, 0.2233], name, "EACH", 135)[0]
    assert all(abs(spc(n) - 60.5) < 0.3 for n in ("พื้น SPC 183 x 1220 x 4 มม. (กล่อง 10 แผ่น)", "พื้น SPC 18.3 x 122 ซม. (กล่อง 10 แผ่น)", "พื้น SPC 4 x 6 (กล่อง 10 แผ่น)"))


def shelf():
    """From the store's unit to the row's, the conversions convert() had no figure for."""
    c = lambda how, name, price, q=10, unit="ชิ้น", sold="EACH": store_price.convert({"q": q, "unit": unit}, how, name, sold, price)
    assert c(["kg"], "ตะปูตอกไม้ 2 นิ้ว 18 กก.", 900)[0] == 50, "P2 nails by the kilo, sold by the 18 kg box"
    assert abs(c(["purlin", 0.5, 4.0], "แปสำเร็จรูป 0.55 มม. ยาว 6 เมตร", 330)[0] - 200) < 0.01, "P3 330 × 0.5/0.55 × 4/6"
    assert c(["box", 4, None], "แกรนิตโต้ 60 x 60 ซม.", 500, q=31, unit="กล่อง", sold="Case of 3")[:3] == (500, 42, "กล่อง"), "P6 31 boxes of 4 are 42 boxes of 3"
    assert store_price.out_of_scale(["len", 2.4], 4.8, 100), "P7 a twentieth of the store's piece is a size read wrong"

    def settled(q, unit, kind, pick):
        r = dict(label="x", q=q, unit=unit, price=None, labour=0, buy=dict(kind=kind, words=""), why="", work="", flag="")
        assert store_price.settle(r, pick, DAY)
        return [r["q"], r["unit"], r["price"]]
    tier = ["6", "ลูกบิด ห้องน้ำ", 0, 53, "EACH", "10@50", 1, 53, 53, ""]
    assert [settled(n, "ชุด", "knob", tier)[2] for n in (9, 10)] == [53, 50], "P1 the price of ten is for ten"
    assert settled(96, "ตัว", "wall_plug", ["6", "พุกพลาสติก (แพ็ค 50 ตัว)", 0, 30, "EACH", "", 1, 30, 30, ""]) == [2, "แพ็ก", 30], "P8 96 plugs are two packs, not 96"


def sales_rows():
    """Every row of the sales house: quantity, unit, labour."""
    part = lambda name, cls, **kw: dict({"name": name, "cls": cls, "dims": [0.4, 0.4, 0.4], "spec": {}}, **kw)
    door = lambda name: {"names": [name], "kind": "door", "exterior": False, "w": 0.8, "h": 2.0}
    q = make_qty.build({"source": {"kind": "sales"}, "openings": [door("D1"), door("D2")], "objects": [
        part("W_Front", "wall", net_area_one_side=30.0, ext_frac=1.0, thickness=0.1), part("Floor_Living", "finish", area={"up": 40}, dims=[8, 5, 0.01])]})[0]
    assert find(q, "^ปูนฉาบ")[1] == 31, "S1 both faces: 30 × 2 × 23 ÷ 50 × 1.10"
    assert find(q, "^ประตูบานเปิด")[1:3] == [2, "ชุด"], "S3 two doors of one size are two"


def labour_lines():
    """Every labour line a rule names is in the list once: make_qty stops on a list that changed, so try them all."""
    import qty_book
    import qty_finish
    bk = qty_book.Book(qty_book.Rates())
    for pat, unit, kind, form, how in qty_finish.COUNTED:
        assert "work" in qty_finish.labour_of(bk, how), pat
        assert form is None or bk.rates.form(form), pat
        assert store_rules.rule(dict(kind=kind, words="", unit=unit)) is None or isinstance(store_rules.rule(dict(kind=kind, words="", unit=unit))["t"], list), kind


def run():
    n = quantities()
    sales()
    convert()
    rules()
    prices()
    two_stores()
    copied()
    money()
    boxes()
    shelf()
    sales_rows()
    console()
    labour_lines()
    print(f"selftest ok: {n} rows from the small house")
    return 0
