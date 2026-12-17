"""Store prices by rule: the searches a BOQ still needs, written for the browser, and each pick turned into a row's price.
make_qty.py calls it; the product is chosen in the page by store_pick.js, so nobody has to read 48 products a search."""
import datetime as dt
import hashlib
import json
import math
import os
import re

import store_rules
from qty_book import ASK_SHOP, NOT_SEARCHED, txt

HERE = os.path.dirname(os.path.abspath(__file__))
N = r"(\d+(?:\.\d+)?)"
FR = store_rules.FR
PIECE = r"(?:ตัว|ชิ้น|อัน|ดอก|ก้อน|เส้น|ชุด|แผ่น)"
PACK = r"(?:แพ็[กค]|กล่อง|ถุง|ชุด)"
KEEP_DAYS = 30   # as price_cache.py: a price seen longer ago is looked up again
CHOOSE = "ขนาดที่ตรงหรือใกล้แบบที่สุดหมดชั่วคราว เลือกราคาตามสเปกหรือขนาดใกล้เคียงที่มีของ"   # make_qty.py prints these rows as a question
WITH_TAP = "ราคานี้รวมก๊อกแล้ว"   # make_qty.py then leaves the tap's own row out
TAP = r"(?:\+|(?<!ไม่)(?:พร้อม|แถม|รวม))(?:(?!ไม่|รู)[^+()]){0,15}?ก[๊็]อก"   # "มีรูก๊อก" and "ไม่รวมก๊อก" hold no tap
COLS = ["label", "term", "code", "name", "regular", "now", "unit", "bulk", "price used", "conversion", "discount %", "seen"]


def key(rule, kind):
    """A short name for a rule, the same in every house: saved prices are kept under it."""
    pick = {f: v for f, v in rule.items() if f != "u"}   # what the product is, not how its unit becomes the row's
    return f"{kind}-{hashlib.sha256(json.dumps(pick, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:6]}"


def searches(todo):
    """[{at: store, u: term, r: [[id, rule], …]}] for [(store, id, rule)]: one search a term, whatever the rows."""
    by = {}
    for shop, k, rule in todo:
        by.setdefault((shop, rule["t"][0]), {})[k] = rule
    return [{"at": shop, "u": t, "r": [[k, q] for k, q in rs.items()]} for (shop, t), rs in by.items()]


# store: (its page a search goes after, what reads the page, the name of its files)
SITES = {store_rules.STORE2: ("https://www.homesukkapan.com/products/categories?per_page=all&category_id=", "homesukkapan_extract.js", "home"),
         store_rules.STORE1: ("https://www.thaiwatsadu.com/search/", "thaiwatsadu_extract.js", "search")}


def loader(plan, folder):
    """The files of each store that has searches left, the one to search first in front; files of an earlier run go. [names]"""
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if re.fullmatch(r"(?:home|search)(?:_\d+\.js|\.json)|load_\d+\.js", f):
            os.remove(os.path.join(folder, f))
    return [n for shop in SITES for n in load_site([s for s in plan if s["at"] == shop], folder, *SITES[shop])]


