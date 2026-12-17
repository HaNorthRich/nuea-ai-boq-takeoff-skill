#!/usr/bin/env python3
"""Step 3 of the skill, done by a program: the take-off of a house model → its quantity file, with labour and the prices
of the backup form. The same take-off always gives the same file, whoever runs it. No Blender, standard library only.

    python3 make_qty.py <house>/boq/takeoff.json --out <house>/boq/<name>_qty.json [--overrides <house>/boq/overrides.json]
                        [--name "ชื่อโครงการ"] [--owner …] [--place …] [--date …] [--by …] [--floor-area 86.9]
                        [--overhead 0.05] [--profit 0.10] [--vat 0.07]
                        [--saved <house>/boq/saved_prices.csv] [--search <house>/boq/search] [--no-home]
                        [--found <house>/boq/found_1.txt --found <house>/boq/found_2.txt --csv <house>/boq/prices_20261217.csv]
    python3 make_qty.py --selftest

It writes the quantity file (references/qty-format.md). Run it again with more to go on and it writes it again: --saved
prices seen before (price_cache.py), --search the searches still to do in the browser (store_price.py), --found what one
search answered (once for each), --csv the same prices for price_cache.py to keep. --no-home: bathroom and kitchen
goods from ไทวัสดุ too, not from โฮมสุขภัณฑ์ first.
Rules by kind of work: qty_structure.py, qty_finish.py; a sales model: qty_sales.py; products: store_rules.py.
A piece no rule knows becomes a ⚠ row of its own: nothing the model holds is dropped. To change a row, write it in
overrides.json (never in the quantity file, which the next run writes again):
  {"set": {"<row label>": {"qty": 12, "price": 99, "labour": 10, "note": "why",
   "from": "the price list's name"}}, "drop": {"<row label>": "why"},
   "add": [{"section": "out", "label": "รั้ว", "qty": 30, "unit": "ม.", "price": null, "labour": null, "note": "…"}],
   "out_of_stock": "spec"}   the size needed is sold out: its price ("spec") or the nearest size in stock ("near"); {"<row label>": …} per row
"""
import csv
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boq_coverage as bc  # noqa: E402
import qty_finish  # noqa: E402
import qty_sales  # noqa: E402
import qty_structure  # noqa: E402
import store_price  # noqa: E402
import store_rules  # noqa: E402
from house_spec import utf8_out  # noqa: E402
from qty_book import EPS, UNSEARCHED, Book, Rates, clean, groups, txt, up  # noqa: E402

UNKNOWN, DOUBLE = "ตัวถอดปริมาณไม่รู้จักงานชนิดนี้", "โมเดลบอกจำนวน"   # the two flags the run prints again at its end
MISSING = (("ถังบำบัด|บ่อซึม", "ปลายทางน้ำทิ้งหลังถังบำบัด (บ่อซึมหรือท่อสาธารณะ)"), ("รั้ว", "รั้วและประตูรั้ว"), ("ลานจอด|โรงรถ", "ลานจอดรถ ทางเท้า"),
           (None, "ถมและปรับระดับที่ดิน"), (None, "มิเตอร์ไฟฟ้า มิเตอร์น้ำ และสายเมนจากเสาไฟ"), ("ตู้ครัว", "ตู้ครัวและเครื่องใช้ไฟฟ้า"),
           ("^แอร์|เครื่องปรับอากาศ", "เครื่องปรับอากาศ"), ("ปลวก", "ระบบป้องกันปลวก"), ("ฉนวน", "ฉนวนกันความร้อนบนฝ้า"), ("รางน้ำฝน", "รางน้ำฝน"), (None, "ค่าออกแบบ ขออนุญาต ควบคุมงาน และประกัน"))

NOT_YET = ((("wall",), "ผนัง"), (("roof",), "หลังคา"), (("open",), "ประตูและหน้าต่าง"), (("ceil",), "ฝ้าเพดาน"), (("floor",), "ปูพื้นและกระเบื้อง"), (("paint",), "ทาสี"),
           (("san",), "สุขภัณฑ์"), (("drain", "water", "tank"), "ท่อน้ำและถัง"), (("elec", "wire"), "ไฟฟ้า"))   # sections of a whole house


