"""The two tabs build_boq.py adds after สรุปราคา: แบ่งงวด (instalments from the BOQ's own totals) and ตรวจก่อนจ่าย.

Every amount is a formula on the BOQ sheets, so a price typed into a chapter sheet moves the instalments too.
Which BOQ work falls in which instalment is a table on the แบ่งงวด tab with yellow cells the user can change.
"""

import re
import unicodedata

PAY, CHECK = "แบ่งงวด", "ตรวจก่อนจ่าย"
SHEETS = (PAY, CHECK)
# (done-when text) per instalment, in the clip's order: roof before brick, so the crew lays brick in the shade
STAGES = ["ฐานราก ตอม่อ เสา คานคอดิน พื้น", "โครงหลังคา มุงกระเบื้อง", "ก่ออิฐ เสาเอ็น ทับหลัง",
          "ฉาบผนัง บัว งานภายนอก เดินท่อประปาและสุขาภิบาล", "ฝ้า กระเบื้องพื้น กรุผนัง", "ทาสี ติดประตูหน้าต่าง",
          "สุขภัณฑ์ ไฟฟ้า งานเบ็ดเตล็ด ส่งมอบ"]
SAMPLE = {"advance": 0.05, "retention": 0.05, "months": 6}   # sample values in yellow cells, not advice
WARN = "⚠ จับคู่อัตโนมัติไม่ได้ ใส่งวด 4 ไว้ก่อน ตรวจว่าควรอยู่งวดไหน"
# By name on any sheet: hand-over is the last work, site preparation the first (the phrases boq_coverage.py meets
# "งานเตรียม" with), and cleaning the last unless the name is a site-preparation one ("งานเตรียมการและทำความสะอาด").
HANDOVER, CLEANING = "ส่งมอบ", "ทำความสะอาด"
SITE_PREP = ("งานเตรียมการ", "เตรียมพื้นที่", "เตรียมสถานที่")

# Wall items split by their label: plaster → 4, tiling → 5, brick → 3. First match wins, so plaster goes first:
# "ก่อ" also sits inside "ก่อน" and in plaster labels such as "ฉาบผนังก่ออิฐ"
WALL = ((4, ("ฉาบ", "เซี้ยม")), (5, ("กรุ", "กาว", "ยาแนว", "กระเบื้อง")), (3, ("ก่อ", "อิฐ", "เสาเอ็น", "ทับหลัง")))
KINDS = ("โครงสร้าง", "สถาปัตย", "สุขาภิบาล", "ไฟฟ้า")   # a chapter sheet's kind comes from its name, not its place
# Architecture sections by name (first match wins)
ARCH = ((7, ("สุขภัณฑ์", "เบ็ดเตล็ด")), (6, ("ประตู", "หน้าต่าง", "งานสี")), (5, ("ฝ้า", "พื้น")), (4, ("ภายนอก",)))
# A row that names the model's pieces (its 8th item: "STnn element type" keys from takeoff.md) takes its instalment from
# their stage, so a construction model needs no word rules; (stage, element) first, then the stage. A stage not listed
# here (a house's own stage) falls back to the word rules.
BY_STAGE = {"ST00": 1, "ST01": 1, "ST02": 1, "ST03": 1, "ST03b": 1, "ST04": 1, "ST05": 1, "ST07": 2, "ST06": 3,
            "ST16": 4, "ST08": 5, "ST11": 5, "ST09": 6, "ST10": 6, "ST13": 6, "ST14": 6, "ST15": 6,
            "ST12": 7, "ST12b": 7, "ST17": 7, "ST18": 7, "ST19": 7}
# (stage, element[, type]) first. A QS check moved buried conduit and its boxes to 4 (laid and photographed before
# plaster; the wire goes to 5, pulled before the ceilings close, 1.8.2) and the water tank and pump to 7 (set and
# tested last; septic and grease tanks stay 4)
BY_STAGE_ELEMENT = {("ST06", "plaster"): 4, ("ST06", "bead"): 4, ("ST12b", "conduit"): 4, ("ST12b", "flex"): 4,
                    ("ST12b", "box"): 4, ("ST12b", "wire"): 5, ("ST16", "tank", "water"): 7, ("ST16", "pump"): 7,
                    ("ST06", "steel"): 2}   # the wall plate (อะเส) carries the roof: paid with the roof frame

