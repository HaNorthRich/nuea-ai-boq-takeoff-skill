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

window.NUEA_FILTER = 'อ่างล้างหน้า 40X32';   // case, spaces and × aside
const p1 = JSON.parse(eval(src));
assert.strictEqual(window.NUEA_FILTER, undefined, 'the filter is cleared after one run');
assert.deepStrictEqual([p1.of, p1.hits, p1.from, p1.rows.length], [25, 24, 0, 8]);
assert.ok(JSON.stringify(p1).length < 1000, `a full page of long names with bulk tiers fits: ${JSON.stringify(p1).length}`);
assert.ok(p1.rows.every(r => r[1].length <= 60), 'names cut to 60');
assert.ok(p1.rows.some(r => typeof r[5] === 'string' && /^10@\d+\/\d+$/.test(r[5])), 'bulk tier as qty@price/single');

window.NUEA_FILTER = 'อ่างล้างหน้า'; window.NUEA_FROM = 16;
const p3 = JSON.parse(eval(src));
assert.deepStrictEqual([p3.from, p3.rows.length, p3.rows[0][0]], [16, 8, '60400016']);
assert.strictEqual(window.NUEA_FROM, undefined, 'the page start is cleared too');

window.NUEA_FILTER = 'ก๊อก';
const f = JSON.parse(eval(src));
assert.deepStrictEqual([f.hits, f.rows[0][1]], [1, 'ก๊อกน้ำอ่างล้างหน้า ทรงสูง']);
console.log('extract smoke ok');
