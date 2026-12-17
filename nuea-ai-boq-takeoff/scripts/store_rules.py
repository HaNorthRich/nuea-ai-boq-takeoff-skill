"""What to search a store for, and which product on the page prices a row: the price ladder as data. store_price.py turns
a rule into the search the browser runs (store_pick.js) and the pick into the row's price. One rule per kind of product;
the same page always gives the same pick.

A rule: t search terms, tried in order until one finds a product · m every pattern the product's name must hold · n a
pattern it must not · s [pattern, words]: wanted, and said in the note when no product's name shows it · b the brand the
row names (another brand → ราคาเทียบเท่า) · g the same, wanted only among products of the right size · e the very model the
row names, taken when the store has it · c [pattern, word, before the size]: the colour of a finish you see, as the row
names it, else as the model draws it: a name that says another colour gives way, a name that says none stays · near
[pattern, "num"|"area"|"sum"|"litre", wanted, "up"|"abs", tolerance]: the nearest size, or every size within the
tolerance (0.1 = 10 %) when there is one · u how the store's unit becomes the row's (store_price.convert). Names are
compared in lower case, × as x, without thousand commas."""
import math
import re

D = r"(\d+(?:\.\d+)?)"
FR = r"((?:\d+\s+)?\d+/\d+|\d+(?:\.\d+)?)"   # 1/4, 1 1/2, 9.46
WH = D + r"\s*x\s*" + D + r"\s*(?:x\s*[\d.]+\s*)?ซม"       # 120 x 110 ซม.
SIDES = D + r"\s*x\s*(?:\d{3}(?:\.\d+)?\s*x\s*)?" + D   # 5 x 10 and 5 x 300 x 10: the length is no side
IN = {"20": "1/2", "25": "3/4", "32": "1"}


def num(x):
    return f"{x:g}"


def inch(s):
    """A pipe size in inches that does not match inside another (1 in 1 1/2, 1/2 in 1 1/2)."""
    return rf"(?<![\d/.])(?<!\d )(?<!\d-){re.escape(s)}(?!\s*[/\d]|\s+\d/\d)\s*(?:นิ้ว|\")"


def brand(words, *names):
    return next((n for n in names if re.search(n, words, re.I)), None)


def said(words, pattern, default):
    """What the row's words give for a pattern's first group, else the size most houses use."""
    m = re.search(pattern, words or "", re.I)
    return m.group(1) if m else default


def two(words):
    """The two sides in cm the row's words give (70 × 200 ซม., 0.70 × 2.00 ม., 600 × 900 มม.), or None."""
    m = re.search(D + r"\s*×\s*" + D + r"(?:\s*×\s*[\d.]+)?\s*(มม|ม\.)?", words or "")
    k = {"มม": 0.1, "ม.": 100}.get(m.group(3), 1) if m else 1
    return (round(float(m.group(1)) * k, 1), round(float(m.group(2)) * k, 1)) if m else None


def R(t, m=(), n=None, **kw):
    return dict(t=[t] if isinstance(t, str) else list(t), m=list(m), n=n, **kw)


def bar(r):
    if r["deformed"]:
        return R("เหล็กข้ออ้อย", ["ข้ออ้อย", rf"(?<!\d){r['d']}\s*มม", r"10\s*เมตร"], "sd-?50")
    return R("เหล็กเส้นกลม", ["เส้นกลม", rf"(?<!\d){r['d']}\s*มม", r"10\s*เมตร"])


def section(r):
    word, size = r["word"], r["size"]
    if word == "เหล็กตัวซี":
        t = size[-1]
        return R("เหล็กตัวซี", ["ตัวซี", rf"{num(size[0])}\s*x\s*{num(size[1])}"], near=[D + r"\s*มม", "num", t, "up"], u=["steel", word, r["kg"]])
    if word == "เหล็กฉาก":
        return R("เหล็กฉาก", ["^เหล็กฉาก", r"มอก", r"x.*นิ้ว"], "เจาะ|แพ็ก|แพ็ค", near=[r"เหล็กฉาก\s*" + D + r"\s*มม", "num", size[-1], "up"], u=["steel", word, r["kg"]])
    flat = size[0] == size[1]
    return R(["แป๊บโปร่ง", "เหล็กกล่อง"] if flat else ["แป๊บแบน", "เหล็กกล่อง"], ["แป๊บ|กล่อง", r"นิ้ว|มม"], "สแตนเลส|อลูมิเนียม|อะลูมิเนียม|ข้อต่อ",
             near=[D + r"\s*มม", "num", size[-1], "up"], u=["steel", word, r["kg"]])


def tile(r):
    cm = [num(x / 10) for x in r.get("size") or [600, 600]]
    size = rf"{cm[0]}\s*x\s*{cm[1]}(?!\d)" if len(cm) == 2 else r"60\s*x\s*60"
    soft = ["กันลื่น|r11|r10", "กันลื่น R11"] if r.get("grip") else None
    if r["kind"] == "spc":
        return R("พื้น SPC", ["spc"], "บัว|ตัวจบ|คิ้ว|โฟม", u=["box", r.get("box"), 0.2233])
    if r["kind"] == "wall_tile":
        return R("แกรนิตโต้" if cm == ["60", "60"] else f"กระเบื้องผนัง {cm[0]}x{cm[1]}", ["กระเบื้องผนัง|บุผนัง|แกรนิตโต้", size], "โมเสก|คิ้ว", u=["box", r.get("box"), None])
    if r.get("grip") and cm[:1] == ["30"]:
        return R(["กระเบื้องพื้นกันลื่น", "กระเบื้องพื้น 30x30"], ["กระเบื้อง", size], "ผนัง|โมเสก|ยาง", s=soft, u=["box", r.get("box"), None])
    return R(["แกรนิตโต้", f"กระเบื้องพื้น {'x'.join(cm)}"], ["แกรนิตโต้" if r.get("gran") else "กระเบื้อง", size], "ผนัง|โมเสก|ยาง", s=soft, u=["box", r.get("box"), None])


def pail(term, must, r, no=None):
    words = r.get("words", "")
    b = brand(words, "jotun", "toa", "beger", "nippon", "dulux")
    series = re.search(r"jotaplast|easy ceiling|cover plus|jotashield|majestic|shield", words, re.I)
    return R([f"{term} {b.upper()}", term] if b else term, must, no, b=b, s=[series.group(0).lower(), series.group(0)] if series else None,
             near=[FR + r"\s*(?:ลิตร|แกลลอน|แกลอน|gl|l\b)", "litre", r.get("litres") or 9.46, "abs"], u=["litre", r.get("litres") or 9.46])


def window(r):
    w = r.get("words", "")
    door = r["kind"] == "alu_door"
    open_ = "กระทุ้ง" if "กระทุ้ง" in w else "เกล็ด" if "เกล็ด" in w else "ติดตาย|ช่องแสง" if "ติดตาย" in w else "เลื่อน"
    noun = "ประตู" if door else "หน้าต่าง"
    black = "ดำ" in w
    return R([f"{noun}บาน{open_.split('|')[0]}" + (" สีดำ" if black else ""), f"{noun}อะลูมิเนียม"], [f"^{noun}", open_, "อะ?ลูมิเนียม"], "วงกบ(?!.*บาน)|อะไหล่|ลูกล้อ|มือจับ|จีบ|รางแขวน|เหล็กดัด",
             near=[WH, "area", round(r["m2"] * 1e4), "abs", 0.1], u=["m2", r["m2"]])


