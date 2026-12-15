// Extra motifs and helpers built on lib.js
const L = require('./lib.js');
const { f, circle, ellipse, rect, path, line, g, union, place, star, heart, unicorn } = L;

// Unicorn with feet on ground line gy, centred on cx.
// Small unicorns can't hold fine detail: swap the flower crown for a bow.
const tidy = (o, s) => (s < 1.3 && o.flowerCrown ? Object.assign({}, o, { flowerCrown: false, headBow: true }) : o);
const hero = (svg) => `<g class="hero">${svg}</g>`;
const UG = (o, cx, gy, s = 1, flip = false) => hero(place(() => unicorn(tidy(o, s)), cx, gy - 206 * s, s, flip, 220, 190));
// Unicorn centred on (cx, cy)
const UC = (o, cx, cy, s = 1, flip = false) => hero(place(() => unicorn(tidy(o, s)), cx, cy, s, flip, 220, 180));
// Backdrop (ground, hills, sea, frames): heroes may stand in front of these.
const bd = (svg) => `<g class="bd">${svg}</g>`;

// Head-and-shoulders portrait with a ruffled collar hiding the cut.
function portrait(o = {}) {
  const id = 'c' + Math.random().toString(36).slice(2, 9);
  let out = `<defs><clipPath id="${id}"><rect x="-100" y="-200" width="500" height="440"/></clipPath></defs>`;
  out += `<g clip-path="url(#${id})">${unicorn(Object.assign({ mark: false, portrait: true }, o))}</g>`;
  // collar
  let d = 'M92,200 C140,228 210,236 262,214';
  d += ' L270,246';
  const pts = [];
  for (let i = 0; i <= 8; i++) {
    const t = i / 8;
    pts.push([270 - t * 182, 246 + Math.sin(t * Math.PI) * 26]);
  }
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1];
    const [x1, y1] = pts[i];
    d += ` Q${f((x0 + x1) / 2)},${f((y0 + y1) / 2 + 16)} ${f(x1)},${f(y1)}`;
  }
  d += ' Z';
  out += path(d);
  out += heart(176, 262, 14);
  return out;
}
const PC = (o, cx, cy, s = 1, flip = false) => hero(place(() => portrait(o), cx, cy, s, flip, 165, 110));

function musicNote(x, y, s = 1, dbl = false) {
  const S = (v) => v * s;
  let out = ellipse(x, y, S(16), S(12), '#fff', -20);
  out += line(`M${x + S(14)},${y - S(4)} L${x + S(14)},${y - S(70)}`, 0.9);
  if (dbl) {
    out += ellipse(x + S(50), y - S(10), S(16), S(12), '#fff', -20);
    out += line(`M${x + S(64)},${y - S(14)} L${x + S(64)},${y - S(80)}`, 0.9);
    out += path(`M${x + S(14)},${y - S(70)} L${x + S(64)},${y - S(80)} L${x + S(64)},${y - S(66)} L${x + S(14)},${y - S(56)}Z`);
  } else {
    out += path(`M${x + S(14)},${y - S(70)} C${x + S(30)},${y - S(60)} ${x + S(40)},${y - S(50)} ${x + S(32)},${y - S(32)} C${x + S(32)},${y - S(46)} ${x + S(26)},${y - S(52)} ${x + S(14)},${y - S(54)}Z`);
  }
  return out;
}

function snowflake(x, y, r) {
  let d = '';
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI) / 3;
    const ex = x + Math.cos(a) * r, ey = y + Math.sin(a) * r;
    d += `M${f(x)},${f(y)} L${f(ex)},${f(ey)} `;
    const mx = x + Math.cos(a) * r * 0.6, my = y + Math.sin(a) * r * 0.6;
    for (const s of [-1, 1]) {
      const b = a + s * 0.7;
      d += `M${f(mx)},${f(my)} L${f(mx + Math.cos(b) * r * 0.32)},${f(my + Math.sin(b) * r * 0.32)} `;
    }
  }
  return line(d, 0.7) + circle(x, y, r * 0.16);
}

