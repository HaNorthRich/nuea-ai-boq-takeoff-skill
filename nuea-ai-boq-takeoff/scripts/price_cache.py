"""Saved store prices (ไทวัสดุ, โฮมสุขภัณฑ์): a price seen on a store's page serves every BOQ on this computer for 30 days.

    python3 price_cache.py fresh --out <house>/boq/saved_prices.csv   # the saved lines still usable today + one status line
    python3 price_cache.py save <house>/boq/prices_<yyyymmdd>.csv     # keep this run's lines, each with the day it was seen
    python3 price_cache.py save --dry-run <house>/boq/prices_<yyyymmdd>.csv   # check the file as save would; write nothing
    python3 price_cache.py --selftest

The saved file is <home>/.nuea-ai/prices/thaiwatsadu.csv, outside the skill folder: an update replaces that folder.
It keeps what the store showed, never what a house needed: `price used` and `discount %` are blanked on save, and
`conversion` on a line that has a product keeps only the price-ladder rung it names (ราคาเทียบเท่า,
ราคาขนาดใกล้เคียง, ราคาประกอบ): the product stood in for the one the label names. A set's line (codes joined with " + ")
holds sums, and its `now` is the sum of the figure the BOQ used for each part. Standard library only (macOS, Windows, Linux).

A prices file has a header line, then per row: label, term, code, name, regular, now, unit, bulk, price used,
conversion, discount %, seen (yyyy-mm-dd, the day that price was on the store page). A file whose header has no
`seen` column (written before this script) takes the day from its name (prices_20261203.csv).
A line with no code says the store had no such product for that search term (its `conversion` is the reason: one
starting ไม่มีเทียบเท่า says nothing else there could price the row either); a row nobody searched gets no line.
A line is usable while it is under 30 days old. Reusing a line never makes it younger: only a newer `seen` replaces it.
Every line is checked again when the saved file is read: a damaged or edited line is dropped, never passed on,
and a saved file that cannot be read at all is set aside as thaiwatsadu.unreadable-<yyyymmdd>.csv.
"""
import csv
import datetime as dt
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

DAYS = 30
MAX_LINES, MAX_CELL = 5000, 200
RUNGS = ("ราคาเทียบเท่า", "ราคาขนาดใกล้เคียง", "ราคาประกอบ")
# A set's line (codes joined with " + ") holds sums. Before 1.8.0 (16 Dec 2026) a part cut by 20% or more went into the
# sum at its regular price; 1.8.0 uses the price shown. Such a line is not used: the set is searched again.
SETS_FROM = dt.date(2026, 12, 16)
COLS = ["label", "term", "code", "name", "regular", "now", "unit", "bulk", "price used", "conversion", "discount %", "seen"]


def default_path():
    return Path.home() / ".nuea-ai" / "prices" / "thaiwatsadu.csv"


def _cell(v):
    """One short line of plain text; a cell a spreadsheet would run as a formula gets a leading apostrophe."""
    v = "".join(" " if unicodedata.category(c) == "Cc" else c for c in str(v) if unicodedata.category(c) != "Cf")
    v = " ".join(v.split())[:MAX_CELL]
    return "'" + v if unicodedata.normalize("NFKC", v[:1]).startswith(("=", "+", "-", "@")) else v   # NFKC: full-width ＝ too


def _number(v):
    return v == "" or re.fullmatch(r"[0-9][0-9,]*(\.[0-9]+)?", v) is not None


def _line(r, today):
    """(the checked line, its age in days), or ValueError saying what is wrong with it."""
    r = [_cell(c) for c in r]
    if len(r) != 12 or not r[0]:
        raise ValueError(f"expected {len(COLS)} columns ({', '.join(COLS)}) and a label")
    if not re.fullmatch(r"[0-9+ ]*", r[2]) or not _number(r[4]) or not _number(r[5]):
        raise ValueError("code must be digits, regular and now must be numbers or empty")
    if not r[2] and (r[4] or r[5]):
        raise ValueError("a price needs the product code")
    if r[2] and not r[3]:   # the size, thickness and grade are read from the product's name: no name, no price
        raise ValueError("a line with a product code needs the product's name as the store page shows it")
    if not r[2] and not r[1]:
        raise ValueError("a line with no product needs the search term that found none; a row that was not searched gets no line")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", r[11]):
            raise ValueError
        age = (today - dt.date.fromisoformat(r[11])).days
    except ValueError:
        raise ValueError("seen must be yyyy-mm-dd, the day the price was on the store page") from None
    if age < 0:
        raise ValueError(f"seen {r[11]} is after today")
    return r, age


