// nuea-ai-boq-takeoff step 4. Paste into Claude in Chrome's javascript tool on https://www.thaiwatsadu.com/search/<term> after the results load.
// Returns one compact row per product: [code, name, regular, now, unit, bulk, noPrice, outOfStock]
// The code is the reference: https://www.thaiwatsadu.com/search/<code> opens that product again.
//   regular = struck-through "ราคาเดิม" (null when not on sale) · now = price today
//   bulk = {qty, price, single}: "ทุก <qty> ชิ้น" tier price, single-piece price
//   noPrice = "สอบถาม/Chat & Shop" with no price shown → leave the row's price empty (⚠), never guess one
(() => {
  const n = s => (s ? +s.replace(/[฿,\s]/g, '') : null);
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
    rows.push([code, name ? name.slice(0, 120) : name, n(reg), now, unit,
      tier ? { qty: n(tier[1]), price: n(tier[2]), single: n(tier[3]) } : null,
      now === null && !tier && /สอบถาม|Chat & Shop/.test(j), /หมดชั่วคราว/.test(j)]);
  }
  // prices on the page but no product found, or none of them parsed = the page layout changed, not a missing price
  const box = document.querySelector('main'), priced = !!box && /฿\s*\|?\s*\d/.test(box.innerText);
  if (priced && rows.every(r => r[3] === null && !r[5] && !r[6]))
    return JSON.stringify({ error: 'parser: prices on the page but none parsed — look at the page, fix this script' });
  return JSON.stringify(rows.slice(0, 20));
})()
