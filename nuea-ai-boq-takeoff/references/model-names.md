# Model names: what nuea-ai-draftcad reads from a construction model

The construction model that nuea-ai-blender-house builds stage by stage is read by nuea-ai-draftcad's export tools
by collection and piece name. This page is the contract between the two skills: a model whose names match it can be
drawn; a name missing here stops an export. The same copy ships with both skills (`references/model-names.md`), and
`scripts/model_names.py` checks a model against the tables below (it reads this page, so the page is the contract):

    Blender -b -Y <model>.blend -t 1 --factory-startup --python-exit-code 1 --python scripts/model_names.py

While the model is still being built, add ` -- --built` to check only the stages that exist (run it at every stage's
close; the command above, without it, after the last stage).

**Contract version 2** (11 Dec 2026). The house declares its choices in `house-spec.json` in the house folder
(`scripts/house_spec.py`: written with the house spec sheet before ST00; `house_spec.py check <house>` is gate G0,
the choices against `references/capabilities.json`, what DraftCAD draws). `model_names.py` finds the file beside the
model or up to three folders above it (or `--spec <file>`) and holds the model to it both ways: a declared feature
needs all of its rows, a row of a feature not declared stops. A house without the file is checked as in version 1
(features taken from the pieces found), with a note.

Build code writes these names; it never renames a piece the drawings already use. A house that needs a piece this page
lacks (a second storey, a C2 column) adds a row here and the tool that reads it in the same change.

Placeholders: `<PROJ>` the project code (the collection prefix) · `<grid>` a grid point (`B2`) · `<line>` a grid or
wall line (`A`, `LD`) · `<room>` a room code, the key of `rooms` in draw.json (`BED1`) · `<code>` an opening code and
its room (`D1_BED1`) · `<n>` a number or short tag · `<part>` any further name. Each stands for letters, digits and `_`.

Need: `always` = every house; `if carport` · `if wing` (a second roof wing with its own ridge) · `if valley` (two roofs
meet in a valley) · `if hip` (hip rafters) · `if ledge` (a ledge beam round a sunken bathroom slab) · `if ring` (a ring
bar round each footing mat) · `if short posts` (short posts on the rafters and the hips) · `if planks` (a precast plank floor on the
ground beams) · `if cast slab` (slabs cast on the beams with their own bars: bathrooms, a porch) · `if ground slab` (a slab cast on compacted fill) · `if wp sockets` (weatherproof
sockets) · `if outlets` (telephone or TV outlets) · `if hood` (a cooker hood point) · `if pump` (a water pump point) · `if tv` (a TV outlet with its own symbol) · `if ac` (an air-conditioner point) · `if door apron` (a step slab outside a back or side door)
= only a house that has one, and then
every row of that feature: the house declares it in `house-spec.json` `features` (without "if "), or, with no spec,
once any of its rows is found the checker takes the house to have it. The floor is at
least one of `if planks` and `if ground slab` (both allowed): a house with neither stops. A piece is looked for in its stage's collection, and counts only for the most
specific row it matches (`AS_CW_Tube` is the carport plate, never an `AS_<line>_Tube`). One `<PROJ>` per `.blend`.
The export tools also read the spec on each piece's data (`element`, `type`, `th`): names find the piece, the spec says
what it is. Structure pieces (`struct_export`): the type drawn and scheduled (F1, P1, GB3 …) is the spec's `type`,
never read from the name; a rebar, tie or stirrup piece also carries `bar` (`DB12 SD40`), `dia_mm` and, when it repeats
along a length, `spacing` in metres; a concrete piece carries `grade`.

## Stage collections

All twenty, by these exact words; a stage with nothing in it (no exterior mouldings) keeps an empty collection.