def _read(path):
    """(line number, cells) of every non-empty line, header included."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:   # -sig: a file saved by Excel or Notepad starts with a BOM
            rows = [(n, r) for n, r in enumerate(csv.reader(fh), start=1) if any(c.strip() for c in r)]
    except (csv.Error, UnicodeDecodeError):
        raise ValueError(f"{Path(path).name}: not a UTF-8 CSV file") from None
    if len(rows) > MAX_LINES + 1:
        raise ValueError(f"{Path(path).name}: more than {MAX_LINES} lines")
    return rows


def _write(path, rows, head=COLS):
    """Write next to the old file, then swap: a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".nuea-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows([head] + rows)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _saved(cache, today):
    """(lines still usable, lines dropped: 30 days old, dated after today, or damaged)."""
    cache = Path(cache)
    if cache.is_symlink():
        raise ValueError(f"{cache} is a link; the saved prices must be a plain file")
    try:
        rows = _read(cache)[1:] if cache.exists() else []
    except ValueError:   # saved in another encoding, or not a CSV any more: start again rather than fail every run
        cache.replace(cache.with_name(f"thaiwatsadu.unreadable-{today:%Y%m%d}.csv"))
        return [], 1
    good, dropped = [], 0
    for _, r in rows:
        try:
            r, age = _line(r, today)
        except ValueError:
            dropped += 1
            continue
        if age < DAYS and not ("+" in r[2] and r[11] < SETS_FROM.isoformat()):
            good.append(r)
        else:
            dropped += 1
    return good, dropped


def save(prices_csv, cache, today, dry_run=False):
    """Merge one run's prices file into the saved file. Returns (labels read, of them seen today, lines now saved).
    dry_run: check the file only; the saved file is not read or written, and the third figure is the lines of the
    file under 30 days old (the ones save would keep)."""
    src = Path(prices_csv)
    named = re.fullmatch(r"prices_([0-9]{4})([0-9]{2})([0-9]{2})\.csv", src.name)
    if not named or not src.is_file():
        raise ValueError(f"{src.name}: save takes this run's prices file, <house folder>/boq/prices_<yyyymmdd>.csv")
    rows = _read(src)
    if len(rows) < 2:
        raise ValueError(f"{src.name}: no price lines under the header")
    (_, head), body = rows[0], rows[1:]
    old = len(head) < 12   # written before the seen column existed: the day is in the file name
    if (len(head) > 2 and re.fullmatch(r"[0-9+ ]+", head[2].strip())) or (not old and head[11].strip().lower() != "seen"):
        raise ValueError(f"{src.name} line 1: must be the header line ({', '.join(COLS)}), not a price")
    incoming = {}
    for n, r in body:
        r = r + [""] * (12 - len(r))
        if old and not r[11].strip():
            r[11] = "-".join(named.groups())
        try:
            r, _ = _line(r, today)
            if r[0] in incoming and incoming[r[0]][2] != r[2]:
                raise ValueError("this label is already on another line with a different product")
        except ValueError as e:
            raise ValueError(f"{src.name} line {n}: {e}") from None
        r[8] = r[10] = ""   # price used and discount belong to the house they were worked out for
        if r[2]:        # so does the pack arithmetic; the rung stays, or the stand-in would later pass as the named product
            if not re.fullmatch(r"\[\d+, [\d.]+, [\d.]+, \"[a-z]*\"\]", r[9]):   # store_price.py's own words on the pick stay
                r[9] = next((w for w in reversed(RUNGS) if w in r[9]), "")   # anywhere in the cell, the least sure first; a line with no product keeps its reason
        incoming[r[0]] = r
    if dry_run:   # the third figure: lines young enough that save would keep them
        return (len(incoming), sum(1 for r in incoming.values() if r[11] == today.isoformat()),
                sum(1 for r in incoming.values() if (today - dt.date.fromisoformat(r[11])).days < DAYS))
    kept = {r[0]: r for r in _saved(cache, today)[0]}
    for label, r in incoming.items():
        if (today - dt.date.fromisoformat(r[11])).days < DAYS and (label not in kept or r[11] >= kept[label][11]):
            kept[label] = r
    _write(cache, sorted(kept.values(), key=lambda r: r[11])[-MAX_LINES:])   # never write more than _read accepts
    return len(incoming), sum(1 for r in incoming.values() if r[11] == today.isoformat()), len(kept)


