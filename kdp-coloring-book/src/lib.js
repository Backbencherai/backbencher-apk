// Vector drawing library for the coloring book. Everything is plain SVG.
// Shapes are white-filled with black outlines and are layered back-to-front,
// which gives clean, closed regions that are easy for kids to colour.

let LW = 7; // current line width in local units
const f = (n) => +(+n).toFixed(2);
const setLW = (v) => (LW = v);
const getLW = () => LW;

const circle = (cx, cy, r, fill = '#fff', extra = '') =>
  `<circle cx="${f(cx)}" cy="${f(cy)}" r="${f(r)}" fill="${fill}" ${extra}/>`;
const ellipse = (cx, cy, rx, ry, fill = '#fff', rot = 0, extra = '') =>
  `<ellipse cx="${f(cx)}" cy="${f(cy)}" rx="${f(rx)}" ry="${f(ry)}" fill="${fill}"${rot ? ` transform="rotate(${rot} ${f(cx)} ${f(cy)})"` : ''} ${extra}/>`;
const rect = (x, y, w, h, rx = 0, fill = '#fff', extra = '') =>
  `<rect x="${f(x)}" y="${f(y)}" width="${f(w)}" height="${f(h)}" rx="${f(rx)}" fill="${fill}" ${extra}/>`;
const path = (d, fill = '#fff', extra = '') => `<path d="${d}" fill="${fill}" ${extra}/>`;
// detail line (thinner than outlines)
const line = (d, w = 0.6) => `<path d="${d}" fill="none" stroke-width="${f(LW * w)}"/>`;
const dot = (cx, cy, r) => `<circle cx="${f(cx)}" cy="${f(cy)}" r="${f(r)}" fill="#111" stroke="none"/>`;
const g = (inner, t = '') => `<g${t ? ` transform="${t}"` : ''}>${inner}</g>`;

// Merge overlapping shapes into one silhouette (only the outer outline shows).
function union(shapes) {
  const s = shapes.join('');
  return `<g stroke-width="${f(LW * 2)}">${s}</g><g stroke="none">${s}</g>`;
}

// Place a builder at (x,y) with scale s; keeps line width constant on the page.
function place(builder, x, y, s = 1, flip = false, ox = 0, oy = 0, rot = 0) {
  const prev = LW;
  LW = prev / s;
  const c = builder();
  LW = prev;
  return `<g transform="translate(${f(x)},${f(y)})${rot ? ` rotate(${rot})` : ''} scale(${f(flip ? -s : s)},${f(s)}) translate(${f(-ox)},${f(-oy)})" stroke-width="${f(prev / s)}">${c}</g>`;
}

// ---------- small motifs (drawn around their own centre 0,0 unless noted) ----------
function starPts(cx, cy, r, ri = r * 0.48, n = 5, rot = -90) {
  const pts = [];
  for (let i = 0; i < n * 2; i++) {
    const rr = i % 2 ? ri : r;
    const a = ((rot + (i * 180) / n) * Math.PI) / 180;
    pts.push(`${f(cx + rr * Math.cos(a))},${f(cy + rr * Math.sin(a))}`);
  }
  return 'M' + pts.join(' L') + 'Z';
}
const star = (cx, cy, r, fill = '#fff', rot = -90) => path(starPts(cx, cy, r, r * 0.5, 5, rot), fill);
const sparkle = (cx, cy, r, fill = '#fff') => path(starPts(cx, cy, r, r * 0.32, 4, -90), fill);

function heartD(cx, cy, s) {
  // heart about 2s wide
  return `M${f(cx)},${f(cy + s * 0.9)} C${f(cx - s * 1.5)},${f(cy - s * 0.1)} ${f(cx - s * 0.9)},${f(cy - s * 1.25)} ${f(cx)},${f(cy - s * 0.45)} C${f(cx + s * 0.9)},${f(cy - s * 1.25)} ${f(cx + s * 1.5)},${f(cy - s * 0.1)} ${f(cx)},${f(cy + s * 0.9)}Z`;
}
const heart = (cx, cy, s, fill = '#fff') => path(heartD(cx, cy, s), fill);