| collection | read by |
|---|---|
| `<PROJ> ST00 Grid` | elev_export, elev_render (hidden) |
| `<PROJ> ST01 Footings` | elev_export, elev_render (hidden) |
| `<PROJ> ST02 Stubs` | elev_export, elev_render (hidden) |
| `<PROJ> ST03 Ground Beams` | elev_export, tidy |
| `<PROJ> ST04 Floors` | elev_export, elec_export, tidy |
| `<PROJ> ST05 Columns` | elev_export |
| `<PROJ> ST06 Walls` | elev_export, elev_render |
| `<PROJ> ST07 Roof` | elev_export |
| `<PROJ> ST08 Ceilings` | elev_export |
| `<PROJ> ST09 Primer` | elev_export (left out of the lines) |
| `<PROJ> ST10 Paint Coat 1` | elev_export (left out of the lines) |
| `<PROJ> ST11 Tiles Steps` | elev_export, elec_export, tidy |
| `<PROJ> ST12 Electrical` | elev_export, elev_render (hidden) |
| `<PROJ> ST12b Conduit` | elec_export |
| `<PROJ> ST13 Paint Coat 2` | elev_export (left out of the lines) |
| `<PROJ> ST14 Doors Windows` | elev_export |
| `<PROJ> ST15 Exterior Trim` | elev_export |
| `<PROJ> ST16 Sanitary` | sanitary_export |
| `<PROJ> ST17 Fixtures` | elev_export, elev_render (hidden) |
| `<PROJ> ST18 Extras` | elev_export, elev_render (hidden) |

## Pieces