def wood_door(r):
    w = r.get("words", "")
    mat = "wpc" if "WPC" in w else "upvc" if re.search("uPVC", w, re.I) else "pvc" if "PVC" in w else ""
    size = re.search(r"(\d{2,3})\s*×\s*(\d{3})", w)
    must = [rf"^ประตู|บานประตู", mat] if mat else ["^ประตู"]
    return R(f"ประตู {'uPVC' if mat == 'upvc' else mat.upper()}".strip(), [x for x in must if x] + ([rf"{size.group(1)}\s*x\s*{size.group(2)}"] if size else []), "วงกบ|ชุดประตู|รั้ว|ม้วน",
             s=["เกล็ด", "บานเกล็ด"] if "เกล็ด" in w else None)


def frame_size(w):
    m = re.search(r"(\d{2,3})\s*×\s*(\d{3})", w)
    return (int(m.group(1)), int(m.group(2))) if m else None


def frame(r):
    w = r.get("words", "")
    if re.search("(?<!สี)(?<!ลาย)ไม้(?!เทียม)", w):
        return R(["วงกบไม้", "วงกบประตู"], ["^(?:ชุด)?วงกบ", "ไม้"], "หน้าต่าง|wpc|pvc|ลายไม้|สีไม้|ไม้เทียม", near=[WH, "area", frame_size(w)[0] * frame_size(w)[1], "abs"] if frame_size(w) else None, s=["(?<!พื้น)ไม้สัก", "ไม้สัก"] if "สัก" in w else None, u=["frame", *(frame_size(w) or (80, 200))])
    mat = "wpc" if "WPC" in w else "upvc" if re.search("uPVC", w, re.I) else "pvc"
    size = frame_size(w)
    return R([f"วงกบ {'uPVC' if mat == 'upvc' else mat.upper()}", "วงกบประตู"], ["^(?:ชุด)?วงกบ", mat], "หน้าต่าง",
             near=[WH, "area", size[0] * size[1], "abs"] if size else None, u=["frame", *(size or (80, 200))])


def fitting(r):
    w, wet = r.get("words", ""), r.get("wet")
    sizes = re.findall(r"\d+/\d+|\d+(?!°|/|\d)", re.sub(r"\d+°", "", w))
    sizes = [s for s in sizes if s not in ("45", "90")]
    thin = "" if wet else "บาง|8.5|ระบาย"
    if "ลด" in w:
        return R("สามทางลด", ["สามทางลด|ลด", re.escape(sizes[0]) + r".*" + re.escape(sizes[-1])] if len(sizes) > 1 else ["สามทางลด"], "บาง" if wet else None)
    size = [inch(sizes[0])] if sizes else []
    if "Y" in w or "วาย" in w:
        return R("สามทางวาย", ["วาย|y"] + size, "ลด")
    if "สามทาง" in w:
        return R("สามทางหนา" if wet else "สามทางบาง", ["สามทาง"] + size, "ลด|วาย|เกลียว|ทองเหลือง" + ("|บาง" if wet else ""), s=[thin, "แบบบาง"] if thin else None)
    if "45" in w:
        return R("ข้องอบาง 45", ["งอ", "45"] + size, "เกลียว")
    return R("ข้องอ 90 หนา" if wet else "ข้องอ 90 บาง", ["งอ", "90"] + size, "เกลียว|ทองเหลือง|ลด" + ("|บาง" if wet else ""), s=[thin, "แบบบาง"] if thin else None)


def lumber(r):
    size = sorted(r.get("size") or [100, 25], reverse=True)
    if r["kind"] == "fc_batten":
        if size[-2:][0] >= 95:   # 10 cm slats; the narrow ones are sold by one name
            return R("ไม้ระแนง", ["ระแนง", r"10(?:\.\d)?\s*x\s*(?:300|400)|4\s*นิ้ว"], "wpc|อลูมิเนียม|อะลูมิเนียม|บังตา|สำเร็จ|ตัวต่อ|คลิป", u=["len", r["stock"]])
        return R("ไม้ระแนง", ["ระแนง", r"7\.5\s*x\s*300"], "wpc|อลูมิเนียม|อะลูมิเนียม", u=["len", r["stock"]])
    if r["kind"] == "alu_tube":
        return R(["กล่องอะลูมิเนียม PREMIER", "กล่องอลูมิเนียม"], ["กล่อง", "อลูมิเนียม|อะลูมิเนียม"], near=[D + r"\s*x\s*" + D, "sum", size[0] + size[1], "abs"], u=["girth", (size[0] + size[1]) / 10, r["stock"]])
    if r["kind"] == "wpc_deck":
        return R("ไม้พื้น WPC", ["พื้น", "wpc"], "คลิป|ตง|แผ่นยาง|กระเบื้อง", u=["deck", size[0] * r["stock"] / 1000])
    return R("ระแนง WPC", ["wpc", "ระแนง|ตง|ไม้"], "คลิป|พื้น", near=[SIDES, "sum", (size[0] + size[-1]) / 10, "abs"], u=["girth", (size[0] + size[-1]) / 10, r["stock"]])


def thick(r):
    """mm a board's name says, 0 when it says none."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*มม", r.get("words", "")) or re.search(r"×\s*(0\.\d+)\s*ซม", r.get("words", ""))
    return float(m.group(1)) * (10 if "ซม" in m.group(0) else 1) if m else 0


def mesh(r):
    grid = num(r["grid"] * 100)   # no wire or grid in the model's words: no rule, the row asks
    return R("ไวร์เมช", ["ไวร์เมช", rf"(?<![\d.]){num(r['wire'])}(?:\.0)?\s*มม", rf"{grid}\s*x\s*{grid}", r"(?<![\d.])2\s*x\s*50"], "ไฟเบอร์")


def depth(r, default):
    """mm an insulation's words give, also in inches (75 มม., 3 นิ้ว)."""
    return thick(r) or float(said(r.get("words"), r"(\d+(?:\.\d+)?)\s*(?:นิ้ว|\")", 0)) * 25 or default


def hinge(r):
    w = r.get("words")
    pair, one = two(w), said(w, r"(\d+(?:\.\d+)?)\s*(?:นิ้ว|\")", None)
    size = r"{0}\s*x\s*{1}|{0}\s*นิ้ว".format(*(num(x) for x in pair or (4, 3)))
    if one and not pair:   # 3": a hinge 3 high, not the 3 of 4 x 3
        size = rf"(?<![\d.]){one}\s*x\s*[\d./]+|(?<![\d.])(?<!x ){one}\s*นิ้ว"
    return R("บานพับ", ["บานพับ", "สแตนเลส|สเตนเลส", size], "ถ้วย|ตู้|แหนบ", u=["hinge", 2])


def bolt_size(r):
    """(M12, its size in inches)"""
    m = said(r.get("words"), r"M\s*(\d{1,2})(?!\d)", "12")
    return m, {"8": "5/16", "10": "3/8", "12": "1/2", "16": "5/8", "20": "3/4"}[m]


def j_bolt(r):
    m, inch_ = bolt_size(r)
    return R("เจโบลท์", ["เจโบลท์|j-?bolt", rf"(?<![\d/]){inch_}\s*นิ้ว|m{m}(?!\d)"], s=[f"m{m}(?!\\d)", f"M{m} (ใช้ {inch_} นิ้ว)"], u=["pack"])


def chem_bolt(r):
    m, inch_ = bolt_size(r)
    return R(["พุกเคมี", "สตัดเกลียวพุกเคมี"], ["เคมี", rf"m\s*{m}(?!\d)|(?<![\d/]){inch_}"], u=["pack"])


