# Take-off rules: BOQ row → quantity

Read in step 3. Measures named here come from `blend_takeoff.py` (`net`, `ext_frac`, `run_length`, `total_length`,
`members`, `pieces`, `area.slope/up/down`, roof `eave/ridge/hip/valley/rake`). Every row's note carries the arithmetic
and its source: `"ฐาน 14 ชิ้น × 1.00×1.00×0.30 = 4.2 → 4.5"` · `"แบบ S-02"` · `"⚠ แบบไม่ระบุ ถามวิศวกร"`.

## Source order
1. Construction drawings when the user has them: structure sizes, rebar, levels, schedules (doors, windows, lights,
   sanitary). A model can be an older revision than the drawing. When the two disagree, use the drawing and list the
   difference in the report.
2. The model: lengths, areas, counts, finishes and decoration the drawings do not list (cornice, trims, columns,
   arches, gutters). Mark those rows `จากโมเดล 3D ตัดออกได้`.
3. A typical allowance when neither has it, for non-structural items only (tie wire, nails, pipe and wire runs,
   fittings): flag the row `⚠`. A structural size, bar count, spacing or concrete grade that neither the drawing nor
   the model gives is never assumed: leave the quantity `null`, flag the row `⚠`, and put the question for the
   engineer in the note.

## Units and rounding
- Ready-mix concrete is ordered **per pour**, not per row: pieces cast together are one row naming all their keys
  (footing + stub; ground beam + ledges + column heads poured with it; slab + its edge), net m³ summed, then round
  **up** to 0.5 (`ceil(x*2)/2`). A pour under 0.5 m³ on its own (a pump pad, a tank base, steps) is site-mixed: label
  it `คอนกรีตผสมเองหน้างาน …` with its net volume, priced by the materials, one row per pour. Small pours of one kind
  and one instalment (the tie columns of every wall) may share one row: its note gives the count and the largest
  pour, `<n> ครั้ง ใหญ่สุด <m³>`, each under 0.5 m³ (`build_boq.py` checks it). `build_boq.py` refuses any other ready-mix
  quantity. Say on every concrete row whether the grade is cylinder or cube strength (see columns below).
- Merge rows of the same product before rounding (adhesive, paint, hinges named by several stages): one row, all keys,
  but only rows paid in the same instalment (`SKILL.md` step 6b places a row by the last stage its keys name). The
  same product in two instalments stays two rows, each rounded up on its own: merged, the earlier work would be
  paid only with the later one. One exception: a material bought whole once for the house (a mesh roll, a truck of
  sand) is rounded once: one row naming every key, with `ซื้อครั้งเดียว` in its label, paid with the
  **first** stage its keys name (it is delivered for the first use). Three mesh rows of one roll each, for 65 m²
  of a 100 m² roll, would buy two rolls too many.