function snowman(x, y, s = 1) {
  const S = (v) => v * s;
  let out = line(`M${x - S(40)},${y - S(120)} L${x - S(95)},${y - S(160)} M${x + S(40)},${y - S(120)} L${x + S(95)},${y - S(165)}`, 0.8);
  out += circle(x, y - S(55), S(60)) + circle(x, y - S(150), S(45)) + circle(x, y - S(225), S(35));
  out += rect(x - S(35), y - S(270), S(70), S(12), S(4)) + rect(x - S(24), y - S(320), S(48), S(52), S(4));
  out += L.dot(x - S(12), y - S(232), S(4.5)) + L.dot(x + S(12), y - S(232), S(4.5));
  out += path(`M${x},${y - S(222)} L${x + S(30)},${y - S(214)} L${x},${y - S(212)}Z`);
  out += line(`M${x - S(14)},${y - S(203)} q${S(14)},${S(10)} ${S(28)},0`, 0.6);
  out += circle(x, y - S(160), S(6)) + circle(x, y - S(135), S(6)) + circle(x, y - S(70), S(7)) + circle(x, y - S(40), S(7));
  out += path(`M${x - S(38)},${y - S(190)} C${x - S(20)},${y - S(178)} ${x + S(20)},${y - S(178)} ${x + S(38)},${y - S(190)} L${x + S(40)},${y - S(176)} C${x + S(20)},${y - S(164)} ${x - S(20)},${y - S(164)} ${x - S(40)},${y - S(176)}Z`);
  out += rect(x + S(12), y - S(178), S(18), S(48), S(4));
  return out;
}

const raindrop = (x, y, s = 1) => path(`M${x},${y - 26 * s} C${x + 4 * s},${y - 14 * s} ${x + 16 * s},${y - 4 * s} ${x + 16 * s},${y + 6 * s} A${16 * s},${16 * s} 0 0 1 ${x - 16 * s},${y + 6 * s} C${x - 16 * s},${y - 4 * s} ${x - 4 * s},${y - 14 * s} ${x},${y - 26 * s}Z`);

function kite(x, y, s = 1) {
  const S = (v) => v * s;
  let out = line(`M${x},${y + S(90)} C${x + S(40)},${y + S(140)} ${x - S(30)},${y + S(190)} ${x + S(20)},${y + S(250)} C${x + S(50)},${y + S(290)} ${x + S(10)},${y + S(320)} ${x + S(40)},${y + S(360)}`, 0.6);
  out += path(`M${x},${y - S(90)} L${x + S(65)},${y} L${x},${y + S(90)} L${x - S(65)},${y}Z`);
  out += line(`M${x},${y - S(90)} L${x},${y + S(90)} M${x - S(65)},${y} L${x + S(65)},${y}`, 0.6);
  out += L.bowShape(x + S(15), y + S(165), 0.6 * s) + L.bowShape(x + S(18), y + S(275), 0.6 * s);
  return out;
}

function planet(x, y, r) {
  let out = path(`M${x - r * 1.75},${y} A${r * 1.75},${r * 0.45} 0 0 1 ${x + r * 1.75},${y} L${x + r * 1.45},${y} A${r * 1.45},${r * 0.3} 0 0 0 ${x - r * 1.45},${y}Z`, '#fff', `transform="rotate(-18 ${x} ${y})"`);
  out += circle(x, y, r);
  out += line(`M${x - r * 0.7},${y - r * 0.3} q${r * 0.7},${r * 0.2} ${r * 1.4},${-r * 0.1} M${x - r * 0.8},${y + r * 0.25} q${r * 0.8},${r * 0.15} ${r * 1.6},0`, 0.5);
  out += path(`M${x - r * 1.75},${y} A${r * 1.75},${r * 0.45} 0 0 0 ${x + r * 1.75},${y} L${x + r * 1.45},${y} A${r * 1.45},${r * 0.3} 0 0 1 ${x - r * 1.45},${y}Z`, '#fff', `transform="rotate(-18 ${x} ${y})"`);
  return out;
}

function pineTree(x, y, s = 1, snow = false) {
  const S = (v) => v * s;
  let out = rect(x - S(14), y - S(40), S(28), S(40));
  for (const [w, top, bot] of [[110, 150, 40], [90, 215, 110], [65, 270, 175]]) {
    out += path(`M${x - S(w)},${y - S(bot)} L${x},${y - S(top + 60)} L${x + S(w)},${y - S(bot)} Q${x},${y - S(bot - 20)} ${x - S(w)},${y - S(bot)}Z`);
  }
  if (snow) out += star(x, y - S(335), S(26));
  return out;
}

function envelope(x, y, s = 1) {
  const S = (v) => v * s;
  let out = rect(x - S(110), y - S(70), S(220), S(140), S(8));
  out += line(`M${x - S(108)},${y - S(66)} L${x},${y + S(10)} L${x + S(108)},${y - S(66)} M${x - S(108)},${y + S(66)} L${x - S(30)},${y - S(12)} M${x + S(108)},${y + S(66)} L${x + S(30)},${y - S(12)}`, 0.8);
  out += heart(x, y + S(5), S(20));
  return out;
}

