#!/usr/bin/env python3
"""Build a BOQ workbook (live formulas, summary, chart) from a quantity file.

    python3 build_boq.py <qty.json> --out BOQ.xlsx        # opens in GridCraft, Excel, LibreOffice, Google Sheets
    python3 build_boq.py <qty.json> --jsonl boq.jsonl     # then: gridcraft-cli run --script boq.jsonl --out BOQ.xlsx
    python3 build_boq.py <qty.json> --out T.xlsx --blank  # same rows, no quantities or prices (an empty template)
    python3 build_boq.py <qty.json> --out BOQ.xlsx --numbers  # for Apple Numbers (GridCraft cannot read that file)
    python3 build_boq.py <qty.json> --out BOQ.xlsx --no-instalments  # the BOQ alone: no แบ่งงวด / ตรวจก่อนจ่าย tabs
    An existing --out file is refused (the user may have typed prices into it); add --force to replace it.
    python3 build_boq.py --selftest

Prints the totals computed in Python; the workbook's สรุปราคา sheet must show the same numbers.
The quantity file format is in references/qty-format.md. --out needs openpyxl (python3 -m pip install "openpyxl>=3.1,<4").
"""
import json
import math
import os
import re
import sys
from types import SimpleNamespace
from decimal import Decimal, ROUND_HALF_UP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python3 -I leaves the script's folder off the path
import boq_coverage
import card
import instalments
sys.path.pop(0)   # later imports (copy, openpyxl) must not look in this folder first

# the nuea.ai clip palette (site board): charcoal bands, safety yellow for the instalment and section codes
NAVY, GREEN, SAND, MINT, INK, GREY, AMBER, MUTED = "#1D1D1F", "#1D1D1F", "#ECECEE", "#F5F5F7", "#1D1D1F", "#D2D2D7", "#C4612A", "#86868B"
YELLOW, OK, INPUT = "#FFD60A", "#1F7A4D", "#FFF4C2"   # accent · a passed check · a cell the user may change
BACKUP = "ราคาสำรอง"   # in a priced row's note: the price is from prices/backup_prices.csv, not from a store
ASK = "สืบราคาจากร้านค้าเอง"   # in a row's note: no store searched sells it → the empty price cell is highlighted
UNSEARCHED = "ยังไม่ได้ค้นราคา"   # in a row's note: Chrome was not connected or the search stopped → still to search, counted
ASK_LAB = "ถามผู้รับเหมา"   # in a row's note: the labour list has no line for its work → the empty labour cell is highlighted
# (words in a priced row's note, the ที่มาราคา column's word, what it means). The first match wins: the user's own
# price, then the least sure source, so a note that also names the store product it was worked out from is not "ร้าน"
SOURCES = (("ราคาของผู้ใช้", "ผู้ใช้", "ราคาที่ผู้ใช้ให้มาเอง"),
           ("ราคาประมาณ", "ประมาณ", "ไม่มีแหล่งใดให้ราคาของรายการนี้ จึงใช้ตัวเลขที่ใกล้ที่สุดเท่าที่มี ตามหมายเหตุของแถว ต้องสืบราคาก่อนใช้"),
           (BACKUP, "สำรอง", "ราคาอ้างอิงจากแม่แบบของผู้รับเหมารายหนึ่ง ไม่ใช่ราคาร้าน"),
           ("ราคาประกอบ", "ประกอบ", "รวมจากราคาชิ้นส่วนหรือวัสดุที่ร้านขาย ตามสูตรในหมายเหตุของแถว"),
           ("ราคาขนาดใกล้เคียง", "ใกล้เคียง", "คิดจากสินค้าขนาดใกล้เคียงที่ร้านขาย ตามความยาว พื้นที่ หรือน้ำหนัก"),
           ("ราคาเทียบเท่า", "เทียบเท่า", "ราคาร้านของสินค้าชนิดและขนาดเดียวกัน คนละยี่ห้อหรือรุ่นกับที่แบบระบุ"),
           ("ไทวัสดุ #", "ร้าน", "ราคาร้านของสินค้าตามที่แบบระบุ"),
           ("โฮมสุขภัณฑ์ #", "ร้าน", "ราคาร้านของสินค้าตามที่แบบระบุ"))
NO_SOURCE = "ไม่ระบุ"   # a priced row whose note names no source
ORDER = list(dict.fromkeys(w for _, w, _ in reversed(SOURCES))) + [NO_SOURCE]   # as shown: the store first, the least sure last
ROUGH = "ประมาณ"   # the last rung: a figure of something else, the nearest there is
LAB_EST = "ค่าแรงประมาณ"   # in a note: labour for work the labour list has no line for
ESTIMATE = ("เทียบเท่า", "ใกล้เคียง", "ประกอบ")   # a store price of another product or size than the row names
LOW = "⚠ ความมั่นใจต่ำ"   # in a priced row's note: the conversion crosses a kind or goes far from the priced size
PROMO = re.compile(r"ลด\s*(\d+(?:\.\d+)?)\s*%")   # in a store row's note: the cut from the regular price on the day seen
OLD_RULE = "ราคาปกติ: ร้านลด"   # a 1.7.x note: the row was priced at the regular price, not the one shown
SITE_MIX = re.compile(r"(\d+)\s*ครั้ง\s*ใหญ่สุด\s*(\d+(?:\.\d+)?)")   # a site-mix row of several small pours: count and largest
HEAVY = 0.20   # an instalment above this share of the work is pointed out (an example plan, not a rule)
MONEY = "#,##0.00"
# Thai text needs a Thai font or it sits off the digit baseline in GridCraft
FONT = {"darwin": "Sukhumvit Set", "win32": "Leelawadee UI"}.get(sys.platform, "Noto Sans Thai")
CUSTOMER = "ลูกค้า"   # a row with this in the supplier column is priced but left out of the total
KEY = re.compile(r"ST\d\d[a-z]? (\(no element\)|[A-Za-z0-9_]+)( [^\n]{1,80})?")   # a takeoff.md stage line's head
RATES = {"overhead": 0.05, "profit": 0.10, "vat": 0.07}   # sample defaults: set your own in the file's "rates"
RESERVED = ("สรุปราคา", "ข้อมูลโครงการ", card.SHEET, *instalments.SHEETS)
FORMULA = re.compile("[\\s\u200b-\u200f\u2060\ufeff\u00ad\\x00-\\x1f]*(=|\\+|@|-(?=\\S))")   # what a spreadsheet may read as a formula
HEAD = ["ลำดับ", "รายการ", "ปริมาณ", "หน่วย", "ราคาวัสดุ\n(บาท/หน่วย)", "รวมค่าวัสดุ\n(บาท)", "ค่าแรง\n(บาท/หน่วย)",
        "รวมค่าแรง\n(บาท)", "รวมทั้งสิ้น\n(บาท)", "หมายเหตุ · ที่มาของตัวเลข", "ผู้จัดหา", "ที่มาราคา\nวัสดุ"]


def sheet_ref(name, numbers=False):
    """A sheet name as a formula writes it. Quoted is the default: GridCraft 0.19 to 0.20.0 cannot read a bare Thai name with a
    tone mark (งานโครงสร้าง!F13). Apple Numbers is the opposite: it drops a formula whose quoted Thai name has a tone
    mark or an upper vowel, so --numbers writes a one-word name bare (as Excel itself does: อาคารAผ่อนตรง!G8)."""
    bare = numbers and name.isidentifier() and not re.fullmatch(r"[A-Za-z]{1,3}\d+|[Rr]\d*[Cc]\d*|TRUE|FALSE", name, re.I)
    return name if bare else f"'{name}'"


def r2(x):
    """Half-up to 2 places, like a spreadsheet's ROUND (Python's round() is banker's on the binary value)."""
    return float(Decimal(str(round(x, 9))).quantize(Decimal("0.01"), ROUND_HALF_UP))


def fmt(q):
    return "#,##0" if float(q).is_integer() else "#,##0.00"


