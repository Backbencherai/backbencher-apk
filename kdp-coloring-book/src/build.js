// Builds the KDP interior PDF (8.5 x 11 in, no bleed) and preview images.
// Usage: node build.js [interior|sheet|page N]
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const B = require('./brand.js');
const { scenes } = require('./pages.js');
const L = require('./lib.js');
const X = require('./extras.js');

const ROOT = path.resolve(__dirname, '..');
const OUT = path.join(ROOT, 'output');
const FONTS = `
@font-face{font-family:Lucky;src:url('file://${ROOT}/fonts/LuckiestGuy.ttf')}
@font-face{font-family:Fredoka;src:url('file://${ROOT}/fonts/Fredoka.ttf');font-weight:300 700}`;

const svgPage = (inner, caption = '') =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 850 1100" width="8.5in" height="11in">` +
  `<rect width="850" height="1100" fill="#fff"/>` +
  `<g stroke="#111" stroke-width="7" stroke-linejoin="round" stroke-linecap="round" fill="#fff">${inner}</g>` +
  (caption ? `<text x="425" y="1062" font-family="Fredoka" font-weight="600" font-size="24" text-anchor="middle" fill="#333">${caption}</text>` : '') +
  `</svg>`;

const blank = () => svgPage('');
const T = (x, y, size, str, weight = 500, fam = 'Fredoka', fill = '#111', anchor = 'middle') =>
  `<text x="${x}" y="${y}" font-family="${fam}" font-weight="${weight}" font-size="${size}" text-anchor="${anchor}" fill="${fill}" stroke="none">${str}</text>`;

function titlePage() {
  let s = L.rainbow(425, 640, 220, 5, 24) + L.cloud(205, 635, 0.75) + L.cloud(645, 635, 0.75);
  s += X.bigText('MAGICAL', 425, 200, 110) + X.bigText('UNICORNS', 425, 320, 110);
  s += T(425, 395, 44, 'Coloring Book for Kids Ages 4-8', 600);
  s += L.place(() => L.unicorn({ eye: 'open' }), 425, 790, 0.5, false, 220, 180);
  s += B.logoMono(440, 960, 1.25);
  return svgPage(s);
}

function copyrightPage() {
  const lines = [
    `${B.TITLE}`,
    `${B.SUBTITLE}`,
    '',
    `Copyright © ${B.YEAR} ${B.BRAND}. All rights reserved.`,
    '',
    'No part of this book may be reproduced, copied or sold in any form',
    'without written permission from the publisher, except for personal,',
    'non-commercial use by the purchaser (colouring the pages!).',
    '',
    'Illustrations created for this book.',
    '',
    `Published by ${B.BRAND}`,
  ];
  let s = lines.map((l, i) => T(425, 640 + i * 30, 19, l, i < 2 ? 600 : 400)).join('');
  s += L.place(() => L.star(0, 0, 40), 425, 540, 1);
  return svgPage(s);
}

function belongsPage() {
  let s = L.scallopFrame();
  s += X.bigText('THIS BOOK', 425, 200, 90) + X.bigText('BELONGS TO', 425, 300, 90);
  s += L.rect(140, 360, 570, 120, 30);
  s += L.place(() => X.portrait({ eye: 'open', crown: true }), 425, 700, 1.1, false, 165, 110);
  s += L.heart(150, 930, 30) + L.heart(700, 930, 30) + L.sparkle(425, 980, 22);
  return svgPage(s);
}

function testColorsPage() {
  let s = X.bigText('TEST YOUR COLORS', 425, 150, 70);
  s += T(425, 205, 24, 'Try your crayons, pencils and markers here first!', 500);
  const shapes = [];
  for (let r = 0; r < 4; r++)
    for (let c = 0; c < 4; c++) {
      const x = 170 + c * 170, y = 330 + r * 170, k = (r * 4 + c) % 4;
      shapes.push(k === 0 ? L.heart(x, y, 52) : k === 1 ? L.star(x, y, 66) : k === 2 ? L.circle(x, y, 58) : L.cloud(x, y + 10, 0.55));
    }
  s += shapes.join('');
  s += T(425, 1000, 20, 'Tip: place a sheet of card behind the page when using markers.', 400, 'Fredoka', '#333');
  return svgPage(s);
}