def load_site(plan, folder, url, extract, stem):
    """Write <stem>.json: the extractor, the picker and the plan, which the page reads from a file input into its
    storage (SKILL.md step 4). The same as <stem>_1.js, <stem>_2.js, … for a browser tool that cannot upload a file."""
    if not plan:
        return []
    store = {"nueaUrl": url, "nueaOpen": "0"}
    for name, path in (("nueaExt", extract), ("nueaPick", "store_pick.js")):
        with open(os.path.join(HERE, path), encoding="utf-8") as fh:
            lines = [ln.strip() for ln in fh if ln.strip() and not ln.strip().startswith("//")]
        store[name] = "\n".join(re.sub(r"\s{2,}// [^'\"`]*$", "", ln) for ln in lines)
    page = [{"u": s["u"], "r": [[k, dict({f: v for f, v in q.items() if f not in ("u", "t", "s")}, **({"s": q["s"][:1]} if q.get("s") else {}), **({"t": q["t"][1:]} if len(q["t"]) > 1 else {}))]
                                for k, q in s["r"]]} for s in plan]   # what the page needs: the conversion stays here
    store["nueaPlan"] = json.dumps(page, ensure_ascii=False, separators=(",", ":"))
    parts = []
    for name, text in store.items():
        for i in range(0, len(text), 6000):
            had = f"localStorage.getItem('{name}') + " if i else ""
            parts.append(f"localStorage.setItem('{name}', {had}{json.dumps(text[i:i + 6000], ensure_ascii=False)}); '{name} ' + localStorage.getItem('{name}').length")
    parts.append("localStorage.removeItem('nueaFound'); localStorage.setItem('nueaAt', 0); JSON.parse(localStorage.getItem('nueaPlan')).length + ' searches'")
    names = [os.path.join(folder, f"{stem}.json")]
    with open(names[0], "w", encoding="utf-8") as fh:
        json.dump(store, fh, ensure_ascii=False)
    for i, p in enumerate(parts, 1):
        names.append(os.path.join(folder, f"{stem}_{i}.js"))
        with open(names[-1], "w", encoding="utf-8") as fh:
            fh.write(p + "\n")
    return names


# ---- from the product's unit to the row's

def length(name):
    """The length in metres a product's name states, or None."""
    m = re.findall(N + r"\s*หลา", name)
    if m:
        return round(float(m[-1]) * 0.9144, 3)
    m = re.findall(N + r"\s*(?:เมตร|ม\.|m\b)(?!\s*ม)", name)
    if m:
        return float(m[-1])
    m = re.findall(N + r"\s*ฟุต", name)
    if m:
        return round(float(m[-1]) * 0.3048, 3)
    cm = [float(x) for g in re.findall(N + r"\s*x\s*" + N + r"(?:\s*x\s*" + N + r")?\s*ซม", name) for x in g if x]
    return max(cm) / 100 if cm and max(cm) >= 90 else None


def frac(x):
    """1 1/2 → 1.5"""
    return sum(float(p.split("/")[0]) / float(p.split("/")[1]) if "/" in p else float(p) for p in x.split())


def across(name):
    """A stick's cross-section in cm, the larger side first: the sizes its name states, without its length (2.5 x 300 x 2.5,
    3/4 x 4 นิ้ว x 3 เมตร)."""
    inch = re.search(r"((?:\d+\s+)?\d+/\d+|\d+)\s*x\s*((?:\d+\s+)?\d+/\d+|\d+)\s*นิ้ว", name)
    m = re.search(N + r"\s*x\s*" + N + r"(?:\s*x\s*" + N + r")?\s*(ซม|มม)", name)
    sides = [frac(x) * 2.54 for x in inch.groups()] if inch else [float(x) * (0.1 if m.group(4) == "มม" else 1) for x in m.groups()[:3] if x] if m else []
    return sorted((x for x in sides if x < 90), reverse=True)[:2]


def sides(text):
    """The two larger sides in cm of the first size a text gives (375 × 780 × 785 มม., 60 x 90 cm.), or None."""
    m = re.search(N + r"\s*[x×]\s*" + N + r"(?:\s*[x×]\s*" + N + r")?\s*(มม|mm|ม\.|m\b)?", text, re.I)
    if not m:
        return None
    v = sorted((float(x) for x in m.groups()[:3] if x), reverse=True)[:2]
    k = 100 if (m.group(4) or "").lower() in ("ม.", "m") else 0.1 if m.group(4) or v[0] > 300 else 1   # a page may leave the unit out
    return [x * k for x in v]


