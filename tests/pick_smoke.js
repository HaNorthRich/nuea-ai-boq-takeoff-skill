// Smoke test of scripts/store_pick.js on a fake site (no browser, no network): which product a rule takes.
//     node tests/pick_smoke.js
const fs = require('fs');
const assert = require('assert');
const src = fs.readFileSync(`${__dirname}/../nuea-ai-boq-takeoff/scripts/store_pick.js`, 'utf8');

const store = {};
global.localStorage = new Proxy({
  getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; },
}, { get: (t, k) => t[k] || store[k], set: (t, k, v) => { store[k] = String(v); return true; }, ownKeys: () => Object.keys(store),
     getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }) });
global.window = {};
const SHOP = 'https://www.thaiwatsadu.com/search/';
global.location = { origin: 'https://www.homesukkapan.com', href: SHOP + 'x' };
global.document = { querySelector: () => ({}), body: { innerText: '' } };
const now = global.setTimeout;
let opened = null;
global.setTimeout = (f, ms) => (ms === 300 ? (opened = f) : now(f, 0));   // 300 ms is the next page: kept, not run

// [code, name, regular, price, unit, bulk, text, out of stock], as thaiwatsadu_extract.js gives them
const row = (code, name, price, more = {}) => [code, name, more.regular || null, price, 'EACH', more.bulk || null, '', more.oos];
const ask = async (rows, rule) => {
  Object.keys(store).forEach(k => delete store[k]);
  store.nueaExt = JSON.stringify(rows); store.nueaPlan = JSON.stringify([{ u: 'x', r: [['id', rule]] }]); store.nueaAt = '0';
  store.nueaUrl = SHOP; global.location.href = SHOP + 'x';
  const said = await eval(src)();
  return { said, got: JSON.parse(store.nueaFound || '{}').id, plan: JSON.parse(store.nueaPlan) };
};