def brick(r):
    n = "สำหรับตกแต่ง|โชว์"
    if not r.get("holes"):
        return R("อิฐมอญ", ["อิฐมอญ"], n, u=["pack_each"])
    long = round(max(r.get("mm") or [0]) / 10, 1)   # a brick of another length lays another number to the metre: never priced for this one
    return R("อิฐมอญ", ["อิฐ(?:มอญ|แดง)", r"\d\s*รู"] + ([rf"(?<![\d.]){num(long)}(?:\.0)?\s*x\s*[\d.]+\s*x\s*[\d.]+\s*ซม"] if long else []), n, u=["pack_each"])


def board(r):
    """Fibre-cement boards: from 6 mm up by thickness, the thin ones of a ceiling by their face, vented or plain."""
    mm_, w = thick(r), r.get("words", "")
    if mm_ >= 6:
        return R(["สมาร์ทบอร์ด", "แผ่นผนังไฟเบอร์ซีเมนต์"], ["บอร์ด|แผ่นผนัง|ไฟเบอร์ซีเมนต์", r"120\s*x\s*240"], "ยิปซัม|สกรู|ประตู|ลาย|เซาะ|เว้นร่อง|spc|\\bpu\\b", near=[r"240\s*x\s*" + D, "num", mm_ / 10, "abs"], u=["m2", r["area"]])
    vent = re.search("ระบาย|ร่อง", w)
    return R(["ฝ้าระบายอากาศ", "สมาร์ทบอร์ด", "ไฟเบอร์ซีเมนต์บอร์ด"] if vent else ["สมาร์ทบอร์ด", "ไฟเบอร์ซีเมนต์บอร์ด"],
             ["ฝ้า|บอร์ด", "ระบาย"] if vent else ["ฝ้า|บอร์ด"], "ยิปซัม|โครง|สกรู|ประตู|\\bpu\\b|spc" + ("" if vent else "|ระบาย|ร่อง|ลาย|เซาะ"),
             s=[rf"0?\.{num(mm_)}\s*ซม|(?<![\d.]){num(mm_)}(?:\.0)?\s*มม", f"หนา {num(mm_)} มม."] if mm_ else None, near=[WH, "area", round(r["area"] * 1e4), "abs"], u=["m2", r["area"]])


def tape(r):
    if "ไฟเบอร์" in r.get("words", ""):
        return R(["เทปตาข่าย", "เทปยิปซัม"], ["เทป", "ตาข่าย|ใยแก้ว|ไฟเบอร์"], "บิทูเมน|กาวสองหน้า|กันซึม", u=["len", 75])
    return R("เทปยิปซัม", ["เทป", "ยิปซัม|ฉาบ|รอยต่อ"], "บิทูเมน|กาวสองหน้า|ตาข่าย", s=["กระดาษ", "เทปกระดาษ"], u=["len", 75])


def compound(r):
    if "ไฟเบอร์" in r.get("words", ""):
        return R(["ฉาบรอยต่อ สมาร์ทบอร์ด", "ปูนฉาบรอยต่อ"], ["ฉาบรอยต่อ|รอยต่อ"], "เทป", s=["ไฟเบอร์|สมาร์ท|บอร์ด", "สำหรับไฟเบอร์ซีเมนต์"])
    return R("ปูนฉาบรอยต่อ", ["ฉาบรอยต่อ|รอยต่อ"], "เทป")


def skirting(r):
    mat = said(r.get("words"), "(PVC|WPC)", "").upper()
    return R(["บัวพื้น PVC", "บัวพื้น"] if mat == "PVC" else "บัวพื้น", ["บัว"], "คลิป|เข้ามุม|กาว|ตัวต่อ", s={"PVC": ["pvc|พีวีซี|โพลีสไตรีน", "PVC"], "WPC": ["wpc", "WPC"]}.get(mat), u=["len", r.get("stock") or 2.4])


def box(r):
    w = r.get("words", "")
    size = r"2\s*x\s*4|4\s*x\s*2" if re.search("ฝัง|2\\s*×\\s*4", w) else r"4\s*x\s*4" if re.search(r"4\s*×\s*4", w) else r"4\s*x\s*4|2\s*x\s*4"
    if "กัน" in w.split("/")[0]:
        return R("กล่องพักสาย กันน้ำ", ["กล่องพักสา", size], "ฝาปิด", s=["กัน(?:น้ำ|ฝน|ละออง)", "กันน้ำ"], u=["pack"])
    return R("บล็อกฝัง" if "ฝัง" in w else "กล่องพักสาย", ["บล็อก|กล่อง", size], "กันน้ำ|ฝาปิด", u=["pack"])


def pipe_part(r, default):
    """The size in inches a valve or a clean-out names, as a pattern."""
    return inch(said(r.get("words"), r"(\d+\s\d+/\d+|\d+/\d+|\d+)\s*(?:นิ้ว|\")", default))

def power(r):
    w = re.search(r"(\d{2,5})\s*(?:W|วัตต์|BTU)", r.get("words", "").replace(",", ""))
    return int(w.group(1)) if w else None


def volume(r, default):
    m = re.search(r"([\d,]{3,6})\s*ลิตร", r.get("words", ""))
    return int(m.group(1).replace(",", "")) if m else default