function cloud(cx, cy, s = 1, fill = '#fff') {
  const c = [
    [-60, 10, 32], [-25, -12, 42], [20, -22, 46], [60, -2, 36], [82, 18, 24], [-82, 22, 22],
  ];
  const shapes = c.map(([x, y, r]) => circle(cx + x * s, cy + y * s, r * s, fill));
  shapes.push(rect(cx - 90 * s, cy + 8 * s, 185 * s, 34 * s, 17 * s, fill));
  return union(shapes);
}

function flower(cx, cy, r, petals = 6, fills = {}) {
  let out = '';
  for (let i = 0; i < petals; i++) {
    const a = (i * 2 * Math.PI) / petals;
    out += circle(cx + Math.cos(a) * r * 0.62, cy + Math.sin(a) * r * 0.62, r * 0.45, fills.petal || '#fff');
  }
  out += circle(cx, cy, r * 0.38, fills.center || '#fff');
  return out;
}

function daisy(cx, cy, r, petals = 10, fills = {}) {
  let out = '';
  for (let i = 0; i < petals; i++) {
    const a = (i * 360) / petals;
    out += ellipse(cx, cy - r * 0.55, r * 0.2, r * 0.45, fills.petal || '#fff', 0, `transform="rotate(${f(a)} ${f(cx)} ${f(cy)})"`);
  }
  out += circle(cx, cy, r * 0.3, fills.center || '#fff');
  return out;
}

function stemFlower(x, groundY, h, r, kind = 'flower') {
  let out = line(`M${x},${groundY} C${x - 8},${groundY - h * 0.4} ${x + 8},${groundY - h * 0.7} ${x},${groundY - h}`, 0.9);
  out += ellipse(x + 16, groundY - h * 0.4, 16, 7, '#fff', -30);
  out += kind === 'daisy' ? daisy(x, groundY - h, r) : flower(x, groundY - h, r);
  return out;
}

function tulip(x, groundY, h, s = 1) {
  let out = line(`M${x},${groundY} L${x},${groundY - h}`, 0.9);
  out += ellipse(x - 14 * s, groundY - h * 0.35, 18 * s, 7 * s, '#fff', 35);
  out += path(
    `M${x - 22 * s},${groundY - h - 26 * s} L${x - 11 * s},${groundY - h - 8 * s} L${x},${groundY - h - 30 * s} L${x + 11 * s},${groundY - h - 8 * s} L${x + 22 * s},${groundY - h - 26 * s} C${x + 24 * s},${groundY - h + 8 * s} ${x - 24 * s},${groundY - h + 8 * s} ${x - 22 * s},${groundY - h - 26 * s}Z`,
  );
  return out;
}

function rainbow(cx, cy, r, bands = 5, w = 26, fills = []) {
  let out = '';
  for (let i = 0; i < bands; i++) {
    const ro = r - i * w;
    const ri = ro - w;
    out += path(
      `M${f(cx - ro)},${f(cy)} A${f(ro)},${f(ro)} 0 0 1 ${f(cx + ro)},${f(cy)} L${f(cx + ri)},${f(cy)} A${f(ri)},${f(ri)} 0 0 0 ${f(cx - ri)},${f(cy)}Z`,
      fills[i] || '#fff',
    );
  }
  return out;
}

function sun(cx, cy, r, face = true, fill = '#fff') {
  let out = '';
  for (let i = 0; i < 12; i++) {
    const a = (i * 30 * Math.PI) / 180;
    const a1 = a - 0.13, a2 = a + 0.13;
    out += path(
      `M${f(cx + Math.cos(a1) * r * 1.15)},${f(cy + Math.sin(a1) * r * 1.15)} L${f(cx + Math.cos(a) * r * 1.6)},${f(cy + Math.sin(a) * r * 1.6)} L${f(cx + Math.cos(a2) * r * 1.15)},${f(cy + Math.sin(a2) * r * 1.15)}Z`,
      fill,
    );
  }
  out += circle(cx, cy, r, fill);
  if (face) {
    out += line(`M${cx - r * 0.45},${cy - r * 0.1} q${r * 0.15},${-r * 0.18} ${r * 0.3},0`, 0.7);
    out += line(`M${cx + r * 0.15},${cy - r * 0.1} q${r * 0.15},${-r * 0.18} ${r * 0.3},0`, 0.7);
    out += line(`M${cx - r * 0.35},${cy + r * 0.25} q${r * 0.35},${r * 0.35} ${r * 0.7},0`, 0.7);
  }
  return out;
}