function thanksPage() {
  let s = L.scallopFrame();
  s += X.bigText('GREAT JOB!', 425, 200, 110);
  s += T(425, 290, 34, 'You finished the whole book!', 600);
  s += L.place(() => L.unicorn({ eye: 'open', crown: true, tailBow: true }), 425, 560, 0.9, true, 220, 180);
  s += T(425, 830, 26, 'Did you enjoy colouring these magical unicorns?', 500);
  s += T(425, 870, 26, 'Ask a grown-up to share a review on Amazon -', 500);
  s += T(425, 910, 26, 'it helps other kids find this book!', 500);
  s += B.logoMono(425, 975, 0.7);
  return svgPage(s);
}

function interiorPages() {
  const pages = [titlePage(), copyrightPage(), belongsPage(), blank(), testColorsPage(), blank()];
  scenes.forEach((sc) => {
    pages.push(svgPage(sc.draw(), sc.title));
    pages.push(blank()); // single-sided: stops markers bleeding through
  });
  pages.push(thanksPage(), blank());
  return pages;
}

const html = (pages, w = '8.5in', h = '11in') =>
  `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${FONTS}
@page{size:${w} ${h};margin:0}html,body{margin:0;padding:0}
.p{width:${w};height:${h};page-break-after:always;overflow:hidden}.p:last-child{page-break-after:auto}
svg{display:block}</style></head><body>${pages.map((p) => `<div class="p">${p}</div>`).join('')}</body></html>`;

async function main() {
  const mode = process.argv[2] || 'interior';
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage();
  if (mode === 'interior') {
    const pages = interiorPages();
    if (pages.length % 2) throw new Error('odd page count');
    const file = path.join(OUT, 'tmp-interior.html');
    fs.writeFileSync(file, html(pages));
    await page.goto('file://' + file);
    await page.evaluate(() => document.fonts.ready);
    await page.pdf({ path: path.join(OUT, 'Magical-Unicorns-Interior.pdf'), width: '8.5in', height: '11in', printBackground: true });
    fs.unlinkSync(file);
    console.log('interior pages:', pages.length);
  } else if (mode === 'sheet' || mode === 'page') {
    // contact sheet of all scenes (or one page) for checking
    const all = [titlePage(), belongsPage(), testColorsPage(), ...scenes.map((s) => svgPage(s.draw(), s.title)), thanksPage()];
    const list = mode === 'page' ? [all[+process.argv[3]]] : all;
    const cols = mode === 'page' ? 1 : 6;
    const w = mode === 'page' ? 850 : 300;
    const body = list.map((p) => `<div style="width:${w}px;height:${(w * 11) / 8.5}px;border:1px solid #ccc;display:inline-block;margin:4px">${p.replace('width="8.5in" height="11in"', 'width="100%" height="100%"')}</div>`).join('');
    const file = path.join(OUT, 'tmp-sheet.html');
    fs.writeFileSync(file, `<!DOCTYPE html><html><head><style>${FONTS}body{margin:0;width:${cols * (w + 10)}px}</style></head><body>${body}</body></html>`);
    await page.setViewportSize({ width: cols * (w + 10), height: 800 });
    await page.goto('file://' + file);
    await page.evaluate(() => document.fonts.ready);
    const outPng = process.argv[4] || path.join(OUT, mode === 'page' ? 'page.png' : 'contact-sheet.png');
    await page.screenshot({ path: outPng, fullPage: true });
    fs.unlinkSync(file);
    console.log('wrote', outPng, list.length);
  }
  await browser.close();
}

if (require.main === module) main();
module.exports = { svgPage, interiorPages, FONTS, html };
