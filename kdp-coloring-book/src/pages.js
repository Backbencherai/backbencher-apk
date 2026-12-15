// The 50 colouring scenes. Each returns SVG content for an 850 x 1100 page (1 unit = 0.01 in).
// Layout rule: each unicorn ("hero") has its own clear zone. Props never sit behind or on top
// of a unicorn; only backdrops (bd: ground, hills, sea, frames, platform clouds) may.
// `node check.js` + `python3 check.py` verify this for every page.
const L = require('./lib.js');
const X = require('./extras.js');
const { cloud, rainbow, sun, moon, star, sparkle, heart, flower, daisy, stemFlower, tulip, balloon, castle, tree, mushroom, cupcake, iceCream, donut, butterfly, gift, lollipop, candy, wand, bubbles, grassTuft, ground, hill, waves, scallopFrame, line, circle, path } = L;
const { bd, UG, UC, PC, musicNote, snowflake, snowman, raindrop, kite, planet, pineTree, envelope, shell, starfish, umbrella, picnicBlanket, teacup, shootingStar, bigText, petalRing } = X;

const tufts = (gy, xs) => xs.map((x) => grassTuft(x, gy + 40)).join('');
const stars = (list) => list.map(([x, y, r]) => star(x, y, r)).join('');
const sparkles = (list) => list.map(([x, y, r]) => sparkle(x, y, r)).join('');
const hearts = (list) => list.map(([x, y, s]) => heart(x, y, s)).join('');
const G = (y = 820) => bd(ground(y));
const sea = (y) => bd(path(`M50,${y} L800,${y} L800,990 Q800,1010 780,1010 L70,1010 Q50,1010 50,990Z`) + waves(y + 50, 70, 770, 2));
const sand = (y) => bd(path(`M50,${y} C250,${y - 30} 600,${y - 30} 800,${y} L800,990 Q800,1010 780,1010 L70,1010 Q50,1010 50,990Z`));