STORE = {
    "nail": lambda r: R("ตะปูตอกไม้", ["ตะปูตอกไม้", r"18\s*กก"], u=["kg"]),
    "bar": bar,
    "tie_wire": lambda r: R("ลวดผูกเหล็ก", ["ลวดผูก"], "สี|pvc", u=["kg"]),
    "plate": lambda r: R("เหล็กฉาก", ["^เหล็กฉาก", "มอก", r"x.*นิ้ว"], "เจาะ|แพ็ก|แพ็ค", near=[r"เหล็กฉาก\s*" + D + r"\s*มม", "num", r["mm"], "up"], u=["steel", "เพลท", r["kg"]]),
    "j_bolt": j_bolt, "chem_bolt": chem_bolt, "mesh": mesh, "brick": brick, "box": box,
    "epoxy": lambda r: R(["อีพ็อกซี่เสียบเหล็ก", "กาวอีพ็อกซี่เสียบเหล็ก"], ["เสียบเหล็ก", r"300\s*มล|3\d\d\s*มล"]),
    "section": section,
    "rust_primer": lambda r: R("สีรองพื้นกันสนิม", ["กันสนิม", r"(?<!\d)1\s*(?:แกลลอน|แกลอน|gl)"], u=["gallon"]),
    "roof_tile": lambda r: R(["กระเบื้องคอนกรีต", "กระเบื้องหลังคาคอนกรีต"], ["หลังคาคอนกรีต|กระเบื้องคอนกรีต", r"33\s*x\s*42"], "แผ่นเรียบ|สี[^ ]*แต่ง|สกรู", b="scg|ซีแพค"),
    "purlin": lambda r: R("แปสำเร็จรูป", ["^แป"], near=[D + r"\s*(?:มม|x\s*\d)", "num", r.get("mm") or 0.55, "abs"], b="profast", s=["อลูซิงค์|อะลูซิงค์", "อะลูซิงค์"], u=["purlin", r.get("mm") or 0.55, r["stock"]]),
    "cap": lambda r: R({"หางมน": "ครอบหางมน", "สามทาง": "ครอบสามทาง", "สองทาง": "ครอบสองทาง"}.get(r["shape"], "ครอบสันโค้ง"),
                       ["ครอบ", {"หางมน": "หางมน", "สามทาง": "3 ทาง|สามทาง", "สองทาง": "2 ทาง|สองทาง"}.get(r["shape"], "สันโค้ง")],
                       "ลอนคู่|ไตรลอน|จตุลอน|ลอนเล็ก|ลูกฟูก|cmr|elitar|เซรามิก|diamond|ปิดปลาย" + ("|ทาง|หัว|หางมน" if r["shape"] == "สัน" else ""), b="scg|ซีแพค"),
    "cap_screw": lambda r: R("SCG หลังคา", ["ตะปูเกลียวยึดกระเบื้อง|สกรูยึดกระเบื้อง", "ปลายสว่าน"], u=["pack"]),
    "fascia": lambda r: R("ไม้เชิงชาย", ["เชิงชาย", r"หน้า\s*6|6\s*นิ้ว|15\s*x" if r.get("inch") == 6 else r"หน้า\s*8|8\s*นิ้ว|20\s*x"], "ทับเชิงชาย", b="scg|เอสซีจี", u=["len", r.get("stock") or 4.0]),
    "bird_stop": lambda r: R("ไม้ปิดกันนก", ["กันนก", "ไม้"], b="scg|เอสซีจี", u=["len", r.get("stock") or 3.0]),
    "wing_screw": lambda r: R("สกรูปลายสว่านมีปีก", ["มีปีก"], near=[r"sd-w-\d(\d\d)|x\s*" + D + r"\s*มม", "num", r["mm"] or 45, "abs"], u=["pack"]),
    "screw": lambda r: R("สกรูเกลียวปล่อย", ["เกลียวปล่อย", r"เบอร์\s*8\s*x|#\s*8\s*x"], near=[r"x\s*((?:\d+\s+)?\d+/\d+|\d+(?:\.\d+)?)\s*นิ้ว", "frac", (r.get("mm") or 38) / 25.4, "abs", 0.1], u=["pack"]),
    "aac": lambda r: R("อิฐมวลเบา", ["มวลเบา", r"20\s*x\s*60"], "ปูน"),
    "mortar": lambda r: R("ปูนก่อ", ["ปูนก่อ", r"50\s*กก"], "มวลเบา|บล็อก|อัดแรง"),
    "aac_mortar": lambda r: R("ปูนก่อมวลเบา", ["ปูนก่อ", "มวลเบา", r"50\s*กก"]),
    "ladder": lambda r: R("เสาเอ็น", ["เสาเอ็น", r"4\s*มม", rf"{num(r['roll'])}\s*เมตร"]),
    "plaster": lambda r: R("ปูนฉาบ", ["ปูนฉาบทั่วไป", r"50\s*กก"]),
    "bead": lambda r: R("เซี้ยม", ["^เซี้ยม", r"1(?:\.0)?\s*x\s*200"], "โค้ง|ปูน"),
    "floor_tile": tile, "wall_tile": tile, "spc": tile,
    "tile_glue": lambda r: R("ปูนกาวซีเมนต์", ["กาวซีเมนต์|ปูนกาว", r"(?:20|25)\s*กก"], "ยาแนว|มวลเบา", b="จระเข้ฟ้า") if "จระเข้ฟ้า" in r.get("words", "") else R("ปูนกาวซีเมนต์", ["กาวซีเมนต์|ปูนกาว", r"(?:20|25)\s*กก"], "ยาแนว|มวลเบา|สระ|หิน|สโตน|ทอง|เงิน|แดง|ขาว|เอ็กซ์|เฟล็กซ์|อีพ็?อ?กซี่|ชุด"),   # the grades for pools, stone and façades cost two to ten times the plain one
    "grout": lambda r: R("ยาแนว", ["ยาแนว", r"(?<!\d)1\s*กก"], "น้ำยา|ซิลิโคน|โพลิเมอร์|ครอบ"),
    "waterproof": lambda r: R(["กันซึม จระเข้", "กันซึม"], ["กันซึม|ชิลด์", r"20\s*กก|ชุด"], "เทป|ดาดฟ้า|ตาข่าย", b="จระเข้"),
    "fibre_mesh": lambda r: R("ตาข่ายไฟเบอร์", ["ไฟเบอร์", r"20\s*ซม|0?\.2\s*x|20\s*x"], u=["len", 10]),
    "nosing": lambda r: R("จมูกบันได", ["จมูกบันได"], "ไม้|กระเบื้อง|ยางกันลื่นเปล่า", s=["อะ?ลูมิเนียม", "อะลูมิเนียม"] if "ลูมิเนียม" in r.get("words", "") else None, u=["len", r.get("stock") or 6.0]),
    "t_trim": lambda r: R(["ตัวจบพื้น SPC", "ตัวจบ"], ["ตัวจบ|ตัวที|ตัว t|คิ้ว"]),
    "gypsum": lambda r: R("แผ่นยิปซัม", ["ยิปซัม|ยิบซั่ม", rf"(?<![\d.]){num(thick(r) or 9)}(?:\.0)?\s*มม", r"120\s*x\s*240|1\.2"], "ชื้น|กันน้ำ|ฟอยล์|อะลูมิเนียม|ความร้อน"),
    "gypsum_mr": lambda r: R(["แผ่นยิปซัม ทนชื้น", "แผ่นยิปซัม"], ["ยิปซัม|ยิบซั่ม", "ชื้น", rf"(?<![\d.]){num(thick(r) or 9)}(?:\.0)?\s*มม"]),
    "cline": lambda r: R("โครงคร่าว", ["โครงคร่าว|ซีลาย|c-?line", r"ซีลาย|c-?line|โครงล่าง|4\s*(?:เมตร|ม\.)|400"], "ผนัง|u-|ตัวยู|ฉาก|ชุด|สกรู|ลวด", u=["len", r.get("stock") or 4.0]),
    "wall_angle": lambda r: R("ฉากริมฝ้า", ["^ฉากริม|^ฉากสังกะสี"], "ทีบาร์", near=[D + r"\s*(?:ฟุต|เมตร|ม\.)", "num", (r.get("stock") or 4.0) / 0.3048, "abs"], u=["len", r.get("stock") or 4.0]),
    "hanger": lambda r: R(["ลวดโยงโครงคร่าว", "โครงคร่าว"], ["ลวด"], near=[D + r"\s*มม", "num", thick(r) or 4, "up"], u=["len", 1] if r.get("unit") == "ม." else ["pack"]),
    "joint_tape": tape, "joint_compound": compound, "fc_board": board, "skirting": skirting,
    "pu_sealant": lambda r: R(["โพลียูรีเทน", "พียู ยาแนว"], ["โพลียูรีเทน|โพลี-?ยู", r"[36]\d\d\s*มล"], "โฟม|เงา|ด้าน|กันซึม", u=["litre", 0.3]),
    "silicone": lambda r: R("ซิลิโคน", ["ซิลิโคน", r"(?:2\d\d|3\d\d)\s*มล"], "ปืน"),
    "wool": lambda r: R("ฉนวนกันความร้อน", ["ฉนวน", rf"(?<![\d.]){num(depth(r, 75))}\s*(?:มม|mm)|(?<![\d.]){num(round(depth(r, 75) / 25, 1))}\s*นิ้ว", r"\d\s*x\s*\d"], "ท่อ|โฟม", u=["roll_m2"]),
    "hatch": lambda r: R("ช่องเซอร์วิส", ["เซอร์วิส", r"{}\s*x\s*{}".format(*(num(x) for x in two(r.get("words")) or (60, 60)))]),
    "dry_screw": lambda r: R("สกรูดำ", ["สกรู", "ดำ|ยิปซัม|ยิบซั่ม"], near=[r"x\s*" + D + r"(?:\s*นิ้ว)?", "num", 1, "abs"], u=["pack"]),
    "cline_clip": lambda r: R("ตัวล็อคโครงคร่าว", ["ล็อ?คกิ้งคีย์|^(?:ตัวล็อ?[คก]|คลิป).*(?:โครง|ฝ้า|c-?line)"], "กุญแจ|ประตู", u=["pack_each"]),
    "spring": lambda r: R("สปริงปรับระดับ", ["^สปริง(?!เก)", "ฝ้า|โครง|ปรับระดับ"], "ประตู|ที่นอน|เกลอร์|เกอร์|น้ำ", u=["pack"]),
    "hanger_head": lambda r: R("ฉาก 2 รู", [r"^ฉาก\s*2\s*รู"], "สเตนเลส|สแตนเลส", u=["pack_each"]),
    "primer": lambda r: pail("สีรองพื้นปูนใหม่", ["รองพื้น"], r, "กันสนิม|ไม้|อีพ็?อ?กซี่"),
    "paint_ceil": lambda r: pail("สีทาฝ้า", ["ฝ้า|ceiling"], r, "ยิปซัมบอร์ด"),
    "paint_in": lambda r: pail("สีน้ำภายใน", ["ภายใน|essence|majestic"], r, "รองพื้น|ฝ้า|ceiling"),
    "paint_out": lambda r: pail("สีน้ำภายนอก", ["ภายนอก|shield"], r, "รองพื้น|หลังคา"),
    "oil_paint": lambda r: R("สีน้ำมัน", ["สีน้ำมัน", "ดำ", r"1/4\s*(?:แกลลอน|แกลอน)"], u=["sets", max(1, round(r["m2"] * 3 / 9 + 0.49))]),
    "floor_paint": lambda r: R("สีทาพื้น", ["พื้น", r"(?<!\d)1\s*(?:แกลลอน|แกลอน)|3\.\d+\s*ลิตร"], "รองพื้น|ไฟเบอร์ซีเมนต์|ไม้", u=["gallon"]),
    "clear_coat": lambda r: R("น้ำยาเคลือบใส", ["เคลือบ", r"(?<!\d)1\s*(?:แกลลอน|แกลอน)|3\.\d+\s*ลิตร"], u=["gallon"]),
    "alu_window": window, "alu_door": window, "door": wood_door, "door_frame": frame,
    "lever": lambda r: R("มือจับก้านโยก", ["ก้านโยก"] + (["กุญแจ|ประตูใหญ่|ห้องทั่วไป"] if r.get("key") else []), "บิวท์อิน|หน้าต่าง|ก๊อก|ดิจิตอล"),
    "knob": lambda r: R("ลูกบิด", ["ลูกบิด", "ห้องน้ำ"], "ดิจิตอล"),
    "hinge": hinge,
    "door_stop": lambda r: R("กันชนประตู", ["กันชน", "สแตนเลส|สเตนเลส"], "ยาง(?!.*สแตนเลส)", u=["pack"]),
    "wc": lambda r: R("สุขภัณฑ์ 2 ชิ้น", ["^(?:ชุด)?(?:สุขภัณฑ์|โถสุขภัณฑ์|ชักโครก)", "ชิ้นเดียว|1 ชิ้น" if "1 ชิ้น" in r.get("words", "") else "2 ชิ้น|สองชิ้น"], "ฝารอง|อะไหล่|อุปกรณ์|สายฉีด|ปุ่ม|แปรง|เด็ก"),
    "basin": lambda r: R("อ่างล้างหน้าวางบนเคาน์เตอร์", ["อ่างล้างหน้า", "วางบน|บนเคาน์เตอร์"], "ก๊อก|ขาตั้ง|สะดือ|ชุด"),
    "basin_tap": lambda r: R("ก๊อกอ่างล้างหน้า", ["ก๊อก", "อ่างล้างหน้า|อ่างหน้า"], "ผสม|สะดือ|กำแพง", s=["สูง", "ทรงสูง"]),
    "mirror": lambda r: R("กระจกเงา", ["กระจก"], "ไฟ|led|ตู้|ขยาย|รถ|โต๊ะ", near=[WH, "area", round(math.prod(two(r.get("words")) or (50, 70))), "abs"]),
    "bidet": lambda r: R("สายฉีดชำระ", ["ฉีดชำระ|สายชำระ"], "ขอ|หัวฉีดเปล่า|วาล์ว"),
    "stop_valve": lambda r: R("สต๊อปวาล์ว", ["สต๊อปวาล์ว|สต็อปวาล์ว|วาล์วเปิดปิด"], "3 ทาง|สามทาง|ฝักบัว"),
    "shower_valve": lambda r: R("วาล์วฝักบัว", ["วาล์ว", "ฝักบัว"], "ผสม|อุ่น"),
    "shower": lambda r: R("ฝักบัวสายอ่อน", ["ฝักบัว", "ชุด|สายอ่อน"], "หัวฝักบัวเปล่า|วาล์ว|rain|เรน"),
    "heater": lambda r: R("เครื่องทำน้ำอุ่น", ["เครื่องทำน้ำอุ่น", rf"{power(r) or 3500}"], "น้ำร้อน|ฝักบัวเรน"),
    "floor_drain": lambda r: R("ตะแกรงกันกลิ่น", ["ตะแกรง", "กลิ่น"], "ครัว"),
    "floor_tap": lambda r: R("ก๊อกล้างพื้น", ["ก๊อก", "ล้างพื้น|ติดผนัง|บอล"], "ซิงค์|อ่าง"),
    "garden_tap": lambda r: R("ก๊อกสนาม", ["ก๊อก", "สนาม"]),
    "sink": lambda r: R("ซิงค์ล้างจาน 1 หลุม", ["^(?:อ่างล้างจาน|ซิงค์|ซิ้งค์)", "ฝัง", r"1\s*หลุม", "สเตนเลส|สแตนเลส"], "ก๊อก|ขาตั้ง|ตู้|ใต้เคาน์เตอร์|2 ที่พัก", near=[D + r"\s*ซม", "num", next((int(x) for x in re.findall(r"(\d{2,3})\s*×\s*\d{2}", r.get("words", ""))), 80), "abs", 0.1]),
    "sink_tap": lambda r: R("ก๊อกซิงค์", ["ก๊อก", "ซิงค์|ซิ้งค์|ซิงก์"], "ผสม|ตัวกรอง"),
    "soap": lambda r: R("ที่วางสบู่", ["สบู่"], "กด|เหลว|ก้อน"),
    "towel": lambda r: R("ราวแขวนผ้า", ["ราวแขวนผ้า"], "ตากผ้า|ล้อ|สองชั้น|2 ชั้น", near=[D + r"\s*ซม", "num", int(said(r.get("words"), r"(\d{2,3})\s*ซม", 60)), "abs"]),
    "paper": lambda r: R("ที่ใส่กระดาษชำระ", ["กระดาษชำระ"], "ม้วนใหญ่|กล่อง"),
    "screen": lambda r: R("ฉากกั้นอาบน้ำ", ["ฉากกั้น"], "ม่าน|อะไหล่|ล้อเลื่อน", s=[r"(?<!\d)10\s*มม", "กระจกหนา 10 มม."] if re.search(r"10\s*มม", r.get("words", "")) else None, near=[WH, "area", round(math.prod(two(r.get("words")) or (70, 200))), "abs", 0.35], u=["m2", round(math.prod(two(r.get("words")) or (70, 200)) / 1e4, 3)]),
    "shelf": lambda r: R("ชั้นวางของเข้ามุม", ["ชั้นวาง", "มุม"]),
    "curtain_rail": lambda r: R("ราวม่านห้องน้ำ", ["ราวม่าน"]),
    "downlight": lambda r: R("ดาวน์ไลท์", ["ดาวน์ไลท์"] + ([] if "LED" not in r.get("words", "") else ["led"]) + [rf"(?<!\d)(?:{'|'.join(str(x) for x in range(round((power(r) or 9) * 0.75), round((power(r) or 9) * 1.25) + 1))})\s*(?:w|วัตต์)"], "ราง|ติดลอย(?!.*ฝัง)|โซล่า|ฉุกเฉิน",
             near=[D + r"\s*(?:w|วัตต์)", "num", power(r) or 9, "abs"], b="philips" if re.search("philips", r.get("words", ""), re.I) else None),
    "wet_lamp": lambda r: R(["โคมไฟกันน้ำ", "โคมไฟภายนอก"], ["โคม", r"กันน้ำ|ip\s*[56]\d|ภายนอก"], "โซล่า|โซลาร์|สปอร์ต|ฟลัด|สนาม|ถนน|ราง|เปล่า|หัวเสา|t8|t5|โรงงาน"),
    "cut_switch": lambda r: R(["เซฟตี้เบรกเกอร์", "สวิตช์เครื่องทำน้ำอุ่น"], ["สวิ?ต?ช์|สวิทช์|เบรกเกอร์", r"(?<!\d)20\s*a"], "เฟรม|ลูกย่อย|กันน้ำ|แรงดัน|ปั๊ม|rcbo|3p"),
    "switch": lambda r: R("สวิตช์ทางเดียว", ["สวิ?ต?ช์|สวิทช์", "ทางเดียว"], "2 ทาง|สองทาง|หรี่|กันน้ำ", b="chang|ช้าง" if "CHANG" in r.get("words", "") else None),
    "outlet": lambda r: R("เต้ารับคู่", ["เต้ารับ|ปลั๊กกราวด์", "คู่"], "usb|กันน้ำ|ราง|ต่อพ่วง|ปลั๊กไฟ", b="chang|ช้าง" if "CHANG" in r.get("words", "") else None),
    "outlet_wp": lambda r: R("กล่องกันน้ำ", ["เต้ารับ", "กันน้ำ"], s=["ip\\s*44|ip\\s*5", "IP44"]),
    "tv_outlet": lambda r: R("เต้ารับทีวี", ["ทีวี|โทรทัศน์|tv"], "สาย|กล่อง"),
    "tel_outlet": lambda r: R("เต้ารับโทรศัพท์", ["โทรศัพท์"], "สาย"),
    "blank_plate": lambda r: R(["หน้ากากปิด", "แผงหน้ากาก"], ["หน้ากาก|ฝาปิด", "ปิด|ทึบ|อุด"], "กันน้ำ|ท่อ"),
    "plate_cover": lambda r: R("แผงหน้ากาก", ["หน้ากาก", "1 ช่อง" if "1 ช่อง" in r.get("words", "") else "2 ช่อง" if "2 ช่อง" in r.get("words", "") else "ช่อง"], "กันน้ำ"),
    "consumer_unit": lambda r: R("ตู้คอนซูมเมอร์", ["ตู้คอนซูม|consumer|ตู้ไฟ", r"(?<!\d)" + said(r.get("words"), r"(\d+)\s*ช่อง", "14") + r"\s*ช่อง"], "กันน้ำ|เปล่า"),
    "breaker": lambda r: R("ลูกเซอร์กิต", ["เซอร์กิต|เบรกเกอร์", rf"(?<!\d){r.get('amp') or 16}\s*a"], "เมน|กันดูด|rcbo|3p|2p|กล่อง"),
    "rcbo": lambda r: R(["RCBO", "เบรกเกอร์กันดูด"], ["rcbo|กันดูด", rf"(?<!\d){r.get('amp') or 32}\s*a"], "ตู้"),
    "connector": lambda r: R("คอนเนคเตอร์ท่อ", ["คอนเนคเตอร์|ข้อต่อเข้ากล่อง", r"1/2|20"], u=["pack"]),
    "conduit": lambda r: R(f"ท่อร้อยสายไฟ สี{'ขาว' if r.get('white') else 'เหลือง'}", ["ท่อร้อยสาย|ท่อยูพีวีซี", "ขาว" if r.get("white") else "เหลือง", rf"(?<!\d){r['mm']}\s*มม|(?<![\d/]){IN.get(str(r['mm']), '1/2')}\s*(?:นิ้ว|\")"],
                              "ข้อ|โค้ง|งอ|คลิป|อ่อน|hdpe", u=["len", r.get("stock") or 2.92]),
    "emt": lambda r: R("ท่อ EMT", ["^ท่อ", "emt", rf"(?<![\d/.-])(?<!\d ){IN.get(str(r['mm']), '1/2')}(?![\d/])"], "ข้อ|โค้ง|งอ|คลิป|แคล้?ม", u=["len", r.get("stock") or 3.05]),
    "flex": lambda r: R("ท่ออ่อนลูกฟูก", ["ลูกฟูก|ท่ออ่อน", r"20\s*มม|1/2"], "เหล็ก|น้ำ|แอร์", u=["len", 50]),
    "clip": lambda r: R("คลิปจับท่อ", ["คลิป|กิ๊บ|ก้ามปู", rf"(?<!\d){r['mm']}\s*มม|(?<![\d/]){IN.get(str(r['mm']), '1/2')}\s*(?:นิ้ว|\")"], "เหล็ก|ขันสกรู", u=["pack"]),
    "coax": lambda r: R("สาย RG6", [r"^สาย.*rg\s*-?6", "เป็นเมตร"], "สายไฟ"),
    "thw": lambda r: R(f"สายไฟ THW {num(r['sq'])}", ["thw", rf"(?<![\d.x])(?:1\s*x\s*)?{re.escape(num(r['sq']))}\s*(?:ตร|sq)"], "thw-?[af]|vaf|vct", u=["len", r["roll"]], near=[D + r"\s*(?:เมตร|ม\.)", "num", r["roll"], "abs"]),
    "weatherhead": lambda r: R("หัวรับสาย", ["หัวรับสาย|หัวงูเห่า"]),
    "earth_rod": lambda r: R("หลักดิน", ["หลักดิน|กราวด์(?:โหลด|ร็?อด)|แท่งกราวด์|ground rod", r"5/8"], "บ่อ|^แคล้?ม", near=[D + r"\s*(?:ฟุต|เมตร|ม\.)", "num", 8, "abs"], u=["len", 2.4]),
    "earth_pit": lambda r: R("บ่อกราวด์", ["กราวด์|หลักดิน", "บ่อ"]),
    "meter_board": lambda r: R("แผงมิเตอร์", ["มิเตอร์", "แผง|แป้น"]),
    "aircon": lambda r: R("แอร์ติดผนัง", ["แอร์|เครื่องปรับอากาศ", "ผนัง|inverter|อินเวอร์เตอร์"], "รีโมท|ล้าง|ขายึด|ราง", near=[r"(\d{4,5})\s*btu", "num", power(r) or 12000, "abs"]),
    "pvc": lambda r: R(f"ท่อ PVC {r['cls']}", ["ท่อ", re.escape(r["cls"]), inch(r["inch"])], "ข้อ|งอ|เกลียว|ร้อยสาย|เซาะ", u=["len", 4.0]),
    "asbestos": lambda r: R("ท่อใยหิน", ["ใยหิน|ซีเมนต์", rf"(?<!\d){r['inch']}\s*นิ้ว"], u=["len", 4.0]),
    "pvc_fitting": fitting,
    "pvc_glue": lambda r: R(["น้ำยาประสานท่อ", "กาวทาท่อ"], ["ประสานท่อ|กาว.*ท่อ", r"(?:50|100|125)\s*(?:กรัม|ก\.|cc|มล)"]),
    "gate_valve": lambda r: R("ประตูน้ำทองเหลือง", ["ประตูน้ำ", pipe_part(r, "1")], "มินิ|บอล|pvc|พีวีซี|ลอย"),
    "check_valve": lambda r: R("เช็ควาล์ว", ["เช็ควาล์ว|เช็ควาว", pipe_part(r, "1")], "หัวกะโหลก|pvc"),
    "p_trap": lambda r: R("P-TRAP", ["p-?\\s*trap|พีแทรป|ที่ดักกลิ่น"]),
    "aav": lambda r: R("วาล์วเติมอากาศ", ["เติมอากาศ|aav"], "ปั๊ม|ประปา|ตู้ปลา|ทองเหลือง"),
    "cleanout": lambda r: R("คลีนเอาท์", ["คลีนเอาท์|clean|ล้างท่อ|fco", pipe_part(r, "4")], "เครื่อง|น้ำยา|สาย"),
    "flex_joint": lambda r: R("ข้อต่ออ่อน", ["ข้อต่อ", "อ่อน|ยาง|flex", pipe_part(r, "4")]),
    "septic": lambda r: R("ถังบำบัดน้ำเสีย", ["ถังบำบัด", rf"(?<!\d){volume(r, 1000)}\s*ลิตร"]),
    "grease": lambda r: R("ถังดักไขมัน", ["ดักไขมัน"], "ตะแกรง|จุลินทรีย์", s=["ฝังดิน|ใต้ดิน", "แบบฝังดิน"]),
    "water_tank": lambda r: R("ถังเก็บน้ำบนดิน", ["ถังเก็บน้ำ|แท็งก์", rf"(?<!\d){volume(r, 1000)}\s*ลิตร"], "ปั๊ม|ใต้ดิน|ฝังดิน|สแตนเลส|สเตนเลส|เกษตร|mouse|iron man|cool"),   # printed and insulated tanks cost three to five times the plain one
    "pump": lambda r: R("ปั๊มน้ำอัตโนมัติ", ["ปั๊ม", rf"(?<!\d){power(r) or 250}\s*(?:วัตต์|w)"], "ถังเก็บ|หอยโข่ง|แช่", s=["คงที่|inverter|อินเวอร์เตอร์", "แรงดันคงที่"]),
    "wpc_deck": lumber, "wpc_batten": lumber, "fc_batten": lumber, "alu_tube": lumber,
    "deck_clip": lambda r: R(["คลิปไม้พื้น WPC", "คลิปยึดไม้พื้น"], ["คลิป|ตัวล็อ?[คก]|กิ๊บ", "wpc|ไม้พื้น|ไม้เทียม"], u=["pack"]),
    "wall_plug": lambda r: R("พุกพลาสติก", ["พุก", "พลาสติก|ไนล่อน|ผีเสื้อ"], "เหล็ก|เคมี", u=["pack"]),
    "bolt": lambda r: R("โบลต์", ["หกเหลี่ยม|โบล", r"m\s*10\s*x|3/8"], "ประแจ|ลูกบล็อก", near=[r"x\s*" + D + r"\s*มม", "num", 40, "abs", 0.3], u=["pack"]),
    "pe_sheet": lambda r: R("พลาสติกปูพื้น", ["พลาสติก"], "กระเบื้อง|หญ้า|วัชพืช|ลาย|ฟุต", u=["roll_m2"]),
    "chicken_wire": lambda r: R("ลวดกรงไก่", ["กรงไก่|ตาข่ายสี่เหลี่ยม"], u=["roll_m2"]),
}