| stage | name | need | what | read by |
|---|---|---|---|---|
| ST01 | `F<n>_<grid>_Conc` | always | footing concrete (`F0_CP<n>` under a carport post) | struct_export |
| ST01 | `F<n>_<grid>_Lean` | always | lean concrete under a footing | struct_export |
| ST01 | `F<n>_<grid>_Sand` | always | compacted sand under the lean concrete | struct_export |
| ST01 | `F<n>_<grid>_Rebar` | always | footing bar mat | struct_export |
| ST01 | `F<n>_<grid>_Ring` | if ring | ring bar round the mat | struct_export |
| ST02 | `P<n>_<grid>_Conc` | always | stub concrete (ตอม่อ); a footing with no concrete column over it (a porch corner under a steel post) must carry exactly one stub | struct_export |
| ST02 | `P<n>_<grid>_Bars` | always | main bars, each one line from the footing to the column head | struct_export |
| ST02 | `P<n>_<grid>_Ties` | always | stub ties | struct_export |
| ST03 | `GB<n>_<line>_Conc` | always | ground beam concrete | section_cut, struct_export |
| ST03 | `GB<n>_<line>_Bars` | always | ground beam main bars | struct_export |
| ST03 | `GB<n>_<line>_Stirrups` | always | ground beam stirrups | struct_export |
| ST03 | `J<n>_<part>_Conc` | always | beam joint over a stub, cast with the beams | struct_export |
| ST03 | `D<n>_<part>_Conc` | if ledge | ledge beam concrete | struct_export |
| ST03 | `D<n>_<part>_Bars` | if ledge | ledge bars | struct_export |
| ST03 | `D<n>_<part>_Long` | if ledge | ledge long bars | struct_export |
| ST04 | `FL_House_Planks` | if planks | precast floor planks | section_cut |
| ST04 | `FL_House_Topping` | if planks | topping on the planks | section_cut |
| ST04 | `FL_House_Mesh` | if planks | the mesh in the topping | struct_export |
| ST04 | `S1_<room>_Conc` | if cast slab | slab cast on the beams with its own bars (bathrooms, a porch) | section_cut, fixture_heights, struct_export |
| ST04 | `S1_<room>_Bars` | if cast slab | its bars | struct_export |
| ST04 | `GF<n>_<room>_Conc` | if ground slab | slab on compacted fill, one per area (house, bathroom, porch) | struct_export |
| ST04 | `GF<n>_<room>_Mesh` | if ground slab | its wire mesh | struct_export |
| ST04 | `GF<n>_<room>_Fill` | if ground slab | compacted fill under it | struct_export |
| ST04 | `GS_Conc` | if carport | carport slab on ground | elev_export, A-02, struct_export |
| ST04 | `GS_Bars` | if carport | its bars | struct_export |
| ST04 | `GS_Sand` | if carport | sand under it | struct_export |
| ST04 | `GS_Rib<part>` | if carport | its thickened edges | struct_export |
| ST05 | `C<n>_<grid>_Conc` | always | column concrete (type C0 or C1: the cuts read only these) | plan_cut, section_cut, struct_export |
| ST05 | `C<n>_<grid>_Ties` | always | column ties | struct_export |
| ST05 | `C<n>_<grid>_Plate` | always | steel plate on the column head | struct_export |
| ST05 | `C0_CP<n>` | if carport | carport column | elev_export |
| ST06 | `WL_<line>_Brick` | always | brick wall | plan_cut, section_cut, elev_export |
| ST06 | `WL_<line>_Conc` | always | wall posts, lintels and ties (one mesh per wall) | plan_cut, section_cut |
| ST06 | `WL_<line>_PlLow` | always | plaster, lower part | plan_cut, section_cut |
| ST06 | `WL_<line>_PlHigh` | always | plaster, upper part | plan_cut, section_cut |
| ST06 | `WL_<line>_Rev` | always | plaster return round an opening | section_cut, elev_export |
| ST06 | `CP_<part>_Plaster` | always | column plaster | plan_cut, section_cut |
| ST06 | `SM_<part>` | always | corner beads | section_cut, elev_export |
| ST06 | `AS_<line>_Tube` | always | wall plate | elev_export |
| ST06 | `CP_CP<n>` | if carport | carport column plaster | elev_export |
| ST06 | `AS_CS_Tube` | if carport | carport plate, side | elev_export |
| ST06 | `AS_CW_Tube` | if carport | carport plate, wall side | elev_export, A-17 |
| ST07 | `RF_Bed` | always | the tile underlay: roof planes | roof_export |
| ST07 | `RF_Tiles` | always | tile courses | elev_export, section_cut |
| ST07 | `RF_Cut` | always | the roof shape the tiles are laid on | retile |
| ST07 | `RF_P<n>` | always | posts | elev_export, A-07, struct_export |
| ST07 | `RF_RM` | always | ridge beam, main roof | elev_export, A-07, struct_export |
| ST07 | `RF_RW` | if wing | ridge beam, wing | elev_export, struct_export |
| ST07 | `RF_BT_<part>` | always | battens (one mesh per roof plane) | section_cut, struct_export |
| ST07 | `RF_R_<part>` | always | rafters, one mesh each | struct_export |
| ST07 | `RF_S_<part>` | if short posts | short posts on the rafters | struct_export |
| ST07 | `RF_H<n>` | if hip | hip rafters | struct_export |
| ST07 | `RF_HS_<part>` | if short posts | short posts on the hips | struct_export |
| ST07 | `RF_V` | if valley | valley rafter | struct_export |
| ST07 | `RF_<part>` | always | every other roof-frame piece | elev_export, section_cut |
| ST07 | `RC_RM_<part>` | always | ridge caps, main roof | elev_export |
| ST07 | `RC_RW_<part>` | if wing | ridge caps, wing | elev_export |
| ST07 | `RC_<part>` | always | hip caps and the rest of the caps | elev_export, roof_export, section_cut |
| ST07 | `FS_<part>` | always | fascia | elev_export, section_cut |
| ST07 | `FA_<part>` | always | fascia angles | elev_export, section_cut |
| ST07 | `RF_ValleySheet` | if valley | valley sheet | elev_export, roof_export |
| ST07 | `RF_Sheets` | if carport | metal sheet roof | elev_export, roof_export, A-17 |
| ST07 | `RF_Gutter` | if carport | gutter | elev_export, roof_export, A-17 |
| ST07 | `RF_Pipe` | if carport | downpipe | elev_export, specs_export |
| ST07 | `RF_Foam` | if carport | sheet insulation | elev_export |
| ST07 | `RF_CP_<n>` | if carport | carport purlins | elev_export, A-17 |
| ST07 | `RF_CR_<n>` | if carport | carport rafters | elev_export, A-17 |
| ST07 | `RF_CS_<n>` | if carport | carport short posts | elev_export, A-17 |
| ST07 | `RF_P_C<part>` | if carport | carport extra plates | elev_export, A-17 |
| ST08 | `CL_<room>_Board` | always | one ceiling per room: its material gives the ceiling type | ceiling_export, elev_export, fixture_heights |
| ST08 | `CL_EAVE_Board` | always | the eave soffit round the house: a ceiling board that is no room (its pieces are `CL_EAVE_…`) | A-04 rooms, A-05, A-07 |
| ST08 | `CL_CARPORT_Board` | if carport | carport ceiling | elev_export, A-17 |
| ST08 | `CL_CARPORT_Frame` | if carport | carport ceiling frame | A-17 |
| ST10 | `PC_Ceil` | always | ceiling paint | elev_export (room ceiling levels) |
| ST11 | `TL_FL<n>` | always | floor tiles by type (`TL_FL2` the bathroom's) | elev_export, fixture_heights |
| ST11 | `TL_P2` | always | bathroom wall tiles | plan_furniture, fixture_heights |
| ST11 | `TL_Steps` | always | steps | site_export, tidy |
| ST11 | `TL_Apron` | if carport | carport apron | elev_export, site_export |
| ST12 | `EL_Lights` | always | lamps (one mesh) | elec_export |
| ST12 | `EL_Switches` | always | switches | elec_export |
| ST12 | `EL_Sockets` | always | sockets | elec_export |
| ST12 | `EL_SocketsWP` | if wp sockets | weatherproof sockets | elec_export |
| ST12 | `EL_Outlets` | if outlets | telephone and TV outlets | elec_export |
| ST12 | `EL_LoadCentre` | always | load centre | elec_export |
| ST12 | `EL_Heaters` | always | water heater points | elec_export |
| ST12 | `EL_Hood` | if hood | cooker hood point | elec_export |
| ST12 | `EL_TV` | if tv | TV outlet points (type TV) | elec_export |
| ST12 | `EL_AC` | if ac | air-conditioner points: the blank plate on its 2×4 box (type AC; the units are not read) | elec_export |
| ST12 | `EL_Pump` | if pump | pump point | elec_export |
| ST12b | `CD_Boxes` | always | conduit boxes (one mesh) | elec_export |
| ST14 | `UN_<code>_Frame` | always | each door and window: its frame | openings_export, tidy |
| ST14 | `UN_<code>_Glass` | always | window glass | openings_export |
| ST14 | `UN_<code>_Leaf` | always | door leaf (a door also needs `_Hinges` and `_Stop`) | openings_export |
| ST14 | `UN_<code>_Hinges` | always | door hinges | openings_export |
| ST14 | `UN_<code>_Stop` | always | door stop | openings_export |
| ST15 | `TR_Arch` | if carport | carport arch | elev_export |
| ST15 | `TR_Cornice` | if carport | carport cornice | elev_export, A-17 |
| ST15 | `TR_Posts` | if carport | carport post caps and bases | elev_export |
| ST15 | `TR_Soffit` | if carport | carport soffit board | elev_export |
| ST16 | `SN_S_4` | always | soil pipe 4" | fixture_heights |
| ST16 | `SN_W_2` | always | waste pipe 2" | fixture_heights |
| ST16 | `SN_V_2` | always | vent pipe 2" (VTR on the septic tank) | SN-33 |
| ST16 | `SN_AC_8` | always | asbestos-cement line out 8" (MH1 → MH2 → public) | SN-34 |
| ST16 | `SN_CW_12` | always | cold water ½" | fixture_heights |
| ST16 | `SN_Fit_S_4_elbow` | always | soil elbow 4" | fixture_heights |
| ST16 | `SN_Fit_W_2_elbow` | always | waste elbow 2" | fixture_heights |
| ST16 | `SN_Dev_ptrap` | always | P-trap | fixture_heights |
| ST16 | `SN_Dev_aav` | always | air admittance valve | fixture_heights |
| ST16 | `SN_Septic` | always | septic tank | SN-33 |
| ST16 | `SN_GreaseTrap` | always | grease trap | SN-33 |
| ST16 | `SN_MH1` | always | manhole 1 | SN-33, SN-34 |
| ST16 | `SN_MH2` | always | manhole 2 | SN-34 |
| ST16 | `SN_WaterTank` | always | water tank | SN-31 |
| ST16 | `SN_Pump` | always | pump | SN-31 |
| ST16 | `SN_PadPump` | always | pump pad | SN-31 |
| ST17 | `FX_Wc` | always | WC | plan_furniture, fixture_heights |
| ST17 | `FX_Basin` | always | basin | plan_furniture |
| ST17 | `FX_Counter` | always | bathroom counter | plan_furniture, fixture_heights |
| ST17 | `FX_Faucet` | always | basin tap | plan_furniture |
| ST17 | `FX_Grate` | always | floor grate | plan_furniture |
| ST17 | `FX_Shower` | always | shower | plan_furniture |
| ST17 | `FX_Spray` | always | spray hose | fixture_heights |
| ST17 | `FX_Stop` | always | stop valve | fixture_heights |
| ST17 | `FX_KitchenTop` | always | kitchen counter | plan_furniture, SN-31 |
| ST17 | `FX_Sink` | always | kitchen sink | plan_furniture, SN-31 |
| ST18 | `XT_Apron_<door>_Plaster` | if door apron | the step slab outside a door: its plaster skin is its footprint on the floor plan | site_export, elev_export, elev_render |
| material | `M_Roof_CPAC` | always | tile material | retile |

A house's own stage after ST18 (the class house: `<PROJ> ST19 Front`) is outside this contract and is not checked.
`site_export` draws these of its pieces on the floor plan where the model has them, by name: `FR_Deck_Trim` (the
front deck's edge), `FR_Stair_Conc` (front stair, one island per tread), `FR_Perg_Posts` (pergola posts, one island
each), `FR_Box_Frame` (slat box), `FR_Fin_Rails` (fin screen) and `FR_Plant_Walls` (planters, one box per mesh
island: build each wall as its own island, or a U-shaped planter shows as one filled box). Another house's own
outside pieces need a row in
`tools/site_export.py` `OUTSIDE` before they show on A-04. In the elevations, the sections and their 3D pictures every
mesh of a stage numbered after 18 is drawn as it stands (`elev_export` prints the stages it took in), so keep there only
what belongs to the house's face. A stage named `<PROJ> ST03b Termite Pipes` (pipes laid before the ground floor) is
hidden in those views, as `ST18 Extras` is apart from the door aprons.

Opening codes (`UN_<code>_*`, the `<code>` before the first `_` of an opening's name): `D<n>` for every door,
a sliding glass door too, and `W<n>` for every window; one code per size and make (NA-42's kitchen door is a `D2`, as the
bedrooms'); the codes run D1, D2 … and W1, W2 … with no gap (the user, 28 Nov 2026; DraftCAD `openings_lib.check_codes`
stops the door sheet otherwise).

Not on this page: `FUR_*` furniture, read from the furnished copy when there is one; the names draw.json picks for
`views.levels[].top`, which name pieces of this house; the picture crops of the structure sheets (S-21, S-22), which
still name the training house's pieces.

## Specs

The words on each piece's data that the drawings select by. A piece with the right name but another `element` or
`type` is not found: the sheet that needs it stops or leaves it out. `<n>` is a number; `type` codes not listed here are
free (the build's own schedule codes).

| piece | `element` | `type` |
|---|---|---|
| footing / stub / column concrete (`F…`, `P…`, `C…_Conc`) | `concrete` | `F<n>` · `P<n>` · `C0` / `C1` |
| lean concrete · sand · compacted fill | `lean_concrete` · `sand` · `fill` | the footing's or slab's type |
| footing bars · ring | `rebar` | `F<n>` · `F<n>_ring` |
| stub, beam, slab main bars · ties · stirrups · mesh | `rebar` · `ties` · `stirrups` · `mesh` | the member's type |
| ground beam · beam joint · ledge · ledge long bars | `concrete` (bars as above) | `GB<n>` · `J<n>` · `D<n>` · `D<n>_long` |
| cast slab (`S1_…`) · plank topping · planks | `concrete` · `concrete` · `plank` | `S<n>` · `PS` · `PS` |
| slab on fill (`GF…`) | `concrete` | `GF<n>` |
| carport slab · its ribs | `concrete` | `GS` · `GS_rib` |
| column head plate | `plate` | the column's type |
| wall plate · ridge beam · hip · valley · rafter · post · short post | `steel` | `AS` · `RG` · `HP` · `VL` · `RT` · `PS` · `ST` |
| the same roof members under the build's own schedule code (stages ST06, ST07) · a beam under the posts | `steel` | free (`RF1`…), with spec `member` in lower case: `ridge` · `post` · `hip` · `valley` · `rafter` · `beam` (or type `KB`: its back level with the wall plates, one spec for all). A type that is a contract code less its number (`AS1`, `ST`) wins over the role word; a roof steel piece with neither stops the roof-frame sheets |
| carport rafters · purlins | `steel` | `CR` · `CP` |
| battens | `batten` | `RB` |
| roof tiles (`RF_Bed`) · carport sheet | `roof_tile` · `sheet` | free |
| floor / wall tiles · their bed | `tile` · `bed` | `FL1`… per floor type · `P2` bathroom walls |
| brick · plaster | `masonry` · `plaster` | `WL` · `PL1` |
| paint | `paint` | primer `PR1` walls · `PR2` ceilings in · `PR3` ceilings out · `PC1` walls in · `PC2` walls out · `PC4` ceilings · `PC6` ceilings out, only when they take another paint than `PC4` |
| skirting · ceiling insulation | `skirt` · `wool` | `skirt` · `CW` |
| ceiling board · frame · rods | `board` · `cline` · `rod` | `gyp` · `mr` · `smart` (the board's material: `M_Gypsum`, `M_GypsumMR`, `M_Smartboard`; its `th` gives the sheet size `1.20`; its `room` is the `<room>` of its name) |
| fixtures (`FX_…`) | `fixture` | `wc` `basin` `counter` `faucet` `shower` `shvalve` `tap` `mirror` `paper` `spray` `grate` `rail` `soap` `stop` |
| kitchen counter (`FX_KitchenTop`) | `counter` | `kitchen` |
| sanitary pipes · fittings · devices | `pipe` · `fitting` · `device` | fittings: `<system>_…` · devices `gv` `gvnc` `cv` `meter` `fco` `aav` `ptrap` `fj` |
| sanitary items | `tank` · `pump` · `manhole` · `concrete` | `water` `septic` `grease` · `pump` · `mh` · `pad` |
| electrical points (`EL_…`) · conduit boxes | free | `DL` `SW` `SO` `WP` `TEL` `LP` `WH` `HOOD` `PUMP`; the mesh also carries `names`: one name per device in it |
| conduit · flexible conduit | `conduit` · `flex` | free |

A concrete piece also carries `grade` (`St.240 ksc`: a cylinder strength in ksc). A bar, tie, stirrup or mesh piece
carries `bar`, `dia_mm` and, when it repeats, `spacing` (m).

nuea-ai-boq-takeoff takes its quantities from these specs alone: every piece that is bought or paid for carries its
product in `th` and, where its stage counts it, `count`, `length` (m) or `area` (m2); concrete, sand and bars are
measured from the geometry.

## Data on the pieces

What the export tools read off a piece's data beyond `element`, `type` and `th`, stage by stage. A value in another
form does not stop the names check, but the export stops or the sheet draws the wrong thing.

- **`th`** is the product as a list of materials prints it: no `·`, no sheet code, no date, no object name, no build note
  ("สมมติ", "รอยืนยัน"). A note goes in a key of its own (`note`).
- **ST08.** The eave soffit is `CL_EAVE_Board`, `room` = `EAVE`: a ceiling board, never a room.
- **ST12 device meshes (`EL_…`).** One mesh per kind. A device is the mesh parts whose centres lie within 5 cm of each other; two devices' centres stand
  further apart. `names`:
  one name per device; `gangs`: one number per device (a switch plate's 1, 2 or 4; 1 for the rest); both **in the order
  the devices are made in the mesh**, because the export pairs them with the parts in mesh order (names sorted by
  letter put every label on another device). `count`: what the BOQ counts (a 4-gang plate counts 4). Each device but a
  lamp stands on its wall: a wall within 3 cm behind the plate, 6.5 cm for `WP` and `PUMP` on a surface box; a floor
  under it (a pump point, or a `WP` on a surface box outside, may stand over the ground: no floor reads ±0.00); its
  height above that floor between 0 and 2.5 m. A water-heater point that is a blank plate says
  "หน้ากากปิด" in its `th`.
- **ST12b.** `CD_Boxes`: `names` (one per box) and `th`. A conduit run is a mesh under `conduit` (its `type` the size)
  with `a` and `b`, the points its two ends meet (an end at the load centre reads `LP:<its world x or y along the load centre's long side, in metres>`), and
  `circuits` (`L1+P3`). The first conduit piece the stage makes is a real run, a 12-sided round tube: it gives the
  drawn diameter and the conduit's spec, so a piece that only carries a total is made after the runs. Each lamp has one flexible conduit, a mesh of its own
  under `flex`, with `length` (m), `box` (the `CD_Boxes` name it leaves), `light` (the lamp's place in `EL_Lights`'
  `names`, counted from 0: the lighting plan and E-27's typical run find the lamp by that place, whatever its name; no two flexes name one lamp) and `switch` (`<the switch's name in EL_Switches>:<gang>`, gangs counted from 1). Every
  gang of every switch plate switches at least one lamp. A piece that only carries a total for the BOQ (all the flex,
  all the clips) stays under `conduit`.
- **ST16.** A pipe mesh (`pipe`): `system` (`CW` `S` `W` `V` `AC`), `size` (cold water: `1/2` `3/4` `1` `1 1/4`
  `1 1/2`), `od_m`, and a `th` reading "ท่อ <kind> (<use>) ขนาด <n> นิ้ว"; each part one straight
  segment, a closed 12-sided tube of that diameter. The
  cold-water meshes carry `terminals`, a JSON text `[[code, x, y, z], …]` for every dead end that feeds a fixture
  (`WC` `LAV` `SH` `SRH` `SV` `SINK` `HB`). A device mesh (`device`): `names`, one per part, `type` one of `gv` `gvnc`
  `cv` `meter` `fco` `aav` `ptrap` `fj`. Standing items: `tank` (`water` `septic` `grease`), `pump` (`pump`),
  `manhole` (`mh`), the pump pad `concrete` (`pad`).
- **ST17.** `FX_Wc`: two parts per WC and no more: the bowl (seat and lid in it) and its tank, the tank's underside above the
  bowl's.

## Checked spec words

`scripts/model_names.py` checks these rows of Specs as it checks the names: they are the words a drawing stops
without. `any` = at least one piece of that stage carries the words; a named row = every piece of that name does, with
the keys under "also" on its data; `each` = every piece of that stage under that `element` carries those keys (a
device mesh's `names`, `gangs`: one per device in it, in the order of the mesh's parts; a pipe's `od_m`, `system`,
`size`), and with `always` the stage has at least one such piece. A type listed here belongs to its stage: the same `element` and `type` on a piece of
another stage is a problem (the drawings would read two specs where the house has one), so a later stage gives its own
pieces a type code of their own (a counter leg's paint is not `PC6`; a plinth's plaster is not `PL1`). `optional` =
only a house that has it; `free` = any word. A second coat's pieces carry no `element`, so they are not counted twice.
The words are read on the piece's data (the mesh or curve), where the export tools read them, never on the object. A
ceiling board's `room` is the `<room>` of its name. Only a floor tile's name starts `TL_FL`: its bed's does not
(`TL_BedFL<n>` or `TL_Bed_FL<n>`), nor the skirting's.
A curve piece of ST01 to ST05 that carries an `element` is a bar: `rebar`, `ties`, `stirrups` or `mesh` (drawn on the
structure sheets), or `anchor_bolt` or `dowel` (carried for the BOQ, not drawn). Another word there stops the check.

| stage | name | element | type | also | need |
|---|---|---|---|---|---|
| ST06 | any | `masonry` | `WL` | `th` | always |
| ST06 | any | `plaster` | `PL1` | `th` | always |
| ST08 | `CL_<room>_Board` | `board` | `gyp` `mr` `smart` | `th` `room` | always |
| ST08 | `CL_EAVE_Board` | `board` | `gyp` `mr` `smart` | `th` | always |
| ST08 | any | `cline` | free | `th` | always |
| ST08 | any | `rod` | free | `th` | always |
| ST08 | any | `wool` | `CW` | `th` | optional |
| ST09 | any | `paint` | `PR1` | `th` | always |
| ST09 | any | `paint` | `PR2` | `th` | always |
| ST09 | any | `paint` | `PR3` | `th` | optional |
| ST10 | any | `paint` | `PC1` | `th` | always |
| ST10 | any | `paint` | `PC2` | `th` | always |
| ST10 | `PC_Ceil` | `paint` | `PC4` | `th` | always |
| ST10 | any | `paint` | `PC6` | `th` | optional |
| ST11 | `TL_FL<n>` | `tile` | `FL<n>` | `th` | always |
| ST11 | `TL_P2` | `tile` | `P2` | `th` | always |
| ST11 | any | `bed` | `FL<n>` | `th` | always |
| ST11 | any | `bed` | `P2` | `th` | always |
| ST11 | any | `skirt` | `skirt` | `th` | always |
| ST12 | `EL_Lights` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_Switches` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_Sockets` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_SocketsWP` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_Outlets` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_LoadCentre` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_Heaters` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_Hood` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_TV` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_AC` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12 | `EL_Pump` | free | free | `names` `type` `gangs` `th` `count` | always |
| ST12b | `CD_Boxes` | free | free | `names` `th` | always |
| ST12b | each | `conduit` | free | `th` | always |
| ST12b | each | `flex` | free | `th` `box` `light` `length` `switch` | always |
| ST16 | each | `pipe` | free | `th` `od_m` `system` `size` | always |
| ST16 | each | `device` | free | `names` `type` `th` | always |
| ST16 | each | `fitting` | free | `type` `th` | always |
| ST16 | each | `tank` | free | `type` `th` | always |
| ST16 | each | `pump` | free | `type` `th` | always |
| ST16 | each | `manhole` | free | `type` `th` | always |
| ST16 | each | `concrete` | free | `type` `th` | always |
| ST17 | each | `fixture` | free | `type` `th` | always |

## BOQ words

nuea-ai-boq-takeoff sorts every piece by its `element` into one of these classes: the class says what the take-off
measures from the geometry, beside the `count` / `length` / `area` the stage wrote in the spec. Every `element` word a
build writes belongs in this table, the Specs words above included; a word missing here is still listed under its stage
when the piece carries `th`, but only counted, never measured. A `count`, `length` or `area` may be written per size as
JSON (`{"1.5": 321.2, "2.5": 288.8}`); pieces of one `element` and `type` that name different products in `th`
get a stage line each, keyed by the piece's name. The BOQ's own test holds its map and this table equal,
and `sync_shared.py` runs it on every sync.

| class | `element` words | measured |
|---|---|---|
| structure | `concrete` `lean_concrete` `sand` `fill` `excavation` `plank` `screed` `soil` | volume m3 |
| rebar | `rebar` `ties` `stirrups` `mesh` `ladder` `rebar_row` | bar length m by section |
| steel | `steel` `batten` `cline` `rod` `rail` | members by section, length m |
| wall | `masonry` | net wall face m2, share outdoors |
| roof | `roof_tile` | slope area m2, pitch, roof lines |
| sheet | `sheet` | one face m2 |
| ceiling | `board` | one face m2 |
| finish | `plaster` `paint` `tile` `bed` `membrane` `wool` `finish` `termite_area` | one face m2 |
| linear | `bead` `skirt` `trim` `weld` `strip` `joint` | length m |
| pipe | `pipe` `conduit` `flex` `wire` `termite_pipe` | run length m |
| item | `piece` `point` `device` `fitting` `fixture` `tank` `pump` `manhole` `counter` `cap_piece` `plate` `box` `anchor_bolt` `dowel` | pieces counted |