def pack_count(name, unit=""):
    """How many pieces a pack holds; 1 when it is sold by the piece, None when the name says a pack but not how many."""
    m = re.search(PACK + r"\s*\(?\s*(?:ละ\s*)?(\d+)\s*" + PIECE, name) or re.search(r"(\d+)\s*" + PIECE + r"\s*/\s*" + PACK, name)
    if m:
        return int(m.group(1))
    return None if re.search(r"แพ็[กค]|กล่อง\s*\(|\(\s*กล่อง", name) or re.match(r"pack|box|case", unit or "", re.I) else 1


def steel_kg(word, name):
    """kg of the stick a store's steel section is, from the sizes in its name (inches at 25 mm)."""
    t = re.search(N + r"\s*มม", name)
    s = re.search(N + r"\s*x\s*" + N + r"(?:\s*x\s*" + N + r")?\s*(นิ้ว|มม)", name)
    inch = re.search(r"((?:\d+\s+)?\d+/\d+|\d+)\s*x\s*((?:\d+\s+)?\d+/\d+|\d+)\s*นิ้ว", name)
    if not t or not (s or inch):
        return None
    if inch:
        a, b, c = frac(inch.group(1)) * 25, frac(inch.group(2)) * 25, 0
    else:
        a, b, c = float(s.group(1)), float(s.group(2)), float(s.group(3) or 0)
    t = float(t.group(1))
    long = length(name) or 6.0
    if word == "เหล็กตัวซี":
        area = (a + 2 * b + 2 * (c or 20) - 4 * t) * t
    elif word in ("เหล็กฉาก", "เพลท"):
        area = (a + b - t) * t
    else:
        area = (2 * (a + b) - 4 * t) * t
    return area * 0.00785 * long


def out_of_scale(how, each, price):
    """The same goods cut to another size cost between a fifth and five times the store's piece; anything else is a size
    read wrong (a length taken for a width), and a wrong price is worse than none. A plate from an angle and a metre
    from a roll are small parts by nature."""
    kind, *arg = how or ["each"]
    small = kind == "steel" and arg[0] == "เพลท" or kind == "len" and arg[0] <= 1
    return kind in ("girth", "deck", "frame", "m2", "len", "steel", "purlin", "litre") and not small and not 0.2 <= each / price <= 5


def cut_to(price, ratio, calc):
    """The price of the size asked for; within 2 % it is that size, at its own price and with no arithmetic."""
    return (price, None, None, "") if abs(ratio - 1) <= 0.02 else (price * ratio, None, None, calc)


