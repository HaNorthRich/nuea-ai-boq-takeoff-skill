// Smoke test of scripts/thaiwatsadu_extract.js on a fake ไทวัสดุ search page (no browser, no network).
//     node tests/extract_smoke.js nuea-ai-boq-takeoff/scripts/thaiwatsadu_extract.js
// The filtered result must stay under the ~1,000 characters Claude in Chrome's browser_batch keeps per step.
const fs = require('fs');
const assert = require('assert');
const src = fs.readFileSync(process.argv[2] || `${__dirname}/../nuea-ai-boq-takeoff/scripts/thaiwatsadu_extract.js`, 'utf8');

function card(i, name, reg, now, bulk) {
  const lines = [name, `รหัสสินค้า : ${60400000 + i}`, '฿', reg ? `฿${reg}` : null, String(now), '/ EACH'];
  if (bulk) lines.push(`ทุก ${bulk[0]} ชิ้น`, String(bulk[1]), 'บาท/ชิ้น', '1 ชิ้น', String(now));
  return { innerText: name, parentElement: { innerText: lines.filter(Boolean).join('\n'), parentElement: null } };
}
const long = i => `อ่างล้างหน้าแบบวางบนเคาน์เตอร์ ยี่ห้อตัวอย่าง รุ่นยาวมากเพื่อทดสอบความยาวชื่อ 40 x 32 ซม. สีขาว ${i}`;
const links = [];
for (let i = 0; i < 24; i++) links.push(card(i, long(i), i % 3 ? 2990 : null, 1000 + i * 37, i % 2 ? [10, 950 + i] : null));
links.push(card(99, 'ก๊อกน้ำอ่างล้างหน้า ทรงสูง', null, 590));
global.document = { querySelectorAll: () => links,
                    querySelector: () => ({ innerText: links.map(l => l.parentElement.innerText).join('\n') }) };
global.window = {};

const plain = JSON.parse(eval(src));
assert.ok(Array.isArray(plain) && plain.length === 20, 'no filter: the first 20 rows, as before');

// 17 Dec: goods with a tier price and no other price come worded "<n> ชิ้นขึ้นไป"; they read as "no price" until 1.8.4
const tier = { innerText: 'x', parentElement: { parentElement: null, innerText:
  ['GIANT KINGKONG', 'โบลท์หัวหกเหลี่ยมพร้อมนอต M10 x 50 มม. (แพ็ก 10 ชุด)', 'รหัสสินค้า: 60434235', '10\u00a0ชิ้นขึ้นไป', '50', '/ Pack', '1 ชิ้น', '53', '/ Pack', 'ใส่รถเข็น'].join('\n') } };
links.unshift(tier);
window.NUEA_RAW = true;
assert.deepStrictEqual(eval(src)[0].slice(0, 6), ['60434235', 'โบลท์หัวหกเหลี่ยมพร้อมนอต M10 x 50 มม. (แพ็ก 10 ชุด)', null, null, 'Pack', { qty: 10, price: 50, single: 53 }]);
links.shift();

window.NUEA_FILTER = 'อ่างล้างหน้า 40X32';   // case, spaces and × aside
const p1 = JSON.parse(eval(src));
assert.strictEqual(window.NUEA_FILTER, undefined, 'the filter is cleared after one run');
assert.deepStrictEqual([p1.of, p1.hits, p1.from, p1.rows.length], [25, 24, 0, 7]);
assert.ok(JSON.stringify(p1).length < 1000, `a full page of long names with bulk tiers fits: ${JSON.stringify(p1).length}`);
assert.ok(p1.rows.every(r => r[1].length <= 64), 'long names keep head and tail, 64 letters at most');
assert.ok(p1.rows.every(r => /ซม\. สีขาว \d+$/.test(r[1])), 'the tail (size, colour, pack) survives');
assert.ok(p1.rows.some(r => typeof r[5] === 'string' && /^10@\d+\/\d+$/.test(r[5])), 'bulk tier as qty@price/single');

window.NUEA_FILTER = 'อ่างล้างหน้า'; window.NUEA_FROM = 14;
const p3 = JSON.parse(eval(src));
assert.deepStrictEqual([p3.from, p3.rows.length, p3.rows[0][0]], [14, 7, '60400014']);
assert.strictEqual(window.NUEA_FROM, undefined, 'the page start is cleared too');