function moon(cx, cy, r, fill = '#fff') {
  return path(
    `M${f(cx + r * 0.2)},${f(cy - r)} A${f(r)},${f(r)} 0 1 0 ${f(cx + r * 0.95)},${f(cy + r * 0.45)} A${f(r * 0.8)},${f(r * 0.8)} 0 1 1 ${f(cx + r * 0.2)},${f(cy - r)}Z`,
    fill,
  ) + line(`M${cx - r * 0.35},${cy + r * 0.05} q${r * 0.12},${r * 0.14} ${r * 0.24},0`, 0.6);
}

function balloon(cx, cy, s = 1, toX = null, toY = null, fill = '#fff') {
  const tx = toX ?? cx, ty = toY ?? cy + 160 * s;
  let out = line(`M${cx},${cy + 52 * s} C${cx - 18 * s},${cy + 90 * s} ${tx + 18 * s},${ty - 50 * s} ${tx},${ty}`, 0.6);
  out += path(`M${cx - 8 * s},${cy + 58 * s} L${cx + 8 * s},${cy + 58 * s} L${cx},${cy + 46 * s}Z`, fill);
  out += ellipse(cx, cy, 40 * s, 50 * s, fill);
  out += line(`M${cx - 22 * s},${cy - 18 * s} q4,${-14 * s} ${16 * s},${-20 * s}`, 0.6);
  return out;
}

function castle(x, y, s = 1) {
  // x,y = bottom centre
  const S = (v) => v * s;
  let out = '';
  const tower = (tx, w, h, roofH) => {
    let o = rect(x + S(tx - w / 2), y - S(h), S(w), S(h));
    o += path(`M${x + S(tx - w / 2 - 8)},${y - S(h)} L${x + S(tx)},${y - S(h + roofH)} L${x + S(tx + w / 2 + 8)},${y - S(h)}Z`);
    o += line(`M${x + S(tx)},${y - S(h + roofH)} L${x + S(tx)},${y - S(h + roofH + 30)}`, 0.7);
    o += path(`M${x + S(tx)},${y - S(h + roofH + 30)} L${x + S(tx + 26)},${y - S(h + roofH + 22)} L${x + S(tx)},${y - S(h + roofH + 14)}Z`);
    o += path(`M${x + S(tx - 9)},${y - S(h - 55)} L${x + S(tx - 9)},${y - S(h - 30)} A${S(9)},${S(9)} 0 0 1 ${x + S(tx + 9)},${y - S(h - 30)} L${x + S(tx + 9)},${y - S(h - 55)}Z`);
    return o;
  };
  out += tower(-110, 70, 230, 90);
  out += tower(110, 70, 230, 90);
  out += tower(0, 90, 300, 110);
  // wall with battlements
  let d = `M${x - S(150)},${y} L${x - S(150)},${y - S(140)}`;
  for (let i = 0; i < 6; i++) {
    const bx = x - S(150) + S(i * 50);
    d += ` L${bx + S(25)},${y - S(140)} L${bx + S(25)},${y - S(160)} L${bx + S(50)},${y - S(160)} L${bx + S(50)},${y - S(140)}`;
  }
  d += ` L${x + S(150)},${y}Z`;
  out += path(d);
  // door
  out += path(`M${x - S(30)},${y} L${x - S(30)},${y - S(60)} A${S(30)},${S(30)} 0 0 1 ${x + S(30)},${y - S(60)} L${x + S(30)},${y}Z`);
  out += line(`M${x},${y} L${x},${y - S(88)}`, 0.6);
  // bricks / hearts
  out += heart(x, y - S(115), S(13));
  out += line(`M${x - S(130)},${y - S(40)} h${S(30)} M${x + S(100)},${y - S(70)} h${S(30)} M${x - S(115)},${y - S(95)} h${S(30)} M${x + S(85)},${y - S(25)} h${S(30)}`, 0.5);
  return out;
}

function tree(x, y, s = 1) {
  const S = (v) => v * s;
  let out = path(`M${x - S(16)},${y} L${x - S(12)},${y - S(120)} L${x + S(12)},${y - S(120)} L${x + S(16)},${y}Z`);
  out += union([
    circle(x, y - S(170), S(62)), circle(x - S(50), y - S(135), S(42)), circle(x + S(50), y - S(135), S(42)),
    circle(x - S(35), y - S(205), S(40)), circle(x + S(38), y - S(205), S(40)),
  ]);
  out += circle(x - S(25), y - S(165), S(9)) + circle(x + S(30), y - S(185), S(9)) + circle(x + S(10), y - S(130), S(9)) + circle(x - S(45), y - S(205), S(8));
  return out;
}