CHECKS = {   # (what to check, how to see it) · drafted by a QS reviewer, the first line per instalment is the clip's
    "ทุกงวด": [
        ("งานที่ขอเบิกตรงกับรายการของงวดนี้ในสัญญา ครบทุกข้อ", "ตารางงวดงาน · เดินดูหน้างาน"),
        ("ยอดจ่ายสะสมไม่เกินงานที่เสร็จสะสม", "แท็บแบ่งงวด · ช่องตรวจ"),
        ("งานที่จะถูกปิดทับ ถ่ายรูปไว้ก่อนปิด", "รูปถ่ายมีวันที่"),
        ("ขอใบส่งของวัสดุหลักของงวดนี้ ชื่อ จำนวน วันที่ ตรงกับงาน", "ใบส่งของ · ใบกำกับภาษี"),
        ("จุดที่ไม่ผ่าน ให้ช่างแก้ แล้วตรวจซ้ำก่อนจ่าย", "รายการแก้งาน"),
        ("บันทึกผลตรวจงวดนี้เป็นลายลักษณ์อักษร ระบุงวด วันที่ จุดที่ยังต้องแก้ และเขียนว่าการจ่ายงวดนี้ไม่ใช่การรับมอบงานทั้งหลัง", "บันทึกตรวจงวด · ลายเซ็นสองฝ่าย"),
        ("งานส่วนที่เกี่ยวกับโครงสร้าง ให้ผู้ควบคุมงานยืนยันก่อนจ่าย (ระบุชื่อในสัญญา ถ้าเป็นคนของผู้รับเหมาเอง จะจ้างวิศวกรอีกคนช่วยดูก็ได้)", "ผู้ควบคุมงานเซ็นยืนยัน")],
    1: [("ก่อนเทปูน ดูเหล็กเสริมขนาดกับระยะห่างตามแบบ แล้วถ่ายรูปเก็บไว้", "แบบโครงสร้าง · ตลับเมตร · รูปถ่าย"),
        ("มีลูกปูนหนุนเหล็ก เหล็กไม่แนบพื้นดินหรือแบบหล่อ", "ดูด้วยตา · รูปถ่าย"),
        ("ใบส่งคอนกรีตระบุกำลังอัดตรงตามสเปกในสัญญา", "ใบส่งคอนกรีต"),
        ("ตำแหน่งเสาและตอม่อตรงตามผังในแบบ", "แบบผัง · ตลับเมตร"),
        ("เสาตั้งตรง ดูด้วยลูกดิ่ง ไม่เอียงให้เห็นชัด", "ลูกดิ่ง · ดูด้วยตา"),
        ("พื้นเรียบ ไม่มีรอยร้าวใหญ่ ไม่มีรูโพรงที่เห็นชัด", "ดูด้วยตา · ไม้บรรทัดยาว"),
        ("ให้ผู้ควบคุมงานยืนยันว่าเหล็กและการเทถูกต้องตามแบบ", "ผู้ควบคุมงานเซ็นยืนยัน")],
    2: [("ถ้าเจอฝน ดูใต้หลังคาว่ามีรอยรั่วไหม", "มองจากในบ้าน หลังฝนตก"),
        ("ระยะแปตามสเปกกระเบื้อง ไม่ห่างจนกระเบื้องแอ่น", "สเปกกระเบื้อง · ตลับเมตร"),
        ("โครงยึดแน่น ไม่มีจุดที่ขาดหรือหลวม", "ให้ผู้รับเหมาพาดู ไม่ต้องปีนขึ้นหลังคาเอง"),
        ("กระเบื้องมุงเรียบเสมอกัน ไม่แตกร้าว ครอบสันแน่นหนา", "มองจากพื้นดิน"),
        ("ถ้ามีโรงรถ: โรงรถมีครบตามแบบ ทั้งโครงและหลังคา", "แบบสถาปัตย์ · รายการงวดนี้"),
        ("ให้ผู้ควบคุมงานยืนยันว่าโครงหลังคาเป็นไปตามแบบ", "ผู้ควบคุมงานเซ็นยืนยัน")],
    3: [("มีเสาเอ็นกับทับหลังครบทุกช่องประตูหน้าต่าง", "แบบผนัง · เดินนับทีละช่อง"),
        ("ผนังได้ดิ่ง ไม่เอียง ไม่ป่อง", "ลูกดิ่ง · ไม้บรรทัดยาว"),
        ("หนวดกุ้งยึดผนังกับเสา ไม่มีช่องว่างตรงรอยต่อ", "ดูด้วยตา · รูปถ่าย"),
        ("แนวก่อตรง ปูนก่อเต็มรอยต่อ ไม่มีช่องโหว่", "ดูด้วยตา"),
        ("ช่องประตูหน้าต่างขนาดและตำแหน่งตามแบบ", "แบบ · ตลับเมตร"),
        ("ก้อนอิฐที่ใช้ตรงกับสเปกในสัญญา ไม่แตกบิ่นมาก", "สเปกในสัญญา · ใบส่งของ"),
        ("ให้ผู้ควบคุมงานยืนยันเสาเอ็นและทับหลังก่อนจ่าย", "ผู้ควบคุมงานเซ็นยืนยัน")],
    4: [("ก่อนฉาบปิดท่อ อัดน้ำทดสอบว่าท่อไม่รั่ว", "ให้ผู้รับเหมาอัดน้ำให้ดู · เกจวัดแรงดัน"),
        ("ผนังฉาบเรียบ ไม่ร้าว ไม่มีรอยปูนโป่งหรือหลุดร่อน", "ดูด้วยตา · เคาะฟัง"),
        ("มุมและขอบผนังได้ฉาก ไม่เบี้ยว", "ไม้ฉาก · ดูด้วยตา"),
        ("บัวปูนปั้นเรียบ ต่อแนวเสมอกัน ไม่มีรอยแตก", "ดูด้วยตา"),
        ("ท่อร้อยสายไฟในผนังครบตามแบบ ถ่ายรูปไว้ก่อนฉาบปิด", "แบบไฟฟ้า · รูปถ่าย"),
        ("ตำแหน่งจุดน้ำและท่อสุขาภิบาลตรงตามแบบ", "แบบประปา · ตลับเมตร · รูปถ่าย"),
        ("ท่อน้ำทิ้งลาดลงตามแบบ ไม่มีจุดน้ำขัง", "เทน้ำทดสอบ · ดูด้วยตา"),
        ("ให้ผู้ควบคุมงานยืนยันผลอัดน้ำทดสอบท่อ", "ผู้ควบคุมงานเซ็นยืนยัน")],
    5: [("เคาะกระเบื้อง ถ้าเสียงโปร่งแปลว่าปูนใต้กระเบื้องไม่เต็ม", "ไม้เคาะหรือเหรียญ · ฟังเสียง"),
        ("พื้นห้องน้ำลาดลงท่อ เทน้ำแล้วไหลลงหมด ไม่ขัง", "เทน้ำทดสอบ"),
        ("ก่อนปิดฝ้า สายไฟร้อยครบทุกวงจร ขนาดสายตามแบบ", "แบบไฟฟ้า · ดูม้วนสาย · รูปถ่าย"),
        ("ฝ้าเรียบได้ระดับ ไม่เป็นคลื่น แนวต่อไม่เห็นชัด", "ดูด้วยตา · ส่องไฟเฉียง"),
        ("ร่องยาแนวกระเบื้องเสมอกัน ไม่มีกระเบื้องแตกหรือบิ่น", "ดูด้วยตา"),
        ("ลายและสีกระเบื้องตรงกับที่เลือกไว้ในสัญญา", "สเปกในสัญญา · ใบส่งของ"),
        ("กระเบื้องไม่ต่างระดับกันจนสะดุด ลองเอามือลูบ", "เอามือลูบ · ไม้บรรทัด"),
        ("ถ้าสัญญามีงานกันซึม ให้ผู้ควบคุมงานยืนยันก่อนปูกระเบื้องห้องน้ำ", "ผู้ควบคุมงานเซ็นยืนยัน")],
    6: [("เปิดปิดประตูหน้าต่างทุกบาน ดูขอบวงกบยาซิลิโคนครบ", "ลองเปิดปิดทุกบาน · ดูด้วยตา"),
        ("ดูถังสีให้ตรงรุ่นในสัญญา", "ถังสี · สเปกในสัญญา"),
        ("สีเรียบไม่ด่าง ไม่มีรอยแปรงหรือคราบ ทารองพื้นแล้ว", "ดูด้วยตา · ส่องไฟเฉียง"),
        ("ทาสีครบจำนวนเที่ยวตามสเปกในสัญญา", "สเปกในสัญญา · ถามช่างทุกเที่ยว"),
        ("ล็อก กุญแจ บานพับ ใช้ได้ดี ไม่ฝืดไม่ดัง", "ลองใช้ทุกบาน"),
        ("ประตูหน้าต่างปิดสนิท ไม่มีช่องแสงลอด กระจกไม่แตก", "ปิดแล้วดูรอบบาน"),
        ("สีและรุ่นประตูหน้าต่างตรงกับที่ตกลงในสัญญา", "สเปกในสัญญา")],
    7: [("เปิดไฟทุกดวง ลองทุกปลั๊ก เปิดน้ำทุกก๊อก ก่อนรับมอบ จุดที่ยังต้องแก้ จดลงในใบรับมอบให้ครบทุกจุด", "ลองใช้เอง · ใบรับมอบงาน"),
        ("น้ำไม่ขังในห้องน้ำ น้ำไหลลงท่อหมด", "เทน้ำทดสอบ"),
        ("เบรกเกอร์กันดูดทำงาน กดปุ่มทดสอบแล้วตัด", "กดปุ่มทดสอบที่ตัวเบรกเกอร์"),
        ("สุขภัณฑ์ยึดแน่น ไม่โยก ไม่รั่วซึมที่ข้อต่อ", "ลองโยก · ใช้กระดาษเช็ดดูรอยน้ำ"),
        ("สวิตช์ ปลั๊ก ไฟ ตรงตำแหน่งตามแบบ", "แบบไฟฟ้า · เดินดูหน้างาน"),
        ("ขอแบบที่สร้างจริง คู่มือ และเอกสารจากผู้ผลิตของแต่ละชิ้น", "เอกสารส่งมอบ"),
        ("ให้ผู้ควบคุมงานยืนยันระบบไฟฟ้าและเดินสายถูกต้อง", "ผู้ควบคุมงานเซ็นยืนยัน")],
    "คืนประกัน": [
        ("ครบระยะเวลาที่ตกลงในสัญญา นับจากวันเซ็นรับมอบ", "สัญญา · ใบรับมอบงาน"),
        ("เดินดูผนัง เพดาน พื้น มีรอยร้าวหรือรอยน้ำซึมใหม่ไหม", "ดูด้วยตา · รูปถ่ายเทียบ"),
        ("ถ้าฝนตกหนัก ดูใต้หลังคาและมุมห้องว่ามีรอยรั่วไหม", "ดูด้วยตา หลังฝนตก"),
        ("ลองระบบน้ำ ไฟ ประตูหน้าต่างอีกรอบ ดูว่ายังใช้ได้ปกติ", "ลองใช้ทุกจุด"),
        ("งานแก้ที่แจ้งไว้ ช่างแก้ครบหรือยัง", "รายการแก้งาน · รูปก่อน/หลัง"),
        ("ให้ผู้ควบคุมงานยืนยันว่าไม่มีงานค้างหรือรอยร้าวผิดปกติ", "ผู้ควบคุมงานเซ็นยืนยัน"),
        ("คืนเงินประกันแล้ว ความรับผิดเรื่องความชำรุดของผู้รับเหมายังไม่จบ เป็นไปตามสัญญาและกฎหมาย เก็บสัญญาและใบรับมอบไว้", "สัญญา · ใบรับมอบงาน")],
}
DISCLAIMER = ("ตัวเลขทุกตัวเป็นตัวอย่างที่คำนวณจาก BOQ ในไฟล์นี้ · ข้อมูลทั่วไป ไม่ใช่คำปรึกษากฎหมาย สัญญาจริงควรให้ทนายช่วยดู · "
              "จำนวนงวด % และระยะเวลาขึ้นกับที่ตกลงในสัญญา · ช่องสีเหลืองแก้ได้")


