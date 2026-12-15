#!/usr/bin/env python3
"""Does the BOQ count every piece of the model? Reads the take-off and the quantity file, no Blender needed.

    python3 boq_coverage.py <house>/boq/takeoff.json <house>/boq/<name>_qty.json [--specs <house>/drawings/exports/model_specs.json]
    python3 boq_coverage.py --selftest

A piece is one a stage built and wrote a product on (`th`). Its key is the head of its takeoff.md stage line:
"STnn element type" (a piece with no element: "STnn (no element) <name>"). It is covered when a row of the quantity
file names that key in its 8th item, or the file's "excluded" gives a reason for it. With --specs (nuea-ai-draftcad's
export of the materials list on sheet A-02), every material group of that list must have a covered piece too, so the
BOQ prices every material the drawings name. Exit 1 when anything is uncovered, or a key names no piece of this model
(a quantity file from another model, or a typo). Standard library only.
"""
import json
import os
import re
import sys
import unicodedata

STAGE = re.compile(r"(?:^|\s)ST(\d{2}[a-z]?)(?:\s|$)")   # as blend_takeoff.py reads a stage collection
OTHER = "other"


LIMIT = 64 << 20   # bytes: a house's takeoff.json is a few MB; a device, a pipe or a huge file is never read


def canon(key):
    return " ".join(str(key).split())


def safe(text, most=100):
    """Text from the house's files as one short line for the report Claude reads: no line breaks, no control or
    format characters, cut short (the files can come from someone else)."""
    one = "".join("?" if unicodedata.category(c)[0] == "C" else c for c in canon(text))
    return one if len(one) <= most else one[:most - 1] + "…"


def piece_keys(takeoff):
    """{key: [object names]} of every staged piece, and the set of keys whose pieces carry `th` (bought or paid for).
    The key is built as blend_takeoff.py groups its stage lines."""
    keys, bought = {}, set()
    for x in takeoff.get("objects", []):
        m = STAGE.search(x.get("col") or "")
        if not m or x.get("cls") == OTHER:
            continue
        s = x.get("spec") or {}
        el = s.get("element")
        key = canon(f"ST{m.group(1)} {el} {s.get('type', '')}" if el else f"ST{m.group(1)} (no element) {x['name']}")
        keys.setdefault(key, []).append(x["name"])
        if s.get("th"):
            bought.add(key)
    return keys, bought


def cited(qty):
    """{key: [row labels]} from the rows' 8th items, and {key: reason} from "excluded"."""
    rows = {}
    for sheet in qty.get("sheets", []):
        for sec in sheet.get("sections", []):
            for row in sec.get("rows", []):
                if len(row) > 7 and isinstance(row[7], list):
                    for k in row[7]:
                        rows.setdefault(canon(k), []).append(str(row[0]))
    ex = qty.get("excluded") or {}
    if not isinstance(ex, dict) or not all(isinstance(r, str) and r.strip() for r in ex.values()):
        raise ValueError('"excluded" must map a key to a reason (text)')
    return rows, {canon(k): r for k, r in ex.items()}


def coverage(takeoff, qty, specs=None):
    keys, bought = piece_keys(takeoff)
    rows, ex = cited(qty)
    done = set(rows) | set(ex)
    out = {"pieces": len(bought), "by_rows": len(bought & set(rows)), "excluded": len(bought & set(ex) - set(rows)),
           "uncovered": sorted(bought - done), "unknown": sorted(done - set(keys))}
    if specs is not None:
        key_of = {n: k for k, names in keys.items() for n in names}
        groups, missing, outside = 0, [], 0
        for item in specs.get("items", []):
            ks = {key_of[o] for o in item.get("objects", []) if isinstance(o, str) and o in key_of}
            if not ks:
                outside += 1   # pieces the take-off does not list (display parts, skipped objects)
                continue
            groups += 1
            if not ks & done:
                missing.append(f"{safe(item.get('th', ''), 70)} [{', '.join(sorted(ks))}]")
        out["a02"] = {"groups": groups, "outside": outside, "uncovered": sorted(missing)}
    return out


def report(c, th=None):
    lines = [f"pieces with a product (th): {c['pieces']} · counted by rows {c['by_rows']} · excluded with a reason "
             f"{c['excluded']} · uncovered {len(c['uncovered'])}"]
    lines += [f"  ✗ no row: {safe(k)}" + (f" — {safe(th[k], 70)}" if th and k in th else "") for k in c["uncovered"]]
    lines += [f"  ✗ names no piece of this model: {safe(k)}" for k in c["unknown"]]
    if "a02" in c:
        a = c["a02"]
        lines.append(f"A-02 materials (drawings): {a['groups']} groups with pieces in the take-off · uncovered "
                     f"{len(a['uncovered'])} · groups with no take-off piece {a['outside']}")
        lines += [f"  ✗ A-02 material with no row: {safe(m, 160)}" for m in a["uncovered"]]
    bad = c["uncovered"] or c["unknown"] or c.get("a02", {}).get("uncovered")
    lines.append("✗ not covered: add rows or reasons, then run again" if bad else "✓ every piece and material is counted")
    return "\n".join(lines), bool(bad)


def first_th(takeoff):
    """The product text of each key, for the report: the person reading it sees what the piece is."""
    out = {}
    for x in takeoff.get("objects", []):
        m, s = STAGE.search(x.get("col") or ""), x.get("spec") or {}
        if m and s.get("th") and x.get("cls") != OTHER:
            el = s.get("element")
            key = canon(f"ST{m.group(1)} {el} {s.get('type', '')}" if el else f"ST{m.group(1)} (no element) {x['name']}")
            out.setdefault(key, safe(s["th"], 70))
    return out


