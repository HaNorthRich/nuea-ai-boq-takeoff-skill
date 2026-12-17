#!/usr/bin/env python3
"""Golden test of the whole BOQ chain on a real house: the same model must give the same take-off, the same coverage
and the same totals, to the satang. For maintainers; never run on a house someone is working in (it reads a copy).

    python3 tests/golden.py make  <model.blend> <golden dir> [--house <house folder>]   # write the golden, then read it
    python3 tests/golden.py check <model.blend> <golden dir> [--house <house folder>]   # exit 1 on any difference

The model is copied into a temporary folder (with the house's house-spec.json beside it, else the one beside the model,
as blend_takeoff.py finds it in a house folder) and
measured headless by scripts/blend_takeoff.py. The golden holds, per stage line key, the pieces and the quantities the
stage wrote; the Source and House spec lines; the openings. With --house: what `nuea_state.py model` says (is it the
drawings' model?) and, when the house has drawings, coverage against the A-02 materials. A fixture quantity file
(fixture_qty.json: one row per piece key, quantity 1, fixed prices) is written by make and proves the coverage check and
the workbook's totals and instalments; it is not a priced BOQ. "rows" is the quantity file make_qty.py writes for the
model before any store search (label: quantity, unit, the form's price, labour rate): a changed rule shows here row by row. BLENDER = the Blender executable (default: macOS app).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

TESTS = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(TESTS, "..", "nuea-ai-boq-takeoff", "scripts")
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
QTY = ("count", "length", "area", "volume", "kg")
sys.path.insert(0, SCRIPTS)
import boq_coverage  # noqa: E402
import build_boq  # noqa: E402
import instalments  # noqa: E402
import make_qty  # noqa: E402


def spec_of(model, house=None):
    """The house spec the take-off of this model reads: the house folder's, else the one beside the model (NA-42's
    example keeps it in its folder); None when there is none."""
    folders = ([house] if house else []) + [os.path.dirname(os.path.abspath(model))]
    return next((p for p in (os.path.join(f, "house-spec.json") for f in folders) if os.path.isfile(p)), None)


def take_off(model, house=None):
    """(takeoff json, takeoff.md text) of a copy of the model, its house spec beside it."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = os.path.join(tmp, "model.blend")
        shutil.copyfile(model, copy)
        if spec_of(model, house):
            shutil.copyfile(spec_of(model, house), os.path.join(tmp, "house-spec.json"))
        out = os.path.join(tmp, "takeoff.json")
        done = subprocess.run([BLENDER, "-b", copy, "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                               "-t", "1", "-P", os.path.join(SCRIPTS, "blend_takeoff.py"), "--", "--out", out],
                              capture_output=True, text=True, timeout=900)
        if done.returncode or not os.path.exists(out):
            sys.exit(f"golden: the take-off failed\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}")
        with open(out, encoding="utf-8") as f:
            return json.load(f), done.stdout


def summary(takeoff, md):
    keys, bought = boq_coverage.piece_keys(takeoff)
    th = boq_coverage.first_th(takeoff)
    per = {}
    for x in takeoff["objects"]:
        k = next((k for k, names in keys.items() if x["name"] in names), None)
        if k is None:
            continue
        p = per.setdefault(k, {"n": 0, "th": th.get(k, ""), **{q: 0.0 for q in QTY}})
        p["n"] += 1
        for q in QTY:
            v = (x.get("spec") or {}).get(q)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                p[q] = round(p[q] + v, 3)
            elif isinstance(v, dict):   # a quantity per size (wire by cross-section): summed size by size
                by = p.setdefault(q + "_by", {})
                for size, n in v.items():
                    by[size] = round(by.get(size, 0) + n, 3)
    for p in per.values():   # only the quantities the stage wrote
        for q in QTY:
            if not p[q]:
                del p[q]
    # the stage lines blend_takeoff.py printed and the keys boq_coverage.py builds must be the same set
    printed, col = set(), None
    for ln in md.splitlines():
        m = re.match(r"### .*?\bST(\d{2}[a-z]?)\b", ln)
        if m:
            col = "ST" + m.group(1)
        elif ln.startswith("## "):
            col = None
        elif col and ln.startswith("- ") and " ×" in ln:
            printed.add(boq_coverage.canon(f"{col} {ln[2:].split(' ×')[0]}"))
    parity = sorted(printed ^ set(keys))
    lines = md.splitlines()
    head = lambda tag: next((ln for ln in lines if ln.startswith(tag)), "")
    return {"source": head("## Source"), "house_spec": head("## House spec"), "bought": sorted(bought), "key_parity": parity,
            "keys": dict(sorted(per.items())),
            "openings": sorted(n for o in takeoff.get("openings", []) for n in o.get("names", []))}


SHEETS = (("งานโครงสร้าง", ("ST00", "ST01", "ST02", "ST03", "ST03b", "ST04", "ST05", "ST07")),
          ("งานสถาปัตยกรรม", ("ST06", "ST08", "ST09", "ST10", "ST11", "ST13", "ST14", "ST15", "ST19")),
          ("งานสุขาภิบาล", ("ST16", "ST17")), ("งานระบบไฟฟ้า", ("ST12", "ST12b", "ST18")))


def fixture(bought):
    """One row per piece key, quantity 1, material 100 and labour 10 baht: the chain's arithmetic, not a BOQ."""
    sheets = []
    for name, stages in SHEETS:
        rows = [[k, 1, "หน่วย", 100, 10, "fixture", None, [k]] for k in bought if k.split(" ")[0] in stages]
        sheets.append({"name": name, "title": name, "sections": [{"code": str(len(sheets) + 1), "name": name,
                                                                  "rows": rows or [["ไม่มี", None, "หน่วย"]]}]})
    rest = [k for k in bought if not any(k.split(" ")[0] in st for _, st in SHEETS)]
    if rest:
        sheets[0]["sections"].append({"code": "1.9", "name": "งานอื่น", "rows": [[k, 1, "หน่วย", 100, 10, "fixture", None, [k]] for k in rest]})
    return {"floor_area": 100, "sheets": sheets,
            "left_out": {w: "fixture: no work rows" for w, *_ in golden_required()}}


def golden_required():
    return boq_coverage.REQUIRED


def totals(qty):
    e = build_boq.expected(qty)
    k = instalments.expected(qty, e, SimpleNamespace(**vars(build_boq)))
    return {"total": e["total"], "subtotal": e["subtotal"], "work": [round(w, 2) for w in k["work"]],
            "amount": k["amount"]}


def model_check(house, model):
    done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "nuea_state.py"), "model", house, model, "--json"],
                          capture_output=True, text=True)
    return json.loads(done.stdout)["status"] if done.stdout.strip().startswith("{") else f"error {done.returncode}"