- Rebar sold in 10 m bars: `ceil(m × factor / 10)`; factor 1.10 main bars (laps), 1.05 mats and offcuts. Stirrups:
  count `(L / s + 1)` × stirrup length (0.20×0.40 beam ≈ 1.06 m, 0.20×0.20 column ≈ 0.75 m). Modelled rebar
  (`members`, or a stage line's `length`): `bar≈6mm` = RB6, `≈12mm` = DB12; the length is the bars as modelled,
  hooks included. The longest single bar decides the factor: one bar's length from the stage's spec (the longest
  `cut` or `len`; a line's `length` ÷ `count` only when its bars are all one length: an average hides the long one),
  else the largest dimension in `takeoff.json` of a piece that is one bar; none known → × 1.10 and
  `⚠ ตรวจแผนตัดเหล็ก`; a piece
  drawn as many bars (a row of stirrups or ties, a mat) is not one bar and its object length decides nothing: no
  longer than half the stock (5 m), two or more pieces come out of one bar: × 1.05 (offcuts); longer, each piece
  leaves the rest of its stock bar as offcut (8.1 m from 10 m wastes 1.9 m): × 1.10 and `⚠ ตรวจแผนตัดเหล็ก`, since
  a real cut plan needs each bar's length, which `takeoff.md` does not list. Runs longer than the stock need laps
  the model does not draw: × 1.10 as well.
- A spec word other than `count`, `length` and `area` (`form`, `grout_kg`, `adh_bags`, `kg`, `buckets`) is shared by
  the pieces of the line, so it is a figure **per piece**: × the line's `×n`. Check it against `measured` (C1 `form`
  2.475 × 12 pieces = 29.7 ≈ `area.side` 29.76).
- Steel sections 6 m: `ceil(m × 1.05 / 6)`; hips and valleys with mitres × 1.10. Stick lengths come from the spec's
  `stock` when it gives one; otherwise PVC water and drain pipe 4 m, yellow PVC conduit **2.92 m**. Round counts up.
- A spec quantity written per size (`length_by`, `count_by` in takeoff.md: wire by cross-section, clips by conduit size)
  is one row per size, each naming the same key.
- Tie wire ≈ 18 kg per tonne of rebar in the section. Nails ≈ 0.25 kg per m² of formwork.

## Buyable units
A row is in the unit the store or the crew sells. When the work is priced by area but the material by pack, write two
rows: the material in packs and the labour in m² (the material row's labour empty, the labour row's material empty).

| work | material row | labour row |
|---|---|---|
| paint | pails: the spec's `buckets` (area ÷ `per_bucket`, m² per pail at the spec's `coats`), summed per product and rounded up; no spec → area × coats ÷ the coverage the product states. A spec whose words say one coat while its `per_bucket` is the two-coat figure → ask, and note it `⚠` | m² |
| brick wall | bricks (`ก้อน`, per m² × 1.05) and mortar (bags or m³) | m² |
| plaster | ready plaster bags: area × kg per m² at the spec's thickness ÷ the bag's kg × 1.10 (uneven walls, droppings), rounded up once per product. The kg per m² is the chosen product's own label figure; a label with none, or no product yet: TPI's figures for its M200 general plaster (50 kg bag), 17 kg/m² at 10 mm and 23 kg/m² at 15 mm, another thickness by the line through them (5 + 1.2 × mm); the kg figure decides, not an m² a bag. A label range → its higher end; a label figure at another thickness → × the spec's mm ÷ the label's mm; plaster for lightweight blocks whose label gives no figure → ask the user and note it `⚠`. The note gives the rate and its source | m² |
| tiles | m² × 1.05, adhesive bags and grout from the spec's `adh_bags` and `grout_kg` when the stage wrote them; else 1 bag per 5 m² and 1 bag per 3 m² | m² |
| boards (gypsum, cement, fibre) | sheets = area ÷ sheet area × 1.05, not the spec's piece count | m² |
| wire THW ≤ 4 mm² | 100 m rolls, from the route length the spec gives (its drops included, no extra); larger sizes by the metre | m |
| screws, clips, rivets | pieces (`ตัว`) in step 3; step 4 turns the row into boxes or packs of the product chosen and rewrites its quantity, unit and note | — |
| wire mesh | m² (area × 1.10 for laps) in step 3; step 4 turns it into whole sheets or rolls of the product chosen, one row for the house (`ซื้อครั้งเดียว`). Its labour stays per m² laid: per sheet or roll it is the rate × the m² laid (no lap allowance) ÷ the sheets or rolls, with that arithmetic in the note | m² |
| fill (`ดินถม`) | the soil bought: the model's compacted volume × 1.25 for loose soil by the truck, `⚠ ค่าเผื่อยุบตัว ปรับตามดินจริง`; the labour of filling and compacting is paid on the compacted volume, so it is a row of its own (`ค่าแรงถมบดอัด`, the model's m³), never the rate on the bought m³ | m³ |
| steel and aluminium sections | 6 m sticks (or the stated length) | kg or m |

