# Quantity file format (`<house>_qty.json`)

One JSON file per house. `make_qty.py` writes it, `build_boq.py` checks it and builds the workbook. Do not edit it: the next
run of `make_qty.py` writes it again. Changes go in `overrides.json`.

## overrides.json (the user's changes)

```json
{"set": {"ปั๊มน้ำอัตโนมัติแรงดันคงที่ 250 W": {"price": 7900, "from": "ใบเสนอราคาร้านเอ.xlsx"},
         "ดินถม (ซื้อ เผื่อยุบตัว)": {"qty": 30, "price": 350, "note": "ราคาต่อ ลบ.ม. รวมส่ง ตามที่ผู้รับเหมาบอก"}},
 "drop": {"ฉนวนใยแก้ว 3 นิ้ว (75 มม.) ปูบนฝ้า": "ลูกค้าไม่เอาฉนวน"},
 "add": [{"section": "out", "label": "รั้วบล็อกสูง 1.80 ม.", "qty": 42, "unit": "ม.", "price": 1800, "labour": 0, "from": "ผู้รับเหมา", "note": "วัดจากผังบริเวณ"}],
 "out_of_stock": "spec"}
```

| Key | Meaning |
|---|---|
| `set` | Changes to a row, by its label copied letter for letter: any of `qty`, `unit`, `price`, `labour`, `note` (why), `from` (the list a price came from), `owner` (`"ลูกค้า"`: the owner buys it). A `qty` also answers the program's question about that row |
| `drop` | Rows to leave out, each with the reason |
| `add` | Rows the program did not write. `section`: `prep` `foot` `beam` `slab` `col` `roof` `wall` `ceil` `floor` `open` `paint` `deco` `out` `clean` · `drain` `water` `tank` `san` · `elec` `wire` `earth`. `pieces`: the model pieces it counts, as `boq_coverage.py` names them |
| `out_of_stock` | When the size a row needs is sold out: `"spec"` that size's price, `"near"` the nearest size in stock, or per row `{"<row label>": "spec", "*": "near"}` |

A label that is not in the file, or a word this table does not have, stops the run and says which: nothing is skipped in silence.
Two rows of one name: the second carries its piece in brackets (`คิ้วตัวจบ [ST11 trim B]`), and that is its label.

## The file

Worked example with 153 rows: `examples/ep7_house_qty.json`.

```json
{
  "project": {
    "title": "ใบประมาณราคา (BOQ) · บ้านคุณเอ",
    "desc": "บ้านพักอาศัย ค.ส.ล. ชั้นเดียว 3 ห้องนอน 2 ห้องน้ำ",
    "doc_no": "BOQ-001", "name": "บ้านคุณเอ", "owner": "–", "place": "–",
    "date": "11 พ.ย. 2569", "by": "Claude Code จากโมเดล Blender"
  },
  "floor_area": 86.99,
  "rates": {"overhead": 0.05, "profit": 0.10, "vat": 0.07},
  "sheets": [
    {"name": "งานโครงสร้าง", "title": "หมวดที่ 1 : งานโครงสร้าง", "sections": [
      {"code": "1.1", "name": "งานฐานราก", "rows": [
        ["คอนกรีต St.240 ksc", 4.5, "ลบ.ม.", 2000, null, "ฐาน 1.00×1.00×0.30 × 14 หลุม = 4.2 → 4.5"],
        ["ค่าแรงช่างโครงสร้างชั้นที่ 1", 86.99, "ตร.ม.", null, 500, "พื้นที่ห้อง + เฉลียง"],
        ["สีทาฝ้าเพดาน 5 แกลลอน", 2, "ถัง", 1500, null, "ฝ้า 137.98 ตร.ม. ÷ 87.5", "ลูกค้า"]
      ]}
    ]}
  ],
  "notes": ["ไม่รวม: รั้ว ภูมิทัศน์ เครื่องปรับอากาศ"],
  "facts": [["ฐานราก", "ฐานแผ่ 1.00×1.00×0.30 ม. 14 หลุม"]],
  "key": [["คอนกรีตโครงสร้างรวม", 24.81, "ลบ.ม.", "ฐาน 4.22 · คาน 6.78 · พื้น 9.02"]],
  "pieces": [["ฐานราก F1", "1.00 × 1.00 × 0.30 ม. · DB12 14 ท่อน", 0.30, "ลบ.ม./หลุม", 14, "หลุม"]]
}
```

