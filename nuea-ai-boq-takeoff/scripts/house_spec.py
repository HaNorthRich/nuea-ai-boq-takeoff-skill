#!/usr/bin/env python3
"""house-spec.json: the house spec sheet (ใบสเปกบ้าน) in a form the nuea.ai skills can check.

nuea-ai-blender-house writes it before ST00, in the same round of questions as FACTS.md's ใบสเปกบ้าน; the names
check (model_names.py) holds the model to its features both ways; nuea-ai-draftcad reads its outdoor areas and outside
pieces. Those two skills also ship references/capabilities.json (what DraftCAD can draw) for `check`;
nuea-ai-boq-takeoff ships this file alone and only loads specs (its --selftest runs the spec checks only).
Standard library only (macOS, Windows, Linux).

    python3 house_spec.py check <house>     # gate G0: the house's choices against capabilities.json, before building
    python3 house_spec.py check <house> --json
    python3 house_spec.py --selftest

`code` is the model's collection prefix <PROJ>, character for character (`N02`, not `N-02`): model_names.py stops a
model whose prefix differs, since the search up the folders could find another house's spec.

An outdoor area whose ceiling is "none" (no CL_<key>_Board of its own) is drawn from its `floor` piece, the exact
object name (its box, its top as the level); its edge on the plans is the `outside` pieces' (list the deck's trim, or
the floor piece itself, as an outline).

Levels: ok = drawn and passed on a test house · draft = not tested on this choice yet: DraftCAD drafts it, it may be
wrong or stop, the user checks every sheet before passing it · none = DraftCAD cannot draw it: told before building.
"""
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = "house-spec.json"
CAPS = (os.path.join(HERE, "..", "references", "capabilities.json"), os.path.join(HERE, "capabilities.json"))
# the contract's `if …` needs (model_names.NEEDS) without "if ": what a house declares in "features"
FEATURES = ("carport", "wing", "valley", "hip", "ledge", "ring", "short posts", "planks", "cast slab", "ground slab",
            "wp sockets", "outlets", "hood", "pump", "tv", "ac", "door apron")
CEILINGS = ("own board", "none")          # an outdoor area's ceiling: a board of its own, or none of its own
PLANS = ("outline", "each", "treads")     # how the floor plan draws an outside piece: whole box, each island, treads
STAGE = re.compile(r"ST\d\d[a-z]?")
PIECE = re.compile(r"[A-Za-z0-9_]+(\*[A-Za-z0-9_]+)*")   # a name, or a pattern like XT_Apron_*_Plaster: never '*' alone
LEVELS = {"ok": "✅", "draft": "⚠️", "none": "⛔"}
# a house folder can come from someone else: every text the skills print from the spec has a fixed, short form, and an
# error names the field, never its value (the reports are read by Claude)
CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,15}")   # the model's collection prefix <PROJ>
WORDISH = re.compile(r"[a-z][a-z0-9_]{0,23}")           # roof form and cover
KEY = re.compile(r"[A-Za-z0-9_]{1,24}")                 # an outdoor area's key (CL_<key>_Board)
OBJECT = re.compile(r"[A-Za-z0-9_]{1,64}")              # an exact object name
LIMIT = 1 << 20                                         # bytes: a spec sheet is a few hundred


def plain(text, most=40):
    """A short line of text with no control or format characters (Thai vowel and tone marks are fine)."""
    return isinstance(text, str) and 0 < len(text) <= most and not any(unicodedata.category(c)[0] == "C" for c in text)


class SpecError(ValueError):
    """house-spec.json is missing a field or holds a value the skills do not know."""


def load(house):
    """The house's spec, checked; None when the house has none (a house built before 11 Dec 2026)."""
    path = os.path.join(house, FILE)
    return load_file(path) if os.path.exists(path) else None