def convert(row, how, name, unit, price):
    """(price in the row's unit, new quantity or None, new unit or None, the arithmetic) or None: the name does not say."""
    low = re.sub(r"(\d),(?=\d{3})", r"\1", name.lower().replace("×", "x"))
    low = re.sub(r"(\d)\.(\d/\d)", r"\1 \2", low)   # 1.1/2 นิ้ว is one and a half
    kind, *arg = how or ["each"]
    if kind == "each":
        return price, None, None, ""
    if kind == "kg":
        m = re.findall(N + r"\s*กก", low)
        return (price / float(m[-1]), None, None, f"{txt(price)} ÷ {m[-1]} กก.") if m else None
    if kind in ("pack", "pack_each", "hinge"):
        n = pack_count(low, unit)
        if not n:
            return None   # a pack's price for one piece would be many times too much
        if kind == "hinge":
            return price / n * arg[0], None, None, f"{txt(price)} ÷ {n} × {arg[0]} ตัว" if n != arg[0] else ""
        if kind == "pack_each":
            return price / n, None, None, f"{txt(price)} ÷ {n}" if n > 1 else ""
        if n == 1:
            return price, None, None, ""
        return price, math.ceil(row["q"] / n - 1e-9), "แพ็ก", f"{txt(row['q'])} {row['unit']} ÷ {n} ต่อแพ็ก"
    if kind == "steel":
        kg = steel_kg(arg[0], low)
        if kg and abs(kg - arg[1]) <= arg[1] * 0.05:   # the same section: its own price, no arithmetic
            return price, None, None, ""
        return (price / kg * arg[1], None, None, f"{txt(price)} ÷ {txt(kg)} กก. = {price / kg:.2f}/กก. × {txt(arg[1])} กก.") if kg else None
    if kind == "purlin":
        t = re.search(N + r"\s*(?:มม|x\s*\d)", low)
        long = length(low)
        if not t or not long:
            return None
        return cut_to(price, arg[0] / float(t.group(1)) * arg[1] / long, f"{txt(price)} × {txt(arg[0])}/{t.group(1)} มม. × {txt(arg[1])}/{txt(long)} ม.")
    if kind == "len":
        long = (length(low) or 0) * (pack_count(low) or 1)
        if not long:
            return None
        return (price, None, None, "") if abs(long - arg[0]) <= arg[0] * 0.02 else (price * arg[0] / long, None, None, f"{txt(price)} × {txt(arg[0])}/{txt(long)} ม.")
    if kind == "m2":
        m = re.search(N + r"\s*x\s*" + N + r"\s*(?:x\s*[\d.]+\s*)?ซม", low)
        a = float(m.group(1)) * float(m.group(2)) / 1e4 if m else 0
        return (price / a * arg[0], None, None, "" if abs(a - arg[0]) <= arg[0] * 0.02 else f"{txt(price)} ÷ {txt(a)} ตร.ม. × {txt(arg[0])} ตร.ม.") if a else None
    if kind == "box":
        m = re.search(r"case of (\d+)", unit.lower()) or re.search(r"กล่อง\s*(\d+)\s*แผ่น", low)
        n = int(m.group(1)) if m else 1
        if row["unit"] == "กล่อง" and arg[0]:
            return price, math.ceil(row["q"] * arg[0] / n - 1e-9), "กล่อง", f"{txt(row['q'])} กล่อง × {arg[0]} แผ่น ÷ {n} แผ่น/กล่องที่ขาย" if n != arg[0] else ""
        s = re.search(N + r"\s*x\s*" + N + r"(?:\s*x\s*[\d.]+)?\s*(ซม|มม)?", low)
        usual = arg[1] if len(arg) > 1 else None
        a = float(s.group(1)) * float(s.group(2)) / (1e6 if s.group(3) == "มม" else 1e4) if s and (s.group(3) or not usual) else usual or 0
        return (price / (n * a), None, None, f"{txt(price)} ÷ {txt(round(n * a, 3))} ตร.ม./กล่อง") if a else None
    if kind in ("litre", "gallon"):
        m = re.search(FR + r"\s*(ลิตร|แกลลอน|แกลอน|มล|gl|l\b)", low)
        if not m:
            return None
        litres = frac(m.group(1)) * (1 if m.group(2) in ("ลิตร", "l") else 0.001 if m.group(2) == "มล" else 3.785)
        want = arg[0] if arg else 3.785
        return (price, None, None, "") if abs(litres - want) <= want * 0.1 else (price * want / litres, None, None, f"{txt(price)} × {txt(want)}/{txt(litres)} ลิตร")
    if kind == "roll_m2":
        m = re.search(N + r"\s*x\s*" + N + r"(?:\s*x\s*" + N + r")?\s*(ซม|เมตร|ม\.|m\b)", low)
        if not m:
            return None
        wide, far = sorted((float(x) for x in m.groups()[:3] if x), reverse=True)[:2]   # a third figure is the thickness
        a = wide * far / (1e4 if m.group(4) == "ซม" else 1)
        return (price / a, None, None, f"{txt(price)} ÷ {txt(a)} ตร.ม./ม้วน") if a > 0.2 else None
    if kind == "frame":   # a frame is its two jambs and its head
        m = re.search(N + r"\s*x\s*" + N, low)
        if not m:
            return None
        has, want = float(m.group(1)) + 2 * float(m.group(2)), arg[0] + 2 * arg[1]
        return (price, None, None, "") if abs(has - want) <= want * 0.02 else (price * want / has, None, None, f"{txt(price)} × เส้นรอบวงกบ {txt(want)}/{txt(has)} ซม.")
    if kind == "sets":
        return price * arg[0], None, None, f"{arg[0]} กระป๋อง × {txt(price)} ยังไม่รวมสีรองพื้น"
    if kind == "girth":
        side, long = across(low), length(low)
        if len(side) < 2 or not long:
            return None
        g = round(sum(side), 2)
        return cut_to(price, arg[0] / g * arg[1] / long, f"{txt(price)} × รอบหน้าตัด {txt(arg[0])}/{txt(g)} × {txt(arg[1])}/{txt(long)} ม.")
    if kind == "deck":
        side, long = across(low), length(low)
        wide = side[0] / 100 if side and side[0] < 60 else None
        return cut_to(price, arg[0] / (wide * long), f"{txt(price)} ÷ {txt(round(wide * long, 3))} ตร.ม. × {txt(round(arg[0], 3))}") if wide and long else None
    return None