// a word past the 64 letters shown, even past 120, still matches: the filter reads the full name
links.push(card(98, 'กล่องพักสายไฟ ' + 'ก'.repeat(130) + ' รุ่นพิเศษ แพ็ก 10 ชิ้น', null, 90));
window.NUEA_FILTER = 'รุ่นพิเศษ';
const deep = JSON.parse(eval(src));
assert.deepStrictEqual([deep.hits, deep.rows[0][0]], [1, '60400098']);
assert.ok(deep.rows[0][1].length <= 64 && deep.rows[0][1].endsWith('แพ็ก 10 ชิ้น'), deep.rows[0][1]);

window.NUEA_FILTER = 'ก๊อก';
const f = JSON.parse(eval(src));
assert.deepStrictEqual([f.hits, f.rows[0][1]], [1, 'ก๊อกน้ำอ่างล้างหน้า ทรงสูง']);
// 1.8.2: thousands commas, whole-number words, colour folding
const oos = (i, name, now) => { const c = card(i, name, null, now); c.parentElement.innerText += '\nหมดชั่วคราว'; return c; };
links.length = 0;
links.push(card(1, 'ถังเก็บน้ำบนดิน 1,000 ลิตร รุ่นทดสอบ สีเทา', null, 5390),
           card(2, 'คลีนเอาท์ ตรามือ รุ่น 541-75 ขนาด 3 นิ้ว สีฟ้า', null, 183),
           card(3, 'คลีนเอาท์ ตรามือ รุ่น 541-100 ขนาด 4 นิ้ว สีฟ้า', null, 275),
           card(4, 'ท่อ PVC ชั้น 13.5 ขนาด 1/2 นิ้ว ยาว 4 เมตร สีฟ้า', null, 56),
           card(5, 'ท่อ PVC ชั้น 13.5 ขนาด 1 1/2 นิ้ว ยาว 4 เมตร สีฟ้า', null, 193),
           card(6, 'หน้าต่างบานเลื่อน 2 ช่องพร้อมมุ้ง รุ่น X ขนาด 120 x 110 ซม. สีขาว', null, 2890),
           card(7, 'หน้าต่างบานเลื่อน 2 ช่องพร้อมมุ้ง รุ่น X ขนาด 120 x 110 ซม. สีดำ', null, 3100),
           oos(8, 'หน้าต่างบานเลื่อน 2 ช่องพร้อมมุ้ง รุ่น X ขนาด 120 x 110 ซม. สีชา', 1990),
           card(9, 'กาวอีพ็อกซี่เสียบเหล็ก ยี่ห้อ ก ขนาด 300 มล. สีเทา', null, 559),
           card(10, 'กาวอีพ็อกซี่เสียบเหล็ก ยี่ห้อ ข ขนาด 300 มล. สีเทา', null, 598));
window.NUEA_FILTER = 'ถังเก็บน้ำ 1000 ลิตร';
assert.strictEqual(JSON.parse(eval(src)).hits, 1, 'a thousands comma in the name is ignored');
window.NUEA_FILTER = 'คลีนเอาท์ 4 นิ้ว';
assert.deepStrictEqual(JSON.parse(eval(src)).rows.map(r => r[0]), ['60400003'], '"4" does not match inside 541');
window.NUEA_FILTER = 'ท่อ 1/2 นิ้ว';
assert.deepStrictEqual(JSON.parse(eval(src)).rows.map(r => r[0]), ['60400004'], '"1/2" does not match 1 1/2');
window.NUEA_FILTER = 'หน้าต่าง 120x110';
const plainWin = JSON.parse(eval(src));
assert.deepStrictEqual([plainWin.hits, plainWin.products], [3, undefined], 'no fold: every colour is a row');
window.NUEA_FILTER = 'หน้าต่าง 120x110'; window.NUEA_FOLD = true;
const folded = JSON.parse(eval(src));
assert.strictEqual(window.NUEA_FOLD, undefined, 'the fold is cleared after one run');
assert.deepStrictEqual([folded.hits, folded.products, folded.rows[0][0], folded.rows[0][8]], [1, 3, '60400006', 3],
  'three colours fold into one: the cheapest in stock (the out-of-stock one is cheaper but not kept)');
