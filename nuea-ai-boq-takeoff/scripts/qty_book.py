"""The parts make_qty.py builds a quantity file from: groups of the model's pieces, the two rate lists, and the rows.
Standard library only; no Blender. Every function here gives the same answer for the same take-off."""
import csv
import math
import os
import re

import boq_coverage as bc

HERE = os.path.dirname(os.path.abspath(__file__))
PRICES = os.path.join(os.path.dirname(HERE), "prices")
FORM_DAY = "4/12/69"
NOT_SEARCHED = "ยังไม่ได้ค้นร้าน"          # a form price on a row a store sells: the search can still replace it
ASK_SHOP = "สืบราคาจากร้านค้าเอง"          # build_boq.ASK
UNSEARCHED = "ยังไม่ได้ค้นราคา"            # build_boq.UNSEARCHED
ASK_LAB = "⚠ ค่าแรง: บัญชี ว480 ไม่มีงานนี้ ถามผู้รับเหมา"
EPS = 1e-6


def up(x, step=1.0):
    """x rounded up to the next step, a hair over a whole step not counted as the next one."""
    n = math.ceil(x / step - EPS) * step
    return int(n) if step == 1 else round(n, 3)


def txt(x):
    """A quantity as it reads in a note: 12.5, 1,440, 0.047."""
    s = f"{x:,.3f}".rstrip("0").rstrip(".")
    return s or "0"


def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def clean(th):
    """A product's words without what is not the product: assumptions, notes in brackets about where it goes."""
    s = re.sub(r"\((?:[^()]*(?:สมมติ|BY OWNER|ยืนยัน|นอร์ท|ไทวัสดุ)[^()]*)\)", "", str(th or ""))
    s = re.sub(r"\s+—.*$", "", s)
    return re.sub(r"\s+", " ", s).strip(" ·,")


class Group:
    """The pieces of one take-off line (one key of takeoff.md): what they are and how much of them there is."""

    def __init__(self, key, xs):
        self.key, self.xs = key, xs
        self.specs = [o.get("spec") or {} for o in xs]
        self.st = key.split(" ")[0]
        self.el = str(self.get("element") or "")
        self.ty = str(self.get("type") or "")
        self.th = str(self.get("th") or "")
        self.name = min(o["name"] for o in xs)

    def get(self, field):
        return next((s[field] for s in self.specs if s.get(field) not in (None, "")), None)

    def total(self, field):
        """The sum of a figure the stage wrote on its pieces, or None when it wrote none."""
        v = [s[field] for s in self.specs if isnum(s.get(field))]
        return sum(v) if v else None

    def sizes(self, field):
        """{size: quantity} when the stage wrote the figure per size."""
        out = {}
        for s in self.specs:
            for k, v in (s[field] if isinstance(s.get(field), dict) else {}).items():
                out[k] = out.get(k, 0) + v
        return out

    def m3(self):
        v = sum(o["volume"] for o in self.xs if isnum(o.get("volume")))
        return v if v > EPS else (self.total("volume") or 0)

    def largest(self):
        return max((o["volume"] for o in self.xs if isnum(o.get("volume"))), default=0)

    def m2(self):
        """One face, in m²: the stage's own figure, else half the skin of a thin layer, else its widest projection."""
        a = self.total("area")
        if a is not None:
            return a
        if self.el == "plaster" and all(isnum(o.get("net_area_one_side")) for o in self.xs):
            return sum(o["net_area_one_side"] for o in self.xs)   # volume ÷ thickness: right for a coat modelled as layers too
        if all(o.get("cls") in ("finish", "ceiling", "sheet") for o in self.xs):
            return self.skin() / 2
        return sum(max([v for k, v in (o.get("area") or {}).items() if k in ("up", "down", "slope")] or [0]) or
                   (o.get("area") or {}).get("side", 0) / 2 for o in self.xs)

    def skin(self):
        """The whole surface, in m² (what a primer covers)."""
        return sum(v for o in self.xs for k, v in (o.get("area") or {}).items() if k in ("up", "down", "side", "slope"))

    def runs(self):
        """The length of every piece, in metres (a section doubled face to face counts twice)."""
        out = []
        for o, s in zip(self.xs, self.specs):
            m = o.get("members")
            if isinstance(m, dict) and m:
                run = [v[1] / v[0] for v in m.values() for _ in range(int(v[0])) if v[0]]
                joined = s.get("pieces") if self.el == "steel" and len(run) == 1 and isnum(s.get("pieces")) else 1
                out += run * max(int(joined), 1)   # two C's face to face, cut together at a joint: one mesh, two sticks to buy
            elif isnum(s.get("length")):
                out.append(s["length"])
            elif isnum(o.get("total_length")):
                out.append(o["total_length"])
            elif isnum(o.get("length")):
                out.append(o["length"])
            elif isnum(s.get("len")):
                out.append(s["len"])
            elif o.get("dims"):
                out.append(max(o["dims"]))
        return out

    def metres(self):
        t = self.total("length")
        return t if t is not None else sum(self.runs())

    def count(self):
        """How many the stage says there are; else the loose parts it modelled, else the objects."""
        c = self.total("count")
        if c is not None:
            return c
        by = self.sizes("count")
        if by:
            return sum(by.values())
        return sum(o.get("pieces") or 1 for o in self.xs) if self.el == "box" else len(self.xs)   # boxes joined into one mesh

    def span(self):
        return max((max(o["dims"]) for o in self.xs if o.get("dims")), default=0)

    def spread(self):
        """How far apart the group's pieces stand: the longest side of the box around them all; no positions, several pieces: far."""
        if len(self.xs) < 2:
            return self.span()
        if not all(o.get("lo") and o.get("hi") for o in self.xs):
            return math.inf
        return max(max(o["hi"][i] for o in self.xs) - min(o["lo"][i] for o in self.xs) for i in range(3))

    def has(self, pattern):
        return re.search(pattern, self.th, re.I) is not None


