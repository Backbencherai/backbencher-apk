// Full wraparound paperback cover for KDP (8.5x11 trim, white paper, B&W interior).
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const L = require('./lib.js');
const X = require('./extras.js');
const B = require('./brand.js');
const { scenes } = require('./pages.js');
const { svgPage, FONTS } = require('./build.js');

const PAGES = 108; // must match the interior PDF
const SPINE = PAGES * 0.002252; // inches, white paper
const BLEED = 0.125, TW = 8.5, TH = 11;
const WIN = BLEED * 2 + TW * 2 + SPINE, HIN = TH + BLEED * 2;
const U = 100; // units per inch
const W = WIN * U, H = HIN * U;
const backX = 0, spineX = (BLEED + TW) * U, frontX = spineX + SPINE * U;
const INK = '#3B2667';
const RAINBOW = ['#FF6F91', '#FF9F45', '#FFD93D', '#6BCB77', '#4D96FF', '#9B72F2'];

const uniColors = {
  body: '#FFFFFF', mane: ['#FF7AA2', '#FFB347', '#FFE066', '#7ED957', '#5CC8FF', '#A78BFA'], tail: ['#A78BFA', '#5CC8FF', '#7ED957', '#FFE066', '#FFB347', '#FF7AA2'],
  horn: '#FFD23F', hoof: '#C4A1FF', snout: '#FFE4EC', ear: '#FFC7D6', cheek: '#FF9DB5', mark: '#FFD23F', extra: '#FF9DB5', wing: '#E9DDFF',
};

const inkG = (inner, sw = 6) => `<g stroke="${INK}" stroke-width="${sw}" stroke-linejoin="round" stroke-linecap="round" fill="#fff">${inner}</g>`;

function sky(x0, w) {
  let s = `<rect x="${x0}" y="0" width="${w}" height="${H}" fill="url(#sky)"/>`;
  // soft dots / sparkles
  const pts = [[0.1, 0.08, 14], [0.85, 0.06, 18], [0.92, 0.3, 12], [0.06, 0.4, 12], [0.5, 0.04, 10],];
  s += inkG(pts.map(([a, b, r]) => L.sparkle(x0 + a * w, b * H, r * 1.6, '#FFF6B0')).join(''), 4);
  return s;
}

function titleText(cx, y, size, str) {
  return `<text x="${cx}" y="${y}" font-family="Lucky" font-size="${size}" text-anchor="middle" fill="#fff" stroke="#fff" stroke-width="${size * 0.28}" stroke-linejoin="round" letter-spacing="1">${str}</text>` +
    `<text x="${cx}" y="${y}" font-family="Lucky" font-size="${size}" text-anchor="middle" fill="url(#titleFill)" stroke="${INK}" stroke-width="${size * 0.09}" stroke-linejoin="round" paint-order="stroke" letter-spacing="1">${str}</text>`;
}

function front() {
  const x0 = frontX, cx = frontX + 12.5 + 425; // centre of trimmed front
  let s = sky(x0, W - x0);
  s += inkG(L.rainbow(cx, 900, 400, 6, 34, RAINBOW), 6);
  s += inkG(L.cloud(cx - 330, 880, 1.5) + L.cloud(cx + 330, 880, 1.5), 6);
  s += titleText(cx, 200, 138, 'MAGICAL');
  s += titleText(cx, 340, 128, 'UNICORNS');
  // ribbon banner
  s += inkG(
    L.path(`M${cx - 330},${395} L${cx + 330},${395} L${cx + 310},${440} L${cx + 330},${485} L${cx - 330},${485} L${cx - 310},${440}Z`, '#FF6F91'),
    6,
  );
  s += `<text x="${cx}" y="458" font-family="Lucky" font-size="54" text-anchor="middle" fill="#fff" letter-spacing="4">COLORING BOOK</text>`;
  // unicorn
  s += inkG(L.place(() => L.unicorn({ colors: uniColors, eye: 'open', flowerCrown: false, flowerCrown: true, mark: 'star' }), cx + 10, 720, 1.05, false, 220, 180), 7);
  s += inkG(L.cloud(cx, 1035, 2.4), 6);
  // age badge
  s += inkG(L.circle(cx - 300, 600, 96, '#FFD93D') + L.circle(cx - 300, 600, 80, 'none', `stroke-dasharray="6 10" stroke-width="4"`), 6);
  s += `<text x="${cx - 300}" y="588" font-family="Fredoka" font-weight="700" font-size="28" text-anchor="middle" fill="${INK}">FOR KIDS</text>`;
  s += `<text x="${cx - 300}" y="635" font-family="Lucky" font-size="34" text-anchor="middle" fill="${INK}">AGES 4-8</text>`;
  // count badge
  s += inkG(L.path(L.starPts(cx + 290, 590, 108, 86, 12), '#9B72F2'), 6);
  s += `<text x="${cx + 290}" y="592" font-family="Lucky" font-size="64" text-anchor="middle" fill="#fff">50</text>`;
  s += `<text x="${cx + 290}" y="625" font-family="Fredoka" font-weight="700" font-size="21" text-anchor="middle" fill="#fff">CUTE PAGES</text>`;
  s += B.logoColor(cx + 15, 1050, 1.15);
  return s;
}

