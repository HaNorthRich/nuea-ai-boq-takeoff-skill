# How each quantity is worked out

`scripts/make_qty.py` does this for every row and writes the arithmetic in the row's note. Read this page to explain a number to
the user, or before adding a row the program did not write (`overrides.json`). Nobody works the rows out by hand from it.

## Source order
1. What the piece itself says (its spec: `count`, `length`, `area`, `per_m2`, `stock`, `waste`, bags and pails the stage wrote).
2. The piece's geometry, when the spec is silent: concrete, sand and digging by volume, bars and pipes by length, thin layers by
   one face.
3. A usual allowance, for things that are not structure only (nails, tie wire, mortar, adhesive): `⚠` when it is a guess.

The drawings decide when they disagree with the model: tell the user, and put their figure in `overrides.json`. A structural size,
bar count, spacing or concrete grade that neither gives is never assumed: the quantity stays empty and the note asks the engineer.

## Units and rounding

| thing | bought as | how |
|---|---|---|
| ready-mixed concrete | m³ in steps of 0.5 | one row per section and grade (pieces poured together), rounded up |
| concrete under 0.5 m³ a pour (posts in walls, pump pads) | `ผสมเอง`, its own volume | mixed on site; several small pours say how many and the largest |
| rebar | 10 m bars | length × 1.05, or × 1.10 for pieces longer than half a bar, with `⚠ ตรวจแผนตัดเหล็ก` |
| steel sections | 6 m sticks, or the spec's `stock` | length × 1.05 (short pieces) to 1.10, two C's face to face counted as two |
| wire mesh, sand, nails, tie wire | whole rolls, 0.5 m³, kg, once for the house (`ซื้อครั้งเดียว`) | mesh × 1.10 laps · nails 0.25 kg a m² of formwork · tie wire 18 kg a tonne |
| soil for filling | m³ as bought | the compacted volume × 1.25; the labour is on the compacted volume |
| pipes, conduit | whole lengths (water and drain 4 m, or the `stock`) | by size |

## Buyable units
A row is in the unit the shop sells. Work priced by area with a material sold by the pack is two rows: the material, and a
`ค่าแรง…` row in the unit the crew works in.

| work | material |
|---|---|
| brick | the spec's bricks a m² × (1 + its waste, 5% when it gives none) · ready mortar 1.5 m² a 50 kg bag (`⚠`, see the bag) |
| plaster | area × (5 + 1.2 × mm) kg a m² ÷ 50 kg × 1.10: 17 kg at 10 mm, 23 kg at 15 mm, the maker's figures for a general plaster |
| corner bead | the run of the corners × 1.05 ÷ 2 m: a bead modelled as two wings is one run |
| paint | area × coats ÷ what a pail covers: the spec's figure, else 10 m² a litre |
| tiles | boxes as the spec counts them, else area × 1.05 · adhesive 2.5 m² a 20 kg bag · grout 1 kg for 3 m² |
| boards | area ÷ a sheet × 1.05 |
| wire up to 4 mm² | 100 m rolls, from the length of the route |
| screws, clips | pieces, then whole packs of the product chosen |

## Work with no piece
The model holds what is built, not how. These rows are written without a piece, or the file's `left_out` says why not
(`scripts/boq_coverage.py` checks): `ไม้แบบ` and `ตะปู` with any concrete · `ลวดผูกเหล็ก` with any bar · `ค่าขนส่ง` · `งานเตรียม…` · `ทำความสะอาด` ·
`นั่งร้าน` (left out on one storey: the labour rates for plaster and paint include it up to 4 m) · `ยาแนวกระเบื้อง` with tiles ·
`คลิปยึดกระเบื้อง` on a tiled roof · `รางน้ำ` when the model has gutters · `เบรกเกอร์` with electrical points.

## Labour
From `prices/labour_rates.csv` (`SOURCE.md` says what those rates are): the list's line for the work, on the section's net
quantity in the model (no cutting waste); the list's nearest line, marked `ค่าแรงประมาณ`; 30% of the material price for work fixed
on site that the list does not have; nothing, with `ถามผู้รับเหมา`, for a ready-made unit set in place (a tank, a pump). Material used
up by another row's work says `ค่าแรงรวมในแถว …`.

## Before you call it done
- The areas agree: brick ≈ the walls; plaster ≈ twice that with columns, beams and reveals; paint ≈ plaster less the tiled walls.
  `boq_coverage.py` prints `⚠ areas disagree` when they are more than a tenth apart: ask the user which stage is current.
- Nothing is counted twice. A lump sum holds no work another row has. Termite injection heads are in the termite system's price.
  A toilet modelled as bowl and cistern is one toilet. The water tank and its pump are two rows.
- The quantities are an estimate for pricing, not a design check. A licensed engineer or a quantity surveyor checks them before
  anyone orders material, sends a quotation or signs a contract.