## Work with no piece
The model holds pieces for what is built, not for how it is built. Every construction model's BOQ has a row for each
of these when the house needs it (`scripts/boq_coverage.py` checks the word in a row's label), or a reason in the
quantity file's `"left_out"` (`{"นั่งร้าน": "ผู้รับเหมามีเอง ไม่คิดค่า"}`):

| word in the row's label | when | how much |
|---|---|---|
| `ไม้แบบ` | any concrete | side areas of the concrete pieces (`area.side`, or the spec's `form`); add props for slabs |
| `ตะปู` | any concrete | 0.25 kg per m² of formwork |
| `ลวดผูกเหล็ก` | any rebar, ties, stirrups | 18 kg per tonne of bars |
| `ค่าขนส่ง` | always | ready-mix trucks below a full load (the plant's minimum), a concrete pump where the truck cannot reach, delivery of materials: lump sums; a store price that includes delivery → `left_out` with that reason |
| `นั่งร้าน` | always | exterior wall perimeter × height (m²), or one lump sum |
| `งานเตรียม` | always | setting out, clearing, temporary power, water and toilet: lump sum |
| `ทำความสะอาด` | always | cleaning and debris removal: lump sum |
| `ยาแนวกระเบื้อง` | any tiles | the spec's `grout_kg`; no spec → 1 bag per 3 m² of floor and wall tile |
| `คลิปยึดกระเบื้อง` | a tiled roof | about 1/3 of the tiles |
| `รางน้ำ` | any roof | gutter and downpipes as modelled or drawn; none → `left_out` with the reason |
| `เบรกเกอร์` | electrical points | one branch breaker per circuit of the panel |

## 1 งานโครงสร้าง
Every member size, bar count, spacing and grade used below is read from the drawing or the model as drawn. The
formulas only turn those into quantities; they do not choose a size.
- **ฐานราก**: count = footing `pieces` (or the drawing); size B×B×T from volume ÷ pieces. Concrete n·B²·T; lean
  concrete 0.05 and sand under it n·B²·thickness; mat bars 2 directions × (B/s + 1) × (B − 0.10 + 2 × 0.15 hooks);
  formwork n·4B·T. Structure labour as a rate per m² of floor (the user's own price is per m²): house floor area
  with the porch, without the carport. Labour priced per row from `labour_rates.csv` (per m³, m², tonne) replaces it:
  never both.
- **คานคอดิน**: gross length = beam centrelines (or grid lines); net = gross − columns × width. Concrete net·b·h;
  main bars n × gross × 1.10; stirrups; formwork 2·h·net (add the soffit when the beam hangs clear of the ground).
  Termite treatment = floor area. A plan label like "GB3+0.60" is the beam-top level, not a deeper beam.
- **พื้น**: hollow-core planks = area of the plank bays between beams. Topping thickness and steel per the drawing
  (RB6@0.20 both ways ≈ 10 m/m² + 10 %). Cast slabs (baths, porch) area × thickness + steps; RB9@0.20 both ways
  10 m/m². `Slab.up` is the gross footprint with walls; `Floor_*.up` are finish areas inside the walls.
- **ตอม่อและเสา**: count from column `pieces` or the drawing; H = footing top → wall top. Concrete n·b²·H; main bars
  (count as drawn) × (H + 0.90) × 1.10; stirrups; formwork 4b·H. Use the grade the drawing states. Drawing notes give
  **cylinder** strength and ready-mix price lists quote **cube**: 240 cylinder ≈ 280 cube, 280 cylinder ≈ 350 cube.
  Say which one the row means and let the engineer confirm.
- **หลังคากระเบื้องคอนกรีต**: A = tiled slope area (sum the tile meshes' `area.slope`; a wing's hip plane still
  holds the part buried under the main roof, the tile mesh does not). Tiles `ceil(A × 10.5 × 1.05, 10)`; ridge caps
  = cap length × 3.3 × 1.03; end caps = hip ends + ridge ends; roof labour = A, not tiles ÷ 10.5 (that would count
  the 5 % cutting waste); bird stop = eave length; valley flashing = valley run. Steel from the frame `members` by
  cross-section (50 cm² = 100×50 rafter, and so on); battens at the tile lap. Paint: steel surface × 2 coats ÷ 35
  m²/gallon. Plates = column heads + king posts + carport posts. Tile clips ≈ 1/3 of the tiles. A concrete-tile
  roof is heavy: put `⚠ วิศวกรยืนยันขนาดจันทัน-แป` on the frame rows.
- **หลังคาเมทัลชีท**: sheet m² = slope area × 1.05 (laps); flashing = where a roof meets a wall. No tile, cap or clip rows.
- **รางน้ำฝน**: gutter `run_length`, downpipes `total_length`, only when modelled or drawn. Otherwise leave the row
  out and list it as excluded. Count elbows, end caps and brackets too.
- **โรงรถ**: sheet = carport roof plan; frame from `members` (100 cm² = 100×100, 50 = 100×50, 25 = 50×50). Concrete
  carport columns go with the footings and columns. Floor: area × 0.15 → 0.5 step, RB9@0.15 both ways 13.4 m/m² +
  10 %, sand 5 cm.

## 2 งานสถาปัตยกรรม
- **ผนัง**: block area = Σ wall `net` (openings already cut). Bricks per m² depend on the unit: about 40 for a
  large hollow clay block, about 117–130 for small solid clay brick in a half-brick wall, 8.3 for 20×60 AAC. Say
  which the house uses and add 5 % breakage.
- **ฉาบ** = 2 × Σ `net` + exposed column and beam faces + opening reveals. Tiles go on plaster.
- **เสาเอ็น-ทับหลัง** = Σ wall lengths + 2 posts per opening × wall height + heads and sills.
- **เซี้ยม** = Σ opening perimeters × 2 faces + external corners × wall height.
- **สี**: exterior = Σ `net × ext_frac` − exterior tiles and cladding; interior = interior faces (both faces of
  interior walls, inner face of exterior walls) − wall tiles; primer = exterior + interior paint area, never the
  tiled area. 5-gallon pail ≈ 87.5 m² at 2 coats, 2.5-gallon ≈ 43.75 m². Exterior work above arm's reach needs a
  scaffolding row.
- **กระเบื้องพื้น** = `Floor_*.up` by room type (bath anti-slip apart) × 1.05; porch and steps = treads + risers.
  **กระเบื้องผนัง** bath = 2(w + d) × tile height − door; kitchen splash = counter run × 0.6. Adhesive and grout as the
  "Buyable units" table says (the spec's figures first).
- **ฝ้า** = `Ceiling.down` (bath and kitchen apart when they are moisture-resistant board); eave soffit =
  `Roof_Soffit.down`, or `*_Eave.down` − building footprint (the eave box spans the whole roof plan). Insulation as
  the drawing says: on the ceiling (ceiling area) or under the battens (slope area).
- **บัวพื้น** = room perimeters − door widths − tiled walls.
- **ประตู/หน้าต่าง**: the `## Openings` list grouped by size and EXT/int; schedule code from the name (D1, W1) or the
  drawing. One frame per opening; hardware per door leaf (handle or knob, 3 hinges, door stop).
- **ตกแต่ง (จากโมเดล)**: cornice run length, architraves per opening, porch columns by piece, arches, cladding area.
- **ห้องน้ำ/ครัว**: placed fixtures by piece, counter length, sink, floor taps, soap holders. Things the builder
  must buy belong in a row even when the user's own BOQ form has no line for them.

## 3 สุขาภิบาล · 4 ไฟฟ้า
A sales model has no pipes or wiring, and its lights are render lamps, not electrical points. Take fixtures from the
model and the drawing's schedules. Without a drawing, use a typical layout and flag every row `⚠ ประมาณ`: light 1
per bedroom, bath, kitchen, 2 living, 1 per outside door; switch per room door; sockets 2 per bedroom, 3 living, 2
kitchen + 1 fridge; AC circuit per bedroom; septic tank 1000 L up to 7 persons; grease trap for the kitchen; floor
drain per bath; manhole per sewer turn. Pipe and wire lengths are estimates from the plan route. A price "per
point" usually covers conduit and wire of the branch circuit, not the fitting itself, the breakers or the mains:
ask what the user's price covers. Mains cable and utility meters are normally outside the contract: list them as
excluded.

## Before you call it done
- The areas agree. Brick m² ≈ Σ wall `net`; plaster ≈ 2 × brick + exposed column and beam faces + reveals; paint
  (interior + exterior) ≈ plaster − the tiled wall area (column faces and reveals are painted too); primer = paint
  area. Two that differ by more than a tenth with no reason in the notes → name the stage specs that disagree in the
  report and ask which one is current; do not change a spec's quantity yourself.
- Nothing is counted twice: a lump sum (`งานเตรียม`) holds no work a row already counts (digging, backfill); a
  `นั่งร้าน` row is left out (`left_out` with the reason) when the labour line used already includes scaffolding
  (`labour_rates.csv` 2.8.x painting: `รวมค่านั่งร้าน`); a material price that includes fixing takes no separate labour.
  Termite injection heads and their caps are in the termite system's price (the termite contractor does not charge
  them apart): their pieces go in `excluded` with `รวมในราคาระบบท่อกันปลวก`, never a row of their own. The water
  tank and its pump are two rows, each priced alone: a store set of a tank with a pump prices neither.
- Every object under `## other` in `takeoff.md` is assigned to a row or dismissed in one line (cars, plants: not BOQ).
- Every work category the house has appears, and things left out are named in `notes` (fence, landscape, AC, …).
- Rows with `⚠` are listed in the report with the question the user or the engineer must answer.
- The quantities are an estimate for pricing, not a design check. The report and the workbook both say that a
  licensed engineer or a quantity surveyor checks them before anyone orders material, sends a quotation or signs a
  contract.
