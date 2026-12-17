# What the price words in a note mean

`scripts/make_qty.py` prices every row by these rules (`store_rules.py` says which product a row needs, `store_pick.js`
chooses it, `store_price.py` turns its price into the row's). This page is for explaining a price to the user. Nobody works a
price out by hand from it.

The first that gives a price is used:

| word in the note | where the price comes from | workbook column ที่มาราคา |
|---|---|---|
| `ราคาของผู้ใช้ (…)` | the user's own list or workbook (`overrides.json`) | ผู้ใช้ |
| `<product> ไทวัสดุ #<code> …` or `… โฮมสุขภัณฑ์ #<code> …` alone | the product the row names, as the store showed it that day | ร้าน |
| `ราคาเทียบเท่า:` | the same kind and size in another brand or model | เทียบเท่า |
| `ราคาขนาดใกล้เคียง:` | the nearest size the store sells, turned into the row's by length, area, weight or thickness: the note holds the arithmetic | ใกล้เคียง |
| `ราคาประกอบ:` | a set priced as the sum of what is in it | ประกอบ |
| `ราคาประมาณ:` | the figure of something close to the row's thing: a product whose name gives no size, or a form line that holds more or less than the row | ประมาณ |
| `ราคาสำรอง:` | a line of the backup price form (`SOURCE.md`): work a shop does not sell (ready-mixed concrete, formwork, termite treatment), or a product not searched yet | สำรอง |
| `สืบราคาจากร้านค้าเอง` | nobody here has a price: the cell is yellow and the total does not hold it | – |
| `⚠ ยังไม่ได้ค้นราคา` | the store has not been searched for it yet | – |

**Which store.** Toilets, basins, taps, showers, drains, mirrors, sinks and grease traps: โฮมสุขภัณฑ์ (homesukkapan.com) first, ไทวัสดุ when it has
none. Everything else: ไทวัสดุ (thaiwatsadu.com) first; a heater or a water tank from โฮมสุขภัณฑ์ when ไทวัสดุ has none. `--no-home` leaves
โฮมสุขภัณฑ์ out: it delivers in เชียงใหม่ เชียงราย พะเยา แพร่ ลำพูน ลำปาง only, and its price elsewhere is a guide. Its notes hold the size and the
material of the product's own page (`ขนาด: … วัสดุ: …`). Open a product again: `https://www.homesukkapan.com/products/view/<code>`,
`https://www.thaiwatsadu.com/search/<code>`.

**Which product.** Of the products on the search page, those whose name says the row's kind, size and grade, in stock, not a
part or an accessory of it. The same product in several colours counts once. Of what is left the middle by price is taken, and
of two in the middle the cheaper: the cheapest is often a clearance or a trade pack, the dearest another class of goods. The model
the row names comes first when the store has it, then its maker among products of the right size; a price from another maker or
model says so (`ต่างจากแบบ: ยี่ห้อ` or `รุ่น`). A finish you see (tiles, paint, frames, sanitary ware, lamps) is looked for in the colour the row
names, else the colour the model draws it in; pipes, conduit, wire and steel are not, because a model's colours there tell
systems apart.

**Which price.** The one the page shows that day, also when a higher price is struck through (`ลด <x>%` says how much), or the
price for a quantity when the row buys that many. VAT is included.

**Out of stock.** The size the row needs is sold out and another size is in stock: the user chooses (`overrides.json`
`out_of_stock`). Until then the row takes the nearest size in stock and asks. Such a price is not kept for the next BOQ.

**What `⚠ ความมั่นใจต่ำ:` says**: `ช่วงราคากว้าง` the dearest product that fits costs more than three times the cheapest ·
`ขนาดต่างจากแบบเกินหนึ่งในสาม` · `บางกว่าแบบ` thinner than drawn · `หมดชั่วคราว` only sold-out products fit · `แพงกว่าฟอร์มสำรอง … เกิน 2 เท่า` ·
`ชื่อสินค้าไม่ยืนยัน …` the name does not say something that matters (watts, IP44) · `คิดตามน้ำหนักจากเหล็กฉาก` a plate priced by weight from
an angle, cutting not included. Without `⚠`: `ราคานี้รวมก๊อกแล้ว` (the sink comes with a tap: the tap's own row is left out), `ชื่อสินค้าไม่ระบุขนาด` (the store's name is short, the thing is the right one) and
`สินค้าที่ได้ราคาไม่ใช่สี…` (the right thing in another colour).

To change a price: `overrides.json`, with where the new one comes from. To change a rule for every house: the maintainers,
in `store_rules.py`, with its test.