# Goods whose colour is seen in the finished house. Pipes, conduit, wire and steel are drawn in colours that tell the systems apart.
SEEN = set("roof_tile cap fascia bird_stop floor_tile wall_tile spc skirting nosing t_trim fc_board fc_batten wpc_deck wpc_batten alu_tube "
           "paint_in paint_out paint_ceil floor_paint alu_window alu_door door door_frame lever knob hinge door_stop wc basin basin_tap mirror bidet "
           "shower heater sink sink_tap floor_tap garden_tap paper towel soap shelf screen grate downlight wet_lamp switch outlet outlet_wp tv_outlet "
           "tel_outlet blank_plate plate_cover".split())
HUES = (("ดำ", "ดำ|black"), ("ขาว", "ขาว|white"), ("เทา", "เทา|เกรย์|gr[ae]y"), ("น้ำเงิน", "น้ำเงิน"),
        ("เงิน", "(?<!น้ำ)เงิน|โครเมี่?ยม|โครม|ส[เแ]ตนเลส|อะ?ลูมิเนียม|นิกเกิล"), ("ไม้", "ไม้|น้ำตาล|โอ๊[คก]|สัก|วอลนัท|มะค่า|บราวน์"),
        ("ครีม", "ครีม|เบจ|งาช้าง"), ("แดง", "แดง"), ("ส้ม", "ส้ม"), ("เหลือง", "เหลือง"), ("เขียว", "เขียว"), ("ฟ้า", "ฟ้า"), ("ม่วง", "ม่วง"), ("ชมพู", "ชมพู"), ("ทอง", "ทอง"))