function mushroom(x, y, s = 1) {
  const S = (v) => v * s;
  let out = path(`M${x - S(22)},${y} C${x - S(25)},${y - S(30)} ${x - S(18)},${y - S(55)} ${x - S(15)},${y - S(60)} L${x + S(15)},${y - S(60)} C${x + S(18)},${y - S(55)} ${x + S(25)},${y - S(30)} ${x + S(22)},${y}Z`);
  out += path(`M${x - S(60)},${y - S(55)} C${x - S(60)},${y - S(120)} ${x + S(60)},${y - S(120)} ${x + S(60)},${y - S(55)} C${x + S(30)},${y - S(45)} ${x - S(30)},${y - S(45)} ${x - S(60)},${y - S(55)}Z`);
  out += circle(x - S(25), y - S(80), S(10)) + circle(x + S(18), y - S(92), S(12)) + circle(x + S(38), y - S(66), S(7));
  return out;
}

function cupcake(x, y, s = 1) {
  const S = (v) => v * s;
  let out = path(`M${x - S(45)},${y - S(60)} L${x + S(45)},${y - S(60)} L${x + S(34)},${y} L${x - S(34)},${y}Z`);
  out += line(`M${x - S(20)},${y - S(60)} L${x - S(16)},${y} M${x + S(5)},${y - S(60)} L${x + S(5)},${y} M${x + S(28)},${y - S(60)} L${x + S(22)},${y}`, 0.6);
  out += path(`M${x - S(55)},${y - S(60)} C${x - S(70)},${y - S(80)} ${x - S(45)},${y - S(100)} ${x - S(30)},${y - S(95)} C${x - S(30)},${y - S(130)} ${x + S(30)},${y - S(130)} ${x + S(30)},${y - S(95)} C${x + S(45)},${y - S(100)} ${x + S(70)},${y - S(80)} ${x + S(55)},${y - S(60)}Z`);
  out += circle(x, y - S(130), S(13));
  out += line(`M${x - S(30)},${y - S(85)} l${S(8)},${S(-6)} M${x + S(10)},${y - S(100)} l${S(8)},${S(4)} M${x + S(25)},${y - S(75)} l${S(-6)},${S(-7)}`, 0.7);
  return out;
}

function iceCream(x, y, s = 1) {
  const S = (v) => v * s;
  let out = path(`M${x - S(35)},${y - S(110)} L${x + S(35)},${y - S(110)} L${x},${y}Z`);
  out += line(`M${x - S(25)},${y - S(85)} L${x + S(15)},${y - S(55)} M${x + S(25)},${y - S(85)} L${x - S(15)},${y - S(55)} M${x - S(15)},${y - S(110)} L${x + S(25)},${y - S(80)} M${x + S(15)},${y - S(110)} L${x - S(25)},${y - S(80)}`, 0.5);
  out += circle(x, y - S(140), S(38));
  out += path(`M${x - S(40)},${y - S(118)} q${S(10)},${S(14)} ${S(20)},0 q${S(10)},${S(14)} ${S(20)},0 q${S(10)},${S(14)} ${S(20)},0 q${S(10)},${S(14)} ${S(20)},0 L${x + S(40)},${y - S(130)} L${x - S(40)},${y - S(130)}Z`, '#fff', 'stroke="none"');
  out += line(`M${x - S(40)},${y - S(118)} q${S(10)},${S(14)} ${S(20)},0 q${S(10)},${S(14)} ${S(20)},0 q${S(10)},${S(14)} ${S(20)},0 q${S(10)},${S(14)} ${S(20)},0`, 1);
  out += circle(x + S(5), y - S(182), S(11));
  return out;
}