def rows_of(d):
    for sheet in d["sheets"]:
        for sec in sheet["sections"]:
            for row in sec["rows"]:
                yield sheet, sec, (list(row) + [None] * 7)[:7]


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _texts(x):
    """Every string anywhere in the file, so none can reach a cell as a formula. A NaN or Infinity is refused here too."""
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError("ตัวเลขในไฟล์ต้องไม่เป็น NaN หรือ Infinity")
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _texts(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _texts(v)


def check(d, units=True):
    """Refuse a quantity file that would build a wrong workbook. Returns the number of item rows. units=False (--blank,
    a form with no quantities to buy) leaves out the buyable-unit check."""
    bad = lambda msg: ValueError(msg)
    if not isinstance(d, dict) or not isinstance(d.get("sheets"), list) or len(d["sheets"]) != 4:
        raise bad("ต้องมี 4 หมวดงานใน sheets (สรุปราคามี 4 แถวหมวด)")
    for t in _texts(d):
        if FORMULA.match(t):
            raise bad(f"ข้อความต้องไม่ขึ้นต้นด้วย = + @ หรือ - ตามด้วยตัวอักษร (ชีตจะอ่านเป็นสูตร): {t[:50]!r}")
    if not isinstance(d.get("project") or {}, dict):
        raise bad("project ต้องเป็น object")
    if any(not isinstance(v, (str, int, float)) for v in (d.get("project") or {}).values()):
        raise bad("ค่าใน project ต้องเป็นข้อความหรือตัวเลข")
    if not _num(d.get("floor_area")) or d["floor_area"] <= 0:
        raise bad("floor_area ต้องเป็นตัวเลขมากกว่า 0 (ใช้คิดราคาต่อ ตร.ม.)")
    rates = d.get("rates") or {}
    if not isinstance(rates, dict) or set(rates) - set(RATES) or any(not _num(v) or not 0 <= v < 1 for v in rates.values()):
        raise bad("rates ใส่ได้แค่ overhead profit vat เป็นเศษส่วน 0 ถึงน้อยกว่า 1 (7% = 0.07)")
    if any(not isinstance(t, str) for t in d.get("notes") or []):
        raise bad("notes ต้องเป็นรายการข้อความ")
    left = d.get("left_out") or {}   # work no model piece stands for, left out on purpose (scripts/boq_coverage.py)
    if not isinstance(left, dict) or any(not isinstance(k, str) or not 0 < len(k) <= 30 or "\n" in k
                                         or not isinstance(v, str) or not v.strip() for k, v in left.items()):
        raise bad('left_out ต้องเป็น {"ชื่องาน": "เหตุผล"}')
    ex = d.get("excluded") or {}   # pieces of the model with no row, each with its reason (scripts/boq_coverage.py)
    if not isinstance(ex, dict) or any(not KEY.fullmatch(k) or not isinstance(v, str) or not v.strip() for k, v in ex.items()):
        raise bad('excluded ต้องเป็น {"STnn element type": "เหตุผล"}')
    for key, width, nums in (("facts", 2, ()), ("key", 4, ()), ("pieces", 6, (2, 4))):
        for row in d.get(key) or []:
            if not isinstance(row, list) or len(row) != width or any(not _num(row[i]) for i in nums) \
                    or any(isinstance(v, (dict, list)) or v is None for v in row):
                raise bad(f"{key}: แต่ละแถวต้องมี {width} ช่อง" + (" ช่องที่ 3 และ 5 เป็นตัวเลข" if nums else "") + f": {row!r}")
    names = []
    for sheet in d["sheets"]:
        if not isinstance(sheet, dict) or not all(isinstance(sheet.get(k), str) and sheet[k].strip() for k in ("name", "title")):
            raise bad("แต่ละหมวดใน sheets ต้องมี name และ title เป็นข้อความ")
        names.append(sheet["name"])
        secs = sheet.get("sections")
        if not isinstance(secs, list) or not secs:
            raise bad(f'หมวดว่าง: {sheet["name"]}')
        for sec in secs:
            if not isinstance(sec, dict) or not all(isinstance(sec.get(k), str) and sec[k].strip() for k in ("code", "name")):
                raise bad(f'หมวดย่อยใน {sheet["name"]} ต้องมี code และ name เป็นข้อความ')
            if not isinstance(sec.get("rows"), list) or not sec["rows"]:
                raise bad(f'หมวดย่อยว่าง: {sec["code"]} {sec["name"]}')   # an empty section makes its SUM wrap
            if any(not isinstance(r, list) or not 3 <= len(r) <= 8 for r in sec["rows"]):
                raise bad(f'แถวใน {sec["code"]} ต้องเป็น [รายการ, ปริมาณ, หน่วย, ราคาวัสดุ, ค่าแรง, หมายเหตุ, ผู้จัดหา, ชิ้นในโมเดล]')
            for r in sec["rows"]:   # the 8th item: the takeoff.md lines ("STnn element type") the row counts
                if len(r) == 8 and r[7] is not None and not (isinstance(r[7], list) and r[7] and all(
                        isinstance(k, str) and KEY.fullmatch(k) for k in r[7])):
                    raise bad(f'ช่องที่ 8 (ชิ้นในโมเดล) ต้องเป็นรายการ "STnn element type" จาก takeoff.md หรือ null: '
                              f'{sec["code"]} {r[0]}')
    low = [n.strip().casefold() for n in names]
    if len(set(low)) != 4 or any(len(n) > 31 or set(n) & set("[]:*?/\\'") or n.strip() in RESERVED for n in names):
        raise bad(f"ชื่อชีตซ้ำ ยาวเกิน 31 ตัว ใช้ชื่อ {RESERVED} หรือมีอักขระที่ชีตไม่รับ: {names}")
    n = 0
    for sheet, sec, (lab, q, u, e, g, note, sup) in rows_of(d):
        where = f'{sec["code"]} {lab}'
        if not isinstance(lab, str) or not lab.strip():
            raise bad(f"ชื่อรายการต้องเป็นข้อความ: {where}")
        for name, v in (("ปริมาณ", q), ("ราคาวัสดุ", e), ("ค่าแรง", g)):
            if v is not None and (not _num(v) or v < 0):
                raise bad(f"{name} ต้องเป็นตัวเลขไม่ติดลบ หรือ null: {where}")
        if q is not None and q <= 0:
            raise bad(f"ปริมาณต้องมากกว่า 0 (ไม่มีในบ้านหลังนี้ให้ลบแถวออก): {where}")
        if any(t is not None and not isinstance(t, str) for t in (u, note)):
            raise bad(f"หน่วยและหมายเหตุต้องเป็นข้อความหรือ null: {where}")
        if sup not in (None, "", CUSTOMER):
            raise bad(f'ช่องผู้จัดหาใส่ได้แค่ "{CUSTOMER}" หรือเว้นว่าง: {where}')
        if "ผสมเอง" in lab and u == "ลบ.ม." and q is not None and q >= 0.5 and not pours_ok(q, note):
            raise bad(f"คอนกรีตผสมเองหน้างานใช้กับการเทที่เล็กกว่า 0.5 ลบ.ม. (ที่ใหญ่กว่าสั่งผสมเสร็จต่อการเท) "
                      f"แถวที่รวมหลายครั้งให้หมายเหตุบอก '<n> ครั้ง ใหญ่สุด <ลบ.ม.>': {where} = {q}")
        if lab.startswith("คอนกรีต") and "ผสมเอง" not in lab and u == "ลบ.ม." and q is not None and abs(q * 2 - round(q * 2)) > 1e-9:
            raise bad(f"คอนกรีตผสมเสร็จสั่งเป็นขั้น 0.5 ลบ.ม.: {where} = {q}")
        n += 1
    units = boq_coverage.unbuyable(d) if units else []   # pieces and m² become the packs, sheets and rolls sold (takeoff-rules.md)
    if units:
        raise bad("แถวที่ซื้อจริงไม่ได้ตามที่เขียน แปลงเป็นแพ็ก แผ่น หรือม้วนของสินค้าที่เลือกก่อน: " + " · ".join(units[:5]))
    return n


def pours_ok(q, note):
    """A site-mix row over 0.5 m³ that its note shows to be several pours, each under 0.5 ("9 ครั้ง ใหญ่สุด 0.29")."""
    m = SITE_MIX.search(note or "")
    return bool(m) and int(m.group(1)) >= 2 and float(m.group(2)) < 0.5 and q <= int(m.group(1)) * float(m.group(2)) + 1e-9


def no_price(d):
    """Rows the total holds no material price for: nothing priced at all, a shop to ask, or a row not searched yet
    (the card's ยังไม่รวม). The words count, not the labour cell: an unsearched row often carries its labour already."""
    return [lab for _, _, (lab, q, u, e, g, note, sup) in rows_of(d)
            if q is not None and e is None and (g is None or ASK in (note or "") or UNSEARCHED in (note or ""))]


def unsearched(d):
    """Rows whose material price is still to be searched (Chrome not connected, or the search stopped)."""
    return [lab for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and e is None and UNSEARCHED in (note or "")]


def promotions(d, least=20):
    """(count, baht) of the priced material rows whose note says the store had cut the price by `least`% or more.
    Only store prices (ไทวัสดุ #) count, and not a 1.7.x row still priced at the regular price (old_rule)."""
    m = [r2(q * e) for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and e is not None and sup != CUSTOMER
         and "ไทวัสดุ #" in (note or "") and OLD_RULE not in (note or "")
         and max((float(x) for x in PROMO.findall(note or "")), default=0) >= least]
    return len(m), sum(m)


PART = re.compile(r"ไทวัสดุ #\d+ ([\d,]+(?:\.\d+)?)(?:/[^\s()+]+)?(?: \(([^()]*)\))?")   # a product, its price, its (day, cut) if any


def promotion_rise(d):
    """Baht the material total would rise by if every store promotion in the notes ended. One product in the note:
    q·price·x/(100 − x). A set built up from parts (ราคาประกอบ, several products in the note): each part's own cut on its
    own price, so a 50% part beside an uncut one does not lift the whole set."""
    total = 0.0
    for _, _, (lab, q, u, e, g, note, sup) in rows_of(d):
        if q is None or e is None or sup == CUSTOMER or "ไทวัสดุ #" not in (note or "") or OLD_RULE in (note or ""):
            continue
        parts = [(float(p.replace(",", "")), max((float(v) for v in PROMO.findall(b)), default=0)) for p, b in PART.findall(note)]
        if "ราคาประกอบ" in note and parts:   # a part with no bracket, or no ลด in it, was not cut
            total += q * sum(p * x / (100 - x) for p, x in parts if 0 < x < 100)
        else:
            x = max((float(v) for v in PROMO.findall(note)), default=0)
            total += q * e * x / (100 - x) if 0 < x < 100 else 0
    return r2(total)


def labour_ask(d):
    """Labels of the rows whose labour the user must ask a builder for (the cell stays empty and is highlighted)."""
    return [lab for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and g is None and ASK_LAB in (note or "")]


def old_rule(d):
    """Labels of the rows a 1.7.x BOQ priced at the regular price ("ราคาปกติ: ร้านลด x% เหลือ <now>"): 1.8.0 prices
    them at the price shown, so they are priced again (their note holds that price) before the total is used."""
    return [lab for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if e is not None and OLD_RULE in (note or "")]


def heavy(shares):
    """[(instalment, share)] of the instalments above HEAVY of the work."""
    return [(i, sh) for i, sh in enumerate(shares, 1) if sh > HEAVY]


def from_backup(d):
    """(count, baht) of the material prices taken from the backup price form."""
    m = [r2(q * e) for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and sup != CUSTOMER and source(e, note) == "สำรอง"]   # an estimate worked out from a form line is ประมาณ
    return len(m), sum(m)


def est_labour(d):
    """(count, baht) of the labour figures whose note says they are an estimate."""
    m = [r2(q * g) for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and g and LAB_EST in (note or "")]
    return len(m), sum(m)


def low_conf(d):
    """(count, baht) of the priced material rows whose note says the price is a low-confidence estimate."""
    m = [r2(q * e) for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and e is not None and sup != CUSTOMER and LOW in (note or "")]
    return len(m), sum(m)


def source(e, note):
    """The ที่มาราคา word of a row: where its material price came from ("" while the price is empty)."""
    if e is None:
        return ""
    return next((word for mark, word, _ in SOURCES if mark in (note or "")), NO_SOURCE)


def by_source(d):
    """{ที่มาราคา word: (rows, baht)} of the priced material rows; the customer's own are left out, as in the total."""
    out = {}
    for _, _, (lab, q, u, e, g, note, sup) in rows_of(d):
        if q is not None and e is not None and sup != CUSTOMER:
            n, baht = out.get(source(e, note), (0, 0.0))
            out[source(e, note)] = (n + 1, r2(baht + r2(q * e)))
    return out


def to_ask(d):
    """(label, labour price) of every row whose material price the user must ask a shop for."""
    return [(lab, g) for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and e is None and ASK in (note or "")]


def unpriced(d):
    return [lab for _, _, (lab, q, u, e, g, note, sup) in rows_of(d) if q is not None and e is None and g is None]


def expected(d):
    """The totals a correct workbook must show, computed here without the spreadsheet."""
    rates = {**RATES, **(d.get("rates") or {})}
    out, sub = {"sheets": []}, 0.0
    for sheet in d["sheets"]:
        mat = lab_ = cust = 0.0
        for sec in sheet["sections"]:
            for row in sec["rows"]:
                lab, q, u, e, g, note, sup = (list(row) + [None] * 7)[:7]
                if q is None:
                    continue
                if sup == CUSTOMER:
                    cust += q * (e or 0)
                elif e is not None:
                    mat += r2(q * e)
                if g is not None:
                    lab_ += r2(q * g)
        out["sheets"].append({"name": sheet["name"], "material": r2(mat), "labour": r2(lab_), "customer": r2(cust)})
        sub += r2(mat) + r2(lab_)
    over, profit = r2(sub * rates["overhead"]), r2(sub * rates["profit"])
    pre = r2(sub + over + profit)
    vat = r2(pre * rates["vat"])
    out.update(subtotal=r2(sub), overhead=over, profit=profit, vat=vat, total=r2(pre + vat),
               per_m2=int(Decimal(str((pre + vat) / d["floor_area"])).quantize(Decimal("1"), ROUND_HALF_UP)))
    return out


def ops(d, blank=False, numbers=False, pay=True):
    """The workbook as a list of (command, params): GridCraft's command names, replayed by write_xlsx too.
    pay=False leaves out the แบ่งงวด and ตรวจก่อนจ่าย tabs (the user asked for the BOQ only, so far)."""
    p = d.get("project") or {}
    title = p.get("title", "ใบประมาณราคา (BOQ)")
    rates = {**RATES, **(d.get("rates") or {})}
    out = []
    ref = lambda name: sheet_ref(name, numbers)

    def cmd(command, **params):
        out.append((command, params))

    def put(rng, values):
        cmd("range.setValues", range=rng, values=values, parse=False)   # keep "1.10" as text, not 1.1

    def band(rng, fill, color="#FFFFFF", bold=True, size=None):
        cmd("home.fillColor", range=rng, color=fill)
        cmd("home.fontColor", range=rng, color=color)
        if bold:
            cmd("home.bold", range=rng, on=True)
        if size:
            cmd("home.fontSize", range=rng, size=size)

    def header_block(sheet_title, last_col):
        put("A1", [[title]])
        cmd("home.mergeAcross", range=f"A1:{last_col}1")
        band(f"A1:{last_col}1", NAVY, size=16)
        put("A2", [[sheet_title]])
        cmd("home.fontSize", range="A2", size=13)
        cmd("home.bold", range="A2", on=True)
        cmd("home.fontColor", range="A2", color=NAVY)
        put("A3", [[p.get("desc", "")]])
        cmd("home.fontColor", range="A3", color=MUTED)
        cmd("home.italic", range="A3", on=True)
        cmd("home.rowHeight", rows="1:1", height=34)
        cmd("home.rowHeight", rows="2:2", height=24)

    F = lambda r: f'=IF($K{r}="{CUSTOMER}","(ลูกค้าจัดหา)",IF(OR($C{r}="",$E{r}=""),"",ROUND($C{r}*$E{r},2)))'
    H = lambda r: f'=IF(OR($C{r}="",$G{r}=""),"",ROUND($C{r}*$G{r},2))'
    # SUM skips text cells; N() and the "--" trick are not understood by every spreadsheet app (Apple Numbers drops them)
    I = lambda r: f'=IF(AND($F{r}="",$H{r}=""),"",SUM($F{r},$H{r}))'
    info_sheet = "ข้อมูลโครงการ"
    has_info = not blank and any(d.get(k) for k in ("facts", "key", "pieces"))   # a blank template carries no house data
    names = [s["name"] for s in d["sheets"]]

    cmd("sheet.rename", name=info_sheet if has_info else "สรุปราคา")
    for i, name in enumerate((["สรุปราคา"] if has_info else []) + (list(instalments.SHEETS) if pay else []) + names):
        cmd("home.insertSheet", name=name, before=i + 1 if has_info else i + 2)

    totals = {}   # sheet → (row of the sheet total, row of the customer-supplied value)
    index = []    # per section: (sheet no, sheet, code, name, total row, [(item label, row, piece keys)]) for the แบ่งงวด tab
    for no, sheet in enumerate(d["sheets"]):
        name = sheet["name"]
        cmd("sheet.activate", sheet=name)
        header_block(sheet["title"], "L")
        put("A5", [HEAD])
        band("A5:L5", GREEN)
        cmd("home.wrapText", range="A5:L5", on=True)
        cmd("home.alignCenter", range="A5:L5")
        cmd("home.alignMiddle", range="A5:L5")
        cmd("home.rowHeight", rows="5:5", height=40)
        r, sec_totals, warn, first_item = 6, [], [], 6
        for sec in sheet["sections"]:
            code, sname = sec["code"], sec["name"]
            put(f"A{r}", [[code, sname]])
            band(f"A{r}:L{r}", SAND, INK)
            cmd("home.fillColor", range=f"A{r}", color=YELLOW)
            cmd("home.alignCenter", range=f"A{r}")
            r += 1
            a = r
            items = [(row[0], a + i, row[7] if len(row) > 7 else None) for i, row in enumerate(sec["rows"])]
            for row in sec["rows"]:
                lab, q, u, e, g, note, sup = (list(row) + [None] * 7)[:7]
                if blank:
                    q = e = g = None
                    note = ""
                put(f"A{r}", [["", "  " + lab, q, u, e, F(r), g, H(r), I(r), note or "", sup or "", "" if sup == CUSTOMER or q is None else source(e, note)]])
                if q is not None:
                    cmd("home.numberFormat", range=f"C{r}", code=fmt(q))
                if (note or "").startswith("⚠") or LOW in (note or ""):
                    warn.append(f"J{r}")
                if q is not None and e is None and ASK in (note or ""):
                    cmd("home.fillColor", range=f"E{r}", color=YELLOW)
                if q is not None and g is None and ASK_LAB in (note or ""):
                    cmd("home.fillColor", range=f"G{r}", color=YELLOW)
                r += 1
            b = r - 1
            put(f"A{r}", [["", f"รวม {code} {sname}", None, None, None, f"=SUM(F{a}:F{b})", None, f"=SUM(H{a}:H{b})",
                           f"=SUM(F{r},H{r})", None, None]])
            band(f"A{r}:L{r}", MINT, INK)
            sec_totals.append(r)
            index.append((no, name, code, sname, r, items))
            r += 2
        last_item = r - 1
        s_sum = lambda col: "=SUM(" + ",".join(f"{col}{t}" for t in sec_totals) + ")"
        put(f"A{r}", [["", f'รวม{sheet["name"]}ทั้งหมด', None, None, None, s_sum("F"), None, s_sum("H"), f"=SUM(F{r},H{r})", None, None]])
        band(f"A{r}:L{r}", GREEN)
        cmd("home.fontSize", range=f"A{r}:L{r}", size=12)
        put(f"A{r+1}", [["", "มูลค่างานที่ลูกค้าจัดหาเอง (ไม่รวมในยอดข้างบน)", None, None, None,
                         f'=SUMPRODUCT(($K{first_item}:$K{last_item}="{CUSTOMER}")*$C{first_item}:$C{last_item}*$E{first_item}:$E{last_item})',
                         None, None, None, None, None]])
        cmd("home.italic", range=f"A{r+1}:L{r+1}", on=True)
        cmd("home.fontColor", range=f"A{r+1}:L{r+1}", color=MUTED)
        totals[name] = (r, r + 1)
        cmd("home.numberFormat", range=f"E6:I{r+1}", code=MONEY)
        cmd("home.borders", range=f"A5:L{r}", preset="insideHorizontal", style="thin", color=GREY)
        for t in sec_totals:   # after the hairlines, so the darker rule over each section total is the one that stays
            cmd("home.borders", range=f"A{t}:L{t}", preset="top", style="thin", color=INK)
        cmd("home.fontColor", range=f"J6:J{r}", color=MUTED)   # where a number came from: there to check, quieter than the money
        for c in warn:
            cmd("home.fontColor", range=c, color=AMBER)
        cmd("home.alignCenter", range=f"L6:L{r}")
        cmd("home.fontName", range=f"A1:L{r+1}", name=FONT)
        cmd("home.rowHeight", rows=f"6:{r+1}", height=22)
        for cols, w in [("A:A", 6), ("B:B", 62), ("C:C", 10), ("D:D", 8), ("E:I", 14), ("J:J", 72), ("K:K", 10), ("L:L", 11)]:
            cmd("home.columnWidth", cols=cols, chars=w)
        cmd("view.freezePanes", cell="C6")
        cmd("view.gridlines", on=False)
        cmd("pageLayout.size", paper="A4")
        cmd("pageLayout.orientation", orientation="landscape")
        cmd("pageLayout.scaleToFit", width=1)
        cmd("pageLayout.printTitles", rows="5:5")
        cmd("sheet.tabColor", sheet=name, color=GREEN)

    # ---- สรุปราคา
    np_rows = [] if blank else unpriced(d)
    ask = [] if blank else to_ask(d)
    todo = [] if blank else unsearched(d)
    no_material = 0 if blank else len(no_price(d))
    cmd("sheet.activate", sheet="สรุปราคา")
    header_block("สรุปราคาค่าก่อสร้าง", "F")
    put("B4", [["เลขที่เอกสาร", p.get("doc_no", "")], ["โครงการ", p.get("name", "")], ["เจ้าของ", p.get("owner", "")],
               ["สถานที่", p.get("place", "")], ["วันที่", p.get("date", "")], ["ผู้ถอดปริมาณ", p.get("by", "")]])
    cmd("home.bold", range="B4:B9", on=True)
    cmd("home.fontColor", range="B4:B9", color=NAVY)
    put("A11", [["ลำดับ", "หมวดงาน", "ค่าวัสดุ (บาท)", "ค่าแรง (บาท)", "รวมราคา (บาท)", "สัดส่วน"]])
    band("A11:F11", GREEN)
    cmd("home.alignCenter", range="A11:F11")
    for i, name in enumerate(names):
        t, r = totals[name][0], 12 + i
        put(f"A{r}", [[str(i + 1), name, f"={ref(name)}!F{t}", f"={ref(name)}!H{t}", f"=SUM(C{r},D{r})", f'=IF($E$16=0,"",E{r}/$E$16)']])
    put("A16", [["", "รวมราคางานก่อสร้าง", "=SUM(C12:C15)", "=SUM(D12:D15)", "=SUM(E12:E15)", '=IF(E16=0,"",1)']])
    band("A16:F16", MINT, INK)
    put("B18", [["ค่าดำเนินการ", rates["overhead"], None, "=ROUND($E$16*C18,2)"], ["กำไรบริหารงาน", rates["profit"], None, "=ROUND($E$16*C19,2)"],
                ["รวมก่อนภาษีมูลค่าเพิ่ม", None, None, "=SUM(E16,E18,E19)"], ["ภาษีมูลค่าเพิ่ม (VAT)", rates["vat"], None, "=ROUND(E20*C21,2)"]])
    put("A22", [["ราคารวมทั้งสิ้น", None, None, None, "=E20+E21", None]])
    band("A22:F22", NAVY, size=13)
    cmd("home.rowHeight", rows="22:22", height=30)
    cmd("home.rowHeight", rows="11:11", height=26)
    put("A23", [["", "(ตัวอักษร)", "=BAHTTEXT(E22)"]])
    cmd("home.mergeAcross", range="C23:F23")
    cmd("home.italic", range="C23", on=True)
    put("B24", [["พื้นที่ใช้สอย", None if blank else d["floor_area"], "ตร.ม."], ["ราคาต่อตารางเมตร", '=IF(C24=0,"",ROUND(E22/C24,0))', "บาท/ตร.ม."]])
    if no_material:
        put("E25", [[f"⚠ ยังไม่รวม {no_material} รายการที่ไม่มีราคา"]])
        cmd("home.fontColor", range="E25", color=AMBER)
    cmd("home.bold", range="B25:C25", on=True)
    put("B26", [["มูลค่าที่ลูกค้าจัดหาเอง (ไม่รวมในยอด)", "=SUM(" + ",".join(f"{ref(n)}!F{totals[n][1]}" for n in names) + ")", "บาท"]])
    notes = [] if blank else list(d.get("notes") or [])
    notes = ["เอกสารนี้เป็นใบประมาณราคาเบื้องต้นจากโมเดล 3 มิติ ปริมาณและราคาเป็นค่าประมาณ ยังไม่ผ่านการตรวจของวิศวกรหรือผู้ประมาณราคา (QS) "
             "ไม่ใช่ใบเสนอราคาและไม่ใช่เอกสารประกอบสัญญาจนกว่าผู้รับผิดชอบจะตรวจและลงนาม"] + notes
    if no_material:   # the same count as the card's
        notes.append(f"ยังไม่มีราคา {no_material} รายการ (ไม่มีทั้งค่าวัสดุและค่าแรง {len(np_rows)} · มีแต่ค่าแรง {no_material - len(np_rows)}) ยอดรวมและราคาต่อ ตร.ม. จึงยังต่ำกว่าจริง · แถว ⚠ คือค่าประมาณหรือแบบยังไม่ระบุ")
    if todo:
        notes.append(f"ยังไม่ได้ค้นราคาวัสดุ {len(todo)} แถว (หมายเหตุขึ้นต้น ⚠ {UNSEARCHED}: ไม่ได้ต่อ Claude in Chrome หรือค้นค้างไว้) "
                     "ยอดรวมยังไม่รวมค่าวัสดุของแถวเหล่านี้ ให้ค้นราคาให้ครบแล้วสร้างไฟล์ใหม่ (นับเมื่อสร้างไฟล์)")
    if ask:
        notes.append(f"ช่องราคาวัสดุที่ระบายสีเหลือง {len(ask)} ช่อง: ร้านที่ค้นไม่มีสินค้านี้ หรือไม่ใช่สินค้าหน้าร้าน ให้{ASK} แล้วพิมพ์ราคาลงในช่องนั้น "
                     "ยอดรวมยังไม่รวมค่าวัสดุของช่องเหล่านี้ (นับเมื่อสร้างไฟล์ พิมพ์ราคาแล้วยอดรวมรวมให้เอง สีและข้อความนี้ไม่เปลี่ยน)")
    nb, sb = (0, 0) if blank else from_backup(d)
    if nb:
        notes.append(f"ราคาวัสดุ {nb} แถว (รวม {sb:,.2f} บาทก่อนค่าดำเนินการ) เป็น{BACKUP}ของ Skill: ราคาอ้างอิงจากแม่แบบของผู้รับเหมารายหนึ่ง "
                     f"ไม่ใช่ราคาร้านและไม่ใช่ใบเสนอราคา ดูหมายเหตุของแถวที่มีคำว่า {BACKUP} แล้วสืบราคาจริงมาพิมพ์ทับก่อนใช้ (นับเมื่อสร้างไฟล์)")
    src = {} if blank else by_source(d)
    est = [src[w] for w in ESTIMATE if w in src]
    if est:
        notes.append(f"ราคาวัสดุ {sum(n for n, _ in est)} แถว (รวม {sum(b for _, b in est):,.2f} บาทก่อนค่าดำเนินการ) คิดจากสินค้าอื่นหรือขนาดอื่นที่ร้านขาย "
                     f"({' '.join(w for w in ESTIMATE if w in src)} ในคอลัมน์ที่มาราคา): ไม่ใช่ราคาของสินค้าตามแบบ ไม่ใช่ใบเสนอราคา และไม่ได้แนะนำให้เปลี่ยนสเปก "
                     "ขอราคาจริงมาพิมพ์ทับก่อนใช้ (นับเมื่อสร้างไฟล์)")
    if ROUGH in src:
        notes.append(f"ราคาวัสดุ {src[ROUGH][0]} แถว (รวม {src[ROUGH][1]:,.2f} บาทก่อนค่าดำเนินการ) เป็นราคาประมาณ ({ROUGH} ในคอลัมน์ที่มาราคา): "
                     "ไม่มีแหล่งใดให้ราคาของรายการนั้นตรงตามแบบ จึงใช้ตัวเลขที่ใกล้ที่สุดเท่าที่มี ตามที่หมายเหตุของแถวบอก "
                     "ราคาจริงอาจต่างจากนี้ แถวที่ติด ⚠ อาจต่างมาก "
                     "สืบราคาจริงมาพิมพ์ทับก่อนใช้ (นับเมื่อสร้างไฟล์)")
    npr, spr = (0, 0) if blank else promotions(d)
    if npr:
        notes.append(f"ราคาวัสดุ {npr} แถว (รวม {spr:,.2f} บาทก่อนค่าดำเนินการ) เป็นราคาที่ร้านลดตั้งแต่ 20% ในวันที่เห็นราคา "
                     "ดูคำว่า ลด ในหมายเหตุของแถว ราคาอาจสูงขึ้นเมื่อหมดโปรโมชัน (นับเมื่อสร้างไฟล์)")
    rise = 0 if blank else promotion_rise(d)
    if rise:
        notes.append(f"ถ้าโปรโมชันทุกรายการในหมายเหตุหมด (ทุกระดับการลด) ค่าวัสดุจะสูงขึ้นราว {rise:,.2f} บาทก่อนค่าดำเนินการ (นับเมื่อสร้างไฟล์)")
    nla = [] if blank else labour_ask(d)
    if nla:
        notes.append(f"ช่องค่าแรงที่ระบายสีเหลือง {len(nla)} ช่อง: บัญชีค่าแรงไม่มีงานนั้น ให้{ASK_LAB}แล้วพิมพ์ลงในช่อง "
                     "ยอดรวมยังไม่รวมค่าแรงของช่องเหล่านี้ (นับเมื่อสร้างไฟล์)")
    ne, se = (0, 0) if blank else est_labour(d)
    if ne:
        notes.append(f"ค่าแรง {ne} แถว (รวม {se:,.2f} บาทก่อนค่าดำเนินการ) มีคำว่า {LAB_EST} ในหมายเหตุ: บัญชีค่าแรงที่มากับ Skill ไม่มีงานนั้น "
                     "จึงใช้อัตราของงานที่ใกล้ที่สุดในบัญชี หรือร้อยละ 30 ของค่าวัสดุ ตามที่หมายเหตุของแถวบอก ค่าแรงจริงอาจต่างจากนี้มาก "
                     "ถามค่าแรงจากผู้รับเหมามาพิมพ์ทับก่อนใช้ (นับเมื่อสร้างไฟล์)")
    nl, sl = (0, 0) if blank else low_conf(d)
    if nl:
        notes.append(f"ราคาวัสดุ {nl} แถว (รวม {sl:,.2f} บาทก่อนค่าดำเนินการ) มีคำว่า {LOW} ในหมายเหตุ: คิดข้ามชนิดหรือไกลจากขนาดที่มีราคา "
                     "ราคาจริงอาจต่างจากนี้มาก ขอราคาผู้ขายก่อนใช้ (นับเมื่อสร้างไฟล์)")
    put("A28", [["หมายเหตุ"]] + [[f"{i}. {t}"] for i, t in enumerate(notes, 1)])
    cmd("home.bold", range="A28", on=True)
    cmd("home.fontColor", range=f"A29:A{28 + len(notes)}", color=MUTED)
    t0 = 30 + len(notes)
    if set(src) - {NO_SOURCE}:   # a BOQ whose notes name no source gets no table
        what = {**{w: m for _, w, m in SOURCES}, NO_SOURCE: "หมายเหตุของแถวไม่ได้บอกที่มาของราคา"}
        put(f"B{t0}", [["ที่มาราคาวัสดุ (นับเมื่อสร้างไฟล์)", "จำนวนแถว", "ค่าวัสดุ (บาท)", "ความหมาย"]]
            + [[w, src[w][0], src[w][1], what[w]] for w in ORDER if w in src])
        band(f"B{t0}:E{t0}", SAND, INK)
        cmd("home.numberFormat", range=f"C{t0 + 1}:C{t0 + len(src)}", code="#,##0")
        cmd("home.numberFormat", range=f"D{t0 + 1}:D{t0 + len(src)}", code=MONEY)
        cmd("home.fontName", range=f"A{t0}:I{t0 + len(src)}", name=FONT)
    put("H11", [["หมวดงาน", "บาท"]] + [[n, f"=E{12+i}"] for i, n in enumerate(names)])
    cmd("home.numberFormat", range="C12:E22", code=MONEY)
    cmd("home.numberFormat", range="F12:F16", code="0.0%")
    cmd("home.numberFormat", range="C18:C21", code="0%" if all(abs(v * 100 - round(v * 100)) < 1e-9 for v in rates.values()) else "0.0%")
    cmd("home.numberFormat", range="C24", code="#,##0.00")
    cmd("home.numberFormat", range="C25", code="#,##0")
    cmd("home.numberFormat", range="C26", code=MONEY)
    cmd("home.numberFormat", range="I12:I15", code="#,##0")
    cmd("home.borders", range="A11:F22", preset="insideHorizontal", style="thin", color=GREY)
    put("G12", [[f'=IF($E$16=0,"",REPT("█",ROUND(E{r}/$E$16*20,0)))'] for r in range(12, 16)])
    cmd("home.fontColor", range="G12:G15", color=INK)
    cmd("insert.chart", range="H11:I15", type="doughnut", title="สัดส่วนค่าก่อสร้างตามหมวด", at="H17", width=460, height=300)
    cmd("home.alignCenter", range="A12:A15")
    band("H11:I11", SAND, INK)
    cmd("home.borders", range="H11:I15", preset="insideHorizontal", style="thin", color=GREY)
    cmd("home.fontName", range=f"A1:I{28 + len(notes)}", name=FONT)
    for cols, w in [("A:A", 14), ("B:B", 36), ("C:E", 16), ("F:F", 10), ("G:G", 24), ("H:H", 22), ("I:I", 14)]:
        cmd("home.columnWidth", cols=cols, chars=w)
    cmd("view.gridlines", on=False)
    cmd("sheet.tabColor", sheet="สรุปราคา", color=NAVY)

    # ---- ข้อมูลโครงการ (only when the file brings facts, key quantities or per-piece rows)
    if has_info:
        facts, key, pieces = d.get("facts") or [], d.get("key") or [], d.get("pieces") or []
        cmd("sheet.activate", sheet=info_sheet)
        header_block("ข้อมูลโครงการและสเปกงานก่อสร้าง", "F")
        r = 5
        if facts:
            put(f"A{r}", [["ข้อมูลอาคาร", ""]] + [list(f) for f in facts])
            band(f"A{r}:F{r}", GREEN)
            cmd("home.mergeAcross", range=f"A{r}:F{r}")
            for i in range(r + 1, r + 1 + len(facts)):
                cmd("home.mergeAcross", range=f"B{i}:F{i}")
            cmd("home.bold", range=f"A{r+1}:A{r+len(facts)}", on=True)
            cmd("home.fontColor", range=f"A{r+1}:A{r+len(facts)}", color=NAVY)
            r += len(facts) + 2
        if key:
            put(f"A{r}", [["ปริมาณหลักทั้งหลัง", "", "", ""]])
            band(f"A{r}:F{r}", GREEN)
            cmd("home.mergeAcross", range=f"A{r}:F{r}")
            put(f"A{r+1}", [["รายการ", "ปริมาณ", "หน่วย", "รายละเอียด"]])
            band(f"A{r+1}:F{r+1}", SAND, INK)
            put(f"A{r+2}", [list(x) for x in key])
            for i, row in enumerate(key):
                cmd("home.mergeAcross", range=f"D{r+2+i}:F{r+2+i}")
                if isinstance(row[1], (int, float)):
                    cmd("home.numberFormat", range=f"B{r+2+i}", code=fmt(row[1]))
            cmd("home.alignLeft", range=f"B{r+2}:B{r+1+len(key)}")
            cmd("home.bold", range=f"B{r+2}:B{r+1+len(key)}", on=True)
            cmd("home.borders", range=f"A{r+1}:F{r+1+len(key)}", preset="insideHorizontal", style="thin", color=GREY)
            r += len(key) + 3
        if pieces:
            put(f"A{r}", [["ถอดต่อชิ้น × จำนวน"]])
            band(f"A{r}:F{r}", GREEN)
            cmd("home.mergeAcross", range=f"A{r}:F{r}")
            put(f"A{r+1}", [["งาน", "รายละเอียดต่อชิ้น", "ต่อชิ้น", "หน่วย", "จำนวน", "รวม"]])
            band(f"A{r+1}:F{r+1}", SAND, INK)
            put(f"A{r+2}", [[w, det, per, unit, n, f"=ROUND(C{r+2+i}*E{r+2+i},2)"] for i, (w, det, per, unit, n, nu) in enumerate(pieces)])
            cmd("home.numberFormat", range=f"C{r+2}:C{r+1+len(pieces)}", code="#,##0.000#")
            cmd("home.numberFormat", range=f"F{r+2}:F{r+1+len(pieces)}", code="#,##0.00")
            for i, row in enumerate(pieces):
                cmd("home.numberFormat", range=f"E{r+2+i}", code=fmt(row[4]))
            cmd("home.bold", range=f"F{r+2}:F{r+1+len(pieces)}", on=True)
            cmd("home.borders", range=f"A{r+1}:F{r+1+len(pieces)}", preset="insideHorizontal", style="thin", color=GREY)
            r += len(pieces) + 3
        cmd("home.fontName", range=f"A1:F{r}", name=FONT)
        for cols, w in [("A:A", 30), ("B:B", 58), ("C:C", 12), ("D:D", 12), ("E:E", 12), ("F:F", 14)]:
            cmd("home.columnWidth", cols=cols, chars=w)
        cmd("pageLayout.size", paper="A4")
        cmd("pageLayout.orientation", orientation="landscape")
        cmd("pageLayout.scaleToFit", width=1)
        cmd("view.gridlines", on=False)
        cmd("sheet.tabColor", sheet=info_sheet, color=NAVY)

    # ---- แบ่งงวด and ตรวจก่อนจ่าย (scripts/instalments.py)
    ns = SimpleNamespace(**{**globals(), "sheet_ref": ref})
    if pay:
        instalments.ops(ns, cmd, put, band, header_block, index)
    card.ops(ns, cmd, put, band, header_block, names, pay=pay)
    cmd("sheet.activate", sheet=card.SHEET)
    return out


def write_jsonl(op_list, path):
    with open(path, "w", encoding="utf-8") as fh:
        for command, params in op_list:
            fh.write(json.dumps({"command": command, "params": params}, ensure_ascii=False) + "\n")


def write_xlsx(op_list, path):
    """Replay the commands with openpyxl. An unknown command is an error, so the two outputs cannot drift apart."""
    from copy import copy
    from openpyxl import Workbook
    from openpyxl.chart import DoughnutChart, LineChart, Reference
    from openpyxl.styles import Alignment, Border, PatternFill, Side
    from openpyxl.utils import get_column_letter, range_boundaries
    from openpyxl.utils.cell import column_index_from_string

    wb = Workbook()
    ws = wb.active
    rgb = lambda c: "FF" + c.lstrip("#").upper()

    def cells(rng):
        c1, ra, c2, rb = range_boundaries(rng)
        return [ws.cell(row=r, column=c) for r in range(ra, rb + 1) for c in range(c1, c2 + 1)]

    def font(rng, **kw):
        for c in cells(rng):
            f = copy(c.font)
            for k, v in kw.items():
                setattr(f, k, v)
            c.font = f

    def align(rng, **kw):
        for c in cells(rng):
            a = copy(c.alignment)
            for k, v in kw.items():
                setattr(a, k, v)
            c.alignment = a

    def span(s, to_int):   # "5:7" → [5, 6, 7] · "E:I" → [5..9]
        a, b = (s.split(":") + [s])[:2]
        return range(to_int(a), to_int(b) + 1)

    for command, p in op_list:
        if command == "sheet.rename":
            ws.title = p["name"]
        elif command == "home.insertSheet":
            wb.create_sheet(p["name"], p["before"] - 1)
        elif command == "sheet.activate":
            ws = wb[p["sheet"]]
            wb.active = wb.index(ws)
        elif command == "range.setValues":
            c0, r0, _, _ = range_boundaries(p["range"])
            for i, row in enumerate(p["values"]):
                for j, v in enumerate(row):
                    if v is not None and v != "":
                        ws.cell(row=r0 + i, column=c0 + j, value=v)
        elif command == "home.fillColor":
            for c in cells(p["range"]):
                c.fill = PatternFill("solid", fgColor=rgb(p["color"]))
        elif command == "home.fontColor":
            font(p["range"], color=rgb(p["color"]))
        elif command == "home.bold":
            font(p["range"], b=p["on"])
        elif command == "home.italic":
            font(p["range"], i=p["on"])
        elif command == "home.fontSize":
            font(p["range"], sz=p["size"])
        elif command == "home.fontName":
            font(p["range"], name=p["name"])
        elif command == "home.wrapText":
            align(p["range"], wrap_text=p["on"])
        elif command in ("home.alignCenter", "home.alignLeft"):
            align(p["range"], horizontal=command[10:].lower())
        elif command == "home.alignMiddle":
            align(p["range"], vertical="center")
        elif command == "home.mergeAcross":
            c1, ra, c2, rb = range_boundaries(p["range"])
            for r in range(ra, rb + 1):
                ws.merge_cells(start_row=r, start_column=c1, end_row=r, end_column=c2)
        elif command == "home.borders":
            side = Side(style=p.get("style", "thin"), color=rgb(p["color"]) if p.get("color") else None)
            c1, ra, c2, rb = range_boundaries(p["range"])
            preset = p["preset"]
            if preset not in ("all", "top", "bottom", "topBottom", "insideHorizontal"):
                raise ValueError(f"build_boq: no xlsx writer for border preset {preset}")
            for c in cells(p["range"]):
                b = copy(c.border)
                top = side if preset == "all" or (preset in ("top", "topBottom") and c.row == ra) else b.top
                bottom = side if preset == "all" or (preset in ("bottom", "topBottom") and c.row == rb) \
                    or (preset == "insideHorizontal" and c.row < rb) else b.bottom
                lr = preset == "all"
                c.border = Border(top=top, bottom=bottom, left=side if lr else b.left, right=side if lr else b.right)
        elif command == "home.rowHeight":
            for r in span(p["rows"], int):
                ws.row_dimensions[r].height = p["height"]
        elif command == "home.columnWidth":
            for c in span(p["cols"], column_index_from_string):
                ws.column_dimensions[get_column_letter(c)].width = p["chars"]
        elif command == "home.numberFormat":
            for c in cells(p["range"]):
                c.number_format = p["code"]
        elif command == "view.freezePanes":
            ws.freeze_panes = p["cell"]
        elif command == "view.gridlines":
            ws.sheet_view.showGridLines = p["on"]
        elif command == "sheet.tabColor":
            wb[p["sheet"]].sheet_properties.tabColor = rgb(p["color"])
        elif command == "pageLayout.size":
            ws.page_setup.paperSize = {"A4": 9, "A3": 8, "Letter": 1}[p["paper"]]
        elif command == "pageLayout.orientation":
            ws.page_setup.orientation = p["orientation"]
        elif command == "pageLayout.scaleToFit":
            ws.sheet_properties.pageSetUpPr.fitToPage = True
            ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = p["width"], 0
        elif command == "pageLayout.printTitles":
            ws.print_title_rows = p["rows"]
        elif command == "insert.chart":
            c1, ra, c2, rb = range_boundaries(p["range"])
            ch = {"doughnut": DoughnutChart, "line": LineChart}[p["type"]]()
            ch.title = p["title"]
            ch.add_data(Reference(ws, min_col=c1 + 1 if p["type"] == "line" else c2, max_col=c2, min_row=ra, max_row=rb), titles_from_data=True)
            if p["type"] == "line":
                ch.y_axis.number_format, ch.y_axis.scaling.min = "0%", 0
                ch.x_axis.delete = ch.y_axis.delete = False   # openpyxl 3.1 hides both axes unless told
            ch.set_categories(Reference(ws, min_col=c1, min_row=ra + 1, max_row=rb))
            ch.width, ch.height = p["width"] / 37.8, p["height"] / 37.8   # px → cm
            ws.add_chart(ch, p["at"])
        else:
            raise ValueError(f"build_boq: no xlsx writer for {command}")
    wb.save(path)


def selftest():
    import os
    import tempfile
    from openpyxl import load_workbook
    row = lambda *a: list(a)
    d = {"project": {"title": "BOQ ทดสอบ", "name": "บ้านทดสอบ"}, "floor_area": 50,
         "sheets": [{"name": n, "title": f"หมวดที่ {i} : {n}", "sections": [{"code": f"{i}.10", "name": "ทดสอบ", "rows": [
             row("คอนกรีต St.240 ksc", 4.5, "ลบ.ม.", 2000, None, "0.30 × 14 = 4.2 → 4.5"),
             row("ค่าแรง", 86.99, "ตร.ม.", None, 500, ""),
             row("สีเจ้าของจัดหา", 2, "ถัง", 2000, 100, "⚠ ประมาณ", CUSTOMER),
             row("ยังไม่มีราคา", 3, "ชุด", None, None, "⚠ ไทวัสดุไม่มี " + ASK)]}]}
             for i, n in enumerate(["งานโครงสร้าง", "งานสถาปัตยกรรม", "งานสุขาภิบาล", "งานระบบไฟฟ้า"], 1)]}
    assert check(d) == 16 and len(unpriced(d)) == 4 and len(to_ask(d)) == 4
    e = expected(d)
    # per sheet: material 4.5×2000 = 9,000 · labour 86.99×500 + 2×100 = 43,695 · customer paint 2×2000 kept apart
    assert e["sheets"][0] == {"name": "งานโครงสร้าง", "material": 9000.0, "labour": 43695.0, "customer": 4000.0}, e["sheets"][0]
    # 4 sheets = 210,780 · +5% 10,539 · +10% 21,078 = 242,397 · VAT 7% 16,967.79
    assert e["subtotal"] == 210780.0 and e["overhead"] == 10539.0 and e["profit"] == 21078.0 and e["vat"] == 16967.79, e
    assert e["total"] == 259364.79 and e["per_m2"] == 5187, e
    assert expected({**d, "rates": {"overhead": 0.03}})["overhead"] == 6323.4
    assert r2(17.18 * 0.25) == 4.30 and r2(2.675) == 2.68
    one = lambda r, **kw: {**d, **kw, "sheets": [{**d["sheets"][0], "sections": [{"code": "1", "name": "x", "rows": [r]}]}] + d["sheets"][1:]}
    sheet0 = lambda **kw: {**d, "sheets": [{**d["sheets"][0], **kw}] + d["sheets"][1:]}
    for bad in ({**d, "sheets": d["sheets"][:3]}, {**d, "floor_area": 0}, {**d, "rates": {"vat": 7}}, {**d, "rates": {"tax": 0.07}},
                one(row("คอนกรีต", 4.2, "ลบ.ม.", 1, None, "")), one(row("=HYPERLINK(1)", 1, "ชุด", 1, None, "")),
                one(row("a", "=1+1", "ชุด", 1, None, "")), one(row("a", 0, "ชุด", 1, None, "")), one(row("a", 1, "ชุด", -5, None, "")),
                one(row("a", 1, "ชุด", 1, None, "@SUM(1)")), one(row("a", 1, "ชุด", 1, None, "--1+1")), one(row("a", 1, "ชุด", 1, None, "-@SUM(1)")),
                one(row("a", 1, "ชุด", 1, None, "\u200b=1")), one(row("a", 1, "=1", 1, None, "")), one(row("a", 1, "ชุด", 1, None, "", "ผู้รับเหมา")),
                one(row("a", 1, "ชุด", float("nan"), None, "")), one(row("a", 1, "ชุด", 1, None, 5)),
                {**d, "project": {"owner": '=HYPERLINK("http://x","ดู")'}}, {**d, "key": [["ก", float("inf"), "ชุด", ""]]}, {**d, "notes": ["+1+1"]}, {**d, "facts": [["ก", "=1"]]},
                {**d, "facts": [["ก"]]}, {**d, "pieces": [["ก", "ข", "0.3", "ลบ.ม.", 14, "หลุม"]]}, {**d, "key": [["ก", 1, "ชุด"]]},
                sheet0(name="สรุปราคา"), sheet0(name="งานสถาปัตยกรรม"), sheet0(name=" "), sheet0(title="=1"), sheet0(sections=[]),
                sheet0(sections=[{"code": "=1", "name": "x", "rows": [row("a", 1, "ชุด", 1, None, "")]}]),
                sheet0(sections=[{"code": "1", "name": "x", "rows": []}])):
        try:
            check(bad)
        except ValueError:
            continue
        raise AssertionError(f"check() should refuse this file: {str(bad)[:200]}")
    assert check({**d, "project": None, "rates": None, "notes": None, "sheets": d["sheets"]}) == 16
    asked = ops(one(row("มีค่าแรงแล้ว", 1, "ชุด", None, 50, "⚠ " + ASK)))   # 3 rows with no price at all + this one with labour only
    assert any(c == "range.setValues" and q["range"] == "E25" and "ยังไม่รวม 4 " in q["values"][0][0] for c, q in asked)
    yellow = lambda o: sum(1 for c, q in o if c == "home.fillColor" and q["color"] == YELLOW and q["range"].startswith("E"))
    assert yellow(asked) == 4 and yellow(ops(one(row("มีราคาแล้ว", 1, "ชุด", 9, None, "เคย" + ASK)))) == 3   # a priced row is never highlighted
    backed = one(row("ราคาจากฟอร์ม", 2, "ชุด", 100, None, "⚠ ไทวัสดุไม่มี · " + BACKUP + ": ทดสอบ 100/ชุด"))
    assert from_backup(backed) == (1, 200) and from_backup(d) == (0, 0) and yellow(ops(backed)) == 3
    assert any(c == "range.setValues" and any(BACKUP in str(v[0]) and "1 แถว" in str(v[0]) for v in q["values"]) for c, q in ops(backed))
    assert from_backup(one(row("ลูกค้าจัดหา", 2, "ชุด", 100, None, BACKUP, CUSTOMER))) == (0, 0)
    assert [source(e, n) for e, n in ((None, BACKUP), (5, "วัดจากแบบ"), (5, "ไทวัสดุ #60 12/ตัว"), (5, "ราคาเทียบเท่า: ไทวัสดุ #60 12/ตัว"),
                                      (5, "ราคาขนาดใกล้เคียง: ราคาเทียบเท่า ไทวัสดุ #60"), (5, "ราคาประกอบ: ไทวัสดุ #1 + " + BACKUP),
                                      (5, "ราคาประกอบ: ก ไทวัสดุ #1 12 + ข ไทวัสดุ #2 3"),
                                      (5, "ไทวัสดุ #60 · ราคาของผู้ใช้ (ไฟล์เก่า)"),
                                      (5, "ราคาประมาณ: " + BACKUP + " ก 100/ตร.ม. · " + LOW))] == ["", NO_SOURCE, "ร้าน", "เทียบเท่า", "ใกล้เคียง", "สำรอง", "ประกอบ", "ผู้ใช้", ROUGH]
    assert by_source(d) == {NO_SOURCE: (4, 36000.0)} and by_source(backed) == {"สำรอง": (1, 200.0), NO_SOURCE: (3, 27000.0)}, by_source(backed)
    table = lambda o: [q["values"] for c, q in o if c == "range.setValues" and str(q["values"][0][0]).startswith("ที่มาราคาวัสดุ")]
    assert not table(ops(d)) and [v[:3] for v in table(ops(backed))[0][1:]] == [["สำรอง", 1, 200.0], [NO_SOURCE, 3, 27000.0]]
    at = lambda o, head: next(q for c, q in o if c == "range.setValues" and str(q["values"][0][0]).startswith(head))
    for case in (backed, one(row("ชุดประกอบ", 2, "ชุด", 100, None, "ราคาประกอบ: ก ไทวัสดุ #1 60 + ข ไทวัสดุ #2 40 · " + LOW + ": ทดสอบ"))):
        o = ops(case)   # the table sits one empty row under the last note, and its baht add up to the material total
        assert at(o, "ที่มาราคาวัสดุ")["range"] == f'B{29 + len(at(o, "หมายเหตุ")["values"])}', at(o, "ที่มาราคาวัสดุ")["range"]
        assert r2(sum(b for _, b in by_source(case).values())) == r2(sum(sh["material"] for sh in expected(case)["sheets"]))
    mixed = [v[0] for v in at(o, "หมายเหตุ")["values"]]
    assert by_source(case)["ประกอบ"] == (1, 200.0) and low_conf(case) == (1, 200) and low_conf(d) == (0, 0)
    assert any("1 แถว" in t and "ไม่ใช่ราคาของสินค้าตามแบบ" in t for t in mixed) and any(LOW in t for t in mixed)
    assert not any("ไม่ใช่ราคาของสินค้าตามแบบ" in v[0] for v in at(ops(backed), "หมายเหตุ")["values"])
    rough = one(row("ปูนทรายปรับระดับ", 2, "ตร.ม.", 100, None, "ราคาประมาณ: " + BACKUP + " งานปรับพื้น 100/ตร.ม. · " + LOW + ": อาจรวมค่าแรง"))
    assert by_source(rough)[ROUGH] == (1, 200.0) and any("เป็นราคาประมาณ" in v[0] and "1 แถว" in v[0] for v in at(ops(rough), "หมายเหตุ")["values"])
    assert from_backup(rough) == (0, 0), "an estimate worked out from a form line is not counted as a backup price"
    lab_est = one(row("ถังบำบัด", 2, "ชุด", 100, 30, LAB_EST + ": 30% ของค่าวัสดุ"))
    assert est_labour(lab_est) == (1, 60.0) and est_labour(rough) == (0, 0)
    for lab in (0, None):   # the words alone count nothing: a labour of 0 or an empty one is not an estimate
        assert est_labour(one(row("ถัง", 2, "ชุด", 100, lab, LAB_EST + ": 30% ของค่าวัสดุ"))) == (0, 0)
    assert est_labour(one(row("ถัง", 2, "ชุด", 100, 30, LAB_EST, CUSTOMER))) == (1, 60.0)   # the owner's material, the builder's labour
    assert any(LAB_EST in v[0] and "1 แถว" in v[0] for v in at(ops(lab_est), "หมายเหตุ")["values"])
    assert from_backup(one(row("ยังว่าง", 2, "ชุด", None, None, BACKUP))) == (0, 0)
    both = one(row("ว่างและให้สืบ", 2, "ชุด", None, None, "⚠ " + ASK + " เคยดู" + BACKUP))
    assert from_backup(both) == (0, 0) and yellow(ops(both)) == 4   # an empty price is never a backup price
    assert check(one(row("ระดับ -0.50 ถึง +0.60", 1, "ชุด", 1, None, "- ไม่มี", ""))) == 13   # only a leading formula sign is refused
    with tempfile.TemporaryDirectory() as tmp:
        x, j = os.path.join(tmp, "t.xlsx"), os.path.join(tmp, "t.jsonl")
        write_xlsx(ops(backed), x)   # the source table in a real file: under the notes, on the summary tab
        t = load_workbook(x)["สรุปราคา"]
        hit = [c.row for c in t["B"] if str(c.value or "").startswith("ที่มาราคาวัสดุ")]
        assert len(hit) == 1 and t[f"B{hit[0] + 1}"].value == "สำรอง" and t[f"D{hit[0] + 1}"].value == 200 and t[f"A{hit[0] - 1}"].value is None
        write_xlsx(ops(d), x)
        write_jsonl(ops(d), j)
        wb = load_workbook(x)
        assert wb.sheetnames == ["การ์ดบ้าน", "สรุปราคา", "แบ่งงวด", "ตรวจก่อนจ่าย", "งานโครงสร้าง", "งานสถาปัตยกรรม", "งานสุขาภิบาล", "งานระบบไฟฟ้า"], wb.sheetnames
        assert wb.active.title == "การ์ดบ้าน" and wb["การ์ดบ้าน"]["A6"].value == "='สรุปราคา'!E22" and wb["การ์ดบ้าน"]["G6"].value == "=IF(LEFT('แบ่งงวด'!E6,1)=\"⚠\",\"⚠ ดูแท็บแบ่งงวด\",'แบ่งงวด'!E6)" and wb["แบ่งงวด"]["E6"].value.startswith('=IF(COUNTIF(K13:K19,"⚠*")')
        assert wb["การ์ดบ้าน"]["F9"].value.startswith('=IF(ISNUMBER(\'สรุปราคา\'!F12),REPT("█"') and "░" not in wb["การ์ดบ้าน"]["F9"].value and wb["การ์ดบ้าน"]["H18"].value == "='แบ่งงวด'!H19"
        ws = wb["งานโครงสร้าง"]
        assert ws["A6"].value == "1.10" and ws["C7"].value == 4.5 and ws["F7"].value.startswith("=IF($K7="), (ws["A6"].value, ws["F7"].value)
        assert ws["F11"].value == "=SUM(F7:F10)" and ws["K9"].value == CUSTOMER and ws["A5"].fill.fgColor.rgb == "FF1D1D1F" and ws["A6"].fill.fgColor.rgb == "FFFFD60A"
        assert ws["E10"].fill.fgColor.rgb == "FFFFD60A" and ws["E7"].fill.fgColor.rgb != "FFFFD60A" and ws["E10"].value is None   # ASK: highlighted, still empty
        assert ws["L5"].value.startswith("ที่มาราคา") and ws["L7"].value == NO_SOURCE and ws["L8"].value is None and ws["L9"].value is None and ws["L10"].value is None   # L9: the customer's own
        s = wb["สรุปราคา"]
        assert any("ระบายสีเหลือง 4 ช่อง" in (c.value or "") for c in s["A"][28:34])
        assert s["C12"].value == "='งานโครงสร้าง'!F13" and s["E22"].value == "=E20+E21" and s["C23"].value == "=BAHTTEXT(E22)"
        assert len(s._charts) == 1 and s["E25"].value.startswith("⚠ ยังไม่รวม 4")
        pay = wb["แบ่งงวด"]   # mapping rows from 27: one per section here; the architecture one has no keyword → งวด 4 with a warning
        assert pay["C5"].value == "='สรุปราคา'!E22" and pay["C13"].value == "=SUMIF($D$27:$D$30,1,$C$27:$C$30)", pay["C13"].value
        assert [pay[f"D{r}"].value for r in range(27, 31)] == [1, 4, 4, 7] and pay["C28"].value == "='งานสถาปัตยกรรม'!I11"
        assert pay["E28"].value == instalments.WARN and pay["E19"].value == "=ROUND($C$5*J19-SUM(E13:E18),2)" and len(pay._charts) == 1
        card = wb["การ์ดบ้าน"]   # every tile, category row and strip cell points at the right cell
        assert [card[c].value for c in ("A6", "C6", "E6")] == ["='สรุปราคา'!E22", "='สรุปราคา'!C25", "='สรุปราคา'!C24"]
        assert card["G6"].value == "=IF(LEFT('แบ่งงวด'!E6,1)=\"⚠\",\"⚠ ดูแท็บแบ่งงวด\",'แบ่งงวด'!E6)"
        assert [(card[f"A{9 + i}"].value, card[f"C{9 + i}"].value, card[f"E{9 + i}"].value) for i in range(4)] == \
            [(n, f"='สรุปราคา'!E{12 + i}", f"='สรุปราคา'!F{12 + i}") for i, n in enumerate(["งานโครงสร้าง", "งานสถาปัตยกรรม", "งานสุขาภิบาล", "งานระบบไฟฟ้า"])]
        assert [[card[f"{c}{r}"].value for c in "BCDEFGH"] for r in (17, 18, 19)] == \
            [[f"='แบ่งงวด'!{col}{13 + i}" for i in range(7)] for col in "DHI"]
        # the bar is the share × 20 in █ only, blank when the share is not a number
        assert [card[f"F{9 + i}"].value for i in range(4)] == \
            [f'=IF(ISNUMBER(\'สรุปราคา\'!F{12 + i}),REPT("█",ROUND(\'สรุปราคา\'!F{12 + i}*20,0)),"")' for i in range(4)]
        # E6 warns when any K13:K19 starts with ⚠ (a negative payment is one), else shows the totals check K22
        assert pay["E6"].value == '=IF(COUNTIF(K13:K19,"⚠*")>0,"⚠ มีงวดที่ต้องดู: ดูคอลัมน์ตรวจตามแผน",K22)', pay["E6"].value
        assert pay["K22"].value.endswith('"✓ ครบ","⚠ ดูตารางจับคู่ด้านล่าง"))') and all(pay[f"K{r}"].value.startswith(f'=IF(H{r}<0,"⚠') for r in range(13, 20))
        chk = wb["ตรวจก่อนจ่าย"]
        assert chk["B12"].alignment.wrap_text and chk.row_dimensions[12].height == 40 and chk.row_dimensions[7].height == 22   # long item wraps
        assert chk["A6"].value == "ก่อนจ่ายทุกงวด" and chk["B14"].value == "='แบ่งงวด'!B13" and chk["D14"].value == "='แบ่งงวด'!H13", chk["B14"].value
        lines = [json.loads(l) for l in open(j, encoding="utf-8")]
        assert lines[0] == {"command": "sheet.rename", "params": {"name": "สรุปราคา"}} and len(lines) == len(ops(d))
        d2 = {**d, "facts": [["ฐานราก", "14 หลุม"]], "key": [["คอนกรีตรวม", 24.81, "ลบ.ม.", "ฐาน 4.22"]],
              "pieces": [["ฐานราก F1", "1.00 × 1.00 × 0.30 ม.", 0.30, "ลบ.ม./หลุม", 14, "หลุม"]]}
        assert check(d2) == 16
        write_xlsx(ops(d2), x)
        wb = load_workbook(x)
        assert wb.sheetnames[:4] == ["การ์ดบ้าน", "สรุปราคา", "แบ่งงวด", "ตรวจก่อนจ่าย"] and wb.sheetnames[-1] == "ข้อมูลโครงการ" and len(wb.sheetnames) == 9, wb.sheetnames
        info = wb["ข้อมูลโครงการ"]
        assert info["A6"].value == "ฐานราก" and info["B10"].value == 24.81 and info["F14"].value == "=ROUND(C14*E14,2)", [info["A6"].value, info["B10"].value, info["F14"].value]
        write_xlsx(ops(d2, blank=True), x)
        wb = load_workbook(x)
        ws = wb["งานโครงสร้าง"]
        assert ws["C7"].value is None and ws["E7"].value is None and ws["B7"].value == "  คอนกรีต St.240 ksc" and ws["L7"].value is None
        assert "ข้อมูลโครงการ" not in wb.sheetnames, wb.sheetnames   # a blank template carries no house data
        # the BOQ alone (--no-instalments): the same totals, no instalment tabs, a card without the strip
        write_xlsx(ops(d, pay=False), x)
        wb = load_workbook(x)
        assert wb.sheetnames == ["การ์ดบ้าน", "สรุปราคา", "งานโครงสร้าง", "งานสถาปัตยกรรม", "งานสุขาภิบาล", "งานระบบไฟฟ้า"], wb.sheetnames
        card = wb["การ์ดบ้าน"]
        assert card["A6"].value == "='สรุปราคา'!E22" and card["G6"].value == "ยังไม่ได้แบ่งงวด" and card["A14"].value is None
        formulas = [c.value for ws in wb.worksheets for row in ws.iter_rows() for c in row
                    if isinstance(c.value, str) and c.value.startswith("=")]
        assert formulas and not any("แบ่งงวด" in f or "ตรวจก่อนจ่าย" in f for f in formulas)   # no tab points at a missing one
        q, x2 = os.path.join(tmp, "q.json"), os.path.join(tmp, "only.xlsx")   # the same through the command line
        with open(q, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False)
        main([q, "--out", x2, "--no-instalments"])
        assert load_workbook(x2).sheetnames == wb.sheetnames
        assert wb["สรุปราคา"]["E22"].value == "=E20+E21" and card["A23"].value.startswith("รายละเอียดอยู่ที่แท็บ สรุปราคา และแท็บหมวดงาน")
    # instalments: keyword rules on the example house's sections, then the payment rules on the test file
    st = instalments.stage_of
    assert [st(0, n)[0] for n in ("งานฐานราก", "งานพื้นชั้นที่ 1", "งานโครงหลังคาและวัสดุมุงหลังคา", "งานโรงรถ")] == [1, 1, 2, 2]
    assert [st(1, n)[0] for n in ("งานพื้นและตกแต่งชั้นที่ 1", "งานฝ้าเพดานชั้นที่ 1", "งานสี", "งานประตู-หน้าต่าง", "งานสุขภัณฑ์",
                                  "งานเบ็ดเตล็ด", "งานตกแต่งภายนอก (จากโมเดล 3D ตัดออกได้)")] == [5, 5, 6, 6, 7, 7, 4]
    wall = "งานผนังและตกแต่งชั้นที่ 1"
    assert [st(1, wall, i)[0] for i in ("ผนังก่ออิฐมอญ (ค่าแรง)", "ผนังฉาบเรียบ (ค่าแรง)", "ผนังกรุกระเบื้อง P2 30×60", "งานเซี้ยม",
                                        "งานเสาเอ็นและคานทับหลัง ค.ส.ล.", "ปูนกาว", "อิฐมอญ", "ปูนก่อ สำเร็จรูป", "ปูนฉาบ สำเร็จรูป")] == [3, 4, 5, 4, 3, 5, 3, 3, 4]
    assert st(1, wall, "อะไรสักอย่าง") == (4, instalments.WARN) and st(2, "x") == (4, "") and st(3, "x") == (7, "")
    assert st(1, wall, "ฉาบผนังก่ออิฐ")[0] == 4 and st(1, wall, "ทาน้ำยาก่อนฉาบ")[0] == 4   # "ก่อ" inside "ก่อน"
    assert [instalments.kind(n) for n in ("งานโครงสร้าง", "งานสถาปัตยกรรม", "งานสุขาภิบาล", "งานระบบไฟฟ้า", "งานอื่น")] == [0, 1, 2, 3, None]
    assert st(None, "งานฐานราก") == (4, instalments.WARN)   # a chapter named outside KINDS is placed by hand, never by its position
    k = instalments.expected(d, e, SimpleNamespace(**globals()))
    assert abs(sum(k["share"]) - 1) < 1e-9 and r2(sum(k["amount"])) == e["total"], k
    # each sheet's 52,695 of work: structure → 1, architecture + sanitary → 4, electrical → 7
    assert k["work"] == [52695.0, 0, 0, 105390.0, 0, 0, 52695.0] and k["advance"] == 12968.24, k
    paid, work = k["advance"], 0   # the sheet's จ่ายสะสม starts from the advance too
    for sh, pd in zip(k["share"], k["paid"]):
        paid, work = paid + pd, work + sh * e["total"]
        assert paid <= work + 0.005, (paid, work)   # never paid ahead of the work done
    assert r2(paid + sum(k["retention"])) == e["total"]
    z = instalments.expected(d2, expected({**d2, "sheets": [{**sh, "sections": [{**sec, "rows": [r[:3] for r in sec["rows"]]} for sec in sh["sections"]]} for sh in d2["sheets"]]}), SimpleNamespace(**globals()))
    assert z["amount"] == [0.0] * 7 and z["share"] == [0] * 7 and z["advance"] == 0   # an unpriced BOQ: zeros, no division by zero
    # a wall section: one mapping row per item, each to its own instalment, and the rows after it shift down
    dw = {**d, "sheets": [d["sheets"][0], {**d["sheets"][1], "sections": [{"code": "2.2", "name": wall, "rows": [
        row("ผนังก่ออิฐมอญ", 10, "ตร.ม.", None, 100, ""), row("ผนังฉาบเรียบ", 20, "ตร.ม.", None, 80, ""),
        row("ผนังกรุกระเบื้อง", 5, "ตร.ม.", 300, 150, "")]}]}] + d["sheets"][2:]}
    with tempfile.TemporaryDirectory() as tmp:
        x = os.path.join(tmp, "w.xlsx")
        write_xlsx(ops(dw), x)
        pay = load_workbook(x)["แบ่งงวด"]
        got = [(pay[f"C{r}"].value, pay[f"D{r}"].value) for r in range(27, 33)]
        assert got == [("='งานโครงสร้าง'!I11", 1), ("='งานสถาปัตยกรรม'!I7", 3), ("='งานสถาปัตยกรรม'!I8", 4), ("='งานสถาปัตยกรรม'!I9", 5),
                       ("='งานสุขาภิบาล'!I11", 4), ("='งานระบบไฟฟ้า'!I11", 7)], got
        write_xlsx(ops(dw, numbers=True), x)   # the Numbers file: every sheet reference bare, in every tab
        wb = load_workbook(x)
        assert wb["สรุปราคา"]["C12"].value == "=งานโครงสร้าง!F13" and wb["แบ่งงวด"]["C5"].value == "=สรุปราคา!E22"
        assert wb["แบ่งงวด"]["C28"].value == "=งานสถาปัตยกรรม!I7" and wb["ตรวจก่อนจ่าย"]["D14"].value == "=แบ่งงวด!H13"
        assert not any("'" in str(c.value) for ws in wb for r in ws.iter_rows() for c in r if str(c.value).startswith("="))
        assert pay["C13"].value == "=SUMIF($D$27:$D$32,1,$C$27:$C$32)" and pay["C33"].value == "=SUM(C27:C32)"
    assert all(sheet_ref(n) == f"'{n}'" for n in ("งานโครงสร้าง", "Struct", "งาน โครงสร้าง"))   # default: always quoted
    assert [sheet_ref(n, True) for n in ("งานโครงสร้าง", "งาน โครงสร้าง", "งาน-ไฟฟ้า", "AB12", "rc", "true", "1งาน", "Struct")] == \
        ["งานโครงสร้าง", "'งาน โครงสร้าง'", "'งาน-ไฟฟ้า'", "'AB12'", "'rc'", "'true'", "'1งาน'", "Struct"]
    kw = instalments.expected(dw, expected(dw), SimpleNamespace(**globals()))
    # brick 1,000 → 3 · plaster 1,600 + the sanitary sheet's 52,695 → 4 · tiling 1,500 + 750 → 5
    assert kw["work"][2:5] == [1000.0, 54295.0, 2250.0] and abs(sum(kw["share"]) - 1) < 1e-9, kw["work"]
    # rows that name the model's pieces (8th item): the stage decides, word rules only for rows without keys
    ks = instalments.keys_stage
    assert [ks(["ST01 concrete F1"]), ks(["ST06 masonry WL"]), ks(["ST06 plaster PL1"]), ks(["ST13 (no element) PC_Ceil_2"]),
            ks(["ST03b termite_area TM"]), ks(["ST19 piece FR_B1"]), ks(None), ks(["ST99 piece X"])] == [1, 3, 4, 6, 1, 7, None, None]
    assert ks(["ST06 masonry WL", "ST06 plaster PL1"]) == 4 and ks(["ST01 concrete F1", "ST99 piece X"]) is None
    assert [ks(["ST12b conduit 1/2"]), ks(["ST12b box EL9"]), ks(["ST12b wire 2.5"]), ks(["ST16 tank water"]),
            ks(["ST16 tank septic"]), ks(["ST16 pump PUMP"]), ks(["ST16 pipe W_2"])] == [4, 4, 5, 7, 4, 7, 4]
    assert ks(["ST06 bead BD1"]) == 4 and ks(["ST06 steel AS"]) == 2 and ks(["ST12b conduit total CD_Wire"]) == 4
    assert ks(["ST16 tank water SN_Tank"]) == 7 and ks(["ST16 tank septic SN_Septic"]) == 4   # a split key keeps its rule
    rs = instalments.row_stage
    assert rs(3, "x", "สายไฟ THW ขนาด 2.5 ตร.มม.", ["ST12b conduit total CD_Wire"])[0] == 5
    assert rs(3, "x", "สายนำสัญญาณ RG6", ["ST12b conduit total CD_Coax"])[0] == 5
    assert rs(3, "x", "กิ๊บจับท่อ CC20", ["ST12b conduit total CD_Clips"])[0] == 4
    assert rs(3, "x", "ค่าแรงเดินสายไฟ THW 2.5", ["ST12b conduit total CD_Wire"])[0] == 5
    assert rs(3, "x", "ค่าแรง เดินสายไฟ THW 4", ["ST12b conduit total CD_Wire"])[0] == 5
    assert rs(3, "x", "ท่อร้อยสายไฟ PVC 20 มม.", ["ST12b conduit 20"])[0] == 4
    # the table as DECISIONS.md ADR-007 item 6 states it, stage by stage
    adr = {1: "ST00 ST01 ST02 ST03 ST03b ST04 ST05", 2: "ST07", 3: "ST06", 4: "ST16", 5: "ST08 ST11",
           6: "ST09 ST10 ST13 ST14 ST15", 7: "ST12 ST12b ST17 ST18 ST19"}
    assert {st: n for n, sts in adr.items() for st in sts.split()} == instalments.BY_STAGE, instalments.BY_STAGE
    # a one-line keyed section takes its keys' instalment, not the word rules (which say 1 for a structure sheet)
    lk = instalments.links
    assert lk([(0, "งานโครงสร้าง", "1.2", "งานรั้วกระบะหน้าบ้าน", 9, [("ก", 7, ["ST19 concrete FR_PL"]), ("ข", 8, ["ST19 rebar FR_PL"])])]) == \
        [("งานโครงสร้าง", "1.2 งานรั้วกระบะหน้าบ้าน", 9, 7, "")]
    assert [(x[2], x[3]) for x in lk([(0, "งานโครงสร้าง", "1.2", "งานรั้วกระบะหน้าบ้าน", 9, [("ก", 7, ["ST19 concrete FR_PL"]),
                                                                                         ("ข", 8, ["ST01 excavation F1"])])])] == [(7, 7), (8, 1)]
    got = [instalments.stage_of(n, sec) for n, sec in (
        (1, "งานเก็บงานและทำความสะอาด"), (0, "งานทำความสะอาดและส่งมอบ"), (None, "งานส่งมอบ"), (0, "งานทำความสะอาดพื้นที่"),
        (0, "งานทำความสะอาดและส่งมอบพื้นที่"), (1, "งานเก็บงาน ทำความสะอาด เตรียมส่งมอบ"),   # hand-over and final clean: 7
        (0, "งานเตรียมการและทำความสะอาด"), (1, "งานเตรียมพื้นที่และทำความสะอาด"), (2, "งานเตรียมสถานที่"),   # site preparation: 1
        (1, "งานสีและเก็บงาน"))]
    assert got == [(7, "")] * 6 + [(1, "")] * 3 + [(6, "")], got
    # a structure section whose rows fall in two instalments is listed row by row; a one-stage section stays one line
    dk = {**d, "sheets": [{**d["sheets"][0], "sections": [
        {"code": "1.1", "name": "งานโครงสร้าง ฐานราก", "rows": [row("คอนกรีตฐานราก", 4.5, "ลบ.ม.", 2800, 450, "", None, ["ST01 concrete F1"]),
                                                          row("เหล็ก DB12", 30, "เส้น", 300, 40, "", None, ["ST01 rebar F1"])]},
        {"code": "1.2", "name": "งานรั้วกระบะหน้าบ้าน", "rows": [row("คอนกรีตกระบะ", 1.0, "ลบ.ม.", 2800, 450, "", None, ["ST19 concrete FR_PL"]),
                                                            row("ขุดดิน", 2, "ลบ.ม.", None, 100, "", None, ["ST01 excavation F1"])]}]}] + d["sheets"][1:]}
    check(dk)
    with tempfile.TemporaryDirectory() as tmp:
        x = os.path.join(tmp, "k.xlsx")
        write_xlsx(ops(dk), x)
        pay = load_workbook(x)["แบ่งงวด"]
        got = [(pay[f"B{r}"].value.strip(), pay[f"D{r}"].value) for r in range(27, 30)]
        assert got == [("1.1 งานโครงสร้าง ฐานราก", 1), ("1.2 งานรั้วกระบะหน้าบ้าน · คอนกรีตกระบะ", 7),
                       ("1.2 งานรั้วกระบะหน้าบ้าน · ขุดดิน", 1)], got
    kk = instalments.expected(dk, expected(dk), SimpleNamespace(**globals()))
    assert kk["work"][0] == r2(4.5 * 3250 + 30 * 340 + 200) and kk["work"][6] == r2(3250 + 52695.0), kk["work"]
    for bad_ex in ({"ST01 concrete F1": ""}, {"concrete F1": "x"}, ["ST01 concrete F1"]):
        try:
            check({**dk, "excluded": bad_ex})
        except ValueError:
            continue
        raise AssertionError(f"excluded passed: {bad_ex!r}")
    check({**dk, "excluded": {"ST07 (no element) RF_Tiles": "ใช้ตรวจทานเท่านั้น"}})
    one = lambda r: {**dk, "sheets": [{**dk["sheets"][0], "sections": [{"code": "1.1", "name": "x", "rows": [r]}]}] + dk["sheets"][1:]}
    check(one(row("คอนกรีต", 1, "ลบ.ม.", 1, 1, "", None, None)))   # a null 8th item: a row with no piece
    for bad_d in (one(row("คอนกรีต", 1, "ลบ.ม.", 1, 1, "", None, ["ST01 concrete F1"], "เกิน")),
                  {**dk, "excluded": {"ST01 concrete F1": "  "}}):
        try:
            check(bad_d)
        except ValueError:
            continue
        raise AssertionError("a 9-item row or a blank reason passed")
    check(one(row("คอนกรีตผสมเองหน้างาน บ่าห้องน้ำ", 0.07, "ลบ.ม.", 1, 1, "", None, None)))   # a small site mix: no 0.5 step
    try:
        check(one(row("คอนกรีตผสมเองหน้างาน พื้น", 2.3, "ลบ.ม.", 1, 1, "", None, None)))
        raise AssertionError("a large site-mixed pour passed")
    except ValueError:
        pass
    check(one(row("คอนกรีตผสมเองหน้างาน เสาเอ็น", 1.103, "ลบ.ม.", 1, 1, "9 ครั้ง ใหญ่สุด 0.29", None, None)))   # several small pours, one row
    for note in ("9 ครั้ง ใหญ่สุด 0.6", "2 ครั้ง ใหญ่สุด 0.4", "1 ครั้ง ใหญ่สุด 0.29"):   # one pour too big · more than n × largest · one pour
        try:
            check(one(row("คอนกรีตผสมเองหน้างาน เสาเอ็น", 1.103, "ลบ.ม.", 1, 1, note, None, None)))
            raise AssertionError(f"a site mix passed with {note!r}")
        except ValueError:
            pass
    # promotions: a store cut of 20% or more is counted, a smaller cut and the customer's own row are not
    promo = {**dk, "sheets": [{**dk["sheets"][0], "sections": [{"code": "1.1", "name": "x", "rows": [
        row("DB12", 10, "เส้น", 166, None, "ไทวัสดุ #60192337 166/EACH (15/12/69, ลด 50%)"),
        row("RB9", 2, "เส้น", 98.75, None, "ไทวัสดุ #1 98.75/EACH (15/12/69, ลด 13%)"),
        row("สีลูกค้า", 1, "ถัง", 100, None, "ไทวัสดุ #2 100/EACH (15/12/69, ลด 25%)", CUSTOMER)]}]}] + dk["sheets"][1:]}
    assert promotions(promo) == (1, 1660.0), promotions(promo)
    old = {**promo, "sheets": [{**promo["sheets"][0], "sections": [{"code": "1.1", "name": "x", "rows": [
        row("DB12", 10, "เส้น", 335, None, "ไทวัสดุ #60192337 335/EACH (15/12/69, ราคาปกติ: ร้านลด 50% เหลือ 166)"),
        row("ร้านประจำ", 1, "ชุด", 100, None, "ราคาของผู้ใช้ (ร้านประจำลด 25%)")]}]}] + promo["sheets"][1:]}
    assert promotions(old) == (0, 0) and old_rule(old) == ["DB12"], (promotions(old), old_rule(old))   # 1.7.x rows: re-price, not a promotion
    assert heavy([0.197, 0.143, 0.053, 0.116, 0.096, 0.11, 0.286]) == [(7, 0.286)] and heavy([0.2] * 5) == []
    mesh = ["ST04 mesh GF1", "ST11 mesh ST1", "ST19 mesh FR_ST"]   # bought once: paid with the first stage, else the last
    assert instalments.row_stage(0, "x", "ไวร์เมช ม้วน 2×50 ม. (ซื้อครั้งเดียว)", mesh) == (1, "") and instalments.row_stage(0, "x", "ไวร์เมช", mesh) == (7, "")
    assert promotion_rise(promo) == r2(1660 * 50 / 50 + 2 * 98.75 * 13 / 87), promotion_rise(promo)   # every cut, not only 20% or more
    kit_row = one(row("ชุด", 1, "ชุด", 10000, None, "ราคาประกอบ: ไทวัสดุ #1 1000/ตัว (16/12/69, ลด 50%) + ไทวัสดุ #2 9000/ตัว (16/12/69) (16/12/69)"))
    assert promotion_rise(kit_row) == 1000.0, promotion_rise(kit_row)   # each part's own cut on its own price
    ladder = one(row("ชุด", 1, "ชุด", 10000, None, "ราคาประกอบ: ตัวถัง ไทวัสดุ #2 9000 + ฝา ไทวัสดุ #1 1000 (ลด 50%) (16/12/69)"))
    assert promotion_rise(ladder) == 1000.0, promotion_rise(ladder)   # the note as LADDER.md rung 4 writes it
    check(one(row("ค่าแรงวางไวร์เมช", 72, "ตร.ม.", None, 25, "")))   # the crew's m² is not a purchase
    check(one(row("ไวร์เมช 4 มม.", 62.8, "ตร.ม.", None, None, "")), units=False)   # --blank: a form, nothing to buy yet
    la = one(row("ถังเก็บน้ำ", 1, "ถัง", 8090, None, "ไทวัสดุ #1 8090/ถัง (16/12/69) · ⚠ ค่าแรง: บัญชี ว480 ไม่มีงานนี้ " + ASK_LAB))
    assert labour_ask(la) == ["ถังเก็บน้ำ"] and any(c == "home.fillColor" and q["range"].startswith("G") and q["color"] == YELLOW for c, q in ops(la))
    assert any("ช่องค่าแรงที่ระบายสีเหลือง 1 ช่อง" in v[0] for v in at(ops(la), "หมายเหตุ")["values"])
    for bad_units in (row("สกรู", 2.5, "กล่อง", 1, None, ""), row("ไวร์เมช 4 มม.", 62.8, "ตร.ม.", 1, None, "")):
        try:
            check(one(bad_units))
            raise AssertionError(f"build_boq took {bad_units[0]} as written")
        except ValueError as err:
            assert "ซื้อจริงไม่ได้" in str(err) or "หน่วยนับ" in str(err), err
    assert any("ลดตั้งแต่ 20%" in v[0] and "1 แถว" in v[0] for v in at(ops(promo), "หมายเหตุ")["values"])
    # no price: the card's count is the rows with nothing priced plus the shop-to-ask rows that carry labour
    np = one(row("ก", 1, "ชุด", None, 50, "⚠ ไทวัสดุไม่มี " + ASK))
    assert no_price(np) == ["ก"] + unpriced(np) and "ก" not in unpriced(np), (no_price(np), unpriced(np))   # the other sheets keep theirs
    # not searched yet (r184: 47 such rows with labour 0 or a labour price, card said 16): counted, never yellow
    for lab_price in (0, 461):
        ns = one(row("ข", 1, "ชุด", None, lab_price, "⚠ " + UNSEARCHED + ": ไม่ได้ต่อ Claude in Chrome"))
        assert no_price(ns) == ["ข"] + unpriced(ns) and unsearched(ns) == ["ข"] and "ข" not in [lab for lab, _ in to_ask(ns)], (no_price(ns), unsearched(ns))
        vals = [v[0] for v in at(ops(ns), "หมายเหตุ")["values"]]
        assert any(f"ยังไม่ได้ค้นราคาวัสดุ 1 แถว" in v for v in vals), vals
        assert yellow(ops(ns)) == yellow(ops(one(row("ข", 1, "ชุด", 5, lab_price, "")))), "an unsearched row is not highlighted"
    assert not unsearched(one(row("ค", 1, "ชุด", 9, 0, "⚠ " + UNSEARCHED))), "a row priced since is not counted"
    assert "ค่าแรงขุดดิน" not in no_price(one(row("ค่าแรงขุดดิน", 3, "ลบ.ม.", None, 153, "ค่าแรง ว480"))), "a labour-only row is priced"
    try:
        check(one(row("คอนกรีตผสมเสร็จ 240 ksc", 4.2, "ลบ.ม.", 1, 1, "", None, None)))
        raise AssertionError("ready-mix 4.2 passed")
    except ValueError:
        pass
    assert [x[1] for x in lk([(1, "งานสถาปัตยกรรม", "2.1", "งานผนัง", 9, [("ผนังก่ออิฐมอญ", 7, []), ("ผนังฉาบเรียบ", 8, [])])])] == \
        ["2.1 ผนัง · ผนังก่ออิฐมอญ", "2.1 ผนัง · ผนังฉาบเรียบ"]   # a wall section with no keys: by the word rules
    for bad_left in ({"ไม้แบบ": " "}, ["ไม้แบบ"], {"x" * 31: "y"}, {"ไม้\nแบบ": "y"}, {"": "y"}):
        try:
            check({**dk, "left_out": bad_left})
        except ValueError:
            continue
        raise AssertionError(f"left_out passed: {bad_left!r}")
    # a keyed section named with ผนัง is listed as itself, not as wall items
    assert lk([(1, "งานสถาปัตยกรรม", "2.4", "งานพื้นและผนังกระเบื้อง", 9, [("ก", 7, ["ST11 tile FL1"]), ("ข", 8, ["ST11 bed FL1"])])]) == \
        [("งานสถาปัตยกรรม", "2.4 งานพื้นและผนังกระเบื้อง", 9, 5, "")]
    for bad_keys in ([], ["concrete F1"], ["ST01"], "ST01 concrete F1", [1], ["ST01 concrete F1\nทำอย่างอื่น"]):
        try:
            check({**dk, "sheets": [{**dk["sheets"][0], "sections": [{"code": "1.1", "name": "x", "rows": [
                row("คอนกรีต", 1, "ลบ.ม.", 1, 1, "", None, bad_keys)]}]}] + dk["sheets"][1:]})
        except ValueError:
            continue
        raise AssertionError(f"8th item passed: {bad_keys!r}")
    # border presets mean what GridCraft's do: the edges of the range
    with tempfile.TemporaryDirectory() as tmp:
        bx, g = os.path.join(tmp, "b.xlsx"), "#C7C7CC"
        write_xlsx([("home.borders", {"range": "A1:B3", "preset": "insideHorizontal", "color": g}),
                    ("home.borders", {"range": "D1:D3", "preset": "bottom", "color": g}),
                    ("home.borders", {"range": "F1:F3", "preset": "topBottom", "color": g})], bx)
        bs = load_workbook(bx).active
        sty = lambda col, side: [getattr(bs[f"{col}{r}"].border, side).style for r in (1, 2, 3)]
        assert sty("A", "bottom") == sty("B", "bottom") == ["thin", "thin", None] and sty("A", "top") == [None] * 3
        assert sty("D", "bottom") == [None, None, "thin"] and sty("D", "top") == [None] * 3
        assert sty("F", "bottom") == [None, None, "thin"] and sty("F", "top") == ["thin", None, None], (sty("F", "top"), sty("F", "bottom"))
        try:
            write_xlsx([("home.borders", {"range": "A1", "preset": "outline", "color": g})], bx)
        except ValueError:
            pass
        else:
            raise AssertionError("an unknown border preset must raise")
    print("selftest ok")


def main(argv):
    for stream in (sys.stdout, sys.stderr):   # Thai totals on a Windows console or pipe (cp1252/cp874) would crash
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if argv == ["--selftest"]:
        return selftest()
    blank, force, numbers = "--blank" in argv, "--force" in argv, "--numbers" in argv
    pay = "--no-instalments" not in argv
    args = [a for a in argv if a not in ("--blank", "--force", "--numbers", "--no-instalments")]
    opt = dict(zip(args[1::2], args[2::2]))
    if len(args) < 3 or len(args) % 2 == 0 or not opt or set(opt) - {"--out", "--jsonl"} or len(opt) != len(args) // 2:
        sys.exit(__doc__)
    src = os.path.abspath(args[0])
    for flag, ext in (("--out", ".xlsx"), ("--jsonl", ".jsonl")):
        if flag in opt and (not opt[flag].lower().endswith(ext) or os.path.abspath(opt[flag]) == src):
            sys.exit(f"build_boq: {flag} ต้องเป็นไฟล์ {ext} และไม่ใช่ไฟล์ปริมาณเอง: {opt[flag]}")
    if "--out" in opt and os.path.exists(opt["--out"]) and not force:
        sys.exit(f"build_boq: มีไฟล์นี้อยู่แล้ว อาจมีราคาที่พิมพ์ไว้ ใช้ชื่อใหม่ หรือเติม --force ถ้าตั้งใจเขียนทับ: {opt['--out']}")
    if numbers and "--jsonl" in opt:
        sys.exit("build_boq: --numbers ใช้กับ --out เท่านั้น (GridCraft อ่านชื่อชีตแบบไฟล์ Numbers ไม่ได้)")
    try:
        with open(src, encoding="utf-8") as fh:
            d = json.load(fh)
        n = check(d, units=not blank)
        # a quoted Thai name would still be dropped by Numbers, and its totals would go to 0 while the checks pass
        quoted = [s["name"] for s in d["sheets"] if numbers and sheet_ref(s["name"], True).startswith("'")]
        if quoted:
            sys.exit(f"build_boq: ไฟล์สำหรับ Numbers ต้องใช้ชื่อชีตคำเดียว ไม่มีช่องว่างหรือเครื่องหมาย: {quoted}")
        op_list = ops(d, blank=blank, numbers=numbers, pay=pay)
        e = expected(d)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as err:
        sys.exit(f"build_boq: {args[0]}: {err}")
    try:
        if "--jsonl" in opt:
            write_jsonl(op_list, opt["--jsonl"])
            print("wrote", opt["--jsonl"], len(op_list), "commands")
        if "--out" in opt:
            write_xlsx(op_list, opt["--out"])
            print("wrote", opt["--out"])
    except ImportError:
        sys.exit('build_boq: --out needs openpyxl: python3 -m pip install "openpyxl>=3.1,<4" (or use --jsonl with gridcraft-cli)')
    except OSError as err:
        sys.exit(f"build_boq: เขียนไฟล์ไม่ได้ (โฟลเดอร์ไม่มี หรือไฟล์เปิดค้างอยู่ในโปรแกรมอื่น): {err}")
    if not blank:
        print(f"rows {n} · no price {len(no_price(d))} (การ์ด: ยังไม่รวม; = nothing priced {len(unpriced(d))} + ask a shop or not searched, "
              f"with labour {len(no_price(d)) - len(unpriced(d))}) · not searched {len(unsearched(d))} · ask a shop {len(to_ask(d))} · backup prices {from_backup(d)[0]} ({from_backup(d)[1]:,.2f} บาท)"
              f" · labour estimates {est_labour(d)[0]} ({est_labour(d)[1]:,.2f} บาท)"
              f" · promotions ≥20% {promotions(d)[0]} ({promotions(d)[1]:,.2f} บาท) · if every promotion ended +{promotion_rise(d):,.2f}"
              f" · labour to ask {len(labour_ask(d))}")
        if old_rule(d):
            print(f"  ⚠ {len(old_rule(d))} แถวยังคิดราคาปกติตามกฎของ 1.7.x (หมายเหตุมี '{OLD_RULE}'): ตั้งราคาใหม่เป็นราคา 'เหลือ' "
                  "ที่หมายเหตุบอก (แปลงหน่วยแบบเดิม) แล้วเขียนหมายเหตุเป็น 'ลด <x>%' ก่อนใช้ยอดรวม")
        src = by_source(d)
        if src:
            print("  ที่มาราคาวัสดุ: " + " · ".join(f"{w} {src[w][0]} แถว {src[w][1]:,.2f}" for w in ORDER if w in src)
                  + (f" · ในนั้น{LOW[1:]} {low_conf(d)[0]} แถว {low_conf(d)[1]:,.2f}" if low_conf(d)[0] else ""))
        for sh in e["sheets"]:
            print(f'  {sh["name"]}: วัสดุ {sh["material"]:,.2f} · ค่าแรง {sh["labour"]:,.2f} · ลูกค้าจัดหา {sh["customer"]:,.2f}')
        print(f'  รวมงานก่อสร้าง {e["subtotal"]:,.2f} · รวมทั้งสิ้น {e["total"]:,.2f} บาท · {e["per_m2"]:,} บาท/ตร.ม.')
        if not pay:
            print("  ยังไม่ได้แบ่งงวด (--no-instalments)")
            return
        k = instalments.expected(d, e, SimpleNamespace(**globals()))
        print("  แบ่งงวด (ล่วงหน้าและเงินประกัน 5% ตามค่าตั้งต้น): ล่วงหน้า " + f'{k["advance"]:,.2f}')
        for i, (sh, a, pd) in enumerate(zip(k["share"], k["amount"], k["paid"]), 1):
            print(f"    งวด {i}: {sh:.1%} ของงาน · มูลค่างวด {a:,.2f} · จ่ายจริง {pd:,.2f}")
        for i, sh in heavy(k["share"]):
            print(f"  ⚠ งวด {i} หนัก {sh:.1%} ของงาน (เกิน {HEAVY:.0%}): ย้ายบางแถวไปงวดอื่นได้ในช่องสีเหลืองของแท็บแบ่งงวด")


if __name__ == "__main__":
    main(sys.argv[1:])