def hue(kind, words, drawn):
    """The colour word a row of this kind looks for: the one its words name, else the one the model draws; or None."""
    if kind not in SEEN or "ทองเหลือง" in words:   # brass is the metal, whatever shade it is drawn in
        return None
    said = re.search(r"สี(?!ทา|น้ำ(?!เงิน|ตาล)|รอง|กัน)(\S+(?:\s+เกรย์)?)|ลาย(ไม้)", words)
    for text in ((said.group(1) or said.group(2)) if said else "", drawn or ""):
        for word, pattern in HUES:
            if re.search(pattern, text, re.I):
                return word
    return None


# The second store, homesukkapan.com: bathroom and kitchen goods. A rule's term is the number of the category page that
# lists them all; e is the very model the row names, taken when the store has it.
STORE1, STORE2 = "ไทวัสดุ", "โฮมสุขภัณฑ์"
MAKERS = ("scg|เอสซีจี|ซีแพค|cpac", "chang|ช้าง", "จระเข้|crocodile", "(?<![a-z])cs(?![a-z])", "eco\\s*door", "cotto|คอตโต้", "american\\s*standard", "กะรัต|karat", "kohler|โคห์เลอร์", "toto|โตโต้", "nasco", "ideal|ไอดีล", "stiebel|สตีเบล", "มาซูม่า|mazuma",
          "hitachi|ฮิตาชิ", "mitsubishi|มิตซู", "(?<![a-z])dos(?![a-z])|ดอส", "(?<![a-z])wave|(?<!โคร)เวฟ", "teka|เตก้า", "(?<![a-z])mex(?![a-z])", "tecnogas", "(?<![a-z])axia")


