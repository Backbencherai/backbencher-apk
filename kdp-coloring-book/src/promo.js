// Social / ads promo image (1080x1080) and a free printable sample page.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { scenes } = require('./pages.js');
const { svgPage, FONTS, html } = require('./build.js');
const B = require('./brand.js');
const OUT = path.resolve(__dirname, '..', 'output');

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1080 } });
  const cover = 'data:image/png;base64,' + fs.readFileSync(path.join(OUT, 'front-cover.png')).toString('base64');
  const sample = (i) => svgPage(scenes[i].draw(), scenes[i].title).replace('width="8.5in" height="11in"', 'width="100%" height="100%"');
  const promo = `<!DOCTYPE html><html><head><style>${FONTS}
body{margin:0;width:1080px;height:1080px;background:linear-gradient(#CDB8FF,#FFC6DE 60%,#FFE3C2);font-family:Fredoka;position:relative;overflow:hidden}
.c{position:absolute;left:70px;top:190px;width:520px;transform:rotate(-5deg);box-shadow:0 20px 50px rgba(59,38,103,.35);border-radius:6px}
.p{position:absolute;width:300px;height:388px;background:#fff;box-shadow:0 14px 34px rgba(59,38,103,.3);border-radius:6px;overflow:hidden}
h1{font-family:Lucky;color:#3B2667;font-size:66px;text-align:center;margin:44px 0 0;letter-spacing:1px}
.b{position:absolute;bottom:44px;left:0;right:0;text-align:center;font-weight:700;font-size:34px;color:#3B2667}
</style></head><body><h1>NEW! 50 MAGICAL PAGES</h1><img class="c" src="${cover}">
<div class="p" style="left:650px;top:190px;transform:rotate(5deg)">${sample(0)}</div>
<div class="p" style="left:700px;top:560px;transform:rotate(-3deg)">${sample(31)}</div>
<div class="b">Now on Amazon &middot; CrayonCub Press</div></body></html>`;
  const tp = path.join(OUT, 'tmp-promo.html');
  fs.writeFileSync(tp, promo);
  await page.goto('file://' + tp);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(OUT, 'promo-instagram-1080.png') });
  fs.unlinkSync(tp);
  // free printable (lead magnet): one page + a small brand line
  const free = svgPage(scenes[0].draw() + B.logoMono(425, 1040, 0.7), '');
  const tmp = path.join(OUT, 'tmp-free.html');
  fs.writeFileSync(tmp, html([free]));
  await page.goto('file://' + tmp);
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({ path: path.join(OUT, 'FREE-Printable-Sample-Page.pdf'), width: '8.5in', height: '11in', printBackground: true });
  fs.unlinkSync(tmp);
  await browser.close();
  console.log('promo done');
})();