def groups(takeoff):
    """Every staged group of the take-off, in stage order, the same order every time."""
    keys = bc.stage_keys(takeoff.get("objects", []))
    by = {}
    for o in takeoff.get("objects", []):
        if o.get("name") in keys:
            by.setdefault(keys[o["name"]], []).append(o)
    return [Group(k, sorted(by[k], key=lambda o: o["name"])) for k in sorted(by, key=stage_order)]


def stage_order(key):
    m = re.match(r"ST(\d+)([a-z]?)", key)
    return (int(m.group(1)), m.group(2), key) if m else (99, "", key)


class Rates:
    """The government labour lines and the backup price form, looked up by their own words. A line the rules name must
    be there exactly once: a list that changed under them stops the run instead of pricing from another line."""

    def __init__(self, folder=PRICES):
        with open(os.path.join(folder, "labour_rates.csv"), encoding="utf-8-sig", newline="") as fh:
            self.lines = [r for r in csv.reader(fh)][1:]
        with open(os.path.join(folder, "backup_prices.csv"), encoding="utf-8-sig", newline="") as fh:
            self.forms = {r[1]: r for r in csv.reader(fh)}

    def labour(self, item, *words):
        """(baht, unit, the words for a note) of the one labour line `item` whose text holds every word."""
        hit = [r for r in self.lines if r[0] == item and all(w in f"{r[1]} {r[2]}" for w in words)]
        if len(hit) != 1:
            raise ValueError(f"labour_rates.csv: {len(hit)} lines for {item} {words}")
        r = hit[0]
        unit = {"เมตร": "ม."}.get(r[3], r[3])
        short = re.sub(r"\s+", " ", f"{r[1]} {r[2]}").strip()
        return float(r[4]), unit, f"ว480 ข้อ {item} {short[:70].strip()} {txt(float(r[4]))} บาท/{unit}"

    def form(self, name):
        """(baht, unit, its remark) of a line of the backup form."""
        if name not in self.forms:
            raise ValueError(f"backup_prices.csv: no line {name!r}")
        r = self.forms[name]
        return float(r[3]), r[2], r[4] if len(r) > 4 else ""