# Capitals in a row's name that are a material, a standard or a class, not a maker or a model
PLAIN = "SUS ABS MDF HMR GRC OWNER ISO ASTM JIS TIS CCTV LAN UTP WARM WHITE COOL DAYLIGHT CDX PVC UPVC CPVC HDPE WPC SPC PP PE PU PS THW VAF IEC LED RCBO RCCB MCB EMT FCO AAV BTU PRIMER MODULAR JACK DRAIN SCG DOS TOA TOP TPI TCL FL PC".split()
CLASS = r"(?:db|rb|sd|sr|ss|sus|sm|sts|st|ip|iec|m|r|rg|rj|e|gu|mr|az|ral)\d+"


def bare(words):
    return re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", words or "")


def models(words):
    """The model codes a row names (C13440, GT-05, DE 35), without dashes and spaces; a sheet's number in brackets is none,
    and so is a class (DB12, M12, IP44)."""
    got = re.findall(r"\b[A-Z]+(?:-[A-Z]+)*-?\d[\dA-Z-]+|\b\d{3}\.\d{2}\.\d{3}\b|\b(?!(?:" + "|".join(PLAIN) + r") )[A-Z]{1,3} \d{2,3}\b", bare(words))
    return [x for x in (re.sub(r"[-.\s]", "", x).lower() for x in got) if not re.fullmatch(CLASS, x)]


