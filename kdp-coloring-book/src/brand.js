// Brand identity: CrayonCub Press
const L = require('./lib.js');

const BRAND = 'CrayonCub Press';
const TITLE = 'Magical Unicorns Coloring Book for Kids Ages 4-8';
const SUBTITLE = '50 Cute & Easy Unicorn Designs with Rainbows, Castles, Sweets and More';
const YEAR = 2026;

// Bear-cub head holding a crayon. Drawn around (0,0), about 110 wide.
function cub(colors = {}) {
  const C = Object.assign({ fur: '#fff', ear: '#fff', muzzle: '#fff', crayon: '#fff', tip: '#fff', cheek: '#fff' }, colors);
  let s = '';
  s += L.circle(-38, -38, 20, C.fur) + L.circle(38, -38, 20, C.fur);
  s += L.circle(-38, -38, 10, C.ear) + L.circle(38, -38, 10, C.ear);
  s += L.circle(0, 0, 50, C.fur);
  s += L.ellipse(0, 18, 24, 18, C.muzzle);
  s += L.ellipse(0, 10, 8, 6, '#111', 0, 'stroke="none"');
  s += L.line('M-9,24 Q0,32 9,24', 0.55);
  s += L.ellipse(-18, -8, 5, 7, '#111', 0, 'stroke="none"') + L.ellipse(18, -8, 5, 7, '#111', 0, 'stroke="none"');
  s += L.circle(-32, 12, 7, C.cheek, 'stroke="none"') + L.circle(32, 12, 7, C.cheek, 'stroke="none"');
  // crayon held across the corner
  s += `<g transform="rotate(-40 48 34)">` + L.rect(28, 24, 60, 20, 4, C.crayon) + L.path('M88,24 L104,34 L88,44Z', C.tip) + L.line('M40,24 L40,44 M74,24 L74,44', 0.5) + `</g>`;
  s += L.circle(44, 40, 12, C.fur);
  return s;
}

// Black-and-white logo lockup for interior pages, centred at (x,y).
function logoMono(x, y, s = 1) {
  const icon = L.place(() => cub(), x - 120 * s, y - 10 * s, 0.55 * s);
  const text = `<text x="${x - 68 * s}" y="${y + 6 * s}" font-family="Lucky" font-size="${34 * s}" fill="#111" stroke="none">CrayonCub</text>` +
    `<text x="${x - 67 * s}" y="${y + 34 * s}" font-family="Fredoka" font-weight="600" font-size="${18 * s}" letter-spacing="${6 * s}" fill="#444" stroke="none">PRESS</text>`;
  return icon + text;
}

// Full-colour logo for covers / social.
const BRAND_COLORS = { fur: '#C8875A', ear: '#F4B6C2', muzzle: '#F6E3CF', crayon: '#7C5CFF', tip: '#FFD23F', cheek: '#FF9DB5' };
function logoColor(x, y, s = 1, textFill = '#2B1E5C') {
  const icon = `<g stroke="#2B1E5C" stroke-width="${5}" stroke-linejoin="round" stroke-linecap="round">` + L.place(() => cub(BRAND_COLORS), x - 120 * s, y - 10 * s, 0.6 * s) + `</g>`;
  const text = `<text x="${x - 64 * s}" y="${y + 6 * s}" font-family="Lucky" font-size="${36 * s}" fill="${textFill}">CrayonCub</text>` +
    `<text x="${x - 63 * s}" y="${y + 34 * s}" font-family="Fredoka" font-weight="600" font-size="${18 * s}" letter-spacing="${6 * s}" fill="${textFill}">PRESS</text>`;
  return icon + text;
}

module.exports = { BRAND, TITLE, SUBTITLE, YEAR, cub, logoMono, logoColor, BRAND_COLORS };
