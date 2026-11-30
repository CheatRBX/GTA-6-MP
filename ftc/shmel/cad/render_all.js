// Рендер кадров инструкции: node render_all.js <outDir> [фильтр]
// Нужен Playwright (Chromium). Файлы страницы отдаются из папки cad/ через перехват запросов.
const {chromium} = require('playwright');
const fs = require('fs');
const path = require('path');
const ROOT = __dirname;
const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.glb': 'model/gltf-binary', '.json': 'application/json'};
(async () => {
  const outDir = process.argv[2] || path.join(ROOT, '..', 'manual', 'img');
  const filter = process.argv[3] ? new RegExp(process.argv[3]) : null;
  fs.mkdirSync(outDir, {recursive: true});
  const jobs = JSON.parse(fs.readFileSync(path.join(ROOT, 'out', 'render_jobs.json'), 'utf8'))
    .filter(j => !filter || filter.test(j.out));
  const browser = await chromium.launch();
  const page = await browser.newPage({viewport: {width: 1400, height: 1000}});
  page.on('pageerror', e => console.log('pageerror', String(e)));
  await page.route('http://local.test/**', route => {
    const u = new URL(route.request().url());
    const f = path.join(ROOT, decodeURIComponent(u.pathname));
    if (!fs.existsSync(f)) return route.fulfill({status: 404, body: ''});
    route.fulfill({status: 200, body: fs.readFileSync(f), headers: {'content-type': MIME[path.extname(f)] || 'application/octet-stream'}});
  });
  for (const j of jobs) {
    const w = +(/w=(\d+)/.exec(j.q) || [0, 1400])[1], h = +(/h=(\d+)/.exec(j.q) || [0, 1000])[1];
    for (let attempt = 1; attempt <= 2; attempt++) {
      try {
        await page.setViewportSize({width: w, height: h});
        await page.goto('http://local.test/render2.html?' + j.q, {waitUntil: 'load'});
        await page.waitForFunction('window.__done===true', null, {timeout: 300000});
        const isJ = j.out.endsWith('.jpg');
        await page.screenshot({path: path.join(outDir, j.out), type: isJ ? 'jpeg' : 'png', quality: isJ ? 88 : undefined,
                               omitBackground: !isJ});
        console.log('ok', j.out);
        break;
      } catch (e) {
        console.log('retry', j.out, String(e).slice(0, 200));
      }
    }
  }
  await browser.close();
})();