def kind(sheet):
    """0 structure, 1 architecture, 2 sanitary, 3 electrical, or None for a sheet name none of KINDS is in."""
    return next((i for i, w in enumerate(KINDS) if w in sheet), None)


def wide(text):
    """Characters that take width: Thai vowel and tone marks sit above or below the letter before them."""
    return sum(unicodedata.category(ch) != "Mn" for ch in text)


def stage_of(sheet_no, section, item=None):
    """(instalment 1-7, warning or "") for a BOQ section, or for one wall item when item is given.
    sheet_no is kind(sheet name); None puts every row in instalment 4 with a warning."""
    if item is None:
        prep = any(w in section for w in SITE_PREP)
        if HANDOVER in section or (CLEANING in section and not prep):
            return 7, ""
        if prep:
            return 1, ""
    if sheet_no is None:
        return 4, WARN
    if sheet_no == 0:
        return (2 if "หลังคา" in section or "โรงรถ" in section else 1), ""
    if sheet_no == 2:
        return 4, ""
    if sheet_no == 3:
        return 7, ""
    for n, words in (WALL if item is not None else ARCH):
        if any(w in (item if item is not None else section) for w in words):
            return n, ""
    return 4, WARN


def is_wall(sheet_no, section):
    return sheet_no == 1 and "ผนัง" in section