def settle(row, pick, day, choice=None, shop=store_rules.STORE1, rule=None):
    """Put a store's answer into a row: pick (store_pick.js), or None: searched, and the store (or stores) has no such product.
    choice, when the size the row needs is only out of stock: "spec" takes that product's price, "near" the nearest size
    in stock; not chosen yet → the nearest, and the row asks."""
    when = f"{day.day}/{day.month}/{(day.year + 543) % 100}"
    rule = rule or store_rules.rule(dict(row["buy"], unit=row["unit"]))
    had = row["price"]
    got, stock = None, ""
    if pick and len(pick) > 10:
        pick, gone = pick[:10], pick[10]
        gone_ = re.sub(r"\s+", " ", gone[1])[:60] + f" #{gone[0]} {txt(float(gone[3]))}"
        if choice == "spec":
            pick, stock = gone[:9] + [gone[9].replace("o", "")], " · หมดชั่วคราว ผู้ใช้เลือกราคาตามสเปก"
        elif choice == "near":
            stock = f" · ผู้ใช้เลือกขนาดใกล้เคียงที่มีของ: {gone_} หมดชั่วคราว"
        else:
            row["flag"] = (row["flag"] + " · " if row["flag"] else "") + f"⚠ {CHOOSE}: {gone_}"
    if pick:
        code, name, regular, now, unit, bulk, n, low, high, flags = pick
        b = re.match(r"(\d+)@([\d.]+)", bulk or "")
        price = float(b.group(2)) if b and row["q"] >= int(b.group(1)) and rule.get("u", ["each"])[0] in ("each", "len") else float(now)
        got = convert(row, rule.get("u"), name, unit, price)
    odd = bool(got) and out_of_scale(rule.get("u"), got[0], price)
    if not got or odd:
        why = f"ราคาที่แปลงได้ผิดสัดส่วนกับสินค้า {pick[0]}" if odd else f"อ่านขนาดจากชื่อสินค้า {pick[0]} ไม่ได้" if pick else f"{shop}ไม่มี"
        if had is None:
            row["why"] = f"⚠ {why} ({when}) {ASK_SHOP}"
        else:
            row["why"] = f"⚠ {why} ({when}) · " + row["why"].replace(f" · {NOT_SEARCHED}", "")
        return False
    each, q, new, calc = got
    row["price"] = round(each + 1e-9, 2)
    if q is not None:
        row.update(q=q, unit=new)
    off = f", ลด {round((1 - price / regular) * 100)}%" if regular and round((1 - price / regular) * 100) >= 1 else ""
    sold = {"pack": "แพ็ก", "box": "กล่อง", "set": "ชุด", "case": "กล่อง", "roll": "ม้วน"}.get((unit or "").lower().split(" ")[0], unit if re.match("[ก-ฮเ]", unit or "") else "ชิ้น")
    src = f"{shop} #{code} {txt(price)}/{sold} ({when}{off})"
    short = re.sub(r"\s+", " ", name)[:70 if shop == store_rules.STORE1 else 200]
    want, has = sides(row["label"]), sides(name.split(" ขนาด: ")[1]) if " ขนาด: " in name else None
    if want and has:   # the product's own page gives the size its name leaves out
        off = max(abs(a - b) / a for a, b in zip(want, has))
        flags = re.sub("[nwz]", "", flags) + ("" if off <= 0.05 else "n" if off <= 1 / 3 else "nw")
    doubt = []
    if high > 3 * low:
        doubt.append(f"ช่วงราคากว้าง {txt(low)}–{txt(high)}")
    if had and row["price"] > 2 * had and q is None:
        doubt.append(f"แพงกว่าฟอร์มสำรอง {txt(had)} เกิน 2 เท่า")
    if "o" in flags:
        doubt.append("หมดชั่วคราว")
    if "t" in flags:
        doubt.append("บางกว่าแบบ")
    if "w" in flags:
        doubt.append("ขนาดต่างจากแบบเกินหนึ่งในสาม")
    silent = ""   # the kind of thing the row is, only its name gives no size: an estimate, not a doubt (LADDER.md)
    if "z" in flags and row["buy"]["kind"] != "downlight":
        silent = "ชื่อสินค้าไม่ระบุขนาด"
    elif "z" in flags:
        doubt.append("ชื่อสินค้าไม่ยืนยันกำลังไฟ")
    if "s" in flags:
        size = re.search(r"มม|นิ้ว|M\d", rule["s"][1])
        if size and not re.search(N + r"\s*(?:มม|นิ้ว)|\bm\d", name, re.I):
            silent = f"ชื่อสินค้าไม่ระบุ {rule['s'][1]}"
        else:
            doubt.append(f"ชื่อสินค้าไม่ยืนยัน {rule['s'][1]}")
    if row["buy"]["kind"] == "sink" and re.search(TAP, name):
        stock += f" · {WITH_TAP}"
    stock += f" · สินค้าที่ได้ราคาไม่ใช่สี{rule['c'][1]}" if "c" in flags else ""
    crossed = rule.get("u", [""])[0] == "steel" and rule["u"][1] == "เพลท"
    if crossed:
        doubt.append("คิดตามน้ำหนักจากเหล็กฉาก ไม่รวมค่าตัดเจาะ")
    who = store_rules.maker(row["label"])   # the maker and the model the row names, against the product's name
    brand = not re.search(who[0], name, re.I) if who else "b" in flags
    other = brand or not any(store_rules.has_model(m, name) for m in store_rules.models(row["label"]) or [""])
    apart = f" · ต่างจากแบบ: {'ยี่ห้อ' if brand else 'รุ่น'}" if other else ""
    # another length, area or section worked into the row's: the nearest size, unless the row only buys a part of a roll
    cut = bool(calc) and rule.get("u", [""])[0] in ("steel", "len", "m2", "girth", "deck", "frame", "purlin") and not (rule["u"][0] == "len" and (rule["u"][1] <= 1 or rule["u"][1] == 75))
    low_ = f" · ⚠ ความมั่นใจต่ำ: {' · '.join(doubt)}" if doubt else ""
    if "s" in flags or "z" in flags:
        row["why"] = f"ราคาประมาณ: {short} {src}{' = ' + calc if calc else ''}{' · ' + silent if silent else ''}{apart}{low_}"
    elif rule.get("u", [""])[0] == "sets":
        row["why"] = f"ราคาประกอบ: {calc} {src}{low_}"
    elif "n" in flags or crossed or cut:
        row["why"] = f"ราคาขนาดใกล้เคียง: {short} {src}{' = ' + calc if calc else ''}{apart}{low_}"
    elif other:
        row["why"] = f"ราคาเทียบเท่า: {short} {src}{' = ' + calc if calc else ''}{apart}{low_}"
    else:
        row["why"] = f"{calc + ' · ' if calc else ''}{short} {src}{low_}"
    row["why"] += stock
    if row["work"] == "ค่าแรงรวมในราคาวัสดุ":   # that was the form's line; a store sells the goods only
        row.update(labour=None, work="⚠ ค่าแรง: บัญชี ว480 ไม่มีงานนี้ ถามผู้รับเหมา")
    return True