def run(model, house):
    takeoff, md = take_off(model, house)
    got = {"summary": summary(takeoff, md)}
    qty = make_qty.build(takeoff)[0]
    got["rows"] = {r[0]: [r[1], r[2], r[3], r[4]] for s in qty["sheets"] for c in s["sections"] for r in c["rows"]}
    got["floor_area"] = qty["floor_area"]
    if house:
        got["model"] = model_check(house, model)
    specs_path = os.path.join(house, "drawings", "exports", "model_specs.json") if house else None
    specs = None
    if specs_path and os.path.isfile(specs_path):
        with open(specs_path, encoding="utf-8") as f:
            specs = json.load(f)
    return got, takeoff, specs


def diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += diff(a.get(k, "<missing>"), b.get(k, "<missing>"), f"{path}/{k}")
        return out
    return [] if a == b else [f"{path}: golden {json.dumps(a, ensure_ascii=False)[:120]} · now {json.dumps(b, ensure_ascii=False)[:120]}"]


def main(argv):
    if len(argv) < 3 or argv[0] not in ("make", "check"):
        sys.exit(__doc__)
    mode, model, gold = argv[0], argv[1], argv[2]
    house = argv[argv.index("--house") + 1] if "--house" in argv else None
    got, takeoff, specs = run(model, house)
    if got["summary"]["key_parity"]:   # the two scripts name the stage lines differently: nothing to compare against
        sys.exit("golden: takeoff.md lines and boq_coverage keys differ:\n" + "\n".join(got["summary"]["key_parity"][:20]))
    fix_path = os.path.join(gold, "fixture_qty.json")
    if mode == "make":
        os.makedirs(gold, exist_ok=True)
        with open(fix_path, "w", encoding="utf-8") as f:
            json.dump(fixture(got["summary"]["bought"]), f, ensure_ascii=False, indent=1)
    with open(fix_path, encoding="utf-8") as f:
        qty = json.load(f)
    build_boq.check(qty)
    cov = boq_coverage.coverage(takeoff, qty, specs)
    got["coverage"] = boq_coverage.report(cov)[0]
    got["totals"] = totals(qty)
    path = os.path.join(gold, "golden.json")
    if mode == "make":
        with open(path, "w", encoding="utf-8") as f:
            json.dump(got, f, ensure_ascii=False, indent=1)
        print(f"wrote {path}: {len(got['summary']['keys'])} keys, coverage: {got['coverage'].splitlines()[-1]}")
        return
    with open(path, encoding="utf-8") as f:
        want = json.load(f)
    bad = diff(want, got)
    if bad:
        print(f"golden differs ({len(bad)}):\n" + "\n".join(bad[:60]))
        sys.exit(1)
    print(f"golden ok: {len(got['summary']['keys'])} keys · {len(got['rows'])} rows · model {got.get('model', '–')} · total {got['totals']['total']:,.2f}")


if __name__ == "__main__":
    main(sys.argv[1:])