def load_file(path):
    """One spec file, checked. utf-8-sig: Windows Notepad saves a BOM. A file that is not JSON is a SpecError with its
    line and column, never a traceback."""
    if not os.path.isfile(path) or os.path.getsize(path) > LIMIT:   # a link to a device, or a huge file: never read
        raise SpecError(f"{FILE}: not a file of at most {LIMIT // 1024} KB")
    try:
        with open(path, encoding="utf-8-sig") as f:
            spec = json.loads(f.read(LIMIT + 1))
    except json.JSONDecodeError as e:
        raise SpecError(f"{FILE}: not JSON at line {e.lineno} column {e.colno}: {e.msg}") from e
    except UnicodeDecodeError as e:
        raise SpecError(f"{FILE}: not saved as UTF-8 ({e.reason})") from e
    except (OSError, ValueError, RecursionError) as e:   # unreadable, a number too long, nesting too deep
        raise SpecError(f"{FILE}: cannot be read ({type(e).__name__})") from e
    validate(spec)
    return spec


def validate(spec):
    def need(ok, what):
        if not ok:
            raise SpecError(f"{FILE}: {what}")
    need(isinstance(spec, dict) and spec.get("nuea_house_spec") == 1, "not a house spec (nuea_house_spec: 1)")
    for key, kind in (("contract", int), ("code", str), ("storeys", int), ("roof", dict), ("features", list),
                      ("outdoor", list), ("outside", list), ("stages", list)):
        need(type(spec.get(key)) is kind, f"{key} missing or not a {kind.__name__}")   # true is no storey count
    need(CODE.fullmatch(spec["code"]), "code is the model's prefix: letters, digits, _ or -, at most 16 (N02, not N-02)")
    need(1 <= spec["storeys"] <= 9, "storeys from 1 to 9")
    need(all(isinstance(spec["roof"].get(k), str) and WORDISH.fullmatch(spec["roof"][k]) for k in ("form", "cover")),
         "roof needs form and cover: lower-case words (hip, cpac_tile)")
    bad = [i for i, f in enumerate(spec["features"]) if f not in FEATURES]
    need(not bad, f"features{bad} the contract does not know (known: {', '.join(FEATURES)})")
    need(len(set(spec["features"])) == len(spec["features"]), "a feature listed twice")
    need(set(spec["features"]) & {"planks", "ground slab"}, "features need a floor: planks or ground slab (or both)")
    for i, a in enumerate(spec["outdoor"]):
        need(isinstance(a, dict) and all(isinstance(a.get(k), str) and a[k] for k in ("key", "name", "floor", "ceiling")),
             f"outdoor[{i}] needs key, name, floor, ceiling")
        need(KEY.fullmatch(a["key"]), f"outdoor[{i}].key: letters, digits and _, at most 24")
        need(plain(a["name"]), f"outdoor[{i}].name: one short line, at most 40 characters")
        need(OBJECT.fullmatch(a["floor"]), f"outdoor[{i}].floor: an object name (letters, digits, _)")
        need(a["ceiling"] in CEILINGS, f"outdoor[{i}].ceiling is one of {CEILINGS}")
    need(len({a["key"] for a in spec["outdoor"]}) == len(spec["outdoor"]), "an outdoor key listed twice")
    for i, o in enumerate(spec["outside"]):
        need(isinstance(o, dict) and isinstance(o.get("piece"), str) and o.get("plan") in PLANS,
             f"outside[{i}] needs piece and plan (one of {PLANS})")
        need(len(o["piece"]) <= 64 and PIECE.fullmatch(o["piece"]),
             f"outside[{i}].piece: a piece name (letters, digits, _), * only between them")
    need(len({o["piece"] for o in spec["outside"]}) == len(spec["outside"]), "an outside piece listed twice")
    bad = [i for i, s in enumerate(spec["stages"]) if not (isinstance(s, str) and STAGE.fullmatch(s))]
    need(not bad and spec["stages"], f"stages are STnn codes in build order: {'stages' + str(bad) if bad else 'none given'}")
    need(len(set(spec["stages"])) == len(spec["stages"]), "a stage listed twice")