function donut(x, y, s = 1) {
  const S = (v) => v * s;
  let out = circle(x, y, S(55));
  out += path(`M${x - S(48)},${y - S(5)} C${x - S(55)},${y - S(55)} ${x + S(55)},${y - S(55)} ${x + S(48)},${y - S(5)} q${S(-10)},${S(18)} ${S(-20)},${S(4)} q${S(-12)},${S(22)} ${S(-26)},${S(2)} q${S(-14)},${S(20)} ${S(-28)},${S(0)} q${S(-14)},${S(16)} ${S(-22)},${S(-6)}Z`);
  out += ellipse(x, y - S(8), S(16), S(11));
  out += line(`M${x - S(30)},${y - S(25)} l${S(6)},${S(-5)} M${x + S(22)},${y - S(32)} l${S(7)},${S(3)} M${x + S(5)},${y - S(40)} l${S(-6)},${S(-4)}`, 0.7);
  return out;
}

function butterfly(x, y, s = 1, rot = 0) {
  const S = (v) => v * s;
  let out = '';
  out += ellipse(x - S(26), y - S(20), S(28), S(24), '#fff', -20);
  out += ellipse(x + S(26), y - S(20), S(28), S(24), '#fff', 20);
  out += ellipse(x - S(20), y + S(18), S(18), S(16), '#fff', 20);
  out += ellipse(x + S(20), y + S(18), S(18), S(16), '#fff', -20);
  out += circle(x - S(28), y - S(22), S(9)) + circle(x + S(28), y - S(22), S(9));
  out += ellipse(x, y, S(7), S(32));
  out += line(`M${x - S(3)},${y - S(30)} q${S(-6)},${S(-18)} ${S(-16)},${S(-22)} M${x + S(3)},${y - S(30)} q${S(6)},${S(-18)} ${S(16)},${S(-22)}`, 0.6);
  return rot ? g(out, `rotate(${rot} ${x} ${y})`) : out;
}

function gift(x, y, s = 1) {
  const S = (v) => v * s;
  let out = rect(x - S(50), y - S(80), S(100), S(80), S(4));
  out += rect(x - S(58), y - S(100), S(116), S(24), S(4));
  out += rect(x - S(10), y - S(100), S(20), S(100), 0);
  out += ellipse(x - S(22), y - S(112), S(22), S(13), '#fff', 20) + ellipse(x + S(22), y - S(112), S(22), S(13), '#fff', -20);
  out += circle(x, y - S(106), S(9));
  return out;
}

function lollipop(x, y, s = 1) {
  const S = (v) => v * s;
  let out = rect(x - S(5), y - S(110), S(10), S(110), S(4));
  out += circle(x, y - S(140), S(40));
  out += line(`M${x},${y - S(140)} m${S(-6)},0 a${S(6)},${S(6)} 0 1 1 ${S(12)},0 a${S(14)},${S(14)} 0 1 1 ${S(-26)},0 a${S(22)},${S(22)} 0 1 1 ${S(42)},0`, 0.6);
  return out;
}

function candy(x, y, s = 1, rot = 0) {
  const S = (v) => v * s;
  let out = path(`M${x - S(28)},${y} L${x - S(55)},${y - S(20)} L${x - S(55)},${y + S(20)}Z`);
  out += path(`M${x + S(28)},${y} L${x + S(55)},${y - S(20)} L${x + S(55)},${y + S(20)}Z`);
  out += ellipse(x, y, S(32), S(22));
  out += line(`M${x - S(10)},${y - S(20)} q${S(10)},${S(20)} 0,${S(40)} M${x + S(12)},${y - S(20)} q${S(10)},${S(20)} 0,${S(40)}`, 0.6);
  return rot ? g(out, `rotate(${rot} ${x} ${y})`) : out;
}

function crownShape(x, y, s = 1, fill = '#fff') {
  const S = (v) => v * s;
  let out = path(`M${x - S(50)},${y} L${x - S(58)},${y - S(55)} L${x - S(28)},${y - S(30)} L${x},${y - S(70)} L${x + S(28)},${y - S(30)} L${x + S(58)},${y - S(55)} L${x + S(50)},${y}Z`, fill);
  out += circle(x - S(58), y - S(60), S(8)) + circle(x, y - S(76), S(9)) + circle(x + S(58), y - S(60), S(8));
  out += line(`M${x - S(52)},${y - S(14)} L${x + S(52)},${y - S(14)}`, 0.6);
  out += heart(x, y - S(28), S(9));
  return out;
}