| Key | Required | Meaning |
|---|---|---|
| `project` | no | Header text of every sheet and the info block of สรุปราคา. Missing keys print empty. |
| `floor_area` | yes | Usable area in m² (rooms + porch, no carport). Used for บาท/ตร.ม. |
| `excluded` | no | `{"STnn element type": "reason"}`: pieces of the model that no row counts, each with why (a display part, a quantity already in another row). `scripts/boq_coverage.py` reads it with the rows' 8th items |
| `left_out` | no | `{"work": "reason"}`: work with no model piece (takeoff-rules.md "Work with no piece") left out on purpose, so `scripts/boq_coverage.py` does not ask for its row |
| `rates` | no | ค่าดำเนินการ, กำไร, VAT as fractions (7 % = 0.07). The defaults 0.05, 0.10, 0.07 are sample values: ask the user for theirs, and set `vat` to 0 when the quoting party is not VAT-registered. The prices in the example above are made up too. |
| `sheets` | yes | **Exactly four** work categories, in the order they appear in สรุปราคา. `name` is the sheet tab (unique, at most 31 characters, none of `[]:*?/\'`). |
| `sections[].rows[]` | yes | `[รายการ, ปริมาณ, หน่วย, ราคาวัสดุ, ค่าแรง, หมายเหตุ, ผู้จัดหา, ชิ้นในโมเดล]`. The last three may be left off. `ชิ้นในโมเดล`: the keys of the takeoff.md stage lines the row counts, each the line's head without the `- ` (`"ST01 concrete F1"`, `"ST13 (no element) PC_Ceil_2"`), or `null`. A construction model's rows always carry them: they prove the BOQ counts every piece (`scripts/boq_coverage.py`) and place the row in its instalment by stage |
| `notes` | no | Numbered lines under สรุปราคา (exclusions, price date). A line about checking by an engineer is always added first. |
| `facts`, `key`, `pieces` | no | Build the ข้อมูลโครงการ sheet: building facts, headline quantities, and "per piece × count" rows. Leave all three out and the sheet is not made. |

## Row rules (`build_boq.py` refuses a file that breaks them)

- `ปริมาณ` is a number above 0, or `null` for a row kept as a reminder. Work that the house does not have is deleted, not zeroed.
- `ราคาวัสดุ` and `ค่าแรง` are numbers per unit, or `null`. A row with a quantity and neither price counts as "ยังไม่มีราคา";
  the summary states how many there are, because the total is too low until they are filled.
- No text anywhere in the file (rows, project, notes, facts, key, pieces, sheet and section names) may start with
  `=`, `+`, `@`, or `-` followed directly by anything but a space. The workbook writes its own formulas; text from a drawing or a
  web page must not become one. Write `ระดับ -0.50` rather than `-0.50 ระดับ`.
- A row labelled `คอนกรีต…` in `ลบ.ม.` is ready-mix: quantity in steps of 0.5.
  A site-mix row (`ผสมเอง` in its label) is under 0.5, or holds several pours each under 0.5 with
  `<n> ครั้ง ใหญ่สุด <m³>` in its note.
- A quantity in a counted unit (ถุง, กล่อง, เส้น, ชุด …) is whole, and wire mesh is never in m².
- `ซื้อครั้งเดียว` in a label: the row is a material bought whole once for the house; the instalment tab pays it with the
  first stage its keys name.
- `ผู้จัดหา` is `"ลูกค้า"` or absent. Such a row shows `(ลูกค้าจัดหา)`: its material value stays out of the total and is
  summed apart; its labour, if the row has one, still counts.
- `หมายเหตุ` holds the arithmetic and the source of the quantity (`"14 หลุม × 0.30 = 4.2 → 4.5"`, `"แบบ S-02"`).
  Start it with `⚠` when the number is an estimate or the drawing does not say: the cell turns amber.

## What the workbook computes

Per row: รวมค่าวัสดุ = ROUND(ปริมาณ × ราคาวัสดุ, 2), รวมค่าแรง = ROUND(ปริมาณ × ค่าแรง, 2). Per section and per sheet: sums.
สรุปราคา: the four sheet totals, + ค่าดำเนินการ, + กำไร, + VAT, the total in Thai words (`BAHTTEXT`), and บาท/ตร.ม.
แบ่งงวด: per instalment, SUMIF of the work-to-instalment table (each row links to a section total, or to one wall item);
% of work = that sum / สรุปราคา E16; amount = ROUND(% × E22, 2), the last instalment taking the rounding left over;
retention = ROUND(amount × retention %, 2); the advance = ROUND(E22 × advance %, 2), taken back in instalment 1.
The section names decide the default instalment (`instalments.stage_of`), so keep the usual Thai names (งานฐานราก,
งานผนัง…, งานสี…), and the words โครงสร้าง สถาปัตย สุขาภิบาล ไฟฟ้า in the sheet names: a sheet named without
them gets every section in instalment 4 with a `⚠`.
`build_boq.py` prints the same totals and instalments computed in Python; the two must agree to the satang.