def lumps(bk):
    """Work no piece stands for, the same four lines in every house (references/takeoff-rules.md "Work with no piece")."""
    bk.material("prep", "งานเตรียมการ (วางผัง ปรับพื้นที่ น้ำ ไฟ ส้วมชั่วคราว)", 1, "งาน", "เหมา · ขุดดินและถมมีแถวของตัวเอง", [],
                form="ปรับพื้นที่ (วางผัง ขุดดิน ถมกลับ)", guess="ยอดเหมาของฟอร์มรวมขุดและถมไว้ด้วย จึงอาจสูงไป และไม่ได้แยกค่าน้ำ ไฟ ส้วมชั่วคราว ขอยอดจริงจากผู้รับเหมา", labour=0, work="ค่าแรงรวมในราคาเหมา")
    bk.add("prep", "ค่าขนส่งวัสดุ และค่าคอนกรีตไม่เต็มคัน", 1, "งาน", "เหมา · คอนกรีตผสมเสร็จต่ำกว่าเที่ยวเต็มมีค่าส่วนต่าง", [],
           why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", labour=0, work="ไม่มีค่าแรง")
    bk.add("clean", "ทำความสะอาดและขนเศษวัสดุก่อนส่งมอบ", 1, "งาน", "เหมา", [], why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", **bk.ask)
    if bk.storeys > 1:
        bk.add("prep", "นั่งร้านงานภายนอก", 1, "งาน", "เหมา อาคารหลายชั้น", [], why="⚠ ไม่ใช่สินค้าหน้าร้าน สืบราคาจากร้านค้าเอง", **bk.ask)
    else:
        bk.left_out["นั่งร้าน"] = "อัตราค่าแรง ว480 งานฉาบและงานสีสูงไม่เกิน 4 ม. รวมนั่งร้านแล้ว"
    if not any("ยาแนวกระเบื้อง" in r["label"] for r in bk.rows):
        bk.left_out["ยาแนวกระเบื้อง"] = "โมเดลยังไม่มีงานปูกระเบื้อง"
    if not any("รางน้ำฝน" in r["label"] for r in bk.rows):
        bk.left_out["รางน้ำ"] = "โมเดลไม่มีรางน้ำฝน"


def leftover(bk, pool):
    """Every piece the rules did not know, as a row that says so."""
    for g in pool:
        if g.el == "grid" or g.has("^(งาน)?วางผัง|^นั่งร้าน"):
            bk.skip(g, "รวมในแถวงานเตรียมการ" if not g.has("นั่งร้าน") else "อัตราค่าแรงทาสีรวมนั่งร้านแล้ว")
            continue
        if not (g.th or g.el):
            continue   # a display face: no product, no element (boq_coverage.py asks no row for it either)
        n, m, a, v = g.total("count"), g.total("length"), g.total("area"), g.m3()
        vol = g.el in ("concrete", "soil", "screed")
        q, unit = (up(n), "ชุด") if n else (round(m, 2), "ม.") if m else (round(a, 2), "ตร.ม.") if a else (round(v, 3), "ลบ.ม.") if vol and v > EPS else (len(g.xs), "ชุด")
        bk.material(qty_structure.sec_of(g), clean(g.th) or f"ชิ้นงาน {g.el} {g.ty}", q, unit, f"อ่านจากชิ้นในโมเดล {g.key}", [g.key],
                    flag=f"⚠ {UNKNOWN} ตรวจปริมาณและหน่วยซื้อก่อนใช้", buy=dict(kind="unknown", words=clean(g.th)), **bk.ask)


TOGETHER = (("wc", ("paper", "bidet"), "ที่ใส่กระดาษหรือสายชำระ"), ("shower", ("shower_valve",), "วาล์วฝักบัว"))


def doubles(bk):
    """Some builders count a toilet's bowl and cistern, or a shower's hose and head, as two. Beside as many paper holders
    or valves as there really are, exactly twice is that; any other number is asked."""
    total = lambda *kinds: max((sum(r["q"] for r in bk.rows if (r["buy"] or {}).get("kind") == k and r["q"]) for k in kinds), default=0)
    for kind, partners, name in TOGETHER:
        n, m = total(kind), total(*partners)
        rows = [r for r in bk.rows if (r["buy"] or {}).get("kind") == kind]
        if not m or n <= m:
            continue
        near = all(g.spread() <= 1.2 for g in bk.all if g.key in (rows[0]["keys"] or []))   # one set stands within a metre
        if n == 2 * m and len(rows) == 1 and (m > 1 or near):
            rows[0].update(q=m, flag=f"⚠ {DOUBLE} {txt(n)} เพราะนับชิ้นส่วนแยกกัน ใช้ {txt(m)} ชุด ตาม{name}")
        else:
            for r in rows:
                r["flag"] = f"⚠ {DOUBLE} {txt(n)} ชุด แต่มี{name} {txt(m)} ชุด นับในแบบก่อนใช้"


def floor_area(bk):
    """Usable floor: the finished floors of the rooms and the porch, without stairs and carport; else the ground slabs."""
    tiles = [g for g in bk.all if g.st == "ST11" and g.el in ("tile", "floor_tile") and g.th and not g.has("ผนัง|บันได|ลูกตั้ง") and not g.ty.startswith("P")]
    seen, a = set(), 0
    for g in tiles:
        if clean(g.th) not in seen or g.total("area"):
            a += g.total("area") or g.m2()
        seen.add(clean(g.th))
    deck = sum(g.m2() for g in bk.all if g.st == "ST19" and g.has("^ไม้พื้น"))
    if a > 5:
        return round(a + deck, 2), "พื้นปูผิวในห้อง" + (f" {txt(a)} + พื้นชาน {txt(deck)}" if deck else " และเฉลียง")
    slabs = [g for g in bk.all if g.st == "ST04" and g.el == "concrete" and not g.has("โรงรถ|สัน")]
    a = sum(g.total("area") or sum((o.get("area") or {}).get("up", 0) for o in g.xs) for g in slabs)
    return round(a, 2), "พื้นหล่อในโมเดล (ยังไม่มีพื้นปูผิว)"


def note_of(r):
    """A row's note: what to check, how the quantity was worked out, where the price and the labour come from."""
    why = r["why"]
    if r["price"] is None and r["buy"] and "สืบราคา" not in why:
        why = f"⚠ {UNSEARCHED}"
    parts = [r["flag"], why if why.startswith(f"⚠ {UNSEARCHED}") else "", r["note"], "" if why.startswith(f"⚠ {UNSEARCHED}") else why, r["work"]]
    s = " · ".join(p.strip(" ·") for p in parts if p and p.strip(" ·"))
    return re.sub(r"\s+", " ", s).lstrip("=+@- ")


def unique(bk):
    """Two pieces, one name: each says which piece it is, so a row's name finds that row alone."""
    by, order = {}, [s for s, _, _ in Book.SECTIONS]
    for r in sorted(bk.rows, key=lambda r: order.index(r["sec"])):
        by.setdefault(r["label"], []).append(r)
    for same in by.values():
        for i, r in enumerate(same[1:], 2):
            r["label"] += f" [{(r['keys'] or [bk.name(r['sec'])])[0]}]"
            if sum(x["label"] == r["label"] for x in bk.rows) > 1:
                r["label"] = f"{r['label'][:-1]} · {i}]"


OVER = {"set": {"qty", "unit", "price", "labour", "owner", "note", "from"}, "add": {"section", "label", "qty", "unit", "price", "labour", "note", "from", "pieces"}}


def check_override(bk, o):
    """A word overrides.json does not know, or a row it does not find, stops the run: nothing the user asked is skipped in silence."""
    bad = [k for k in o if k not in ("set", "add", "drop", "out_of_stock")]
    bad += [f"set {lab!r}: {k}" for lab, new in (o.get("set") or {}).items() for k in new if k not in OVER["set"]]
    bad += [f"add {a.get('label')!r}: {k}" for a in o.get("add") or [] for k in a if k not in OVER["add"]]
    bad += [f"add: ไม่มีชื่อแถว {a}" for a in o.get("add") or [] if not a.get("label")]
    bad += [f"add {a.get('label')!r}: section {a['section']!r}" for a in o.get("add") or [] if a.get("section") and a["section"] not in [s for s, _, _ in Book.SECTIONS]]
    stock = o.get("out_of_stock") or {}
    bad += [f"out_of_stock: {v!r}" for v in ([stock] if isinstance(stock, str) else stock.values()) if v not in ("spec", "near")]
    names = {r["label"] for r in bk.rows} | {a.get("label") for a in o.get("add") or []} | {"*"}
    bad += [f"out_of_stock: ไม่มีแถวชื่อ {lab!r}" for lab in ({} if isinstance(stock, str) else stock) if lab not in names]
    if bad:
        raise SystemExit("overrides.json: ไม่รู้จัก " + " · ".join(bad) + " (ดูคำที่ใช้ได้ใน references/qty-format.md)")


def override(bk, o):
    check_override(bk, o)
    mine = lambda new: "ราคาของผู้ใช้" + (f" ({new['from']})" if new.get("from") else "")   # "from": the list or workbook it stands in
    for lab, why in (o.get("drop") or {}).items():
        hit = [r for r in bk.rows if r["label"] == lab]
        if not hit:
            raise SystemExit(f"overrides.json: ไม่มีแถวชื่อ {lab!r} (คัดชื่อจากไฟล์ปริมาณให้ตรงทุกตัวอักษร)")
        for r in hit:
            bk.rows.remove(r)
            for k in r["keys"] or []:
                if not any(k in (x["keys"] or []) for x in bk.rows):
                    bk.excluded[k] = str(why) or "ผู้ใช้ตัดออก"
    for lab, new in (o.get("set") or {}).items():
        hit = [r for r in bk.rows if r["label"] == lab]
        if not hit:
            raise SystemExit(f"overrides.json: ไม่มีแถวชื่อ {lab!r} (คัดชื่อจากไฟล์ปริมาณให้ตรงทุกตัวอักษร)")
        r = hit[0]
        if "price" in new:
            r.update(price=new["price"], why=mine(new) if new["price"] is not None else r["why"], buy=None if new["price"] is not None else r["buy"])
        if "labour" in new:
            r.update(labour=new["labour"], work="ค่าแรงของผู้ใช้", pct=False)
        r.update({"q" if k == "qty" else k: new[k] for k in ("qty", "unit", "owner") if k in new})
        if "qty" in new and any(w in r["flag"] for w in (UNKNOWN, DOUBLE)):
            r["flag"] = ""   # the question about its quantity is answered
        if new.get("note"):
            r["note"] = f"ผู้ใช้แก้: {new['note']} · {r['note']}"
    for a in o.get("add") or []:
        bk.add(a.get("section", "out"), a["label"], a.get("qty"), a.get("unit", "งาน"), a.get("note", ""), a.get("pieces") or [], price=a.get("price"), labour=a.get("labour"),
               why=mine(a) if a.get("price") is not None else "⚠ สืบราคาจากร้านค้าเอง", work="ค่าแรงของผู้ใช้" if a.get("labour") is not None else bk.ask["work"])


def colours(bk, takeoff):
    """The colour each visible product is looked for in: the one the row names, else the one most of its pieces are drawn in."""
    word = {m: c["word"] for m, c in ((takeoff.get("source") or {}).get("colours") or {}).items() if c.get("hex")}
    by = {g.key: g for g in bk.all}
    for r in bk.rows:
        if r["buy"]:
            drawn = [word.get((o.get("mat") or [None])[0]) for k in r["keys"] or [] if k in by for o in by[k].xs]
            drawn = sorted(d for d in drawn if d)
            hue = store_rules.hue(r["buy"]["kind"], r["label"], max(drawn, key=drawn.count) if drawn else None)
            if hue:
                r["buy"] = dict(r["buy"], hue=hue)


def price(bk, opts):
    """Settle the rows a store answered: today's picks first, then the saved ones. (searches left, csv lines of today)"""
    found, saved = opts.get("found") or {}, opts.get("saved") or {}   # {rule name: (pick or None, the day seen)}
    stock = (opts.get("overrides") or {}).get("out_of_stock") or {}   # "spec" or "near" for all, or {"<row label>": …, "*": …}
    choice = lambda lab: stock if isinstance(stock, str) else stock.get(lab, stock.get("*"))
    lines, todo = {}, []
    for r in bk.rows:
        asked = store_rules.shops(dict(r["buy"], unit=r["unit"], label=r["label"]), not opts.get("no_home")) if r["buy"] and r["q"] else []
        if r["buy"] and r["price"] is None and not r["q"]:
            r["why"] = "⚠ รอปริมาณก่อน แล้วจึงสืบราคา"
        elif r["buy"] and r["price"] is None and not asked:
            r["why"] = "⚠ ไม่มีกฎค้นราคาของงานนี้ สืบราคาจากร้านค้าเอง"
        for i, (shop, rule) in enumerate(asked):
            k = store_price.key(rule, r["buy"]["kind"])
            if k not in found and k not in saved:
                todo.append((r, (shop, k, rule)))   # this store before the next one
                break
            pick, seen = found[k] if k in found else saved[k]
            if k in found and len(pick or ()) <= 10:   # a size that is out of stock today is looked up again next time, not kept
                lines[k] = store_price.line(k, rule, pick, seen)
            if not pick and i + 1 < len(asked):
                continue
            if store_price.settle(r, pick, seen, choice(r["label"]), shop if pick else "และ".join(s for s, _ in asked), rule):
                break
    taps = sum(r["q"] for r in bk.rows if store_price.WITH_TAP in r["why"])   # these sinks' prices hold a tap: its own row would count it twice
    mine = (opts.get("overrides") or {}).get("set") or {}
    for r in [r for r in bk.rows if (r["buy"] or {}).get("kind") == "sink_tap" and r["q"] and r["label"] not in mine]:
        if not taps:
            break
        gone = min(taps, r["q"])
        taps, r["q"] = taps - gone, r["q"] - gone
        if r["q"]:
            r["note"] += f" · หัก {txt(gone)} ชุดที่มากับซิงก์"
            continue
        bk.rows[:] = [x for x in bk.rows if x is not r]
        for k in r["keys"] or []:
            bk.excluded[k] = "ก๊อกรวมอยู่ในราคาซิงก์แล้ว"
    return store_price.searches([s for r, s in todo if any(x is r for x in bk.rows)]), [lines[k] for k in sorted(lines)]


def build(takeoff, opts=None):
    """(quantity file, what is left to search, today's price lines) of a take-off."""
    opts = opts or {}
    kind = (takeoff.get("source") or {}).get("kind")
    spec = (takeoff.get("source") or {}).get("house_spec") or {}
    storeys = int(spec.get("storeys") or 1)
    bk = Book(Rates(), storeys)
    bk.all = groups(takeoff)
    pool = list(bk.all)
    if kind == "construction" and pool:
        area, how = floor_area(bk)
        bk.area = area
        for rule in qty_structure.RULES + qty_finish.RULES:
            rule(bk, pool)
        leftover(bk, pool)
    else:
        area, how = qty_sales.rows(bk, takeoff)
    doubles(bk)
    lumps(bk)
    colours(bk, takeoff)
    unique(bk)
    override(bk, opts.get("overrides") or {})
    unique(bk)
    left, lines = price(bk, opts)
    area = opts.get("floor_area") or area
    if not area:
        raise SystemExit("make_qty: วัดพื้นที่ใช้สอยจากโมเดลนี้ไม่ได้ ถามผู้ใช้แล้วใส่ --floor-area <ตร.ม.>")
    for r in bk.rows:
        if r["pct"]:
            r["labour"] = round(r["price"] * 0.30 + 1e-9, 2) if r["price"] is not None else None
            if r["price"] is None:
                r["work"] += " (คิดเมื่อมีราคาวัสดุ)"
    sheets = []
    for i, (name, title) in enumerate(Book.SHEETS):
        secs = []
        for sec, sheet, sname in Book.SECTIONS:
            rows = [r for r in bk.rows if r["sec"] == sec] if sheet == i else []
            if not rows:
                continue
            code, out = f"{i + 1}.{len(secs) + 1}", []
            for r in rows:
                note = note_of(r)
                out.append([r["label"], r["q"], r["unit"], r["price"], r["labour"], note, r.get("owner"), r["keys"]])
            secs.append({"code": code, "name": sname, "rows": out})
        if not secs:
            secs = [{"code": f"{i + 1}.1", "name": name, "rows": [[f"{name} (โมเดลยังไม่มีงานนี้)", None, "งาน", None, None, "⚠ ถอดจากแบบหรือให้ผู้รับเหมาเสนอ", None, None]]}]
        sheets.append({"name": name, "title": title, "sections": secs})
    without = [w for pat, w in MISSING if not pat or not any(re.search(pat, r["label"]) for r in bk.rows)]
    if kind == "construction":   # a model still being built: its total is not the house's
        have = {r["sec"] for r in bk.rows if r["keys"]}
        yet = [w for s, w in NOT_YET if not have & set(s)]
        if yet:
            bk.notes.insert(0, "⚠ โมเดลยังไม่มีงานเหล่านี้ ยอดรวมจึงยังไม่ใช่ราคาทั้งหลัง: " + " · ".join(yet))
    qty = {"project": dict({"title": "ใบประมาณราคา (BOQ)", "desc": "บ้านพักอาศัย ถอดปริมาณจากโมเดล 3 มิติ", "doc_no": "BOQ-001", "name": "–", "owner": "–", "place": "–", "date": "–",
                            "by": "nuea.ai BOQ จากโมเดล Blender"}, **{k: v for k, v in (opts.get("project") or {}).items() if v}),
           "floor_area": area, "rates": dict({"overhead": 0.05, "profit": 0.10, "vat": 0.07}, **(opts.get("rates") or {})), "sheets": sheets,
           "notes": [f"พื้นที่ใช้สอย {txt(area)} ตร.ม. คิดจากโมเดล: {how}" if not opts.get("floor_area") else f"พื้นที่ใช้สอย {txt(area)} ตร.ม. ตามที่ผู้ใช้บอก",
                     "ไม่รวมในราคานี้ ต้องตั้งงบเผื่อต่างหาก: " + " · ".join(without)] + bk.notes}
    if bk.excluded:
        qty["excluded"] = dict(sorted(bk.excluded.items()))
    if bk.left_out:
        qty["left_out"] = bk.left_out
    return qty, left, lines


def main(argv):
    utf8_out()   # a Windows console or pipe in Thai or Western letters cannot print "·"
    if argv == ["--selftest"]:
        import qty_selftest
        return qty_selftest.run()
    flags = ("--out", "--overrides", "--name", "--owner", "--place", "--date", "--by", "--title", "--floor-area", "--overhead", "--profit", "--vat", "--saved", "--search", "--csv")
    opt, files, found, it = {}, [], {}, iter(argv)
    for a in it:
        if a == "--found":   # once for each store's answers
            found.update(store_price.read_found(next(it, "")))
        elif a == "--no-home":
            opt[a] = True
        elif a in flags:
            opt[a] = next(it, None)
        elif a.startswith("--"):
            raise SystemExit(__doc__)
        else:
            files.append(a)
    if len(files) != 1 or not opt.get("--out"):
        raise SystemExit(__doc__)
    takeoff = bc.read_json(files[0])
    over = bc.read_json(opt["--overrides"]) if opt.get("--overrides") and os.path.exists(opt["--overrides"]) else {}
    saved = {}
    if opt.get("--saved") and os.path.exists(opt["--saved"]):
        with open(opt["--saved"], encoding="utf-8-sig", newline="") as fh:
            saved = store_price.from_saved([r for r in list(csv.reader(fh))[1:] if len(r) == 12], dt.date.today())
    qty, left, lines = build(takeoff, dict(
        overrides=over, found=found, no_home=opt.get("--no-home"), saved=saved, floor_area=float(opt["--floor-area"]) if opt.get("--floor-area") else None,
        project={k: opt.get(f"--{k}") for k in ("title", "name", "owner", "place", "date", "by")},
        rates={k: float(opt[f"--{k}"]) for k in ("overhead", "profit", "vat") if opt.get(f"--{k}")}))
    out = opt["--out"]
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(qty, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    rows = [r for s in qty["sheets"] for c in s["sections"] for r in c["rows"]]
    print(f"rows {len(rows)} · floor area {qty['floor_area']} m2 · products to search: {sum(len(s['r']) for s in left)} with {len(left)} searches · wrote {out}")
    if opt.get("--csv") and lines:
        with open(opt["--csv"], "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows([store_price.COLS] + lines)
        print(f"prices seen {' '.join(sorted({ln[-1] for ln in lines}))}: {len(lines)} lines · wrote {opt['--csv']}")
    if opt.get("--search"):
        if left or os.path.isdir(opt["--search"]):   # with nothing left, the files of the last search go
            store_price.loader(left, opt["--search"])
        for shop, (_, _, stem) in store_price.SITES.items():
            n = sum(s["at"] == shop for s in left)
            if n:
                print(f"  {shop}: {n} pages · {stem}.json in {opt['--search']}")
        if not left:
            print("nothing left to search")
    for r in rows:
        ask = [p.lstrip("⚠ ") for p in (r[5] or "").split(" · ") if any(w in p for w in (UNKNOWN, DOUBLE, store_price.CHOOSE))]
        if ask:
            print(f"  ⚠ check with the user: {r[0]} = {r[1]} {r[2]} · {' · '.join(ask)}")
    text, bad = bc.report(bc.coverage(takeoff, qty), bc.first_th(takeoff))
    print(text)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