function wand(x, y, s = 1, rot = 30) {
  const S = (v) => v * s;
  let out = rect(x - S(6), y - S(10), S(12), S(130), S(5));
  out += star(x, y - S(28), S(36));
  out += line(`M${x - S(50)},${y - S(70)} l${S(-12)},${S(-12)} M${x + S(48)},${y - S(72)} l${S(12)},${S(-12)} M${x},${y - S(80)} l0,${S(-18)}`, 0.7);
  return g(out, `rotate(${rot} ${x} ${y})`);
}

function bubbles(list) {
  return list.map(([x, y, r]) => circle(x, y, r) + line(`M${x - r * 0.5},${y - r * 0.1} a${r * 0.5},${r * 0.5} 0 0 1 ${r * 0.4},${-r * 0.4}`, 0.6)).join('');
}

function grassTuft(x, y, s = 1) {
  const S = (v) => v * s;
  return line(`M${x - S(14)},${y} q${S(2)},${S(-16)} ${S(-8)},${S(-26)} M${x},${y} q${S(0)},${S(-20)} ${S(4)},${S(-32)} M${x + S(14)},${y} q${S(0)},${S(-14)} ${S(10)},${S(-24)}`, 0.7);
}

// Wavy ground region from left to right at height y.
function ground(y, x1 = 50, x2 = 800, bottom = 1010, amp = 18, fill = '#fff') {
  let d = `M${x1},${y}`;
  const n = 4;
  const step = (x2 - x1) / n;
  for (let i = 0; i < n; i++) {
    const xa = x1 + step * i;
    d += ` C${f(xa + step * 0.3)},${y - amp} ${f(xa + step * 0.7)},${y - amp} ${f(xa + step)},${y + (i % 2 ? 0 : 6)}`;
  }
  d += ` L${x2},${bottom - 24} Q${x2},${bottom} ${x2 - 24},${bottom} L${x1 + 24},${bottom} Q${x1},${bottom} ${x1},${bottom - 24}Z`;
  return path(d, fill);
}

function hill(cx, y, w, h, fill = '#fff') {
  return path(`M${cx - w / 2},${y} C${cx - w / 4},${y - h} ${cx + w / 4},${y - h} ${cx + w / 2},${y}Z`, fill);
}

function waves(y, x1 = 50, x2 = 800, rows = 3) {
  let out = '';
  for (let r = 0; r < rows; r++) {
    const yy = y + r * 45;
    let d = `M${x1},${yy}`;
    for (let x = x1; x < x2; x += 60) d += ` q15,-18 30,0 q15,18 30,0`;
    out += line(d, 0.8);
  }
  return out;
}

// Scalloped frame used on some pages.
function scallopFrame(x1 = 66, y1 = 66, x2 = 784, y2 = 990, r = 18) {
  let d = `M${x1},${y1}`;
  const nx = Math.round((x2 - x1) / (r * 2)), ny = Math.round((y2 - y1) / (r * 2));
  const sx = (x2 - x1) / nx, sy = (y2 - y1) / ny;
  for (let i = 0; i < nx; i++) d += ` a${f(sx / 2)},${f(sx / 2)} 0 0 1 ${f(sx)},0`;
  for (let i = 0; i < ny; i++) d += ` a${f(sy / 2)},${f(sy / 2)} 0 0 1 0,${f(sy)}`;
  for (let i = 0; i < nx; i++) d += ` a${f(sx / 2)},${f(sx / 2)} 0 0 1 ${f(-sx)},0`;
  for (let i = 0; i < ny; i++) d += ` a${f(sy / 2)},${f(sy / 2)} 0 0 1 0,${f(-sy)}`;
  return `<path d="${d}Z" fill="none" stroke-width="${f(LW * 0.8)}"/>`;
}