class Book:
    """The rows as they are made, by section. A row is a dict; make_qty writes them out in the quantity file's form."""

    SHEETS = (("งานโครงสร้าง", "หมวดที่ 1 : งานโครงสร้าง"), ("งานสถาปัตยกรรม", "หมวดที่ 2 : งานสถาปัตยกรรม"),
              ("งานสุขาภิบาล", "หมวดที่ 3 : งานระบบสุขาภิบาลและประปา"), ("งานระบบไฟฟ้า", "หมวดที่ 4 : งานระบบไฟฟ้า"))
    SECTIONS = (("prep", 0, "งานเตรียมการ"), ("foot", 0, "งานฐานรากและตอม่อ"), ("beam", 0, "งานคานคอดิน"),
                ("slab", 0, "งานพื้นโครงสร้าง"), ("col", 0, "งานเสา"), ("roof", 0, "งานหลังคา"),
                ("wall", 1, "งานผนัง"), ("floor", 1, "งานพื้นและกระเบื้อง"), ("ceil", 1, "งานฝ้าเพดาน"),
                ("paint", 1, "งานสี"), ("open", 1, "งานประตูและหน้าต่าง"), ("deco", 1, "งานปูนปั้นและตกแต่งภายนอก"),
                ("san", 1, "งานสุขภัณฑ์และเคาน์เตอร์"), ("out", 1, "งานภายนอก"), ("clean", 1, "งานทำความสะอาด"),
                ("drain", 2, "งานท่อระบายน้ำ"), ("water", 2, "งานท่อประปา"), ("tank", 2, "งานถังและบ่อพัก"),
                ("elec", 3, "งานจุดไฟฟ้าและตู้ไฟ"), ("wire", 3, "งานท่อและสายไฟ"), ("earth", 3, "งานสายดิน"))

    def __init__(self, rates, storeys=1):
        self.rates, self.storeys = rates, storeys
        self.rows, self.excluded, self.left_out, self.notes = [], {}, {}, []

    def name(self, sec):
        return next(n for i, _, n in self.SECTIONS if i == sec)

    def add(self, sec, label, q, unit, note, keys, **kw):
        """One row. kw: price, labour (baht a unit, None = empty), buy (what to search the store for), why (notes on the
        price), work (notes on the labour), flag (⚠ words), pct (labour is 30% of the material price, once it has one)."""
        label = re.sub(r"\s+", " ", label).strip()
        if label[:1] in "=+@-":
            label = label.lstrip("=+@- ")
        row = dict(sec=sec, label=label, q=q, unit=unit, note=note, keys=sorted(dict.fromkeys(keys), key=stage_order) or None,
                   price=None, labour=None, buy=None, why="", work="", flag="", pct=False)
        row.update(kw)
        self.rows.append(row)
        return row

    def material(self, sec, label, q, unit, note, keys, buy=None, form=None, per=1.0, guess="", **kw):
        """A row that is bought. form: the backup form's line that prices it (per: form units in one of the row's);
        guess: why the line is only an estimate of this row. buy: what the store search looks for."""
        row = self.add(sec, label, q, unit, note, keys, buy=buy, **kw)
        if form:
            price, funit, remark = self.rates.form(form)
            row["price"] = round(price * per + 1e-9, 2)
            calc = f" × {txt(per)} = {txt(row['price'])}/{unit}" if abs(per - 1) > EPS else ""
            src = f"{form} {txt(price)}/{funit}{calc} (ฟอร์มราคาสำรอง {FORM_DAY})"
            if guess:
                row["why"] = f"ราคาประมาณ: {src} · ⚠ ความมั่นใจต่ำ: {guess}"
            else:
                row["why"] = f"ราคาสำรอง: {src}" + (f" · {remark}" if remark else "")
            if buy:
                row["why"] += f" · {NOT_SEARCHED}"
            if "รวมค่าแรง" in remark:   # the line holds, or may hold, the fixing: no labour on top of it
                row.update(labour=0, work="ค่าแรงรวมในราคาวัสดุ", pct=False)
        return row

    def work(self, sec, label, q, unit, item, words, keys, note="", near=False, per=1.0, how=""):
        """A labour row: the government line's rate (near: the nearest work, an estimate)."""
        rate, runit, text = self.rates.labour(item, *words)
        mark = "ค่าแรงประมาณ: " if near else "ค่าแรง "
        text += " (งานใกล้ที่สุดในบัญชี)" if near else ""
        return self.add(sec, "ค่าแรง" + label, round(q, 2), unit, note, keys, labour=round(rate * per + 1e-9, 2),
                        work=mark + text + (f" · {how}" if how else ""))

    def rate(self, item, *words, per=1.0, near=False, how=""):
        """labour= and work= for a row whose material and labour are counted in the same unit."""
        r, _, text = self.rates.labour(item, *words)
        mark = "ค่าแรงประมาณ: " if near else "ค่าแรง "
        return dict(labour=round(r * per + 1e-9, 2), work=mark + text + (" (งานใกล้ที่สุดในบัญชี)" if near else "") +
                    (f" · {how}" if how else ""))

    @staticmethod
    def within(label):
        """The labour of a material another row lays, fixes or uses up."""
        return dict(labour=0, work=f"ค่าแรงรวมในแถว ค่าแรง{label}")

    ask = dict(labour=None, work=ASK_LAB)
    third = dict(labour=None, work="ค่าแรงประมาณ: 30% ของค่าวัสดุ (ว480 หมายเหตุท้ายบัญชี ข้อ 1: ร้อยละ 30 - 37)", pct=True)

    def skip(self, g, why):
        self.excluded[g.key] = why