def fresh(cache, out, today):
    """Write the lines under 30 days old to `out`. Returns the status line."""
    out = Path(out)
    if out.name != "saved_prices.csv" or not out.parent.is_dir():
        raise ValueError("--out must be saved_prices.csv inside the house's boq folder, and that folder must exist")
    if out.exists() or out.is_symlink():
        out.unlink()   # a run that fails must not leave last run's list behind
    usable, dropped = _saved(cache, today)
    if not usable:
        return f"saved prices: none usable ({dropped} lines 30 days old or unreadable) · search the store for every material"
    _write(out, usable)
    days = sorted(r[11] for r in usable)
    until = dt.date.fromisoformat(days[0]) + dt.timedelta(days=DAYS - 1)
    return (f"saved prices: {len(usable)} lines usable · seen {days[0]} to {days[-1]} · each line is usable for {DAYS} days"
            f" from the day it was seen, the oldest through {until.isoformat()} · {dropped} lines dropped (30 days old"
            f" or unreadable) · written to {out}")


def selftest():
    global SETS_FROM
    keep, SETS_FROM = SETS_FROM, dt.date(2000, 1, 1)   # the tests below are about the 30 days, not the 1.8.0 cut-over
    try:
        _selftest()
    finally:
        SETS_FROM = keep
    with tempfile.TemporaryDirectory() as tmp:   # a set's line from before 1.8.0 is dropped; a single product's is kept
        cache, out = Path(tmp, "thaiwatsadu.csv"), Path(tmp, "saved_prices.csv")
        run = Path(tmp, "prices_20261215.csv")
        _write(run, [["ตู้ไฟ", "ตู้", "601 + 602", "ตู้ + เมน", "", "3688", "EACH", "", "", RUNGS[2], "", "2026-12-15"],
                     ["DB12", "เหล็ก", "60192337", "DB12", "335", "166", "EACH", "", "", "", "", "2026-12-15"]])
        assert save(run, cache, dt.date(2026, 12, 16), dry_run=True) == (2, 0, 2)
        assert save(run, cache, dt.date(2026, 12, 16)) == (2, 0, 2)
        assert "1 lines usable" in fresh(cache, out, dt.date(2026, 12, 16)), "the old set line is not usable"
        assert [r[0] for _, r in _read(out)[1:]] == ["DB12"]
        assert save(run, cache, dt.date(2027, 2, 1), dry_run=True) == (2, 0, 0)   # too old: save would keep none
        assert main(["save", "--dry-run", str(run)]) == 0 and not Path(tmp, "home").exists()
    print("selftest ok")