// ---------------- THE UNICORN ----------------
// Local frame: facing left, about 0..400 wide, -30..375 tall. Centre ~ (230,180).
const WHITE = '#fff';
function unicorn(o = {}) {
  const P = Object.assign(
    { body: WHITE, mane: [WHITE], tail: [WHITE], horn: WHITE, hoof: WHITE, snout: WHITE, ear: WHITE, cheek: WHITE, wing: WHITE, extra: WHITE, mark: WHITE },
    o.colors || {},
  );
  const mc = (i) => P.mane[i % P.mane.length];
  const tc = (i) => P.tail[i % P.tail.length];
  const curl = (cx, cy, r, fill) =>
    circle(cx, cy, r, fill) + line(`M${f(cx - r * 0.42)},${f(cy + r * 0.05)} a${f(r * 0.42)},${f(r * 0.42)} 0 1 1 ${f(r * 0.42)},${f(r * 0.42)}`, 0.55);
  const leg = (x, dy, rot, fill) =>
    g(
      path(`M${x - 21},${255 + dy} L${x + 21},${255 + dy} L${x + 17},${368 + dy} Q${x},${374 + dy} ${x - 17},${368 + dy}Z`, fill) +
        path(`M${x - 18},${362 + dy} L${x + 18},${362 + dy} L${x + 21},${389 + dy} Q${x + 21},${396 + dy} ${x + 14},${396 + dy} L${x - 14},${396 + dy} Q${x - 21},${396 + dy} ${x - 21},${389 + dy}Z`, P.hoof) +
        line(`M${x - 8},${380 + dy} L${x - 8},${394 + dy}`, 0.45),
      rot ? `rotate(${rot} ${x} ${280 + dy})` : '',
    );
  let out = '';

  const pt = !!o.portrait;
  // tail
  const tail = [[338, 222, 31], [362, 256, 31], [369, 295, 28], [360, 330, 23], [342, 356, 17]];
  if (o.longTail) tail.push([322, 374, 13]);
  if (!pt) tail.forEach(([x, y, r], i) => (out += curl(x, y, r, tc(i))));
  if (o.tailBow && !pt) out += bowShape(330, 214, 0.8, P.extra);

  // far wing
  if (o.wings) out += wingShape(268, 178, -1, P.wing, true);

  // legs
  if (!pt) {
  out += leg(198, -8, o.prance ? 22 : 0, P.body);
  out += leg(278, -8, o.prance ? -10 : 0, P.body);
  out += leg(160, 0, o.prance ? 38 : 0, P.body);
  out += leg(308, 0, o.prance ? -18 : 0, P.body);
  }

  // mane behind neck
  const mane = [[190, 56, 27], [207, 90, 28], [214, 128, 27], [222, 164, 25], [238, 194, 21]];
  mane.forEach(([x, y, r], i) => (out += curl(x, y, r, mc(i + 1))));

  // body + neck as one shape
  const neck = path('M138,262 C118,215 104,172 104,128 L180,112 C186,152 200,186 230,206 Z', P.body);
  if (pt) out += neck;
  else {
    out += union([ellipse(240, 248, 112, 72, P.body), neck]);
    out += line('M175,300 C215,318 270,318 305,302', 0.45); // belly line
  }

  // decorations on body
  if (pt) {
  } else if (o.blanket) {
    out += path('M195,182 C230,170 280,172 310,190 L300,268 C265,285 225,282 195,268 Z', P.extra);
    out += line('M197,256 C230,270 268,272 300,256', 0.5);
    out += heart(250, 222, 13);
  } else if (o.mark !== false) {
    const m = o.mark || 'star';
    if (m === 'star') out += star(300, 242, 22, P.mark);
    else if (m === 'heart') out += heart(300, 245, 18, P.mark);
    else if (m === 'moon') out += moon(300, 245, 20, P.mark);
    else if (m === 'flower') out += flower(300, 245, 24);
  }

  // near wing
  if (o.wings) out += wingShape(250, 200, 1, P.wing);

  // ear (behind head)
  out += path('M160,60 C158,30 168,8 182,-2 C196,20 198,48 188,68 Z', P.ear);
  out += line('M170,56 C170,36 175,22 181,14', 0.5);

  // head + snout
  out += ellipse(138, 104, 66, 58, P.body, -12);
  out += ellipse(86, 140, 44, 34, P.snout, -14);

  // horn
  out += path('M104,58 L92,-34 L140,48 Z', P.horn);
  out += line('M101,32 L126,24 M98,6 L114,0 M95,-16 L104,-18', 0.55);

  // forelock curls (over horn base)
  out += curl(152, 46, 24, mc(0));
  out += curl(124, 46, 17, mc(2));
  if (o.flowerCrown) {
    const ff = { petal: P.extra, center: P.horn };
    out += flower(108, 52, 15, 6, ff) + flower(142, 34, 18, 6, ff) + flower(176, 40, 15, 6, ff);
  }
  if (o.crown) out += crownShape(158, 26, 0.55, P.extra);
  if (o.headBow) out += bowShape(172, 28, 0.6, P.extra);

  // face
  if (o.eye === 'open') {
    out += ellipse(124, 98, 11, 15, '#111', -8, 'stroke="none"');
    out += circle(120, 92, 4.5, '#fff', 'stroke="none"');
    out += line('M112,84 l-8,-7 M121,82 l-3,-10 M131,84 l3,-9', 0.6);
  } else {
    out += line('M106,98 Q124,116 144,98', 0.75);
    out += line('M110,106 l-8,8 M120,111 l-3,10 M131,111 l2,10 M140,106 l7,8', 0.6);
  }
  out += circle(160, 132, 10, P.cheek, `stroke-width="${f(LW * 0.5)}"`);
  out += ellipse(66, 130, 5, 7, '#111', -14, 'stroke="none"');
  out += line('M72,155 Q86,166 102,154', 0.6);
  return out;
}