window.NUEA_FILTER = 'หน้าต่าง 120x110'; window.NUEA_FOLD = 'ดำ';
assert.strictEqual(JSON.parse(eval(src)).rows[0][0], '60400007', 'the colour the model names is kept');
window.NUEA_FILTER = 'กาวอีพ็อกซี่'; window.NUEA_FOLD = true;
assert.strictEqual(JSON.parse(eval(src)).hits, 2, 'two brands stay two rows: "เสียบ" is not a colour word');
links.length = 0;
links.push(card(11, 'สีทาภายใน ชนิดด้าน JOTUN รุ่น Essence Cover Plus ขนาด 9 ลิตร สีเบส A', null, 1240),
           card(12, 'สีทาภายใน ชนิดด้าน JOTUN รุ่น Essence Cover Plus ขนาด 9 ลิตร สีเบส AA', null, 1470),
           card(13, 'สีทาภายใน ชนิดกึ่งเงา JOTUN รุ่น Essence Cover Plus ขนาด 9 ลิตร สีเบส B', null, 1370),
           card(14, 'กระจกเงาขยาย ตั้งโต๊ะ สี่เหลี่ยม รุ่น A1', null, 164),
           card(15, 'กระจกเงาขยาย ตั้งโต๊ะ สี่เหลี่ยม รุ่น A2', null, 170));
window.NUEA_FILTER = 'cover plus'; window.NUEA_FOLD = true;
const paint = JSON.parse(eval(src));
assert.deepStrictEqual([paint.hits, paint.rows.map(r => r[0])], [2, ['60400011', '60400013']],
  'a name that starts with สี keeps its finish words: two finishes, the bases folded, the cheapest kept');
window.NUEA_FILTER = 'กระจกเงา'; window.NUEA_FOLD = true;
assert.strictEqual(JSON.parse(eval(src)).hits, 2, 'สี่เหลี่ยม is not a colour word');
links.length = 0;
links.push(card(21, 'วงกบประตู WPC รุ่น H ขนาด 80 x 200 ซม. สีขาว', null, 980),
           card(22, 'วงกบประตู WPC รุ่น H ขนาด 80 x 200 ซม. สีโอ๊ก', null, 960),
           card(23, 'วงกบประตู WPC รุ่น H ขนาด 80 x 200 ซม. สีลายไม้สักทอง', null, 1190));
window.NUEA_FILTER = 'วงกบ 80x200'; window.NUEA_FOLD = 'ไม้|โอ๊ก|สัก';
assert.strictEqual(JSON.parse(eval(src)).rows[0][0], '60400022', 'a colour family keeps the cheapest wood tone, not white');
// Reva 1.8.2: a size after the colour, figures parted by a space, colour words inside other words, both edges
links.length = 0;
links.push(card(31, 'พื้นลามิเนต ยี่ห้อ ก สีโอ๊ค 8 มม. 19x120 ซม.', null, 400),
           card(32, 'พื้นลามิเนต ยี่ห้อ ก สีโอ๊ค 12 มม. 19x120 ซม.', null, 600),
           card(33, 'ท่อ PVC ชั้น 13.5 1/2 นิ้ว ยาว 6 เมตร', null, 56),
           card(34, 'กระเบื้อง 60x60 4 แผ่น สีขาว', null, 474),
           card(35, 'สายไฟฟ้า THW รุ่น X ขนาด 1x2.5 ตร.มม. ยาว 100 เมตร สีดำ', null, 1500),
           card(36, 'สายไฟฟ้า THW รุ่น X ขนาด 1x2.5 ตร.มม. ยาว 100 เมตร สีฟ้า', null, 1520),
           card(37, 'ท่อ PVC ขนาด 3/4 นิ้ว', null, 69), card(38, 'ท่อ PVC ขนาด 4.5 นิ้ว', null, 900),
           card(39, 'ท่อ PVC ขนาด 4 นิ้ว', null, 679));