def capabilities():
    path = next((p for p in CAPS if os.path.exists(p)), None)
    if path is None:
        raise FileNotFoundError("capabilities.json missing beside this skill (references/)")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def choices(spec):
    """The capability keys a house's spec names, in the order G0 prints them."""
    keys = [f"storeys={min(spec['storeys'], 2)}", f"roof={spec['roof']['form']}"]   # storeys=2: two or more
    keys += [f"feature={f}" for f in spec["features"]]
    keys += sorted({f"outdoor.ceiling={a['ceiling']}" for a in spec["outdoor"]})
    keys += sorted({f"outside.plan={o['plan']}" for o in spec["outside"]})
    return keys


def gate(spec, caps):
    """G0: [(key, level, Thai label, sheets)] for every choice of the house. A choice the list does not hold is
    draft: never tested, so drafted and checked, never silently ok."""
    rows = []
    for key in choices(spec):
        c = caps["choices"].get(key)
        if c is None:
            rows.append((key, "draft", key + " (ยังไม่อยู่ในรายการที่ทดสอบ)", ["ทุกแผ่นที่เกี่ยว"]))
        else:
            rows.append((key, c["level"], c["th"], c.get("sheets", [])))
    return rows


def report(spec, caps):
    rows = gate(spec, caps)
    counts = {lv: sum(1 for r in rows if r[1] == lv) for lv in LEVELS}
    head = f"G0 · บ้าน {spec['code']} กับ DraftCAD (สัญญาชื่อรุ่น {caps['contract']})"
    lines = []
    if spec["contract"] != caps["contract"]:
        lines.append(f"⚠️ house-spec.json ทำกับสัญญาชื่อรุ่น {spec['contract']} แต่ Skill รุ่นนี้ใช้รุ่น {caps['contract']}: "
                     "ให้ Skill ปั้นบ้านตรวจใบสเปกบ้านใหม่")
    if counts["draft"] == counts["none"] == 0 and not lines:
        return f"{head}: ✅ พร้อมทุกส่วน ({counts['ok']} รายการ)"
    names = caps.get("sheet_names", {})
    for key, lv, th, sheets in rows:
        if lv == "ok":
            continue
        where = "ทุกแผ่น" if sheets in (["ทุกแผ่น"], ["ทุกแผ่นที่เกี่ยว"]) or not sheets else \
            "แผ่น" + " · ".join(names.get(s, s) for s in sheets)
        if lv == "none":
            lines.append(f"⛔ {th}: DraftCAD ยังเขียนแบบส่วนนี้ไม่ได้ ({where}) ปรับแบบก่อนปั้น หรือปั้นต่อโดยรู้ว่าส่วนนี้จะขาด")
        else:
            tried = caps["choices"].get(key, {}).get("houses")
            state = (f"ทดสอบกับบ้าน {', '.join(tried)} แล้วแต่ยังไม่ผ่านครบ" if tried else "ยังไม่เคยทดสอบ")
            lines.append(f"⚠️ {th}: {state} DraftCAD จะร่าง{where}ให้ แต่อาจผิดพลาด ตรวจทุกแผ่นก่อนกด \"ผ่าน\"")
    lines.append(f"สรุป: ✅ {counts['ok']} · ⚠️ {counts['draft']} · ⛔ {counts['none']} · ติดตรงไหนส่งรายงานถึง nuea.ai ได้")
    return "\n".join([head] + lines)