def line(k, rule, pick, day):
    """One line of the saved-price file (price_cache.py's twelve columns), kept under the rule's name."""
    if not pick:
        return [k, rule["t"][0], "", "", "", "", "", "", "", "ไม่มีเทียบเท่า: ค้นด้วย " + " / ".join(rule["t"]), "", day.isoformat()]
    code, name, regular, now, unit, bulk, n, low, high, flags = pick
    cut = round((1 - now / regular) * 100) if regular and regular > now else ""
    return [k, rule["t"][0], code, name.lstrip("=+-@"), txt(regular).replace(",", "") if regular else "", txt(now).replace(",", ""), unit, bulk, "", json.dumps([n, low, high, flags]), cut, day.isoformat()]


def read_found(path):
    """{rule name: (pick or None, the day seen)} of one search, from the file store_pick.js saved, a part a line. A line
    changed, left out or out of order stops the run: a price under another product's name looks like any other."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        lines = [ln.rstrip("\r") for ln in fh.read().split("\n") if ln.strip()]
    body, n = [], len(lines)
    for i, ln in enumerate(lines, 1):
        m = re.fullmatch(r"(.*) #(\d+)/(\d+):([0-9a-f]{8})", ln, re.S)
        h = 0
        raw = m.group(1).encode("utf-16-le", "surrogatepass") if m else b""
        for k in range(0, len(raw), 2):
            h = (h * 31 + raw[k] + 256 * raw[k + 1]) % 2 ** 32
        if not m or int(m.group(2)) != i or f"{h:08x}" != m.group(4):
            raise SystemExit(f"{path}: บรรทัดที่ {i} ไม่ตรงกับที่เบราว์เซอร์ให้มา บันทึกไฟล์ใหม่ด้วย ('save') หรือขอบรรทัดนี้ใหม่ด้วย ('dump', {i - 1}) ทั้งบรรทัดรวมเครื่องหมายท้ายบรรทัด")
        body.append(m.group(1))
        n = int(m.group(3))
    if n != len(lines):
        raise SystemExit(f"{path}: มี {len(lines)} ส่วนจากทั้งหมด {n} ส่วน คัดให้ครบก่อน")
    got = json.loads("".join(body))
    if not got:
        return {}   # the search stopped before its first page was read
    if "seen" not in got:
        raise SystemExit(f"{path}: ไม่มีวันที่ของการค้น ค้นร้านนี้ใหม่")
    day = dt.date.fromisoformat(got.pop("seen"))
    for k, p in got.items():
        if p is not None and not (re.fullmatch(r"[a-z_]+-[0-9a-f]{6}", k) and len(p) in (10, 11) and float(p[3]) > 0 and float(p[7]) <= float(p[3]) <= float(p[8])):
            raise SystemExit(f"{path}: คำตอบของ {k} ผิดรูป ค้นร้านนี้ใหม่")
    return {k: (p, day) for k, p in got.items()}


def from_saved(rows, today=None):
    """{rule name: (pick or None, day)} from saved_prices.csv lines written by line(); with today, none of 30 days or more."""
    out = {}
    for r in rows:
        if not re.fullmatch(r"[a-z_]+-[0-9a-f]{6}", r[0]):
            continue   # a line an older version saved under a row's label: not ours to read
        day = dt.date.fromisoformat(r[11])
        if today and (today - day).days >= KEEP_DAYS:
            continue
        if not r[2]:
            out[r[0]] = (None, day)
            continue
        try:
            n, low, high, flags = json.loads(r[9])
        except ValueError:
            n, low, high, flags = 1, float(r[5]), float(r[5]), ""
        out[r[0]] = ([r[2], r[3], float(r[4] or 0), float(r[5]), r[6], r[7], n, low, high, flags], day)
    return out
