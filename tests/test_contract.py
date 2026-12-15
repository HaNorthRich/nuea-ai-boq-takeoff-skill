#!/usr/bin/env python3
"""The BOQ's element map against the names contract: blend_takeoff.py's ELEMENT and the "## BOQ words" table
of references/model-names.md must be equal, and every `element` word the contract's Specs and Checked spec words tables
name must have a class. Standard library only; Blender is not needed (the map is read from the script's source).

    python3 tests/test_contract.py            # exit 1 with the differences
    python3 tests/test_contract.py --selftest # the parsers on small samples
"""
import ast
import os
import re
import sys

SKILL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nuea-ai-boq-takeoff")
SCRIPT = os.path.join(SKILL, "scripts", "blend_takeoff.py")
PAGE = os.path.join(SKILL, "references", "model-names.md")
WORD = re.compile(r"`([^`]+)`")


def element_map(source):
    """{word: class} from the ELEMENT dict comprehension, without running the script (it imports bpy)."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "ELEMENT" for t in node.targets):
            if not isinstance(node.value, ast.DictComp):
                raise ValueError("blend_takeoff.py: ELEMENT is no longer the dict comprehension this test reads")
            pairs = ast.literal_eval(node.value.generators[0].iter)   # (("structure", "concrete sand …"), …)
            out = {}
            for cls, words in pairs:
                for w in words.split():
                    if w in out:
                        raise ValueError(f"ELEMENT: {w} in two classes ({out[w]}, {cls})")
                    out[w] = cls
            return out
    raise ValueError("blend_takeoff.py: no ELEMENT map")


def words_of(cell, where):
    """The backticked words of a cell; one that is not a plain element word (letters and _) is an error, not skipped."""
    out = [w for w in WORD.findall(cell) if "<" not in w]   # a <placeholder> names no word
    bad = [w for w in out if not re.fullmatch(r"[a-z_]+", w)]
    if bad:
        raise ValueError(f"{where}: not an element word {bad}")
    return out


def section(text, title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        raise ValueError(f"model-names.md: no '## {title}' section")
    return m.group(1)


def table_rows(body):
    """The cells of a Markdown table's body rows (header and rule skipped)."""
    rows = [l.strip().strip("|").split("|") for l in body.splitlines() if l.lstrip().startswith("|")]
    return [[c.strip() for c in r] for r in rows[2:]]


def boq_words(text):
    out = {}
    for cells in table_rows(section(text, "BOQ words")):
        cls, words = cells[0], words_of(cells[1], "BOQ words")
        if not words:
            raise ValueError(f"BOQ words: a row with no words: {cells}")
        for w in words:
            if w in out:
                raise ValueError(f"BOQ words: {w} in two classes ({out[w]}, {cls})")
            out[w] = cls
    return out


def contract_words(text):
    """Every word the contract names as an `element`: the Specs table's element column and Checked spec words'."""
    words = set()
    for cells in table_rows(section(text, "Specs")):
        words |= set(words_of(cells[1], "Specs"))
    for cells in table_rows(section(text, "Checked spec words")):
        words |= set(words_of(cells[2], "Checked spec words"))
    return words


def problems(source, text):
    code, table = element_map(source), boq_words(text)
    out = [f"{w}: blend_takeoff.py {code.get(w, '—')} · model-names.md {table.get(w, '—')}"
           for w in sorted(set(code) | set(table)) if code.get(w) != table.get(w)]
    out += [f"{w}: the contract names it, no BOQ class" for w in sorted(contract_words(text) - set(table))]
    return out


def selftest():
    src = 'ELEMENT = {e: cls for cls, es in (("structure", "concrete sand"), ("item", "piece")) for e in es.split()}'
    assert element_map(src) == {"concrete": "structure", "sand": "structure", "piece": "item"}
    page = ("## Specs\n\n| piece | `element` | `type` |\n|---|---|---|\n| footing | `concrete` | `F<n>` |\n\n"
            "## Checked spec words\n\n| stage | name | element | type |\n|---|---|---|---|\n| ST06 | any | `masonry` | `WL` |\n\n"
            "## BOQ words\n\n| class | `element` words | measured |\n|---|---|---|\n"
            "| structure | `concrete` `sand` | volume |\n| item | `piece` | count |\n")
    assert contract_words(page) == {"concrete", "masonry"}, contract_words(page)
    assert problems(src, page) == ["masonry: the contract names it, no BOQ class"], problems(src, page)
    drift = src.replace('"piece"', '"piece box"')
    assert problems(drift, page)[0] == "box: blend_takeoff.py item · model-names.md —", problems(drift, page)
    for broken in (src.replace('"piece"', '"piece sand"'), 'ELEMENT = {"concrete": "structure"}'):
        try:
            element_map(broken)
            raise AssertionError(f"passed: {broken}")
        except ValueError:
            pass
    try:
        boq_words(page.replace("`piece`", "`pie-ce`"))
        raise AssertionError("a word that is not an element word passed")
    except ValueError:
        pass
    assert boq_words(page.replace("| item |", "  | item |"))["piece"] == "item", "an indented row is read"
    for odd in ("`pipe2`", "`Box`"):
        try:
            contract_words(page.replace("`masonry`", odd))
            raise AssertionError(f"{odd} passed")
        except ValueError:
            pass
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    with open(SCRIPT, encoding="utf-8") as f, open(PAGE, encoding="utf-8") as g:
        bad = problems(f.read(), g.read())
    if bad:
        sys.exit("contract and BOQ differ:\n" + "\n".join(bad))
    print("contract ok")
