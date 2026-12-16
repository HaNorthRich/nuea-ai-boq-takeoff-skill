#!/usr/bin/env python3
"""Do the checks catch what they are for? Each mutant breaks one thing on a copy and must be caught. For maintainers.

    python3 tests/mutations.py <model.blend> <golden dir> [--house <house folder>]

M1 a lamp deleted from a copy of the model → `nuea_state.py model` says it is not the drawings' model (needs --house
   with drawings) and the golden take-off differs
M2 a row loses its piece keys → boq_coverage lists the piece
M3 a word added to the contract's BOQ words and not to the BOQ → test_contract reports it
M4 house-spec.json says 2 storeys → the take-off's House spec line stops (⛔) (needs --house with a spec)
M5 one price changed → the totals differ from the golden
Exit 1 when a mutant survives. Nothing outside a temporary folder is written.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
import golden  # noqa: E402
import test_contract  # noqa: E402

DELETE_LAMP = """import bpy, sys
o = next(o for o in bpy.data.objects if o.name.startswith("EL_") and o.data is not None and o.data.get("th"))
print("deleted", o.name)
bpy.data.objects.remove(o)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    model, gold = argv[0], argv[1]
    house = argv[argv.index("--house") + 1] if "--house" in argv else None
    with open(os.path.join(gold, "golden.json"), encoding="utf-8") as f:
        want = json.load(f)
    with open(os.path.join(gold, "fixture_qty.json"), encoding="utf-8") as f:
        qty = json.load(f)
    caught = {}
    with tempfile.TemporaryDirectory() as tmp:
        # M1: an edited model
        cut = os.path.join(tmp, "cut.blend")
        script = os.path.join(tmp, "cut.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(DELETE_LAMP)
        subprocess.run([golden.BLENDER, "-b", model, "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                        "-t", "1", "-P", script, "--", cut], capture_output=True, text=True, timeout=600, check=True)
        if golden.spec_of(model, house):   # the same spec beside the cut copy: the lamp is the only difference
            shutil.copyfile(golden.spec_of(model, house), os.path.join(tmp, "house-spec.json"))
        got, _, _ = golden.run(cut, None)
        m1 = [bool(golden.diff(want["summary"], got["summary"]))]
        exports = os.path.join(house, "drawings", "exports", "exports.json") if house else ""
        if os.path.isfile(exports):
            fake = os.path.join(tmp, "house")
            os.makedirs(os.path.join(fake, "drawings", "exports"))
            shutil.copyfile(exports, os.path.join(fake, "drawings", "exports", "exports.json"))
            m1.append(golden.model_check(fake, cut) == "differs")
        caught["M1 edited model"] = all(m1)
        # M2: a row without its keys
        first = next(r for sh in qty["sheets"] for sec in sh["sections"] for r in sec["rows"] if len(r) > 7)
        key, first[7] = first[7][0], None
        takeoff, _ = golden.take_off(model, house)
        cov = golden.boq_coverage.coverage(takeoff, qty)
        caught["M2 row without keys"] = key in cov["uncovered"]
        first[7] = [key]
        # M3: the contract grows a word the BOQ lacks
        with open(test_contract.SCRIPT, encoding="utf-8") as f, open(test_contract.PAGE, encoding="utf-8") as g:
            src, page = f.read(), g.read()
        caught["M3 contract word"] = any("zzz_new" in p for p in test_contract.problems(src, page.replace("| item | `piece`", "| item | `piece` `zzz_new`")))
        # M4: two storeys
        spec = os.path.join(house, "house-spec.json") if house else ""
        if os.path.isfile(spec):
            two = os.path.join(tmp, "two")
            os.makedirs(two)
            with open(spec, encoding="utf-8") as f:
                s = json.load(f)
            with open(os.path.join(two, "house-spec.json"), "w", encoding="utf-8") as f:
                json.dump({**s, "storeys": 2}, f)
            _, md = golden.take_off(model, two)
            caught["M4 two storeys"] = "⛔ 2 storeys" in md
        # M5: a price
        first[3] = first[3] + 1
        caught["M5 one price"] = golden.totals(qty)["total"] != want["totals"]["total"]
    for name, ok in caught.items():
        print(f"{'caught  ' if ok else 'SURVIVED'} {name}")
    for name in sorted({"M4 two storeys"} - set(caught)):
        print(f"skipped  {name} (needs --house with a house-spec.json)")
    if not os.path.isfile(exports):
        print("skipped  M1's drawings check (needs --house with drawings/exports/exports.json)")
    if not all(caught.values()):
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