def has_model(code, name):
    """Whether a product's name holds a model code, however it is spaced: GT-05 is not in SGT-05."""
    return re.search(r"(?<![a-z\d])" + r"[-.\s]*".join(map(re.escape, code)) + r"(?!\d)", name, re.I) is not None


def maker(words):
    """(pattern, the word) of the maker a row names, or None: one of MAKERS, else its first word in capitals."""
    text = re.split("บนกล่อง|พร้อมกล่อง", bare(words))[0]   # the box it stands on has a maker of its own
    for p in MAKERS:
        m = re.search(p, text, re.I)
        if m:
            return p, m.group(0)
    w = next((w for w in re.findall(r"(?<![A-Za-z\d_-])[A-Z]{3,}(?![A-Za-z\d_-])", text) if w not in PLAIN or w in ("TOA", "TOP", "TPI", "TCL")), None)
    return (w.lower(), w) if w else None


def H(page, m, n=None, r=None, **kw):
    words = (r or {}).get("words") or ""
    return R(page, m, n, e=next(iter(models(words)), None), b=brand(words, *MAKERS), **kw)


def home_sink(r):
    cm = re.search(r"(\d{2,3})\s*×", r.get("words") or "")
    rest = [r"1\s*ที่พัก|(?<!ไม่)มีที่พัก"] if "ที่พัก" in (r.get("words") or "") else []
    return H("32", ["ซิงค์", r"1\s*หลุม"] + rest, "บานซิงค์|ตู้|ขาตั้ง", r, near=[r"(\d{3,4})\s*/\s*\d{3}(?!\d)", "num", int(cm.group(1)) * 10, "abs"] if cm else None)


def home_mirror(r):
    cm = re.search(r"(\d{2,3})\s*×\s*(\d{2,3})", r.get("words") or "")
    return H("105", ["กระจก"], "ชุด|ตู้|ไฟ|led", r, s=["กรอบ", "มีกรอบ"] if "มีกรอบ" in (r.get("words") or "") else None,
             near=[r"(\d{2,3})\s*x\s*(\d{2,3})", "area", int(cm.group(1)) * int(cm.group(2)), "abs"] if cm else None)


HOME_FIRST = set("wc basin basin_tap bidet shower shower_valve floor_drain floor_tap garden_tap sink sink_tap soap towel mirror grease".split())
HOME = {   # the kinds in HOME_FIRST are asked here first, the others when the first store has none
    "wc": lambda r: H("6", ["สุขภัณฑ์|ชักโครก", "ชิ้นเดียว" if "1 ชิ้น" in (r.get("words") or "") else "สองชิ้น|2 ชิ้น"], "อ่าง|ปัสสาวะ", r),
    "basin": lambda r: H("6", ["อ่างล้างหน้า", "แขวน" if "แขวน" in (r.get("words") or "") else "ฝังบน" if "ฝัง" in (r.get("words") or "") else "วางบน|หน้าบนเคาน์เตอร์"], "ก๊อก|สุขภัณฑ์", r),
    "basin_tap": lambda r: H("4", ["ก๊อก", "อ่างล้างหน้า"], "ผสม|อัตโนมัติ|อาบน้ำ", r, s=["สูง", "ทรงสูง"]),
    "bidet": lambda r: H("4", ["ฉีดชำระ|สายชำระ"], None, r),
    "shower": lambda r: H("4", ["ฝักบัว", "ชุด|สายอ่อน|พร้อมสาย"], "เรนชาว|rain shower|วาล์ว|ก๊อก|สายฝักบัว", r, s=["ราวเลื่อน|ราวสไลด์|แกนเลื่อน|พร้อมราว", "ราวเลื่อน"] if "ราวเลื่อน" in (r.get("words") or "") else None),
    "shower_valve": lambda r: H("4", ["วาล์ว", "ฝักบัว"], "เรนชาว|ชุด", r),
    "floor_drain": lambda r: H("4", ["ตะแกรง"], None, r, s=["กลิ่น", "กันกลิ่น"]),
    "floor_tap": lambda r: H("132", ["ก๊อก"], None, r),
    "garden_tap": lambda r: H("131", ["ก๊อก"], None, r),
    "sink": home_sink, "mirror": home_mirror,
    "sink_tap": lambda r: H("32", ["ก๊อกซิงค์"], "ผสม", r),
    "soap": lambda r: H("4", ["สบู่"], "กด|เหลว", r),
    "towel": lambda r: H("20", ["ราวแขวนผ้า|ราวผ้า"], None, r, near=[r"ยาว\s*(\d+)\s*ซม", "num", int(said(r.get("words"), r"(\d{2,3})\s*ซม", 60)), "abs"]),
    "heater": lambda r: H("36", ["เครื่องทำน้ำอุ่น"], "double pack", r, near=[r"(\d{4,5})\s*w", "num", power(r) or 3500, "up"]),
    "water_tank": lambda r: H("35", ["ถังเก็บน้ำ", rf"(?<!\d){volume(r, 1000)}\s*ลิตร"], None, r),
    "grease": lambda r: H("35", ["ดักไขมัน"], None, r, s=["ฝังดิน|ใต้ดิน", "แบบฝังดิน"] if "ฝังดิน" in (r.get("words") or "") else None),
}


def shops(row, home=True):
    """[(store, rule)] for one row, the store asked first in front. home=False leaves the second store out."""
    one, two = rule(row), rule(row, HOME) if home else None
    got = [(STORE1, one)] * bool(one) + [(STORE2, two)] * bool(two)
    return got[::-1] if row.get("kind") in HOME_FIRST else got


def rule(row, table=None):
    """The rule of one plan row, or None for a kind no store rule knows (a row to price by hand)."""
    f = (STORE if table is None else table).get(row.get("kind"))
    if not f:
        return None
    row = dict(row, **{k: re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", " × ", row[k]) for k in ("words", "label") if row.get(k)})   # 4x4 is 4 × 4
    try:
        out = f(row)
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    who = maker(row.get("label") or row.get("words"))
    if table is None and who and not out.get("b"):   # the maker the drawing names, when the store has one of the right size
        out["g"] = who[0]
        if who[1].lower() not in out["t"][0].lower():
            out["t"] = [f"{out['t'][0]} {who[1]}"] + out["t"]
    if table is None and models(row.get("label")):
        out["e"] = models(row["label"])[0]
    if row.get("hue"):
        out["c"] = [dict(HUES)[row["hue"]], row["hue"]] + ([1] if row["kind"] in ("alu_window", "alu_door", "door", "door_frame") else [])
    return {k: v for k, v in out.items() if v}
