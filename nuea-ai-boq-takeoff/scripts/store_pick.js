// nuea-ai-boq-takeoff step 4: one search of the plan on thaiwatsadu.com (a term) or homesukkapan.com (a category page), the
// product chosen by the rule.
// store_price.py writes the plan and this script into the browser's storage for the site; each call then does one
// search: wait for the products, pick for every rule of this search, keep the picks, open the next search.
//   nueaUrl the store's page a search term goes after · nueaPlan [{u: term, r: [[id, rule], ...]}, and after a pick from
//   homesukkapan.com {v: code, r: [id, ...]}: that product's own page, for the size and material its name leaves out] · nueaFound {id: pick or null} · nueaAt the search to do next
//   pick: [code, name, regular, price, unit, bulk "<qty>@<price>", products left, lowest, highest, flags]
//         and, when the size asked for is only out of stock, an 11th: that product's own pick (the user chooses)
//   flags: o only out-of-stock ones fit · b another brand · s a wanted word is in no name · c another colour · n the
//          nearest size, not the size · z no name says its size · t thinner than asked · w a third smaller or larger
//   'save' downloads what was found as a file of marked lines (#part/parts:sum) store_price.read_found checks; 'dump', k gives one
//   line, to copy when the browser saves no file; seen is the day
(async (mode, k) => {
  const L = localStorage;
  const parts = Math.ceil((L.nueaFound || '{}').length / 900);
  const line = n => {
    const all = L.nueaFound || '{}';
    const cut = i => { while (i < all.length && (/\s/.test(all[i - 1]) || /[\s\u0e31\u0e34-\u0e3a\u0e47-\u0e4e\udc00-\udfff]/.test(all[i]))) i++; return i; };   // no space, lone vowel mark or half an emoji at the edge of a line
    const part = all.slice(n && cut(n * 900), cut((n + 1) * 900));
    let h = 0;
    for (let i = 0; i < part.length; i++) h = (Math.imul(h, 31) + part.charCodeAt(i)) >>> 0;
    return `${part} #${n + 1}/${parts}:${h.toString(16).padStart(8, '0')}`;
  };
  if (mode === 'dump') return line(k);
  if (mode === 'save') {
    const a = document.createElement('a');
    a.download = `nuea_${/homesukkapan/.test(L.nueaUrl) ? 'home' : 'search'}_${new Date().toLocaleString('sv-SE').replace(/\D/g, '')}.txt`;
    a.href = URL.createObjectURL(new Blob([Array.from({ length: parts }, (_, n) => line(n) + '\n').join('')], { type: 'text/plain' }));
    document.body.append(a);
    a.click();
    a.remove();
    return `asked the browser to save ${a.download}: ${parts} lines`;   // it may hold the file back and ask the user: look for it
  }
  if (mode === 'size') return parts + ' parts';
  if (mode === 'clean') {
    ['nueaUrl', 'nueaExt', 'nueaPick', 'nueaPlan', 'nueaFound', 'nueaAt', 'nueaOpen'].forEach(x => L.removeItem(x));
    return 'left: ' + Object.keys(L).filter(x => /nuea/i.test(x)).length;
  }
  // Thai as people type it: a store's vowels and tone marks in another order look the same, and a copied name would never match
  const tidy = s => String(s || '').replace(/[\u200b-\u200f\ufeff]/g, '').normalize('NFC').replace(/\u0e4d([\u0e48-\u0e4b]?)\u0e32/g, '$1\u0e33')
    .replace(/\u0e33([\u0e48-\u0e4b])/g, '$1\u0e33').replace(/([\u0e48-\u0e4c])([\u0e31\u0e34-\u0e39])/g, '$2$1').replace(/\u0e40\u0e40/g, '\u0e41');
  const norm = s => tidy(s).toLowerCase().replace(/×/g, 'x').replace(/(\d),(?=\d{3})/g, '$1').replace(/(\d)\.(\d\/\d)/g, '$1 $2').replace(/\s+/g, ' ');
  const re = x => new RegExp(x, 'i');
  const gl = u => (/ลิตร|^l/.test(u) ? 1 : 3.785);
  const metric = ([pat, how], s) => {
    const m = s.match(re(pat));
    if (!m) return null;
    const frac = t => t.split(/\s+/).reduce((a, x) => a + (x.includes('/') ? x.split('/')[0] / x.split('/')[1] : +x), 0);   // 1 1/2
    if (how === 'frac') return frac(m[1]);
    if (how === 'litre') return frac(m[1]) * gl(m[0].replace(/[\d.\s/]/g, ''));
    const v = m.slice(1).filter(x => x !== undefined).map(Number);
    return how === 'area' ? v[0] * v[1] : how === 'sum' ? v[0] + v[1] : v[0];
  };
  const HUES = /ขาว|white|ดำ|black|เทา|เกรย์|gr[ae]y|เงิน|โครเมี่?ยม|โครม|ส[เแ]ตนเลส|อะ?ลูมิเนียม|นิกเกิล|น้ำตาล|ไม้|โอ๊[คก]|สัก|วอลนัท|มะค่า|บราวน์|ครีม|เบจ|งาช้าง|แดง|ส้ม|เหลือง|เขียว|ฟ้า|ม่วง|ชมพู|ทอง/;
  const other = (s, hue) => {   // the name says a colour, and it is not this one; a name that says none may be any
    const said = [...s.matchAll(/สี\s?(\S+)/g)].map(m => m[1]).filter(x => HUES.test(x) && !/^(?:ทา|รอง|กัน|เคลือบ|พื้น)/.test(x));
    return said.length > 0 && !said.some(x => re(hue).test(x));
  };
  const pick = (rows, q) => {
    const all = rows.map(r => ({ r, s: norm(r[1]), p: r[3] || (r[5] && r[5].single) || 0 })).filter(x => x.p > 0)
      .filter(x => q.m.every(m => re(m).test(x.s)) && !(q.n && re(q.n).test(x.s)) && !/มือสอง/.test(x.s));   // never second-hand goods
    const here = all.filter(x => !x.r[7]), gone = all.filter(x => x.r[7]);
    if (!all.length) return null;
    if (!here.length) return choose(gone, q, 'o')[0];
    const [got, far] = choose(here, q, '');
    if (q.near && gone.length) {
      const [alt, off] = choose(gone, q, 'o');
      if (off < far - q.near[2] * 0.02) got.push(alt);   // nearer to the size asked for, but out of stock
    }
    return got;
  };
  const choose = (c, q, flags) => {   // [pick, how far its size is from the one asked for]
    let far = 0;
    const keep = (test, flag) => { const k2 = c.filter(test); if (k2.length) c = k2; else flags += flag; };
    const hue = () => { if (q.c) keep(x => !other(x.s, q.c[0]), 'c'); };
    const same = q.e ? c.filter(x => re('(?<![a-z\\d])' + [...q.e].join('[-.\\s]*') + '(?!\\d)').test(x.s)) : [];   // the very model the row names: GT-05 is not SGT-05
    if (same.length) c = same;
    if (q.b) keep(x => re(q.b).test(x.s), 'b');
    if (q.s) keep(x => re(q.s[0]).test(x.s), 's');
    if (q.c && q.c[2]) hue();   // a door or a window: its colour before its size
    if (q.near) {
      const want = q.near[2], up = q.near[3] === 'up', got = c.map(x => ({ x, v: metric(q.near, x.s) })).filter(g => g.v !== null);
      if (!got.length) { flags += 'z'; far = want * 9; }
      else {
        const over = got.filter(g => g.v >= want * 0.98), pool = up && over.length ? over : got;
        const best = Math.min(...pool.map(g => Math.abs(g.v - want))), room = Math.max(best, want * (q.near[4] || 0));
        c = pool.filter(g => Math.abs(g.v - want) <= room + want * 0.001).map(g => g.x);
        far = best + (up && !over.length ? want : 0);
        if (best > want * 0.02) flags += 'n' + (up && !over.length ? 't' : '') + (best > want / 3 ? 'w' : '');
      }
    }
    if (q.g) keep(x => re(q.g).test(x.s), 'b');
    if (!(q.c && q.c[2])) hue();
    const one = new Map();   // the same product in several colours counts once
    for (const x of c.sort((a, b) => a.p - b.p || (a.r[0] < b.r[0] ? -1 : 1))) {
      const key = x.s.replace(/\sสี\S*(\s+-\s+\S+)?/g, '') + '|' + x.p;
      if (!one.has(key)) one.set(key, x);
    }
    c = [...one.values()];
    const { r, p } = c[Math.floor((c.length - 1) / 2)];   // the middle by price; of two, the cheaper
    return [[r[0], [...tidy(r[1])].slice(0, 110).join(''), r[2] || 0, p, r[4] || '', r[5] ? `${r[5].qty}@${r[5].price}` : '', c.length, c[0].p, c[c.length - 1].p, flags], far];
  };
  const S = JSON.parse(L.nueaPlan), F = JSON.parse(L.nueaFound || '{}');
  const i = +(L.nueaAt || 0);
  F.seen = F.seen || new Date().toLocaleDateString('sv-SE');   // the day these prices were on the page, as 2026-12-17
  const page = s => (s.v ? location.origin + '/products/view/' + s.v : L.nueaUrl + encodeURIComponent(s.u));
  const open = s => setTimeout(() => { location.href = page(s); }, 300);
  if (i >= S.length) return 'done ' + S.length;
  const { u, r, v } = S[i], want = decodeURIComponent(page(S[i])), at = decodeURIComponent(location.href.split('#')[0]);
  if (at !== want && !at.startsWith(want + '?')) {
    L.nueaOpen = +(L.nueaOpen || 0) + 1;
    if (+L.nueaOpen > 4) return `STOP the store opens ${at.slice(0, 120)} instead of ${want.slice(0, 120)}`;
    open(S[i]);
    return `open ${i + 1}/${S.length} ${u || v}`;
  }
  const next = said => {
    L.nueaPlan = JSON.stringify(S); L.nueaFound = JSON.stringify(F); L.nueaAt = i + 1; L.nueaOpen = 0;
    if (i + 1 < S.length) open(S[i + 1]);
    return `${i + 1}/${S.length} ${said}`;
  };
  const there = () => (v ? /รหัสสินค้า/.test(document.body.innerText) : document.querySelector('main a[href*="/product/"], a[href*="/products/view/"]'));
  for (let n = 0; n < 16 && !there(); n++) await new Promise(z => setTimeout(z, 500));
  await new Promise(z => setTimeout(z, 1500));
  if (v) {
    const text = document.body.innerText.replace(/\s+/g, ' ');
    const field = x => ((text.match(re(x + ': (.{1,60}?) ?(?=(?:ยี่ห้อ|วัสดุ|สี|น้ำหนัก|ขนาด|หน่วยนับ|จำนวน|รหัสสินค้า|หมวดหมู่) ?:|รายละเอียด|$)')) || [])[1] || '').trim().slice(0, 40);
    const size = field('ขนาด'), made = field('วัสดุ');
    for (const id of r) if (F[id]) F[id][1] += tidy((size && ` ขนาด: ${size}`) + (made && ` วัสดุ: ${made}`));
    return next(`product ${v}: ${size || 'no size'}`);
  }
  window.NUEA_RAW = true;
  const rows = eval(L.nueaExt);
  if (!Array.isArray(rows)) return 'STOP ' + rows;   // the site changed: tell the user, guess nothing
  // an empty page is "the store has none" only when the store says so: a slow, blocked or changed page says nothing
  if (!rows.length && !/ไม่ตรงกับสิ่งใด/.test(document.body.innerText)) return `STOP no products on the page for ${u}: call once more, then look at the page`;
  const said = r.map(([id, q]) => {
    const got = pick(rows, q);
    if (!got && q.t && q.t.length) {   // nothing under this term: the rule's next term goes to the end of the plan
      S.push({ u: q.t[0], r: [[id, { ...q, t: q.t.slice(1) }]] });
      return id + ' →' + q.t[0];
    }
    F[id] = got;
    return id + ' ' + (got ? got[0] + ' ' + got[3] + (got[9] ? ' ' + got[9] : '') : 'none');
  });
  if (/homesukkapan/.test(L.nueaUrl)) {
    const own = new Map();
    for (const [id] of r) if (F[id]) own.set(F[id][0], [...(own.get(F[id][0]) || []), id]);
    own.forEach((ids, code) => S.push({ v: code, r: ids }));
  }
  return next(`${u} (${rows.length}): ` + said.join(' · '));
})