ONCE = "ซื้อครั้งเดียว"   # in a row's label: a material bought whole once for the house, paid with its first stage


def keys_stage(keys, first=False):
    """The instalment a row's piece keys give, or None (no keys, or a stage BY_STAGE does not list). A row whose pieces
    span instalments is paid with the last of them: its work is done when all its pieces are. first: the earliest
    instead, for a material bought once and delivered for its first use (ONCE)."""
    ns = []
    for key in keys or ():
        stage, _, rest = key.partition(" ")
        el = "(no element)" if rest.startswith("(no element)") else rest.split(" ")[0]
        ty = rest[len(el):].strip().split(" ")[0]   # a split key's type is followed by a piece name
        n = BY_STAGE_ELEMENT.get((stage, el, ty)) or BY_STAGE_ELEMENT.get((stage, el)) or BY_STAGE.get(stage)
        if n is None:
            return None
        ns.append(n)
    return (min(ns) if first else max(ns)) if ns else None


WIRE = ("สายไฟ", "สายนำสัญญาณ", "สายเคเบิล")   # pulled before the ceilings close (5), whichever electrical stage holds it
BOXES = ("กล่องพักสาย", "บล็อกฝัง")   # set with the conduit, before the plaster (4)


def row_stage(sheet_no, section, label, keys):
    """(instalment, warning) of one BOQ row: its pieces' stage when it names them, else the word rules."""
    n = keys_stage(keys, first=ONCE in str(label))
    lab = re.sub(r"^\s*ค่าแรง(งาน)?\s*(เดิน|ร้อย)?\s*", "", str(label))   # the wire's own labour row too
    if n in (4, 7) and keys and all(k.startswith(("ST12 ", "ST12b ")) for k in keys):
        n = 5 if lab.startswith(WIRE) else 4 if lab.startswith(BOXES) else n
    return (n, "") if n else stage_of(sheet_no, section, label if is_wall(sheet_no, section) else None)