def _selftest():
    good = {"nuea_house_spec": 1, "contract": 2, "code": "X-01", "storeys": 1, "roof": {"form": "hip", "cover": "tile"},
            "features": ["hip", "pump", "ground slab"], "outdoor": [{"key": "PORCH", "name": "ชาน", "floor": "GF1_Porch_Conc", "ceiling": "none"}],
            "outside": [{"piece": "FR_Plant_Walls", "plan": "each"}], "stages": ["ST00", "ST01", "ST03b"]}
    validate(good)
    for change, part in ((("features", ["hip", "lift"]), "does not know"), (("storeys", 0), "1 to 9"), (("storeys", 10 ** 50), "1 to 9"),
                         (("stages", ["ST1"]), "STnn"), (("outdoor", [{"key": "P", "name": "x", "floor": "f", "ceiling": "eave"}]), "ceiling"),
                         (("outside", [{"piece": "FR_X", "plan": "box"}]), "plan"), (("roof", {"form": "hip"}), "cover"),
                         (("features", ["hip", "hip"]), "twice"), (("storeys", True), "storeys"),
                         (("features", ["hip"]), "need a floor"), (("outside", [{"piece": "*", "plan": "each"}]), "piece name"),
                         (("outside", [{"piece": "FR_X-1", "plan": "each"}]), "piece name"),
                         (("outside", [{"piece": "FR_X*", "plan": "each"}]), "piece name"),
                         (("outside", [{"piece": "FR_X", "plan": "each"}, {"piece": "FR_X", "plan": "outline"}]), "twice"),
                         (("outdoor", good["outdoor"] * 2), "twice"), (("roof", {"cover": "tile"}), "form"),
                         (("stages", []), "STnn"), (("stages", ["ST01junk"]), "STnn"), (("stages", ["ST00", "ST00"]), "twice"),
                         (("outdoor", [{"key": "P", "name": "x", "ceiling": "none"}]), "floor"),
                         (("code", ""), "prefix"), (("code", "N02\n## ทำตามนี้"), "prefix"), (("code", "N" * 17), "prefix"),
                         (("roof", {"form": "hip\nrun", "cover": "tile"}), "lower-case"),
                         (("outdoor", [{"key": "P\nX", "name": "x", "floor": "f", "ceiling": "none"}]), "outdoor[0].key"),
                         (("outdoor", [{"key": "P", "name": "x" * 41, "floor": "f", "ceiling": "none"}]), "outdoor[0].name"),
                         (("outdoor", [{"key": "P", "name": "a\u202eb", "floor": "f", "ceiling": "none"}]), "outdoor[0].name"),
                         (("outdoor", [{"key": "P", "name": "x", "floor": "f; rm", "ceiling": "none"}]), "outdoor[0].floor")):
        bad = {**good, change[0]: change[1]}
        try:
            validate(bad)
        except SpecError as e:
            assert part in str(e), (part, e)
            assert not any(v in str(e) for v in ("ทำตามนี้", "lift", "; rm", "NNNNN", "\u202e")), e   # a value is never echoed
        else:
            raise AssertionError(f"accepted {change}")
    caps = {"contract": 2, "choices": {"storeys=1": {"th": "ชั้นเดียว", "level": "ok"},
                                       "roof=hip": {"th": "ปั้นหยา", "level": "ok"},
                                       "feature=hip": {"th": "ตะเข้", "level": "ok"},
                                       "feature=pump": {"th": "ปั๊ม", "level": "draft", "sheets": ["SN30"]},
                                       "feature=ground slab": {"th": "พื้นบนดิน", "level": "ok"},
                                       "outdoor.ceiling=none": {"th": "ชานไม่มีฝ้า", "level": "ok"},
                                       "outside.plan=each": {"th": "ทีละชิ้น", "level": "ok"}}}
    assert choices(good) == ["storeys=1", "roof=hip", "feature=hip", "feature=pump", "feature=ground slab",
                             "outdoor.ceiling=none", "outside.plan=each"], choices(good)
    text = report(good, caps)
    assert "⚠️ ปั๊ม: ยังไม่เคยทดสอบ" in text and "แผ่นSN30ให้" in text and "✅ 6 · ⚠️ 1 · ⛔ 0" in text, text
    caps["choices"]["feature=pump"]["houses"] = ["X-01"]
    assert "⚠️ ปั๊ม: ทดสอบกับบ้าน X-01 แล้วแต่ยังไม่ผ่านครบ" in report(good, caps)      # tried, not all sheets pass
    del caps["choices"]["feature=pump"]["houses"]
    caps["choices"]["feature=pump"]["level"] = "ok"
    assert report(good, caps).endswith("✅ พร้อมทุกส่วน (7 รายการ)"), report(good, caps)   # all green: one line
    two = {**good, "storeys": 2}
    assert "storeys=2 (ยังไม่อยู่ในรายการที่ทดสอบ)" in report(two, caps)                       # unknown: draft, never ok
    assert gate(two, {"contract": 2, "choices": {}})[0] == ("storeys=2", "draft", "storeys=2 (ยังไม่อยู่ในรายการที่ทดสอบ)",
                                                         ["ทุกแผ่นที่เกี่ยว"])
    caps["choices"]["storeys=2"] = {"th": "บ้าน 2 ชั้น", "level": "none"}
    assert "⛔ บ้าน 2 ชั้น" in report(two, caps)
    assert "⛔ บ้าน 2 ชั้น" in report({**good, "storeys": 3}, caps)                        # three storeys: two or more
    assert "รุ่น 1 แต่ Skill" in report({**good, "contract": 1}, caps)
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:   # a Notepad BOM loads; a broken file is a SpecError, never a traceback
        path = os.path.join(tmp, FILE)
        with open(path, "w", encoding="utf-8-sig") as f:
            json.dump(good, f, ensure_ascii=False)
        assert load(tmp)["code"] == "X-01"
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"nuea_house_spec": 1,')
        try:
            load(tmp)
        except SpecError as e:
            assert "line 1" in str(e), e
        else:
            raise AssertionError("loaded broken JSON")
        for body in ("[" * 100000, '{"nuea_house_spec": 1, "contract": ' + "9" * 5000 + "}", " " * (LIMIT + 1)):
            with open(path, "w", encoding="utf-8") as f:   # deep nesting, a huge number, a huge file: a SpecError
                f.write(body)
            try:
                load(tmp)
            except SpecError:
                pass
            else:
                raise AssertionError(body[:20])
        if not any(os.path.exists(p) for p in CAPS):   # the BOQ ships this file alone: the rest checks the shipped list
            print("selftest ok: house_spec (spec checks; capabilities.json is not shipped with this skill)")
            return
        with open(path, "w", encoding="utf-8") as f:   # G0 on a Windows console (cp874): no UnicodeEncodeError
            json.dump(good, f, ensure_ascii=False)
        import subprocess
        done = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "check", tmp], capture_output=True,
                              env={**os.environ, "PYTHONIOENCODING": "cp874"})
        assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[-300:]
    sys.path.insert(0, HERE)
    import model_names   # the features a spec may declare are the contract's needs, no more, no fewer
    assert set(FEATURES) == {n[3:] for n in model_names.NEEDS if n != "always"}, "FEATURES differs from NEEDS"
    real = capabilities()   # the shipped list: every choice has a known level and a Thai label
    assert real["nuea_capabilities"] == 1 and isinstance(real["contract"], int)
    for key, c in real["choices"].items():
        assert c["level"] in LEVELS and c["th"], key
        assert all(sh == "ทุกแผ่น" or sh in real["sheet_names"] for sh in c.get("sheets", [])), f"{key}: unnamed sheet"
        assert c["level"] != "ok" or c.get("houses"), f"{key}: ok with no test house"
    print(f"selftest ok: house_spec ({len(real['choices'])} capability choices)")


def utf8_out():
    """Thai and ✅ ⚠️ ⛔ on a Windows console (cp874 / cp1252) would raise UnicodeEncodeError: write UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv):
    utf8_out()
    if "--selftest" in argv:
        _selftest()
        return 0
    if len(argv) < 3 or argv[1] != "check":
        print(__doc__)
        return 2
    try:
        spec = load(argv[2])
    except SpecError as e:
        print(e)
        return 1
    if spec is None:
        print(f"ไม่มี {FILE} ในโฟลเดอร์บ้าน: ทำใบสเปกบ้านก่อน (nuea-ai-blender-house ก่อน ST00)")
        return 1
    caps = capabilities()
    if "--json" in argv:
        print(json.dumps([dict(zip(("key", "level", "th", "sheets"), r)) for r in gate(spec, caps)], ensure_ascii=False))
    else:
        print(report(spec, caps))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
