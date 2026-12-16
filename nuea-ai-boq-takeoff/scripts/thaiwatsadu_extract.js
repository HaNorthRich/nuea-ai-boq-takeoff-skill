// nuea-ai-boq-takeoff step 4. Paste into Claude in Chrome's javascript tool on https://www.thaiwatsadu.com/search/<term> after the results load.
// Returns one compact row per product: [code, name, regular, now, unit, bulk, noPrice, outOfStock]
// The code is the reference: https://www.thaiwatsadu.com/search/<code> opens that product again.
//   regular = struck-through "ราคาเดิม" (null when not on sale) · now = price today
//   bulk = {qty, price, single}: "ทุก <qty> ชิ้น" tier price, single-piece price
//   noPrice = "สอบถาม/Chat & Shop" with no price shown → leave the row's price empty (⚠), never guess one
// A tool that cuts a long result short: put `window.NUEA_FILTER = "<kind word>";` before this script in the same call.
// It then returns {filter, of, hits, from, rows}: of `of` products on the page, `hits` have a name holding every word
// (spaces, case, × and Thai spelling forms aside); `rows` holds up to 7 of them from `from` (window.NUEA_FROM, 0 by
// default), a name over 64 letters as its first 36 + "…" + last 27 (sizes and pack counts sit at the end),
// bulk as "<qty>@<price>/<single>", trailing empty fields dropped. Both are read
// once and cleared. 7 rows keep under the ~1,000 characters (not bytes) browser_batch returned per step (15 Dec 2026).
(() => {
  const n = s => (s ? +s.replace(/[฿,\s]/g, '') : null);
  const flat = s => String(s || '').normalize('NFKC').toLowerCase().replace(/×/g, 'x').replace(/\s+/g, '');
  const want = String(window.NUEA_FILTER || '').split(/\s+/).filter(Boolean).map(flat);
  const from = Math.max(0, Math.floor(+window.NUEA_FROM || 0));
  window.NUEA_FILTER = window.NUEA_FROM = undefined;
  const seen = new Set(), rows = [];
  for (const a of document.querySelectorAll('main a[href*="/product/"]')) {
    // the nearest box holding exactly one product code is this product's card; a banner link has none: skip it
    let c = a, k = 0;
    while (c.parentElement && k++ < 8 && ((c.innerText.match(/รหัสสินค้า/g) || []).length !== 1)) c = c.parentElement;
    if ((c.innerText.match(/รหัสสินค้า/g) || []).length !== 1) continue;
    const t = c.innerText.split('\n').map(s => s.trim()).filter(Boolean), j = t.join(' | ');
    const code = (j.match(/รหัสสินค้า\s*:?\s*(\d+)/) || [])[1];
    if (!code || seen.has(code)) continue;
    seen.add(code);
    const name = t.find(s => s.length > 15 && !/รหัสสินค้า|ของแถม|%|หมดชั่วคราว|สาขาที่มี|เตือนเมื่อ|สอบถาม/.test(s));
    const reg = (j.match(/฿\s*\|?\s*฿([\d,.]+)/) || [])[1];
    const tier = j.match(/ทุก ([\d,]+) ชิ้น \| ([\d,.]+) .*?1 ชิ้น \| ([\d,.]+)/);
    const unit = (j.match(/\/\s?(EACH|BOX|Case of \d+|[A-Za-z]+(?: of \d+)?)/) || [])[1];
    const m = j.match(/฿(?:\s*\|\s*฿[\d,.]+)?\s*\|\s*([\d,.]+)\s*\|\s*\//);
    const now = m ? n(m[1]) : null;
    rows.push([code, name, n(reg), now, unit,
      tier ? { qty: n(tier[1]), price: n(tier[2]), single: n(tier[3]) } : null,
      now === null && !tier && /สอบถาม|Chat & Shop/.test(j), /หมดชั่วคราว/.test(j)]);
  }
  // prices on the page but no product found, or none of them parsed = the page layout changed, not a missing price
  const box = document.querySelector('main'), priced = !!box && /฿\s*\|?\s*\d/.test(box.innerText);
  if (priced && rows.every(r => r[3] === null && !r[5] && !r[6]))
    return JSON.stringify({ error: 'parser: prices on the page but none parsed — look at the page, fix this script' });
  if (!want.length) return JSON.stringify(rows.slice(0, 20).map(r => [r[0], r[1] ? r[1].slice(0, 120) : r[1], ...r.slice(2)]));
  const hit = rows.filter(r => want.every(w => flat(r[1]).includes(w)));
  const short = s => (s && s.length > 64 ? s.slice(0, 36) + '…' + s.slice(-27) : s);
  const slim = r => { const x = [r[0], short(r[1]), r[2], r[3], r[4],
    r[5] ? `${r[5].qty}@${r[5].price}/${r[5].single}` : null, r[6], r[7]];
    while (x.length && (x[x.length - 1] === null || x[x.length - 1] === false)) x.pop(); return x; };
  return JSON.stringify({ filter: want.join(' '), of: rows.length, hits: hit.length, from, rows: hit.slice(from, from + 7).map(slim) });
})()