const scenes = [
  { title: 'Hello, Unicorn!', draw: () =>
      rainbow(425, 430, 300, 5, 30) + cloud(150, 420, 0.8) + cloud(700, 420, 0.8) + G() +
      UG({}, 425, 950, 1.05) + stemFlower(110, 995, 120, 36) + stemFlower(740, 995, 100, 34, 'daisy') + tufts(820, [195, 655]) },

  { title: 'Rainbow Dreams', draw: () =>
      rainbow(425, 450, 330, 6, 28) + cloud(140, 440, 0.8) + cloud(710, 440, 0.8) + sparkles([[425, 300, 26], [90, 150, 20], [760, 150, 20]]) +
      bd(cloud(425, 945, 1.5)) + UG({ eye: 'open', tailBow: true }, 425, 925, 0.95) },

  { title: 'Castle Princess', draw: () =>
      cloud(170, 150, 0.8) + stars([[430, 110, 22], [650, 180, 18]]) + castle(665, 800, 0.55) + G(800) +
      UG({ crown: true, blanket: true }, 320, 950, 1.0) + tulip(690, 990, 60) + tulip(760, 995, 50, 0.9) },

  { title: 'Flower Meadow', draw: () =>
      butterfly(160, 170, 1.2, -15) + butterfly(470, 140, 0.9, 10) + sun(700, 150, 40, false) + G(780) +
      UG({ flowerCrown: true, mark: 'flower' }, 430, 935, 1.0) +
      stemFlower(100, 1000, 150, 38) + stemFlower(185, 1000, 80, 28, 'daisy') + tulip(670, 995, 80) + stemFlower(745, 1000, 140, 38, 'daisy') },

  { title: 'Starry Night', draw: () =>
      moon(660, 190, 90) + stars([[150, 120, 30], [330, 220, 20], [460, 100, 24], [110, 330, 18], [760, 400, 20], [520, 330, 14]]) +
      cloud(200, 450, 0.8) + bd(hill(260, 1000, 420, 230) + hill(600, 1000, 400, 180)) + UG({ mark: 'moon' }, 430, 960, 1.0) },

  { title: 'Sweet Treats', draw: () =>
      cupcake(150, 360, 1.1) + lollipop(425, 330, 0.9) + donut(700, 230, 1.0) + sparkles([[300, 150, 20], [560, 120, 16]]) +
      UG({ eye: 'open' }, 430, 960, 1.0, true) + iceCream(120, 995, 0.95) + candy(720, 930, 1.0, -20) },

  { title: 'Happy Birthday!', draw: () =>
      bigText('HAPPY', 425, 170, 110) + bigText('BIRTHDAY!', 425, 290, 110) +
      balloon(110, 430, 0.85, 170, 720) + balloon(205, 470, 0.85, 170, 720) + balloon(120, 590, 0.75, 170, 720) +
      UG({ crown: true }, 480, 950, 0.95) + gift(735, 995, 0.85) + gift(140, 995, 0.75) },

  { title: 'Flying High', draw: () =>
      cloud(160, 160, 0.9) + cloud(690, 190, 0.8) + sun(430, 110, 32, false) + stars([[80, 480, 18], [775, 470, 20]]) +
      UC({ wings: true, prance: true, eye: 'open' }, 425, 530, 1.1) + cloud(220, 910, 1.1) + cloud(640, 930, 1.0) },

  { title: 'Best Friends', draw: () =>
      rainbow(425, 440, 210, 4, 26) + cloud(215, 435, 0.6) + cloud(635, 435, 0.6) + heart(425, 680, 30) + G(800) +
      UG({ eye: 'open', headBow: true }, 225, 950, 0.8, true) + UG({ eye: 'open' }, 625, 950, 0.8) },

  { title: 'Butterfly Garden', draw: () =>
      butterfly(130, 150, 1.3, -10) + butterfly(420, 120, 1, 10) + butterfly(720, 180, 1.2, 15) + butterfly(110, 520, 0.9, -20) + butterfly(740, 520, 0.8, 20) + G(800) +
      UG({ mark: 'heart' }, 430, 950, 1.0, true) + stemFlower(110, 995, 110, 34, 'daisy') + stemFlower(750, 995, 120, 34) },

  { title: 'Mushroom Forest', draw: () =>
      tree(140, 790, 1.0) + tree(705, 790, 1.0) + butterfly(425, 150, 1) + sparkles([[270, 240, 18], [590, 240, 16]]) + G(790) +
      UG({ eye: 'open', flowerCrown: true }, 430, 950, 0.95) + mushroom(130, 1000, 1.0) + mushroom(730, 1000, 0.9) },

  { title: 'Day at the Beach', draw: () =>
      sun(690, 160, 55) + cloud(200, 170, 0.9) + sea(420) + sand(600) +
      UG({ eye: 'open' }, 430, 955, 0.92) + shell(120, 980, 1) + starfish(740, 950, 42) + starfish(130, 760, 30, -60) + shell(735, 780, 0.8) },

  { title: 'Unicorn Portrait', draw: () =>
      bd(scallopFrame()) + hearts([[130, 145, 24], [720, 145, 24], [130, 940, 24], [720, 940, 24]]) + sparkles([[425, 120, 24], [100, 540, 20], [750, 540, 20]]) +
      PC({ flowerCrown: true, eye: 'open' }, 435, 530, 1.95) },

  { title: 'Love You!', draw: () =>
      bd(heart(425, 470, 230)) + hearts([[100, 130, 26], [750, 120, 24], [90, 820, 22], [760, 820, 24]]) +
      UC({ mark: 'heart', headBow: true }, 425, 560, 0.95) + bigText('LOVE YOU!', 425, 990, 90) },

  { title: 'Magic Wand', draw: () =>
      sparkles([[120, 130, 30], [700, 120, 22], [430, 140, 18], [90, 380, 18]]) + stars([[290, 220, 22], [560, 240, 18]]) +
      wand(700, 560, 1.0, 20) + G(820) + UG({ eye: 'open' }, 380, 950, 1.0) + tufts(820, [720]) },

  { title: 'Sunny Day', draw: () =>
      sun(150, 170, 60) + cloud(590, 150, 1) + bd(hill(250, 790, 380, 170) + hill(610, 790, 360, 130)) + tree(720, 790, 0.72) + G(790) +
      UG({}, 420, 950, 1.0) + stemFlower(110, 995, 80, 28) + stemFlower(750, 995, 70, 26, 'daisy') },

  { title: 'Balloon Ride', draw: () =>
      balloon(250, 150, 1.0, 318, 574) + balloon(380, 110, 1.1, 318, 574) + balloon(520, 140, 1.0, 318, 574) + balloon(650, 200, 0.9, 318, 574) + balloon(320, 290, 0.85, 318, 574) +
      cloud(145, 640, 0.75) + cloud(712, 620, 0.7) + UC({ eye: 'open', prance: true }, 425, 760, 0.85) + cloud(170, 950, 0.9) + cloud(690, 960, 0.9) },

  { title: 'Candy Land', draw: () =>
      candy(380, 140, 1.1, 15) + candy(620, 230, 0.9, -15) + candy(170, 230, 0.9, 30) + lollipop(115, 800, 1.25) + lollipop(735, 790, 1.15) + G(800) +
      UG({ eye: 'open', tailBow: true }, 430, 950, 1.0, true) + donut(125, 945, 0.7) + cupcake(735, 1000, 0.7) },

  { title: 'Sweet Dreams', draw: () =>
      moon(170, 180, 80) + stars([[400, 120, 24], [600, 170, 18], [740, 110, 28], [720, 330, 16], [330, 300, 14]]) + sparkles([[100, 520, 18], [760, 540, 22]]) +
      bd(cloud(425, 930, 1.8)) + UG({ mark: 'star' }, 425, 895, 0.95) },

  { title: 'Royal Unicorn', draw: () =>
      bd(scallopFrame()) + stars([[150, 160, 22], [700, 170, 20]]) + L.crownShape(425, 330, 1.6) + sparkles([[270, 260, 18], [580, 250, 18], [425, 470, 16]]) + castle(650, 790, 0.5) + bd(ground(790, 75, 775, 985, 10)) +
      UG({ crown: true, blanket: true, eye: 'open', tailBow: true }, 330, 950, 1.0) },

  { title: 'Spring Blossoms', draw: () =>
      tree(150, 790, 1.0) + butterfly(470, 140, 1.1, 15) + sun(710, 170, 36, false) + G(790) +
      UG({ flowerCrown: true }, 480, 950, 0.95) + daisy(110, 960, 34) + daisy(220, 990, 24) + daisy(750, 975, 30) },

  { title: 'Twin Unicorns', draw: () =>
      star(425, 330, 70) + sparkles([[290, 200, 18], [560, 200, 18], [425, 680, 26]]) + cloud(140, 170, 0.75) + cloud(710, 170, 0.75) + G(800) +
      UG({ mark: 'star' }, 220, 950, 0.8) + UG({ mark: 'heart', eye: 'open' }, 630, 950, 0.8, true) },

  { title: 'Over the Rainbow', draw: () =>
      bd(rainbow(425, 990, 360, 6, 30) + cloud(150, 960, 0.9) + cloud(700, 960, 0.9)) + cloud(170, 170, 0.8) + sun(690, 150, 40) +
      UG({ prance: true, eye: 'open' }, 425, 640, 0.8) + sparkles([[170, 440, 20], [690, 440, 20]]) },

  { title: 'Pegasus Princess', draw: () =>
      stars([[120, 130, 26], [710, 120, 30], [430, 90, 18], [80, 520, 20], [775, 500, 22]]) +
      UC({ wings: true, crown: true }, 425, 540, 1.05, true) + cloud(210, 920, 1.1) + cloud(650, 930, 1.1) },

  { title: 'A Gift for You', draw: () =>
      bigText('FOR YOU!', 425, 170, 100) + hearts([[120, 300, 22], [730, 300, 22]]) + G(800) +
      UG({ eye: 'open', headBow: true }, 330, 950, 0.95) + gift(690, 995, 1.05) + gift(690, 878, 0.65) },

  { title: 'Ice Cream Party', draw: () =>
      bunting() + iceCream(125, 600, 1.15) + iceCream(725, 590, 1.1) + sparkles([[425, 330, 24]]) +
      G(820) + UG({ eye: 'open' }, 425, 955, 1.0) },

  { title: 'Dance Party', draw: () =>
      musicNote(130, 230, 1.3) + musicNote(560, 170, 1.2, true) + musicNote(710, 420, 1.0) + musicNote(90, 560, 0.9, true) +
      stars([[370, 130, 18]]) + G(820) + UG({ prance: true, eye: 'open', tailBow: true }, 425, 950, 1.0) },

  { title: 'Snowy Day', draw: () =>
      snowflake(120, 140, 40) + snowflake(420, 110, 30) + snowflake(720, 160, 44) + snowflake(290, 300, 24) + snowflake(560, 320, 26) + snowflake(90, 440, 28) +
      G(800) + snowman(680, 995, 0.8) + UG({ eye: 'open' }, 315, 950, 0.95) },

  { title: 'Picnic Time', draw: () =>
      tree(705, 780, 1.0) + sun(140, 150, 50) + cloud(420, 150, 0.9) + G(780) + bd(picnicBlanket(330, 1000, 460, 140)) +
      UG({ flowerCrown: true }, 320, 940, 0.9) + teacup(625, 995, 0.8) + cupcake(735, 1000, 0.65) },

  { title: 'Moonlight Magic', draw: () =>
      moon(425, 260, 150) + stars([[120, 120, 26], [730, 130, 30], [110, 420, 18], [760, 420, 20]]) +
      bd(hill(425, 1000, 760, 260)) + UG({ mark: 'moon', eye: 'open' }, 430, 965, 0.95) },

  { title: 'Hearts and Stars', draw: () =>
      hearts([[110, 120, 26], [300, 100, 20], [560, 110, 24], [740, 140, 20], [90, 400, 18], [770, 380, 22], [110, 760, 22], [750, 790, 20], [425, 975, 22]]) +
      stars([[200, 250, 22], [660, 260, 24], [85, 590, 22], [775, 600, 18], [230, 960, 20], [620, 960, 22]]) +
      UC({ mark: 'heart' }, 425, 570, 1.05) },

  { title: 'Unicorn Mandala', draw: () =>
      bd(petalRing(425, 520, 325, 24, 44, 20) + circle(425, 520, 300) + petalRing(425, 520, 270, 16, 34, 26) + circle(425, 520, 236)) +
      PC({ eye: 'open', crown: true }, 435, 515, 1.1) },

  { title: 'Garden Party', draw: () =>
      bunting() + butterfly(110, 430, 0.9) + butterfly(745, 430, 0.8, 15) + G(800) +
      UG({ eye: 'open', headBow: true, mark: 'flower' }, 425, 950, 1.0) +
      tulip(90, 990, 90) + tulip(170, 1000, 60, 0.9) + tulip(690, 990, 80) + tulip(765, 995, 110) },

  { title: 'Cloud Bounce', draw: () =>
      cloud(150, 170, 0.9) + cloud(700, 260, 0.8) + cloud(130, 470, 0.65) + sun(430, 120, 30, false) +
      bd(cloud(425, 920, 2.1)) + UG({ prance: true, eye: 'open' }, 425, 880, 0.95) },

  { title: 'Bubble Fun', draw: () =>
      bubbles([[150, 170, 60], [330, 120, 34], [680, 160, 70], [520, 300, 30], [110, 400, 40], [760, 440, 34], [260, 310, 22]]) + G(820) +
      UG({ eye: 'open' }, 425, 955, 1.0) + bubbles([[100, 690, 26], [760, 700, 28]]) },

  { title: 'Baby Unicorn', draw: () =>
      hearts([[120, 140, 28], [720, 150, 30], [425, 120, 22]]) + cloud(170, 340, 0.75) + cloud(690, 360, 0.75) + G(820) +
      UG({ eye: 'open', headBow: true, tailBow: true, mark: 'heart' }, 425, 955, 1.05) + stemFlower(95, 1000, 70, 24) + stemFlower(760, 1000, 70, 24) },

  { title: 'Rainbow Castle', draw: () =>
      bd(rainbow(425, 700, 350, 5, 30)) + castle(425, 700, 0.85) + G(700) +
      UG({ crown: true }, 175, 995, 0.6) + UG({ eye: 'open', flowerCrown: true }, 675, 995, 0.6, true) },

  { title: 'Shooting Stars', draw: () =>
      shootingStar(690, 150, 40, 150) + shootingStar(330, 250, 30, 110) + shootingStar(760, 440, 22, 80) + stars([[110, 130, 20], [470, 110, 16]]) +
      moon(140, 430, 50) + bd(hill(425, 1000, 760, 200)) + UG({ wings: true }, 425, 960, 0.95) },

  { title: 'Kite Day', draw: () =>
      kite(650, 190, 1.0) + cloud(170, 160, 0.9) + sun(400, 120, 34, false) + G(820) +
      UG({ eye: 'open' }, 320, 950, 1.0) + tufts(820, [720]) },

  { title: 'Unicorn Family', draw: () =>
      rainbow(425, 520, 250, 4, 28) + cloud(180, 515, 0.7) + cloud(670, 515, 0.7) + G(780) +
      UG({ crown: true }, 180, 960, 0.65) + UG({ flowerCrown: true, eye: 'open' }, 670, 960, 0.65, true) + UG({ headBow: true, eye: 'open' }, 425, 990, 0.42) },

  { title: 'Donut Day', draw: () =>
      donut(140, 170, 1.1) + donut(700, 150, 1) + donut(425, 140, 0.8) + donut(110, 500, 0.75) + donut(750, 480, 0.85) + G(820) +
      UG({ eye: 'open', tailBow: true }, 430, 955, 1.05, true) },

  { title: 'Peekaboo!', draw: () =>
      sparkles([[120, 130, 30], [730, 140, 26], [100, 820, 22], [760, 840, 26]]) + stars([[425, 100, 20]]) +
      PC({ eye: 'open', headBow: true }, 435, 480, 2.0) + bigText('PEEKABOO!', 425, 995, 100) },

  { title: 'Sunset by the Sea', draw: () =>
      sun(425, 440, 100, true) + cloud(150, 190, 0.9) + cloud(700, 170, 0.8) + sea(440) + sand(760) +
      UG({ eye: 'open' }, 430, 990, 0.75) + starfish(110, 930, 34) + shell(745, 960, 0.8) },

  { title: 'Rainy Day Rainbow', draw: () =>
      rainbow(425, 330, 220, 4, 26) + cloud(215, 320, 1.0) + cloud(635, 320, 1.0) +
      [[150, 420], [230, 470], [300, 410], [560, 420], [630, 470], [700, 410]].map(([x, y]) => raindrop(x, y, 1)).join('') +
      G(820) + umbrella(705, 995, 0.85) + UG({ eye: 'open' }, 340, 960, 0.95) },

  { title: 'Space Unicorn', draw: () =>
      planet(660, 180, 60) + planet(140, 600, 38) + moon(150, 160, 60) + stars([[410, 100, 22], [760, 450, 20], [300, 260, 14], [560, 300, 16], [90, 880, 20], [760, 900, 24]]) +
      UC({ wings: true, eye: 'open', prance: true }, 440, 640, 1.0, true) },

  { title: 'Starry Crown', draw: () =>
      stars([[130, 140, 34], [720, 130, 30], [90, 600, 22], [770, 640, 26], [150, 940, 26], [700, 950, 30]]) + sparkles([[425, 100, 24]]) +
      PC({ crown: true }, 415, 520, 1.95, true) },

  { title: 'Winter Wonderland', draw: () =>
      pineTree(140, 790, 0.85, true) + pineTree(708, 790, 0.85, true) + snowflake(425, 130, 34) + snowflake(560, 260, 22) + snowflake(290, 260, 24) + G(790) +
      UG({ eye: 'open', headBow: true }, 425, 955, 1.0) + snowflake(110, 945, 26) + snowflake(750, 950, 30) },

  { title: 'Love Letter', draw: () =>
      envelope(610, 220, 1.05) + hearts([[170, 150, 30], [320, 270, 20], [760, 420, 22], [100, 400, 18]]) + G(820) +
      UG({ mark: 'heart', eye: 'open' }, 425, 955, 1.0, true) },

  { title: 'Magic Forest', draw: () =>
      tree(140, 760, 0.95) + pineTree(708, 760, 0.85) + butterfly(330, 150, 0.9) + butterfly(540, 130, 0.8, 15) + G(760) +
      UG({ wings: true, flowerCrown: true }, 430, 945, 0.9) + mushroom(115, 1000, 0.95) + mushroom(745, 1000, 0.85) },

  { title: 'You Are Magical!', draw: () =>
      bigText('YOU ARE', 425, 160, 100) + bigText('MAGICAL!', 425, 285, 120) + sparkles([[90, 140, 24], [765, 130, 24]]) +
      stars([[110, 470, 24], [745, 490, 24]]) + G(830) + UG({ eye: 'open', crown: true, tailBow: true }, 425, 965, 1.0) },
];

// Triangle flag bunting across the top of the page.
function bunting() {
  let out = line('M60,90 Q425,230 790,90', 0.8);
  for (let i = 0; i < 7; i++) {
    const t = (i + 0.5) / 7;
    const x = (1 - t) * (1 - t) * 60 + 2 * (1 - t) * t * 425 + t * t * 790;
    const y = (1 - t) * (1 - t) * 90 + 2 * (1 - t) * t * 230 + t * t * 90;
    out += path(`M${x - 34},${y - 4} L${x + 34},${y - 4} L${x},${y + 64}Z`);
  }
  return out;
}

module.exports = { scenes };
