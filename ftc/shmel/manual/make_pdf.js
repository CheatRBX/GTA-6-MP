// print.html -> ../SHMEL_Instruction_RU.pdf   (node make_pdf.js [--check])
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');
const MIME = { '.html': 'text/html', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml', '.css': 'text/css' };

(async () => {
  const src = 'http://local.test/print.html';
  const out = path.join(__dirname, '..', 'SHMEL_Instruction_RU.pdf');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 711, height: 1000 } });  // 188 мм — ширина поля A4
  await page.route('http://local.test/**', route => {
    const f = path.join(__dirname, decodeURIComponent(new URL(route.request().url()).pathname));
    if (!fs.existsSync(f)) return route.fulfill({ status: 404, body: '' });
    route.fulfill({ status: 200, body: fs.readFileSync(f), headers: { 'content-type': MIME[path.extname(f)] || 'application/octet-stream' } });
  });
  page.on('requestfailed', r => console.log('failed', r.url().slice(0, 90)));
  await page.goto(src, { waitUntil: 'load', timeout: 120000 });
  console.log('loaded');
  await page.emulateMedia({ media: 'print' });
  await page.evaluate(async () => {
    await Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 15000))]);
    for (const i of document.images) i.loading = 'eager';
    await Promise.race([Promise.all([...document.images].map(i => i.complete ? 0 : new Promise(r => { i.onload = i.onerror = r; }))),
                        new Promise(r => setTimeout(r, 30000))]);
  });
  // проверка: каждая .page помещается на один лист (297 − 11 − 14 мм)
  const maxPx = (297 - 11 - 14) * 96 / 25.4;
  const over = await page.evaluate(maxPx => [...document.querySelectorAll('.page')].map((p, i) => {
    const h = p.scrollHeight; const t = (p.querySelector('h2') || {}).textContent || '';
    return { i, h: Math.round(h), t: t.slice(0, 40), over: h > maxPx && !p.classList.contains('flow') };
  }), maxPx);
  const bad = over.filter(o => o.over);
  console.log('pages:', over.length, 'overflow:', bad.length);
  for (const b of bad) console.log('  overflow', b.i, b.h, '>', Math.round(maxPx), b.t);
  const fonts = await page.evaluate(() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family));
  console.log('fonts loaded:', [...new Set(fonts)].join(', ') || 'none');
  if (!process.argv.includes('--check')) {
    await page.pdf({
      path: out, format: 'A4', printBackground: true, preferCSSPageSize: false,
      margin: { top: '11mm', bottom: '14mm', left: '11mm', right: '11mm' },
      displayHeaderFooter: true, headerTemplate: '<div></div>',
      footerTemplate: '<div style="font:7pt Arial,sans-serif;color:#8a939e;width:100%;padding:0 11mm;display:flex;justify-content:space-between">' +
        '<span>ШМЕЛЬ · FTC BIOBUZZ 2026–27 · инструкция по сборке</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>',
    });
    console.log('pdf ->', out);
    // шаблоны сверловки 1:1 — A4 альбомная, без полей и без масштабирования
    const tpl = path.join(__dirname, '..', 'SHMEL_Drill_Templates_A4.pdf');
    await page.emulateMedia({ media: 'screen' });
    await page.goto('http://local.test/drill_print.html', { waitUntil: 'load', timeout: 120000 });
    await page.pdf({ path: tpl, width: '297mm', height: '210mm', printBackground: true, preferCSSPageSize: true,
                     margin: { top: '0', bottom: '0', left: '0', right: '0' }, scale: 1 });
    console.log('pdf ->', tpl);
  }
  await browser.close();
})();
