// nuea-ai-boq-takeoff step 4: the products of a search page https://www.thaiwatsadu.com/search/<term>. store_pick.js runs it on every page.
// On its own (one product looked up by hand): paste into Claude in Chrome's javascript tool after the results load.
// Returns one compact row per product: [code, name, regular, now, unit, bulk, noPrice, outOfStock]
// The code is the reference: https://www.thaiwatsadu.com/search/<code> opens that product again.
//   regular = struck-through "ราคาเดิม" (null when not on sale) · now = price today
//   bulk = {qty, price, single}: "ทุก <qty> ชิ้น" or "<qty> ชิ้นขึ้นไป" tier price, single-piece price
//   noPrice = "สอบถาม/Chat & Shop" with no price shown → leave the row's price empty (⚠), never guess one
// A tool that cuts a long result short: put `window.NUEA_FILTER = "<kind word>";` before this script in the same call.
// It then returns {filter, of, hits, from, rows}: of `of` products on the page, `hits` have a name holding every word
// (spaces, case, × and Thai spelling forms aside); `rows` holds up to 7 of them from `from` (window.NUEA_FROM, 0 by
// default), a name over 64 letters as its first 36 + "…" + last 27 (sizes and pack counts sit at the end),
// bulk as "<qty>@<price>/<single>", trailing empty fields dropped. Both are read
// once and cleared. 7 rows keep under the ~1,000 characters (not bytes) browser_batch returned per step (15 Dec 2026).
// A word that starts or ends with a figure matches whole numbers only ("4" does not match "541", "3/4" or "4.5";
// "1/2" not "1 1/2"),
// and a thousands comma is ignored on both sides ("1000" matches "1,000 ลิตร").
// `window.NUEA_FOLD = true` (or the colour the model gives the row, "ดำ", or a family "ไม้|โอ๊ก|สัก") beside the filter folds products whose
// names differ only in colour (the words from the last " สี…" to the end, a bracket kept) into one: the one kept is in stock when
// any is, of the colour named when one is, else the cheapest; it carries a 9th field, the number of colours folded
// (its noPrice and outOfStock then read 0 or 1, and its name keeps 32 letters of the head),
// and `hits` counts the folded rows (`products` the rows before folding, given when they differ). Read once and
// cleared, like the filter.
(() => {
  const n = s => (s ? +s.replace(/[฿,\s]/g, '') : null);
  // figures that only a space parts keep a mark between them once the spaces go ('13.5 1/2' → '13.5|1/2'), but a
  // mixed fraction stays one figure ('1 1/2' → '11/2', so the word 1/2 does not find it)
  const flat = s => String(s || '').normalize('NFKC').toLowerCase().replace(/×/g, 'x').replace(/(\d),(?=\d)/g, '$1')
    .replace(/(?<![\d.])(\d+)\s+(?=\d+\/\d)/g, '$1').replace(/(\d)\s+(?=\d)/g, '$1|').replace(/\s+/g, '');
  const want = String(window.NUEA_FILTER || '').split(/\s+/).filter(Boolean).map(flat);
  const esc = w => w.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');
  const rx = want.map(w => new RegExp((/^\d/.test(w) ? '(?<!\\d|\\d[./])' : '') + esc(w) + (/\d$/.test(w) ? '(?!\\d|[./]\\d)' : '')));
  const from = Math.max(0, Math.floor(+window.NUEA_FROM || 0));
  const fold = window.NUEA_FOLD;
  window.NUEA_FILTER = window.NUEA_FROM = window.NUEA_FOLD = undefined;
  const seen = new Set(), rows = [];
  for (const a of document.querySelectorAll('main a[href*="/product/"]')) {
    // the nearest box holding exactly one product code is this product's card; a banner link has none: skip it
    let c = a, k = 0;
    while (c.parentElement && k++ < 8 && ((c.innerText.match(/รหัสสินค้า/g) || []).length !== 1)) c = c.parentElement;
    if ((c.innerText.match(/รหัสสินค้า/g) || []).length !== 1) continue;
    const t = c.innerText.split('\n').map(s => s.replace(/\s+/g, ' ').trim()).filter(Boolean), j = t.join(' | ');
    const code = (j.match(/รหัสสินค้า\s*:?\s*(\d+)/) || [])[1];
    if (!code || seen.has(code)) continue;
    seen.add(code);
    const name = t.find(s => s.length > 15 && !/รหัสสินค้า|ของแถม|%|หมดชั่วคราว|สาขาที่มี|เตือนเมื่อ|สอบถาม/.test(s));
    const reg = (j.match(/฿\s*\|?\s*฿([\d,.]+)/) || [])[1];
    const tier = j.match(/(?:ทุก ([\d,]+) ชิ้น|([\d,]+) ชิ้นขึ้นไป) \| ฿?([\d,.]+) .*?\| 1 ชิ้น \| ฿?([\d,.]+)/);   // the site words its tier price both ways
    const unit = ((t.find(s => /^\/\s?[A-Za-z]/.test(s)) || '').match(/^\/\s?(Case of \d+|[A-Za-z]+(?: of \d+)?)/) || [])[1];   // a line of its own: a model code may hold '/BK'
    const m = j.match(/฿(?:\s*\|\s*฿[\d,.]+)?\s*\|\s*([\d,.]+)\s*\|\s*\//);
    const now = m ? n(m[1]) : null;
    rows.push([code, name, n(reg), now, unit,
      tier ? { qty: n(tier[1] || tier[2]), price: n(tier[3]), single: n(tier[4]) } : null,
      now === null && !tier && /สอบถาม|Chat & Shop/.test(j), /หมดชั่วคราว/.test(j)]);
  }
  // prices on the page but no product found, or none of them parsed = the page layout changed, not a missing price
  const box = document.querySelector('main'), priced = !!box && /฿\s*\|?\s*\d/.test(box.innerText);
  if (priced && rows.every(r => r[3] === null && !r[5] && !r[6]))
    return JSON.stringify({ error: 'parser: prices on the page but none parsed — look at the page, fix this script' });
  if (window.NUEA_RAW) { window.NUEA_RAW = undefined; return rows; }   // store_pick.js chooses from every product itself
  if (!want.length) return JSON.stringify(rows.slice(0, 20).map(r => [r[0], r[1] ? r[1].slice(0, 120) : r[1], ...r.slice(2)]));
  let hit = rows.filter(r => rx.every(w => w.test(flat(r[1]))));
  const products = hit.length;
  if (fold) {   // colour variants: the name without its colour words is the group
    // the colour words: the last ' สี<word>' (not a name that starts with สี, not สี่เหลี่ยม), with a base code
    // ('สีเบส AA'), a second tone ('สีขาว - ดำ') or 'Random' after it; what follows stays in the name, so a size
    // ('สีโอ๊ค 8 มม.') or another part ('สีชา กระจกใส', 'สีขาว พร้อมมุ้ง') keeps products apart
    const tint = /\sสี(?![่-๋])\S*(?:\s+[A-Za-z]{1,3}(?=\s|\(|$)|\s+-\s+\S+|\s+Random)*/gi;
    const split = s => {
      s = String(s || ''); let m = null;
      for (const x of s.matchAll(tint)) m = x;
      if (!m) return [flat(s), ''];
      return [flat(s.slice(0, m.index) + ' ' + s.slice(m.index + m[0].length)), flat(m[0])];
    };
    const tone = typeof fold === 'string' ? fold.split('|').map(flat).filter(Boolean) : [];   // 'ไม้|โอ๊ก|สัก': a colour family
    const cost = r => (r[3] !== null ? r[3] : r[5] ? r[5].single : Infinity);
    const groups = new Map();
    for (const r of hit) { const k = split(r[1])[0]; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); }
    hit = [...groups.values()].map(g => {
      const pool = g.some(r => !r[7]) ? g.filter(r => !r[7]) : g;
      // in the colour words only (ฟ้า ⊂ ไฟฟ้า), and not inside a longer colour (เงิน ⊂ น้ำเงิน, แดง ⊂ ทองแดง)
      const is = (seg, w) => ['ทองแดงรมดำ', 'ทองเหลือง', 'ทองแดง', 'น้ำเงิน'].map(flat)   // flat: NFKC splits ำ
        .reduce((x, c) => (c !== w && c.includes(w) ? x.split(c).join('') : x), seg).includes(w);
      const named = pool.filter(r => tone.some(w => is(split(r[1])[1], w)));
      const keep = (named.length ? named : pool).slice().sort((a, b) => cost(a) - cost(b) || (a[0] < b[0] ? -1 : 1))[0];
      return keep.concat([g.length > 1 ? g.length : null]);
    });
  }
  const head = fold ? 32 : 36;   // a folded row carries one field more: its name gives 4 letters of the head
  const short = s => (s && s.length > head + 28 ? s.slice(0, head) + '…' + s.slice(-27) : s);
  const slim = r => { const x = [r[0], short(r[1]), r[2], r[3], r[4],
    r[5] ? `${r[5].qty}@${r[5].price}/${r[5].single}` : null, r[8] ? +r[6] : r[6], r[8] ? +r[7] : r[7], r[8] || null];
    while (x.length && (x[x.length - 1] === null || x[x.length - 1] === false)) x.pop(); return x; };
  return JSON.stringify({ filter: want.join(' '), of: rows.length, hits: hit.length, ...(fold && products !== hit.length ? { products } : {}), from,
    rows: hit.slice(from, from + 7).map(slim) });
})()