function wingShape(x, y, dir = 1, fill = '#fff', far = false) {
  // feathers sweeping up and to the right
  const d = `M${x},${y + 20} C${x + 10},${y - 40} ${x + 50},${y - 110} ${x + 120},${y - 120} C${x + 120},${y - 95} ${x + 110},${y - 85} ${x + 100},${y - 80} C${x + 115},${y - 75} ${x + 115},${y - 60} ${x + 95},${y - 45} C${x + 110},${y - 38} ${x + 105},${y - 22} ${x + 85},${y - 15} C${x + 92},${y} ${x + 80},${y + 15} ${x + 55},${y + 15} C${x + 40},${y + 30} ${x + 15},${y + 32} ${x},${y + 20}Z`;
  let out = path(d, fill, far ? 'transform="translate(-18,-14)"' : '');
  if (!far) out += line(`M${x + 20},${y + 5} C${x + 40},${y - 40} ${x + 70},${y - 80} ${x + 105},${y - 100} M${x + 35},${y + 12} C${x + 55},${y - 15} ${x + 70},${y - 40} ${x + 95},${y - 55} M${x + 45},${y + 16} C${x + 60},${y + 4} ${x + 70},${y - 5} ${x + 80},${y - 12}`, 0.5);
  return out;
}

function bowShape(x, y, s = 1, fill = '#fff') {
  const S = (v) => v * s;
  let out = path(`M${x},${y} L${x - S(14)},${y + S(40)} L${x - S(2)},${y + S(34)} L${x + S(4)},${y + S(46)} L${x + S(10)},${y + S(4)}Z`, fill);
  out += path(`M${x},${y} C${x - S(30)},${y - S(40)} ${x - S(55)},${y - S(10)} ${x - S(40)},${y + S(14)} C${x - S(30)},${y + S(24)} ${x - S(12)},${y + S(10)} ${x},${y}Z`, fill);
  out += path(`M${x},${y} C${x + S(30)},${y - S(40)} ${x + S(55)},${y - S(10)} ${x + S(40)},${y + S(14)} C${x + S(30)},${y + S(24)} ${x + S(12)},${y + S(10)} ${x},${y}Z`, fill);
  out += circle(x, y, S(10), fill);
  return out;
}

// Big portrait of a unicorn head (local frame ~ 0..400)
function unicornHead(o = {}) {
  // reuse the unicorn but only show the head region by clipping
  const id = 'clip' + Math.random().toString(36).slice(2, 8);
  return `<defs><clipPath id="${id}"><path d="M-60,-120 L330,-120 L330,215 C300,250 240,268 160,268 C70,268 -20,250 -60,215Z"/></clipPath></defs><g clip-path="url(#${id})">${unicorn(Object.assign({ mark: false }, o))}</g>` +
    `<path d="M-60,215 C-20,250 70,268 160,268 C240,268 300,250 330,215" fill="none" stroke="none"/>`;
}

module.exports = {
  f, setLW, getLW, circle, ellipse, rect, path, line, dot, g, union, place, star, sparkle, heart, heartD, cloud, flower, daisy,
  stemFlower, tulip, rainbow, sun, moon, balloon, castle, tree, mushroom, cupcake, iceCream, donut, butterfly, gift, lollipop,
  candy, crownShape, wand, bubbles, grassTuft, ground, hill, waves, scallopFrame, unicorn, unicornHead, wingShape, bowShape, starPts,
};