(async () => {
  // the middle by price; of two, the cheaper (the maintainer's rule, 16 Dec)
  let a = await ask([row('1', 'ก๊อก A', 300), row('2', 'ก๊อก B', 100), row('3', 'ก๊อก C', 200), row('4', 'ก๊อก D', 400)], { m: ['ก๊อก'] });
  assert.deepStrictEqual([a.got[0], a.got[3], a.got[6], a.got[7], a.got[8], a.got[9]], ['3', 200, 4, 100, 400, '']);
  // the same product in two colours is one product; second-hand goods and excluded words never count
  a = await ask([row('1', 'กลอน A สีขาว', 100), row('2', 'กลอน A สีดำ', 100), row('3', 'กลอน B', 200), row('4', 'กลอน C', 300), row('5', 'กลอน มือสอง', 5), row('6', 'กลอน อะไหล่', 1)],
    { m: ['กลอน'], n: 'อะไหล่' });
  assert.deepStrictEqual([a.got[0], a.got[6]], ['3', 3]);
  // in stock before out of stock; only out-of-stock ones: taken and flagged
  a = await ask([row('1', 'ปูน', 50, { oos: true }), row('2', 'ปูน', 90)], { m: ['ปูน'] });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['2', '']);
  a = await ask([row('1', 'ปูน', 50, { oos: true })], { m: ['ปูน'] });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['1', 'o']);
  // the model's brand, else another with its flag
  a = await ask([row('1', 'สี TOA', 50), row('2', 'สี JOTUN', 90)], { m: ['^สี'], b: 'jotun' });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['2', '']);
  a = await ask([row('1', 'สี TOA', 50)], { m: ['^สี'], b: 'jotun' });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['1', 'b']);
  // the very model the row names, however the store writes it
  a = await ask([row('1', 'COTTO.C-13440 ชักโครก', 90), row('2', 'COTTO.C1 ชักโครก', 50), row('3', 'TOTO ชักโครก', 40)], { m: ['ชักโครก'], e: 'c13440', b: 'cotto' });
  assert.deepStrictEqual([a.got[0], a.got[6], a.got[9]], ['1', 1, '']);
  a = await ask([row('1', 'ถัง HERO DOS SGT-05 800 ลิตร', 6290), row('2', 'ถัง DOS GT 05', 1990), row('3', 'ถัง A', 10)], { m: ['ถัง'], e: 'gt05' });
  assert.strictEqual(a.got[0], '2', 'SGT-05 is another model');
  // the maker a row names, only among products of the right size; a quarter gallon is a quarter
  const pumps = [row('1', 'ปั๊ม MAZUMA 200 วัตต์', 80), row('2', 'ปั๊ม HITACHI 200 วัตต์', 90), row('3', 'ปั๊ม HITACHI 400 วัตต์', 130)], watt = v => ['(\\d+) วัตต์', '', v, 'abs'];
  a = await ask(pumps, { m: ['ปั๊ม'], g: 'hitachi', near: watt(200) });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['2', '']);
  a = await ask(pumps.slice(0, 1).concat(pumps.slice(2)), { m: ['ปั๊ม'], g: 'hitachi', near: watt(200) });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['1', 'b']);
  const litre = ['((?:\\d+\\s+)?\\d+/\\d+|\\d+(?:\\.\\d+)?)\\s*(?:ลิตร|แกลลอน)', 'litre', 18.925, 'abs'];
  a = await ask([row('1', 'สี 1/4 แกลลอน', 180), row('2', 'สี 2.5 แกลลอน', 900)], { m: ['สี'], near: litre });
  assert.strictEqual(a.got[0], '2', 'a quarter of a gallon is not four gallons');
  // the size asked for; else the nearest, flagged; "up" never goes below when something larger is there
  const pipe = [row('1', 'ท่อ ยาว 3 ม.', 30), row('2', 'ท่อ ยาว 4 ม.', 40), row('3', 'ท่อ ยาว 6 ม.', 60)], near = (v, up) => ['ยาว (\\d+) ม', '', v, up];
  a = await ask(pipe, { m: ['ท่อ'], near: near(4) });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['2', '']);
  a = await ask(pipe, { m: ['ท่อ'], near: near(4.4, 'up') });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['3', 'nw'], 'the nearest, more than a third off');
  a = await ask(pipe, { m: ['ท่อ'], near: near(7, 'up') });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['3', 'nt'], 'nothing as thick: the nearest below says so');
  a = await ask([row('1', 'ท่อ', 30)], { m: ['ท่อ'], near: near(4) });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['1', 'z'], 'no name says its size');
  // the size asked for is sold out: the nearest in stock, and the sold-out one beside it for the user to choose
  a = await ask([row('1', 'ท่อ ยาว 3 ม.', 30), row('2', 'ท่อ ยาว 4 ม.', 40, { oos: true })], { m: ['ท่อ'], near: near(4) });
  assert.deepStrictEqual([a.got[0], a.got[9], a.got[10][0], a.got[10][9]], ['1', 'n', '2', 'o']);
  a = await ask([row('1', 'ท่อ ยาว 4 ม.', 30), row('2', 'ท่อ ยาว 4 ม. ข', 40, { oos: true })], { m: ['ท่อ'], near: near(4) });
  assert.strictEqual(a.got.length, 10, 'the size is in stock: nothing to ask');
  // the colour orders the choice and never empties it; a name that says no colour stays; a window: its colour before its size
  const black = ['ดำ|black', 'ดำ'];
  a = await ask([row('1', 'มือจับ สีเงิน', 10), row('2', 'มือจับ รุ่น A', 20), row('3', 'มือจับ สีดำ', 30)], { m: ['มือจับ'], c: black });
  assert.deepStrictEqual([a.got[0], a.got[6], a.got[9]], ['2', 2, '']);
  a = await ask([row('1', 'มือจับ สีเงิน', 10)], { m: ['มือจับ'], c: black });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['1', 'c']);
  const win = [row('1', 'หน้าต่าง ยาว 4 ม. สีขาว', 10), row('2', 'หน้าต่าง ยาว 5 ม. สีดำ', 30)];
  a = await ask(win, { m: ['หน้าต่าง'], near: near(4), c: [...black, 1] });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['2', 'n']);
  a = await ask(win, { m: ['หน้าต่าง'], near: near(4), c: black });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['1', 'c']);
  a = await ask([row('1', 'ท่อ 1 1/2 นิ้ว', 30), row('2', 'ท่อ 1.1/4 นิ้ว', 20)], { m: ['ท่อ'], near: ['((?:\\d+ )?\\d+/\\d+) นิ้ว', 'frac', 1.25] });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['2', ''], 'the store writes 1 1/4 as 1.1/4');
  // a product sold only by tiers has its single price there; the sale price is the price, the old one beside it
  a = await ask([row('1', 'โบลท์', null, { bulk: { qty: 10, price: 50, single: 53 } })], { m: ['โบลท์'] });
  assert.deepStrictEqual([a.got[3], a.got[5]], [53, '10@50']);
  a = await ask([row('1', 'บานพับ', 45, { regular: 60 })], { m: ['บานพับ'] });
  assert.deepStrictEqual([a.got[2], a.got[3]], [60, 45]);
  // by area, both sides count; every size within the rule's tolerance is in the choice, and no further one
  const face = (v, room) => ['(\\d+) x (\\d+) ซม', 'area', v, 'abs', room];
  a = await ask([row('1', 'หน้าต่าง 120 x 50 ซม.', 10), row('2', 'หน้าต่าง 100 x 130 ซม.', 30)], { m: ['หน้าต่าง'], near: face(13200) });
  assert.deepStrictEqual([a.got[0], a.got[9]], ['2', ''], 'J2 the area, not the width');
  a = await ask([row('1', 'หน้าต่าง 120 x 110 ซม. A', 90), row('2', 'หน้าต่าง 110 x 110 ซม. B', 30), row('3', 'หน้าต่าง 100 x 130 ซม. C', 50), row('4', 'หน้าต่าง 60 x 110 ซม. D', 5)], { m: ['หน้าต่าง'], near: face(13200, 0.1) });
  assert.deepStrictEqual([a.got[0], a.got[6]], ['3', 3], 'J1 the middle of the sizes within 10 %');
  // nothing under this term: the rule's next term is put at the end of the plan; no term left: not sold, said so
  a = await ask([row('1', 'อื่น', 5)], { m: ['ไม้ระแนง'], t: ['ไม้พื้น', 'ไม้รั้ว'] });
  assert.ok(a.got === undefined && a.plan.length === 2 && opened);
  assert.deepStrictEqual([a.plan[1].u, a.plan[1].r[0][1].t], ['ไม้พื้น', ['ไม้รั้ว']]);
  a = await ask([row('1', 'อื่น', 5)], { m: ['ไม้ระแนง'] });
  assert.strictEqual(a.got, null);
  // another page than the search's: opened first, nothing picked from it; a page the extractor cannot read: stop
  store.nueaAt = '0'; global.location.href = 'https://www.thaiwatsadu.com/th/home'; delete store.nueaFound;
  assert.ok((await eval(src)()).startsWith('open 1/1'));
  assert.strictEqual(store.nueaFound, undefined);
  global.location.href = SHOP + 'x?page=1'; store.nueaExt = '"the page changed"';
  assert.ok((await eval(src)()).startsWith('STOP') && store.nueaAt === '0');
  // an empty page: "none" only when the store says so; a store that keeps opening another page: stop, not for ever
  a = await ask([], { m: ['ไม้'] });
  assert.ok(a.said.startsWith('STOP') && a.got === undefined && store.nueaAt === '0');
  global.document.body.innerText = 'ขออภัยครับ! "x" ไม่ตรงกับสิ่งใดเลย';
  a = await ask([], { m: ['ไม้'] });
  assert.ok(a.got === null && store.nueaAt === '1');
  store.nueaAt = '0'; global.location.href = 'https://www.thaiwatsadu.com/th/home';
  const tries = [];
  for (let i = 0; i < 6; i++) tries.push((await eval(src)()).slice(0, 4));
  assert.deepStrictEqual(tries, ['open', 'open', 'open', 'open', 'STOP', 'STOP']);
  // homesukkapan.com: a category page, read by its own extractor; then the picked product's page, for its size and material
  const HOME = 'https://www.homesukkapan.com/products/categories?per_page=all&category_id=';
  const item = (id, name, price) => ({ querySelector: q => (q === 'b' ? { innerText: price } : id && { dataset: { id, name } }) });
  const shelf = [item('2422', 'กระจกเงาพร้อมกรอบ  H&B 60*90ซม.', '890.00 ฿ / บาน'), item('9', 'ตู้กระจก', '1,890.00 ฿')];
  const read = fs.readFileSync(`${__dirname}/../nuea-ai-boq-takeoff/scripts/homesukkapan_extract.js`, 'utf8');
  global.document = { querySelector: () => ({}), querySelectorAll: () => shelf, body: { innerText: 'รหัสสินค้า:\n56012010\nวัสดุ:\nกระจก\nขนาด:\n60 x 90 cm.\nหน่วยนับ:\nบาน\nรายละเอียด\nขนาด: อื่น' } };
  assert.deepStrictEqual(eval(read).map(r => r.slice(0, 5)), [['2422', 'กระจกเงาพร้อมกรอบ H&B 60 x 90ซม.', null, 890, 'บาน'], ['9', 'ตู้กระจก', null, 1890, '']]);
  Object.assign(store, { nueaUrl: HOME, nueaExt: read, nueaAt: '0', nueaPlan: JSON.stringify([{ u: '105', r: [['a', { m: ['กระจก'], n: 'ตู้' }], ['b', { m: ['เงา'] }]] }]) });
  global.location.href = HOME + '105';
  assert.ok((await eval(src)()).startsWith('1/2 105 (2): a 2422 890'));
  assert.deepStrictEqual(JSON.parse(store.nueaPlan)[1], { v: '2422', r: ['a', 'b'] });
  opened(); assert.strictEqual(global.location.href, 'https://www.homesukkapan.com/products/view/2422');
  assert.strictEqual(await eval(src)(), '2/2 product 2422: 60 x 90 cm.');
  assert.strictEqual(JSON.parse(store.nueaFound).b[1], 'กระจกเงาพร้อมกรอบ H&B 60 x 90ซม. ขนาด: 60 x 90 cm. วัสดุ: กระจก');
  assert.strictEqual(await eval(src)(), 'done 2');
  shelf.forEach(s => { s.querySelector = () => null; });
  assert.ok(String(eval(read)).includes('error'), 'products on the page and none read: the site changed');
  // a name is copied by hand from the dump: letters a store types in another order look the same and never match, so they are
  // kept in the usual order (the heater: mai ek before sara u; น้ำ and สำ typed with a separate circle; a zero-width space)
  a = await ask([row('60332242', 'เครื่องทำน้ำอุ่น ร\u0e48\u0e38น DE 35 น\u0e4d\u0e49\u0e32 ส\u0e4d\u0e32หรับ\u200bบ้าน น\u0e33\u0e49 น\u0e49\u0e34ว \u0e40\u0e40ผ่น', 2390)], { m: ['DE 35'] });
  assert.strictEqual(a.got[1], 'เครื่องทำน้ำอุ่น ร\u0e38\u0e48น DE 35 น\u0e49\u0e33 ส\u0e33หรับบ้าน น\u0e49\u0e33 น\u0e34\u0e49ว แผ่น');
  // an emoji in a name is two code units: never cut in half, by the length of a name or of a line
  a = await ask([row('1', 'x'.repeat(109) + '\u{1F525}\u{1F525}', 9)], { m: ['x'] });
  assert.strictEqual(a.got[1], 'x'.repeat(109) + '\u{1F525}');
  store.nueaFound = JSON.stringify({ id: 'x'.repeat(892) + '\u{1F525}' + 'x'.repeat(20) });
  assert.ok([await eval(src)('dump', 0), await eval(src)('dump', 1)].every(x => Buffer.from(x, 'utf8').toString('utf8') === x));
  // and no part starts or ends with a space or splits a letter from its marks: nothing at the edge of a line to lose
  store.nueaFound = JSON.stringify({ id: 'ก็ ที่ นิ้ว '.repeat(400) });
  const cuts = [];
  for (let i = 0; i < parseInt(await eval(src)('size'), 10); i++) cuts.push((await eval(src)('dump', i)).replace(/ #\d+\/\d+:[0-9a-f]{8}$/, ''));
  assert.ok(cuts.length > 4 && cuts.join('') === store.nueaFound && cuts.every(c => c && !/^[\s\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]|\s$/.test(c)), 'a part starts with a letter and ends with one');
  // the picks read back in parts, and nothing left in the site's storage
  store.nueaFound = JSON.stringify({ id: 'x'.repeat(2000) });
  const n = parseInt(await eval(src)('size'), 10);
  let text = '';
  for (let i = 0; i < n; i++) {
    const [, part, mark] = (await eval(src)('dump', i)).match(/^([^]*) #(\d+\/\d+:[0-9a-f]{8})$/);
    assert.ok(mark.startsWith(`${i + 1}/${n}:`));
    text += part;
  }
  assert.strictEqual(text, store.nueaFound);
  // saved as a file: the same lines, byte for byte, so nobody copies them by hand
  let file = null, link = null;
  global.Blob = function (x) { this.text = x.join(''); };
  const realURL = global.URL;
  global.URL = { createObjectURL: b => { file = b.text; return 'blob:x'; } };
  global.document = { createElement: () => (link = { click() { this.clicked = true; }, remove() {} }), body: { append() {} } };
  store.nueaUrl = HOME;
  const lines = [];
  for (let i = 0; i < n; i++) lines.push(await eval(src)('dump', i));
  assert.match(await eval(src)('save'), /^asked the browser to save nuea_home_\d{14}\.txt: 3 lines$/);
  assert.ok(link.clicked && link.href === 'blob:x' && file === lines.join('\n') + '\n');
  global.URL = realURL;
  store.nueaFound = '{"ก":1}';
  assert.strictEqual(await eval(src)('dump', 0), '{"ก":1} #1/1:6a0ab79e');
  assert.strictEqual(await eval(src)('clean'), 'left: 0');
  console.log('pick smoke ok');
})().catch(e => { console.error(e); process.exit(1); });