def _selftest():
    day = dt.date(2026, 12, 3)
    old_head = COLS[:11]
    with tempfile.TemporaryDirectory() as tmp:
        cache, out = Path(tmp, "home", "thaiwatsadu.csv"), Path(tmp, "saved_prices.csv")
        run1 = Path(tmp, "prices_20261203.csv")
        _write(run1, [["DB12", "เหล็กข้ออ้อย", "60192337", "เหล็กข้ออ้อย DB12", "335", "172.75", "EACH", "", "172.75", "", "48"],
                      ["ชักโครก C13440", "C13440", "", "", "", "", "", "", "", "ร้านไม่มีรุ่นนี้", "0"],
                      ["สี", "สี", "60222796", "=HYPERLINK(1)", "2,160", "2160", "EACH", "2@2060", "2060", "ซื้อ 2 ถัง", "0"],
                      ["ตู้ไฟ", "ตู้", "601 + 602", "ตู้ + เมน", "", "3,688", "EACH", "", "3688", RUNGS[2] + ": ตู้ 3,130 + เมน 558", "0"],
                      ["เหล็กกล่อง", "แป๊บแบน", "603", "แป๊บแบน", "", "602", "EACH", "", "", "⚠ ความมั่นใจต่ำ " + RUNGS[1] + ": ตามน้ำหนัก", "0"]], old_head)
        assert save(run1, cache, day) == (5, 5, 5)                    # no seen column: the day comes from the file name
        assert "5 lines usable" in fresh(cache, out, day + dt.timedelta(days=29))
        got = {r[0]: r for _, r in _read(out)[1:]}
        assert got["ตู้ไฟ"][9] == RUNGS[2] and got["ตู้ไฟ"][2] == "601 + 602"   # a ladder price keeps its rung, not the arithmetic
        assert got["เหล็กกล่อง"][9] == RUNGS[1]                              # also behind a leading warning
        assert got["DB12"][11] == "2026-12-03" and got["DB12"][8] == ""      # price used is not kept
        assert got["สี"][3] == "'=HYPERLINK(1)" and got["สี"][9] == ""       # a formula is defused; a house's quantity is not kept
        assert got["ชักโครก C13440"][2] == "" and got["ชักโครก C13440"][9] == "ร้านไม่มีรุ่นนี้"   # not found keeps its reason
        assert "none usable" in fresh(cache, out, day + dt.timedelta(days=30)) and not out.exists()   # no stale list left
        # day 5: one line reused (same seen), one searched again; reuse must not extend the 30 days
        run2 = Path(tmp, "prices_20261205.csv")
        _write(run2, [["DB12", "เหล็กข้ออ้อย", "60192337", "เหล็กข้ออ้อย DB12", "335", "172.75", "EACH", "", "172.75", "", "48", "2026-12-03"],
                      ["สี", "สี", "60222796", "สี 9 ลิตร", "2160", "2100", "EACH", "", "2100", "", "3", "2026-12-05"]])
        assert save(run2, cache, day + dt.timedelta(days=2)) == (2, 1, 5)
        fresh(cache, out, day + dt.timedelta(days=30))
        assert [(r[0], r[5]) for _, r in _read(out)[1:]] == [("สี", "2100")]   # DB12 ran out on its own day
        old = Path(tmp, "prices_20261201.csv")
        _write(old, [["สี", "สี", "60222796", "สี 9 ลิตร", "2160", "1999", "EACH", "", "", "", "7"]], old_head)
        save(old, cache, day + dt.timedelta(days=2))
        fresh(cache, out, day + dt.timedelta(days=2))
        assert {r[0]: r[5] for _, r in _read(out)[1:]}["สี"] == "2100"   # an older sighting never replaces a newer one
        ok = ["x", "x", "", "", "", "", "", "", "", "", "", "2026-12-03"]
        for bad in ([["x", "", "abc", "", "", "", "", "", "", "", "", "2026-12-03"]],          # code is not digits
                    [ok[:11] + ["2026-12-09"]],                                                # seen after today
                    [ok[:11] + ["3/12/69"]], [ok[:11] + ["20261203"]],                         # seen is not yyyy-mm-dd
                    [ok[:11] + [""]],                                                          # new layout, no seen: reuse could grow younger
                    [["x", "", "", "", "", "", "", "", "", "", "", "2026-12-03"]],             # not searched: no code, no term
                    [["x", "x", "", "", "", "99", "", "", "", "", "", "2026-12-03"]],          # a price with no product
                    [["x", "x", "60160734", "", "", "83", "", "", "", "", "", "2026-12-03"]],  # a product with no name (r184: 155 such)
                    [["x", "x", "1", "n1", "", "", "", "", "", "", "", "2026-12-03"],
                     ["x", "x", "2", "n2", "", "", "", "", "", "", "", "2026-12-03"]],         # one label, two products
                    []):                                                                       # header only: nothing was written
            _write(run1, bad)
            try:
                save(run1, cache, day + dt.timedelta(days=2))
            except ValueError:
                pass
            else:
                raise AssertionError(bad)
        for path in (Path(tmp, "prices_20261299.csv"), Path(tmp, "notes.csv")):                 # no such file; not a prices file
            try:
                save(path, cache, day)
            except ValueError:
                pass
            else:
                raise AssertionError(path)
        with open(run1, "w", encoding="utf-8", newline="") as fh:     # no header line: the first price would be eaten
            csv.writer(fh).writerows([["a", "a", "", "", "", "", "", "", "", "", "", "2026-12-03"], ok])
        try:
            save(run1, cache, day + dt.timedelta(days=2))
        except ValueError:
            pass
        else:
            raise AssertionError("headerless file")
        assert len(_read(cache)) == 6                                 # a refused file changes nothing (header + 5)
        with open(cache, "a", encoding="utf-8", newline="") as fh:    # someone edits the saved file by hand
            csv.writer(fh).writerows([["bad", "t", "1", "n", "1", "1", "", "", "", "", "", "03/12/2026"],
                                      ["noname", "t", "1", "", "1", "1", "", "", "", "", "", "2026-12-04"],
                                      ["ctl", "t", "1", "a\x1b[31m‮b" + "ก" * 300, "1", "1", "", "", "", "", "", "2026-12-04"]])
        assert "6 lines usable · " in fresh(cache, out, day + dt.timedelta(days=2))   # the damaged line is dropped, the run goes on
        got = {r[0]: r for _, r in _read(out)[1:]}
        assert "bad" not in got and "noname" not in got and got["ctl"][3].startswith("a [31mb") and len(got["ctl"][3]) == MAX_CELL
        cache.write_bytes(b"\xa1\xa2,\xff\n")                      # saved by a spreadsheet in another encoding
        assert "none usable" in fresh(cache, out, day) and not cache.exists()
        assert cache.with_name("thaiwatsadu.unreadable-20261203.csv").exists()
        _write(run2, [["สี", "สี", "60222796", "สี 9 ลิตร", "2160", "2100", "EACH", "", "", "", "", "2026-12-03"]])
        assert save(run2, cache, day) == (1, 1, 1)                    # and the next save starts a new file
        _write(run2, [["เหล็กรับครอบ", "ครอบแห้ง", "604", "ชุดครอบแห้ง 3 เมตร", "", "597", "EACH", "", "597", RUNGS[2] + ": ชุด 3 ม.", "", "2026-12-03"],
                      ["สกรูยึดครอบ", "ครอบแห้ง", "604", "ชุดครอบแห้ง 3 เมตร", "", "0", "EACH", "", "0", RUNGS[2] + ": รวมอยู่ในแถว เหล็กรับครอบ", "", "2026-12-03"]])
        save(run2, cache, day)
        fresh(cache, out, day)
        got = {r[0]: r for _, r in _read(out)[1:]}                   # a row another row's kit covers keeps its line: code, now 0, the rung
        assert got["สกรูยึดครอบ"][2] == "604" and got["สกรูยึดครอบ"][5] == "0" and got["สกรูยึดครอบ"][9] == RUNGS[2]
        assert got["เหล็กรับครอบ"][2] == "604" and got["เหล็กรับครอบ"][5] == "597"
        before = Path(cache).read_bytes()
        assert save(run2, cache, day, dry_run=True) == (2, 2, 2) and Path(cache).read_bytes() == before
        dry = Path(tmp) / "never.csv"
        save(run2, dry, day, dry_run=True)
        assert not dry.exists(), "a dry run writes no saved file"


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    today = dt.date.today()
    try:
        if argv == ["--selftest"]:
            selftest()
        elif len(argv) == 3 and argv[0] == "fresh" and argv[1] == "--out":
            print(fresh(default_path(), argv[2], today))
        elif len(argv) == 3 and argv[:2] == ["save", "--dry-run"]:
            read, new, young = save(argv[2], default_path(), today, dry_run=True)
            print(f"dry run: {read} materials read, {young} of them under {DAYS} days old would be kept, {new} seen today"
                  f" · {read - young} too old to keep · nothing written")
        elif len(argv) == 2 and argv[0] == "save":
            read, new, total = save(argv[1], default_path(), today)
            print(f"saved prices: {read} materials read from this run, {new} of them seen today · {total} lines kept in {default_path()}")
        else:
            print(__doc__)
            return 2
    except (OSError, ValueError, RuntimeError) as e:   # RuntimeError: no home folder
        print(f"price_cache: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

