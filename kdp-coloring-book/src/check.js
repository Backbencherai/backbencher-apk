// Overlap checker: for every scene, finds props hidden behind a unicorn, unicorns
// overlapping each other, and art outside the safe print margins.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { scenes } = require('./pages.js');
const { svgPage, FONTS } = require('./build.js');
const DIR = process.argv[2] || '/tmp/ovl';
const only = process.argv[3] ? process.argv[3].split(',').map(Number) : null;
(async () => {
  fs.mkdirSync(DIR, { recursive: true });
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 850, height: 1100 } });
  const tmp = path.join(DIR, 'c.html');
  for (let i = 0; i < scenes.length; i++) {
    if (only && !only.includes(i)) continue;
    const svg = svgPage(scenes[i].draw(), '').replace('width="8.5in" height="11in"', 'width="850" height="1100"');
    fs.writeFileSync(tmp, `<html><head><style>${FONTS}body{margin:0}</style><style id="m"></style></head><body>${svg}</body></html>`);
    await p.goto('file://' + tmp);
    await p.evaluate(() => document.fonts.ready);
    const n = await p.evaluate(() => document.querySelectorAll('.hero').length);
    const shot = async (css, name) => {
      await p.evaluate((c) => (document.getElementById('m').textContent = c), css);
      await p.screenshot({ path: path.join(DIR, `${i}-${name}.png`) });
    };
    const solid = 'svg g [fill="#fff"]{fill:#000!important}';
    // all art (for margin check)
    await shot('', 'all');
    // props only (no heroes, no backdrops), as solid silhouettes
    await shot(`.hero,.bd{display:none} ${solid}`, 'props');
    for (let h = 0; h < n; h++) {
      await p.evaluate((h) => document.querySelectorAll('.hero').forEach((e, k) => e.setAttribute('data-k', k)), h);
      await shot(`svg>g>*:not([data-k="${h}"]){display:none} ${solid} [data-k="${h}"] *{fill:#000!important}`, 'hero' + h);
    }
    fs.writeFileSync(path.join(DIR, `${i}.n`), String(n));
  }
  await b.close();
})();