def links(index):
    """index (from build_boq.ops): [(sheet_no, sheet, code, name, total_row, [(label, row, piece keys or None), …]), …]
    → mapping rows [(sheet, text, cell row on that sheet, instalment, warning)]."""
    out = []
    for _, sheet, code, name, total, items in index:
        no = kind(sheet)
        got = [row_stage(no, name, lab, keys) for lab, row, keys in items]
        wall = is_wall(no, name) and not any(keys for _, _, keys in items)   # word rules split a wall section by item
        if wall or len(set(got)) > 1:   # rows in more than one instalment: listed one by one
            head = f"{code} ผนัง" if wall else f"{code} {name}"
            out += [(sheet, f"{head} · {lab.strip()}", row, *g) for (lab, row, _), g in zip(items, got)]
        else:
            out.append((sheet, f"{code} {name}", total, *got[0]))
    return out


def expected(d, e, b):
    """Per instalment: share of work and the payment the sheet must show (amounts only when the BOQ is priced).
    e is b.expected(d) and b is the build_boq module: its r2 and row sums keep the numbers equal to the sheet's."""
    r2, CUSTOMER = b.r2, b.CUSTOMER
    work = [0.0] * 7
    for sheet in d["sheets"]:
        no = kind(sheet["name"])
        for sec in sheet["sections"]:
            for row in sec["rows"]:
                lab, q, u, m, g, note, sup, keys = (list(row) + [None] * 8)[:8]
                if q is None:
                    continue
                val = (r2(q * m) if m is not None and sup != CUSTOMER else 0) + (r2(q * g) if g is not None else 0)
                n = row_stage(no, sec["name"], lab, keys)[0]
                work[n - 1] += val
    sub, price = e["subtotal"], e["total"]
    share = [w / sub if sub else 0 for w in work]
    amount = [r2(s * price) for s in share[:-1]]
    amount.append(r2(price * sum(share) - sum(amount)))
    adv = r2(price * SAMPLE["advance"])
    ret = [r2(a * SAMPLE["retention"]) for a in amount]
    paid = [a - r - (adv if i == 0 else 0) for i, (a, r) in enumerate(zip(amount, ret))]
    return {"work": [r2(w) for w in work], "share": share, "amount": amount, "advance": adv, "retention": ret, "paid": paid}