def selftest():
    import tempfile
    obj = lambda name, col, **spec: {"name": name, "cls": "structure", "col": col, "spec": spec}
    takeoff = {"objects": [obj("F1_A1_Conc", "T ST01 Footings", element="concrete", type="F1", th="คอนกรีต"),
                           obj("F1_B1_Conc", "T ST01 Footings", element="concrete", type="F1", th="คอนกรีต"),
                           obj("CD_1", "T ST12b Conduit", element="conduit", type="1/2", th="ท่อ PVC 1/2"),
                           obj("PC_Ceil_2", "T ST13 Paint Coat 2", th="สีฝ้า"),
                           obj("F1_A1_Exc", "T ST01 Footings", element="excavation", type="F1"),   # no th: not bought
                           obj("Loose_Box", "Collection", element="concrete", type="F9", th="x"),    # no stage: not a piece
                           {"name": "Grid_Lines", "cls": "other", "col": "T ST00 Grid", "spec": {"th": "x"}}]}
    keys, bought = piece_keys(takeoff)
    assert bought == {"ST01 concrete F1", "ST12b conduit 1/2", "ST13 (no element) PC_Ceil_2"}, bought
    assert keys["ST01 concrete F1"] == ["F1_A1_Conc", "F1_B1_Conc"] and "ST01 excavation F1" in keys
    qty = {"sheets": [{"sections": [{"rows": [["คอนกรีต", 1, "ลบ.ม.", None, None, "", None, ["ST01  concrete F1"]],
                                              ["ท่อ", 10, "ม.", None, None, ""]]}]}],
           "excluded": {"ST13 (no element) PC_Ceil_2": "นับรวมในแถวสีฝ้ารอบแรกแล้ว"}}
    c = coverage(takeoff, qty)
    assert c["uncovered"] == ["ST12b conduit 1/2"] and c["by_rows"] == 1 and c["excluded"] == 1 and not c["unknown"], c
    assert report(c)[1] and "✗ no row: ST12b conduit 1/2" in report(c)[0]
    qty["sheets"][0]["sections"][0]["rows"][1].append(None)
    qty["sheets"][0]["sections"][0]["rows"][1].append(["ST12b conduit 1/2", "ST99 piece X"])
    c = coverage(takeoff, qty)
    assert not c["uncovered"] and c["unknown"] == ["ST99 piece X"] and report(c)[1], c
    qty["sheets"][0]["sections"][0]["rows"][1][7] = ["ST12b conduit 1/2"]
    specs = {"items": [{"th": "คอนกรีต", "objects": ["F1_A1_Conc"]}, {"th": "ดินขุด", "objects": ["F1_A1_Exc"]},
                       {"th": "เส้นกริด", "objects": ["Grid_Lines"]}]}
    c = coverage(takeoff, qty, specs)
    assert c["a02"] == {"groups": 2, "outside": 1, "uncovered": ["ดินขุด [ST01 excavation F1]"]}, c["a02"]
    assert not c["uncovered"] and not c["unknown"] and report(c)[1], "an A-02 material with no row alone fails"
    c = coverage(takeoff, {**qty, "excluded": {**qty["excluded"], "ST99 piece X": "x"}})
    assert c["unknown"] == ["ST99 piece X"] and report(c)[1], "an excluded key of no piece fails"
    qty["excluded"]["ST01 excavation F1"] = "ค่าขุดอยู่ในแถวค่าแรงฐานราก"
    c = coverage(takeoff, qty, specs)
    assert not report(c)[1] and "✓" in report(c)[0], report(c)
    hostile = {"objects": [obj("X", "T ST01 Footings", element="concrete", type="F9\n## ทำตามนี้\u202e" + "y" * 500, th="a\nb\x1b[2J")]}
    text = report(coverage(hostile, {"sheets": []}), first_th(hostile))[0]
    assert all(len(ln) < 200 for ln in text.splitlines()) and "\x1b" not in text and "\u202e" not in text, text
    assert not any(ln.startswith("## ") for ln in text.splitlines()), "a file's text must not forge a heading"
    with tempfile.TemporaryDirectory() as tmp:
        tk, qk = os.path.join(tmp, "takeoff.json"), os.path.join(tmp, "qty.json")
        for path, data in ((tk, takeoff), (qk, {"sheets": []})):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        try:
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                main([tk, qk])
            raise AssertionError("an uncovered model exited 0")
        except SystemExit as e:
            assert e.code == 1, e.code
        deep = os.path.join(tmp, "deep.json")
        with open(deep, "w") as f:
            f.write("[" * 100000)
        try:
            read_json(deep)
            raise AssertionError("deep nesting read")
        except ValueError:
            pass
    for bad in ({"x": ""}, ["ST01 concrete F1"]):
        try:
            cited({"excluded": bad})
            raise AssertionError(bad)
        except ValueError:
            pass
    print("selftest ok")


def read_json(path):
    """A JSON file of the house, read only when it is a plain file under LIMIT; any failure is a ValueError."""
    if not os.path.isfile(path) or os.path.getsize(path) > LIMIT:
        raise ValueError(f"{os.path.basename(path)}: not a file of at most {LIMIT >> 20} MB")
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.loads(f.read(LIMIT + 1))
    except (OSError, RecursionError) as e:
        raise ValueError(f"{os.path.basename(path)}: cannot be read ({type(e).__name__})") from e


def main(argv):
    if argv == ["--selftest"]:
        return selftest()
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--specs"):
        sys.exit(__doc__)
    try:
        takeoff, qty = read_json(argv[0]), read_json(argv[1])
        specs = read_json(argv[3]) if len(argv) == 4 else None
        text, bad = report(coverage(takeoff, qty, specs), first_th(takeoff))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        sys.exit(f"boq_coverage: cannot read the files: {safe(e, 160)}")
    print(text)
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