window.NUEA_FILTER = 'ลามิเนต'; window.NUEA_FOLD = true;
assert.strictEqual(JSON.parse(eval(src)).hits, 2, 'a size written after the colour keeps two sizes apart');
window.NUEA_FILTER = 'ท่อ 1/2';
assert.strictEqual(JSON.parse(eval(src)).hits, 1, '13.5 1/2 still holds the word 1/2');
window.NUEA_FILTER = 'ท่อ 13.5';
assert.strictEqual(JSON.parse(eval(src)).hits, 1, '... and 13.5');
window.NUEA_FILTER = 'กระเบื้อง 60x60';
assert.strictEqual(JSON.parse(eval(src)).hits, 1, '60x60 4 แผ่น still holds 60x60');
window.NUEA_FILTER = 'สายไฟฟ้า'; window.NUEA_FOLD = 'ฟ้า';
assert.strictEqual(JSON.parse(eval(src)).rows[0][0], '60400036', 'ฟ้า is read in the colour words, not in ไฟฟ้า');
window.NUEA_FILTER = 'ท่อ 4';
assert.deepStrictEqual(JSON.parse(eval(src)).rows.map(r => r[0]), ['60400039'], '4 matches neither 3/4 nor 4.5');
// a folded page of long names, bulk tiers and five-digit prices stays under the ~1,000 characters a step returns
links.length = 0;
for (let i = 0; i < 14; i++) links.push(card(40 + i, `${long(i % 7)} รุ่นยาวพิเศษเพิ่มความยาวชื่อ สี${i < 7 ? 'ขาว' : 'ดำ'}`,
  12990 + i, 10990 + i, [10, 10500 + i]));
window.NUEA_FILTER = 'อ่างล้างหน้า 40x32 ซม. รุ่นยาวพิเศษ'; window.NUEA_FOLD = true;
const big = JSON.parse(eval(src));
assert.ok(big.rows.length === 7 && big.rows[0][8] === 2 && JSON.stringify(big).length < 1000, `folded page: ${JSON.stringify(big).length}`);
links.length = 0;
links.push(card(61, 'ประตูบานเลื่อน รุ่น P ขนาด 200 x 205 ซม. สีชา กระจกใส', null, 4290),
           card(62, 'ประตูบานเลื่อน รุ่น P ขนาด 200 x 205 ซม. สีชา กระจกฝ้า', null, 4690),
           card(63, 'หน้าต่าง รุ่น Q ขนาด 120 x 110 ซม. สีขาว พร้อมมุ้ง', null, 2890),
           card(64, 'หน้าต่าง รุ่น Q ขนาด 120 x 110 ซม. สีขาว', null, 1920),
           card(65, 'ถังเก็บน้ำ รุ่น R 1,000 ลิตร สีขาว - ดำ', null, 5000),
           card(66, 'ถังเก็บน้ำ รุ่น R 1,000 ลิตร สีเทา', null, 5100));
window.NUEA_FILTER = 'ประตูบานเลื่อน'; window.NUEA_FOLD = true;
assert.strictEqual(JSON.parse(eval(src)).hits, 2, 'a part named after the colour (clear or frosted glass) keeps two rows');
window.NUEA_FILTER = 'หน้าต่าง รุ่น'; window.NUEA_FOLD = true;
assert.strictEqual(JSON.parse(eval(src)).hits, 2, 'with a screen and without stay two rows');
window.NUEA_FILTER = 'ถังเก็บน้ำ'; window.NUEA_FOLD = true;
assert.strictEqual(JSON.parse(eval(src)).hits, 1, 'a two-tone colour folds with a plain one');
links.length = 0;
links.push(card(71, 'ก๊อกสนาม รุ่น S ขนาดเกลียว 1/2 นิ้ว สีน้ำเงิน', null, 160),
           card(72, 'ก๊อกสนาม รุ่น S ขนาดเกลียว 1/2 นิ้ว สีเงิน', null, 175));
window.NUEA_FILTER = 'ก๊อกสนาม'; window.NUEA_FOLD = 'เงิน|โครม';
assert.strictEqual(JSON.parse(eval(src)).rows[0][0], '60400072', 'silver is not read inside น้ำเงิน');
console.log('extract smoke ok');