def ops(b, cmd, put, band, header_block, index):
    """Append the two tabs' commands through build_boq.ops's own helpers (b is the build_boq module)."""
    NAVY, GREEN, SAND, MINT, INK, GREY, AMBER, MUTED, MONEY, font = b.NAVY, b.GREEN, b.SAND, b.MINT, b.INK, b.GREY, b.AMBER, b.MUTED, b.MONEY, b.FONT
    YELLOW, INPUT, OK = b.YELLOW, b.INPUT, b.OK
    rows = links(index)
    m0 = 27                            # first mapping row
    m1 = m0 + len(rows) - 1
    S, E = 13, 19                      # instalment rows

    cmd("sheet.activate", sheet=PAY)
    header_block("ตัวอย่างการแบ่งงวดตามมูลค่างานจาก BOQ บ้านหลังนี้", "K")
    put("A3", [[DISCLAIMER]])
    put("A5", [["ราคาสัญญา (บาท · ตั้งต้นจาก BOQ ถ้าสัญญาจริงต่างจากนี้ ให้แก้ช่องนี้)", None, f"={b.sheet_ref('สรุปราคา')}!E22"],
               ["มูลค่างานจาก BOQ ก่อนค่าดำเนินการ กำไร VAT (บาท)", None, f"={b.sheet_ref('สรุปราคา')}!E16"],
               ["เงินล่วงหน้า (หักคืนในงวด 1)", None, SAMPLE["advance"]],
               ["เงินประกันผลงาน (หักไว้ทุกงวด)", None, SAMPLE["retention"]],
               ["คืนเงินประกันหลังรับมอบ (เดือน)", None, SAMPLE["months"]]])
    cmd("home.bold", range="A5:A9", on=True)
    cmd("home.fontColor", range="A5:A9", color=NAVY)
    cmd("home.fillColor", range="C5", color=INPUT)
    cmd("home.fillColor", range="C7:C9", color=INPUT)
    # the table's own check, where the eye lands first: a pretty sheet nobody can verify earns no trust
    # a total that adds up is not enough: one instalment paid ahead of the work or below zero must show here too
    put("E5", [["สถานะของตาราง"], [f'=IF(COUNTIF(K{S}:K{E},"⚠*")>0,"⚠ มีงวดที่ต้องดู: ดูคอลัมน์ตรวจตามแผน",K{E + 3})']])
    cmd("home.mergeAcross", range="E5:K6")
    cmd("home.fillColor", range="E5:K6", color=MINT)
    cmd("home.fontColor", range="E5", color=MUTED)
    cmd("home.fontSize", range="E6", size=16)
    cmd("home.bold", range="E6", on=True)
    put("A11", [["งวด", "จ่ายเมื่องานนี้เสร็จและตรวจแล้ว", "มูลค่างานจาก BOQ", "% ของงาน", "มูลค่างวด (ตามราคาสัญญา)",
                 "หักเงินประกัน", "หักคืนเงินล่วงหน้า", "จ่ายจริงงวดนี้", "จ่ายสะสม", "งานสะสมตามแผน", "ตรวจตามแผน"]])
    band("A11:K11", GREEN)
    cmd("home.wrapText", range="A11:K11", on=True)
    cmd("home.alignCenter", range="A11:K11")
    cmd("home.alignMiddle", range="A11:K11")
    cmd("home.rowHeight", rows="11:11", height=40)
    put("A12", [["ล่วงหน้า", "เซ็นสัญญา · สัญญาควรระบุงานเตรียมที่ครอบคลุม (เช่น ปรับพื้นที่ วางผัง) ยอดไม่ควรเกินมูลค่างานนั้นมาก", None, None, None, None, None,
                 "=ROUND($C$5*$C$7,2)", '=IF($C$5=0,0,H12/$C$5)', 0, "หักคืนในงวด 1"]])
    mapped = lambda r: f"=SUMIF($D${m0}:$D${m1},{r - S + 1},$C${m0}:$C${m1})"
    for r in range(S, E + 1):
        last = r == E
        put(f"A{r}", [[f"งวด {r - S + 1}", STAGES[r - S], mapped(r), f"=IF($C$6=0,0,C{r}/$C$6)",
                       # the last instalment takes the satang left by rounding, but only of work that has an instalment
                       f"=ROUND($C$5*J{r}-SUM(E{S}:E{r - 1}),2)" if last else f"=ROUND(D{r}*$C$5,2)",
                       f"=ROUND(E{r}*$C$8,2)", "=H12" if r == S else 0, f"=E{r}-F{r}-G{r}",
                       f"=IF($C$5=0,0,SUM($H$12:H{r})/$C$5)", f"=J{r - 1}+D{r}",
                       f'=IF(H{r}<0,"⚠ ยอดติดลบ ลดเงินล่วงหน้า",IF(ROUND(I{r},6)>ROUND(J{r},6),"⚠ จ่ายเกินงาน (ตามแผน)","✓ จ่ายไม่เกินงาน (ตามแผน)"))']])
    put(f"A{E + 1}", [["รวม", None, f"=SUM(C{S}:C{E})", f"=SUM(D{S}:D{E})", f"=SUM(E{S}:E{E})", f"=SUM(F{S}:F{E})",
                       f"=SUM(G{S}:G{E})", f"=SUM(H12:H{E})", None, None, None]])
    band(f"A{E + 1}:K{E + 1}", MINT, INK)
    put(f"A{E + 2}", [["คืนประกัน", '="ครบ "&$C$9&" เดือนหลังรับมอบ และแก้งานที่แจ้งไว้ครบแล้ว"', None, None, None, None, None,
                       f"=F{E + 1}", f"=IF($C$5=0,0,(H{E + 1}+H{E + 2})/$C$5)", f"=J{E}", None]])
    put(f"A{E + 3}", [["ตรวจยอด", "งานรวม ลบ BOQ และจ่ายรวม ลบ ราคาสัญญา (ต้องเป็น 0)", f"=ROUND(C{E + 1}-C6,2)", None, None, None, None,
                       f"=ROUND(H{E + 1}+H{E + 2}-C5,2)", None, None,
                       f'=IF($C$5=0,"⚠ ราคาสัญญาเป็น 0: ยังไม่มีราคา หรือโปรแกรมนี้คำนวณข้ามชีตไม่ได้",IF(AND(C{E + 3}=0,H{E + 3}=0),"✓ ครบ","⚠ ดูตารางจับคู่ด้านล่าง"))']])
    cmd("home.italic", range=f"A{E + 3}:K{E + 3}", on=True)
    cmd("home.numberFormat", range="C5:C6", code=MONEY)
    cmd("home.numberFormat", range="C7:C8", code="0.0%")
    cmd("home.numberFormat", range=f"C12:C{E + 3}", code=MONEY)
    cmd("home.numberFormat", range=f"E12:H{E + 3}", code=MONEY)
    cmd("home.numberFormat", range=f"D12:D{E + 1}", code="0.0%")
    cmd("home.numberFormat", range=f"I12:J{E + 2}", code="0.0%")
    cmd("home.fillColor", range=f"H12:H{E + 2}", color=MINT)
    cmd("home.fillColor", range=f"A{S}:A{E}", color=YELLOW)   # the instalment number, as the clip shows it
    cmd("home.bold", range=f"A{S}:A{E}", on=True)
    cmd("home.fontColor", range=f"K{S}:K{E}", color=OK)
    cmd("home.bold", range=f"H12:H{E + 2}", on=True)
    cmd("home.borders", range=f"A11:K{E + 3}", preset="insideHorizontal", style="thin", color=GREY)
    # timeline: one column per instalment, yellow on the row of that instalment, charcoal for the work done before it
    put("M10", [["ไทม์ไลน์ · เหลือง = งวดนี้ · ดำ = งานที่เสร็จก่อนหน้า"]])
    cmd("home.fontColor", range="M10", color=MUTED)
    put("M11", [list(range(1, 8))])
    cmd("home.fillColor", range="M11:S11", color=YELLOW)
    cmd("home.bold", range="M11:S11", on=True)
    cmd("home.alignCenter", range="M11:S11")
    for r in range(S, E + 1):
        n = r - S + 1
        if n > 1:
            cmd("home.fillColor", range=f"M{r}:{'MNOPQRS'[n - 2]}{r}", color=INK)
        cmd("home.fillColor", range=f"{'MNOPQRS'[n - 1]}{r}", color=YELLOW)
    cmd("home.bold", range=f"K{S}:K{E + 3}", on=True)
    # chart: cumulative paid against cumulative work
    put("U11", [["งวด", "งานสะสมตามแผน", "จ่ายสะสม"]] + [[f"=A{r}", f"=J{r}", f"=I{r}"] for r in range(12, E + 1)])
    band("U11:W11", SAND, INK)
    cmd("home.numberFormat", range=f"V12:W{E}", code="0%")
    cmd("insert.chart", range=f"U11:W{E}", type="line", title="จ่ายสะสม เทียบ งานสะสมตามแผน", at="U22", width=520, height=300)

    put(f"A{m0 - 2}", [["ตารางจับคู่: งานใน BOQ อยู่งวดไหน (แก้เลขงวด 1–7 ในช่องสีเหลืองได้ ยอดทุกงวดเปลี่ยนตาม)"]])
    band(f"A{m0 - 2}:K{m0 - 2}", NAVY)
    put(f"A{m0 - 1}", [["หมวด", "งานใน BOQ", "มูลค่างาน (บาท)", "งวด", "หมายเหตุ"]])
    band(f"A{m0 - 1}:K{m0 - 1}", SAND, INK)
    put(f"A{m0}", [[sheet, "  " + text, f"={b.sheet_ref(sheet)}!I{row}", n, warn] for sheet, text, row, n, warn in rows])
    cmd("home.fillColor", range=f"D{m0}:D{m1}", color=INPUT)
    cmd("home.alignCenter", range=f"D{m0}:D{m1}")
    cmd("home.numberFormat", range=f"C{m0}:C{m1}", code=MONEY)
    for i, (*_, warn) in enumerate(rows):
        if warn:
            cmd("home.fontColor", range=f"E{m0 + i}", color=AMBER)
    put(f"A{m1 + 1}", [["", "รวมทุกงาน (ต้องเท่ามูลค่างานจาก BOQ)", f"=SUM(C{m0}:C{m1})", None, None]])
    band(f"A{m1 + 1}:K{m1 + 1}", MINT, INK)
    cmd("home.numberFormat", range=f"C{m1 + 1}", code=MONEY)
    cmd("home.borders", range=f"A{m0 - 1}:E{m1 + 1}", preset="insideHorizontal", style="thin", color=GREY)
    cmd("home.fontName", range=f"A1:W{m1 + 1}", name=font)
    cmd("home.rowHeight", rows=f"12:{E + 3}", height=22)
    for cols, w in [("A:A", 16), ("B:B", 46), ("C:H", 15), ("I:J", 11), ("K:K", 24), ("L:L", 3), ("M:S", 5), ("U:U", 10), ("V:W", 13)]:
        cmd("home.columnWidth", cols=cols, chars=w)
    cmd("view.freezePanes", cell="C12")
    cmd("view.gridlines", on=False)
    cmd("pageLayout.size", paper="A4")
    cmd("pageLayout.orientation", orientation="landscape")
    cmd("pageLayout.scaleToFit", width=1)
    cmd("sheet.tabColor", sheet=PAY, color=AMBER)

    cmd("sheet.activate", sheet=CHECK)
    header_block("ตรวจก่อนจ่ายแต่ละงวด", "E")
    put("A3", [["ติ๊ก ✓ ทีละข้อ ก่อนโอนเงินงวดนั้น · ข้อมูลทั่วไป ไม่ใช่คำปรึกษากฎหมาย · งานโครงสร้างให้ผู้ควบคุมงานยืนยันเสมอ · การติ๊กเป็นการสังเกตของเจ้าของบ้าน ไม่ใช่การรับรองงานหรือการรับมอบงาน"]])
    put("A5", [["✓", "รายการตรวจ", "ดูจากอะไร", "วันที่ตรวจ", "ผู้ตรวจ"]])
    band("A5:E5", GREEN)
    cmd("home.alignCenter", range="A5:E5")
    r, tall = 6, []
    for key in ["ทุกงวด", *range(1, 8), "คืนประกัน"]:
        if key == "ทุกงวด":
            put(f"A{r}", [["ก่อนจ่ายทุกงวด", None, None, None, None]])
        elif key == "คืนประกัน":
            put(f"A{r}", [["คืนเงินประกัน", f"={b.sheet_ref(PAY)}!B{E + 2}", "คืน (บาท)", f"={b.sheet_ref(PAY)}!H{E + 2}", None]])
        else:
            pr = S + key - 1
            put(f"A{r}", [[f"งวด {key}", f"={b.sheet_ref(PAY)}!B{pr}", "จ่ายจริง (บาท)", f"={b.sheet_ref(PAY)}!H{pr}", None]])
        band(f"A{r}:E{r}", INK)
        cmd("home.fillColor", range=f"A{r}", color=YELLOW)
        cmd("home.fontColor", range=f"A{r}", color=INK)
        cmd("home.numberFormat", range=f"D{r}", code=MONEY)
        items = CHECKS[key]
        put(f"A{r + 1}", [["☐", what, how, None, None] for what, how in items])
        tall += [r + 1 + i for i, (what, how) in enumerate(items) if wide(what) > 60 or wide(how) > 33]   # wraps to 2 lines
        cmd("home.alignCenter", range=f"A{r + 1}:A{r + len(items)}")
        r += len(items) + 1
    cmd("home.borders", range=f"A5:E{r - 1}", preset="insideHorizontal", style="thin", color=GREY)
    put(f"A{r + 1}", [["เช็กลิสต์นี้เป็นจุดสังเกตทั่วไปสำหรับเจ้าของบ้าน ไม่แทนการตรวจของวิศวกรหรือผู้ควบคุมงาน ไม่ครอบคลุมทุกงานในสัญญา และการติ๊กไม่ได้แปลว่ายอมรับจุดที่ชำรุด"]])
    cmd("home.fontColor", range="A3", color=MUTED)
    cmd("home.fontColor", range=f"A{r + 1}", color=MUTED)
    cmd("home.italic", range=f"A{r + 1}", on=True)
    cmd("home.fontName", range=f"A1:E{r + 1}", name=font)
    cmd("home.rowHeight", rows=f"6:{r - 1}", height=22)
    cmd("home.wrapText", range=f"B6:C{r - 1}", on=True)   # a long item must not run under ดูจากอะไร (Excel cuts it there)
    for t in tall:
        cmd("home.rowHeight", rows=f"{t}:{t}", height=40)
    for cols, w in [("A:A", 16), ("B:B", 64), ("C:C", 34), ("D:D", 14), ("E:E", 18)]:
        cmd("home.columnWidth", cols=cols, chars=w)
    cmd("view.freezePanes", cell="A6")
    cmd("view.gridlines", on=False)
    cmd("pageLayout.size", paper="A4")
    cmd("pageLayout.orientation", orientation="portrait")
    cmd("pageLayout.scaleToFit", width=1)
    cmd("pageLayout.printTitles", rows="5:5")
    cmd("sheet.tabColor", sheet=CHECK, color=AMBER)