function back() {
  const x0 = backX, cx = 12.5 + 425; // centre of trimmed back
  let s = sky(x0, spineX);
  s += `<text x="${cx}" y="140" font-family="Lucky" font-size="58" text-anchor="middle" fill="${INK}">A WORLD OF MAGIC</text>`;
  s += `<text x="${cx}" y="205" font-family="Lucky" font-size="58" text-anchor="middle" fill="${INK}">TO COLOR!</text>`;
  // thumbnails of 4 inside pages
  const picks = [0, 6, 12, 31];
  const tw = 170, th = 220;
  picks.forEach((idx, i) => {
    const x = cx - 2 * tw - 45 + i * (tw + 30) + 7.5, y = 265 + (i % 2 ? 18 : 0);
    const rot = [-4, 3, -3, 4][i];
    const inner = svgPage(scenes[idx].draw(), '').replace('width="8.5in" height="11in"', `x="${x}" y="${y}" width="${tw}" height="${th}"`);
    s += `<g transform="rotate(${rot} ${x + tw / 2} ${y + th / 2})"><rect x="${x - 6}" y="${y - 6}" width="${tw + 12}" height="${th + 12}" rx="8" fill="#fff" stroke="${INK}" stroke-width="4"/>${inner}</g>`;
  });
  const bullets = [
    '50 adorable, one-of-a-kind unicorn scenes',
    'Bold, thick lines - perfect for little hands',
    'Single-sided pages so markers never bleed through',
    'Rainbows, castles, sweets, stars and more',
    'Large 8.5 x 11 inch pages',
    'A wonderful gift for birthdays and holidays',
  ];
  s += `<text x="${cx}" y="575" font-family="Fredoka" font-weight="500" font-size="27" text-anchor="middle" fill="${INK}">Little ones will love bringing these magical unicorns to life</text>`;
  s += `<text x="${cx}" y="610" font-family="Fredoka" font-weight="500" font-size="27" text-anchor="middle" fill="${INK}">while building creativity, focus and fine motor skills.</text>`;
  bullets.forEach((b, i) => {
    const y = 670 + i * 46;
    s += inkG(L.heart(115, y - 9, 13, RAINBOW[i]), 4);
    s += `<text x="145" y="${y}" font-family="Fredoka" font-weight="600" font-size="27" fill="${INK}">${b}</text>`;
  });
  s += B.logoColor(cx - 200, 1040, 0.95);
  // barcode area (KDP prints the barcode here: 2 x 1.2 in, 0.25 in from trim)
  s += `<rect x="${12.5 + 850 - 25 - 200}" y="${12.5 + 1100 - 25 - 120}" width="200" height="120" fill="#fff"/>`;
  return s;
}

function spine() {
  return `<rect x="${spineX}" y="0" width="${SPINE * U}" height="${H}" fill="#9B72F2"/>`;
}

function coverSVG(guides = false) {
  const defs = `<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#CDB8FF"/><stop offset="0.55" stop-color="#FFC6DE"/><stop offset="1" stop-color="#FFE3C2"/></linearGradient>
<linearGradient id="titleFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FF7AB8"/><stop offset="1" stop-color="#9B72F2"/></linearGradient></defs>`;
  let g = '';
  if (guides) {
    g = `<g fill="none" stroke="#00AEEF" stroke-width="2" stroke-dasharray="8 6">
<rect x="12.5" y="12.5" width="${W - 25}" height="${H - 25}"/><line x1="${spineX}" y1="0" x2="${spineX}" y2="${H}"/><line x1="${frontX}" y1="0" x2="${frontX}" y2="${H}"/></g>`;
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${WIN}in" height="${HIN}in">${defs}${back()}${spine()}${front()}${g}</svg>`;
}

async function main() {
  const OUT = path.resolve(__dirname, '..', 'output');
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const wrap = (svg, w, h) => `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${FONTS}@page{size:${w} ${h};margin:0}html,body{margin:0}svg{display:block}</style></head><body>${svg}</body></html>`;
  const tmp = path.join(OUT, 'tmp-cover.html');
  fs.writeFileSync(tmp, wrap(coverSVG(), `${WIN}in`, `${HIN}in`));
  await page.goto('file://' + tmp);
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({ path: path.join(OUT, 'Magical-Unicorns-Cover.pdf'), width: `${WIN}in`, height: `${HIN}in`, printBackground: true });
  require('child_process').execFileSync('python3', [path.join(__dirname, 'fix_cover_size.py'), path.join(OUT, 'Magical-Unicorns-Cover.pdf'), WIN.toFixed(4), String(HIN)]);
  // previews
  const px = 1600;
  await page.setViewportSize({ width: px, height: Math.round((px * H) / W) });
  fs.writeFileSync(tmp, wrap(coverSVG(true).replace(`width="${WIN}in" height="${HIN}in"`, 'width="100%"'), '1in', '1in'));
  await page.goto('file://' + tmp);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(OUT, 'cover-full-preview.png'), fullPage: true });
  // front only, for listings / ads / social posts
  const fw = 1650, fh = Math.round(fw * 11.25 / 8.625);
  const frontOnly = coverSVG().replace(`viewBox="0 0 ${W} ${H}" width="${WIN}in" height="${HIN}in"`, `viewBox="${frontX} 0 ${W - frontX} ${H}" width="${fw}" height="${fh}"`);
  await page.setViewportSize({ width: fw, height: fh });
  fs.writeFileSync(tmp, wrap(frontOnly, '1in', '1in'));
  await page.goto('file://' + tmp);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(OUT, 'front-cover.png') });
  fs.unlinkSync(tmp);
  await browser.close();
  console.log(`cover ${WIN.toFixed(4)} x ${HIN} in, spine ${SPINE.toFixed(4)} in`);
}
main();
