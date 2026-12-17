// nuea-ai-boq-takeoff step 4: the products of a category page on https://www.homesukkapan.com, as store_pick.js reads them:
// [code, name, regular, price, unit, bulk, noPrice, outOfStock]. The code opens the product: /products/view/<code>.
// The page shows no struck-through price and no stock (seen 17 Dec 2026), so those stay empty.
// shortcut: a page holds at most 100 products and the fullest category used here has 83; page 2 is for when one passes 100.
(() => {
  const box = [...document.querySelectorAll('#product-list > div')];
  const rows = box.map(b => {
    const c = b.querySelector('[data-id][data-name]'), m = ((b.querySelector('b') || {}).innerText || '').match(/([\d,]+(?:\.\d+)?)\s*฿\s*\/?\s*(\S*)/);
    return c && m && [c.dataset.id, c.dataset.name.replace(/(\d)\s*\*\s*(?=\d)/g, '$1 x ').replace(/\s+/g, ' ').trim(), null, +m[1].replace(/,/g, ''), m[2], null, false, false];
  }).filter(Boolean);
  return box.length && !rows.length ? JSON.stringify({ error: 'parser: products on the page but none read — look at the page, fix this script' }) : rows;
})()