function shell(x, y, s = 1) {
  const S = (v) => v * s;
  let out = path(`M${x - S(40)},${y} C${x - S(50)},${y - S(45)} ${x - S(20)},${y - S(70)} ${x},${y - S(70)} C${x + S(20)},${y - S(70)} ${x + S(50)},${y - S(45)} ${x + S(40)},${y}Z`);
  out += rect(x - S(14), y - S(4), S(28), S(14), S(4));
  out += line(`M${x},${y - S(4)} L${x},${y - S(66)} M${x - S(10)},${y - S(4)} L${x - S(28)},${y - S(55)} M${x + S(10)},${y - S(4)} L${x + S(28)},${y - S(55)}`, 0.5);
  return out;
}

function starfish(x, y, r, rot = -90) {
  return path(L.starPts(x, y, r, r * 0.45, 5, rot)) + circle(x, y - r * 0.1, r * 0.08) + circle(x + r * 0.3, y + r * 0.05, r * 0.07) + circle(x - r * 0.3, y + r * 0.08, r * 0.07);
}

function umbrella(x, y, s = 1) {
  const S = (v) => v * s;
  let out = line(`M${x},${y - S(140)} L${x},${y - S(10)} q0,${S(22)} ${S(-20)},${S(22)} q${S(-16)},0 ${S(-16)},${S(-16)}`, 1);
  let d = `M${x - S(120)},${y - S(130)} C${x - S(110)},${y - S(220)} ${x + S(110)},${y - S(220)} ${x + S(120)},${y - S(130)}`;
  for (let i = 0; i < 4; i++) d += ` q${S(-15)},${S(-18)} ${S(-30)},${S(-2)} q${S(-15)},${S(-18)} ${S(-30)},${S(2)}`;
  out += path(d + 'Z');
  out += line(`M${x},${y - S(202)} L${x},${y - S(133)} M${x},${y - S(202)} C${x - S(40)},${y - S(190)} ${x - S(58)},${y - S(160)} ${x - S(60)},${y - S(132)} M${x},${y - S(202)} C${x + S(40)},${y - S(190)} ${x + S(58)},${y - S(160)} ${x + S(60)},${y - S(132)}`, 0.6);
  return out;
}

function picnicBlanket(x, y, w, h) {
  let out = path(`M${x - w / 2},${y} L${x + w / 2},${y} L${x + w / 2 - 50},${y - h} L${x - w / 2 + 50},${y - h}Z`);
  let d = '';
  for (let i = 1; i < 5; i++) {
    const t = i / 5;
    d += `M${f(x - w / 2 + t * w)},${y} L${f(x - w / 2 + 50 + t * (w - 100))},${y - h} `;
  }
  d += `M${x - w / 2 + 25},${y - h / 2} L${x + w / 2 - 25},${y - h / 2}`;
  return out + line(d, 0.6);
}

function teacup(x, y, s = 1) {
  const S = (v) => v * s;
  let out = path(`M${x + S(30)},${y - S(50)} c${S(30)},0 ${S(30)},${S(35)} ${S(0)},${S(35)}`, 'none') ;
  out += ellipse(x, y, S(55), S(10));
  out += path(`M${x - S(40)},${y - S(60)} L${x + S(40)},${y - S(60)} C${x + S(40)},${y - S(20)} ${x + S(25)},${y - S(4)} ${x},${y - S(4)} C${x - S(25)},${y - S(4)} ${x - S(40)},${y - S(20)} ${x - S(40)},${y - S(60)}Z`);
  out += heart(x, y - S(34), S(9));
  return out;
}

function shootingStar(x, y, r, len = 120) {
  const out = line(`M${x - r * 0.6},${y + r * 0.3} l${-len},${len * 0.45} M${x - r * 0.4},${y + r * 0.7} l${-len * 0.8},${len * 0.4} M${x - r * 0.8},${y - r * 0.1} l${-len * 0.7},${len * 0.3}`, 0.7);
  return out + star(x, y, r, '#fff', -70);
}

// Outlined bubble-letter text (colourable).
function bigText(str, x, y, size, rot = 0) {
  return `<text x="${x}" y="${y}" font-family="Lucky" font-size="${size}" text-anchor="middle" fill="#fff" stroke="#111" stroke-width="${f(size * 0.06)}" stroke-linejoin="round" letter-spacing="2"${rot ? ` transform="rotate(${rot} ${x} ${y})"` : ''}>${str}</text>`;
}

// Ring of petals for mandala-style pages.
function petalRing(cx, cy, r, n, len, wid, fill = '#fff', rot0 = 0) {
  let out = '';
  for (let i = 0; i < n; i++) {
    const a = rot0 + (i * 360) / n;
    out += ellipse(cx, cy - r, wid, len, fill, 0, `transform="rotate(${f(a)} ${cx} ${cy})"`);
  }
  return out;
}

module.exports = { bd, UG, UC, PC, portrait, musicNote, snowflake, snowman, raindrop, kite, planet, pineTree, envelope, shell, starfish, umbrella, picnicBlanket, teacup, shootingStar, bigText, petalRing };
