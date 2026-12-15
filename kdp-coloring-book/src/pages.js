// The 50 colouring scenes. Each returns SVG content for an 850 x 1100 page (1 unit = 0.01 in).
const L = require('./lib.js');
const X = require('./extras.js');
const { cloud, rainbow, sun, moon, star, sparkle, heart, flower, daisy, stemFlower, tulip, balloon, castle, tree, mushroom, cupcake, iceCream, donut, butterfly, gift, lollipop, candy, crownShape, wand, bubbles, grassTuft, ground, hill, waves, scallopFrame, line, circle, rect, path, ellipse, place, unicorn } = L;
const { UG, UC, PC, musicNote, snowflake, snowman, raindrop, kite, planet, pineTree, envelope, shell, starfish, umbrella, picnicBlanket, teacup, shootingStar, bigText, petalRing } = X;

const tufts = (gy, xs) => xs.map((x) => grassTuft(x, gy + 40)).join('');
const stars = (list) => list.map(([x, y, r]) => star(x, y, r)).join('');
const sparkles = (list) => list.map(([x, y, r]) => sparkle(x, y, r)).join('');
const hearts = (list) => list.map(([x, y, s]) => heart(x, y, s)).join('');

const scenes = [
  { title: 'Hello, Unicorn!', draw: () =>
      rainbow(425, 470, 330, 5, 30) + cloud(130, 440, 0.9) + cloud(720, 440, 0.9) + ground(840) +
      UG({}, 430, 900, 1.25) + stemFlower(110, 960, 120, 38) + stemFlower(745, 960, 100, 34, 'daisy') + tufts(840, [300, 560]) },

  { title: 'Rainbow Dreams', draw: () =>
      rainbow(425, 620, 380, 6, 30) + sun(140, 150, 50) + cloud(150, 640, 1.2) + cloud(700, 640, 1.2) +
      UG({ eye: 'open', tailBow: true }, 430, 920, 1.05) + sparkles([[680, 160, 26], [740, 260, 18], [600, 110, 16]]) +
      cloud(430, 960, 1.6) },

  { title: 'Castle Princess', draw: () =>
      castle(640, 760, 0.95) + cloud(180, 160, 0.8) + stars([[400, 110, 22], [90, 300, 18]]) + ground(760) +
      UG({ crown: true, blanket: true }, 330, 920, 1.1) + tulip(690, 950, 60) + tulip(760, 960, 50, 0.9) + tufts(760, [560, 120]) },

  { title: 'Flower Meadow', draw: () =>
      butterfly(160, 160, 1.2, -15) + butterfly(690, 230, 0.9, 20) + sun(700, 100, 38, false) + ground(720) +
      UG({ flowerCrown: true, mark: 'flower' }, 420, 860, 1.15) +
      stemFlower(100, 990, 150, 40) + stemFlower(200, 1000, 90, 32, 'daisy') + tulip(650, 990, 80) + stemFlower(740, 995, 140, 40, 'daisy') + tulip(560, 1000, 50, 0.8) + stemFlower(320, 1000, 60, 26) },

  { title: 'Starry Night', draw: () =>
      moon(660, 170, 90) + stars([[150, 120, 30], [320, 200, 20], [470, 90, 24], [100, 330, 18], [760, 360, 20], [520, 280, 14]]) +
      cloud(170, 500, 1) + hill(250, 1000, 700, 260) + hill(650, 1000, 600, 200) +
      UG({ mark: 'moon' }, 430, 930, 1.1) },

  { title: 'Sweet Treats', draw: () =>
      cupcake(140, 300, 1.2) + donut(700, 200, 1.1) + lollipop(560, 330, 0.9) + sparkles([[330, 120, 22], [430, 190, 15]]) +
      UG({ eye: 'open' }, 400, 900, 1.1, true) + iceCream(110, 990, 1.1) + candy(720, 900, 1.1, -20) + candy(650, 980, 0.8, 25) },

  { title: 'Happy Birthday!', draw: () =>
      bigText('HAPPY', 425, 170, 110) + bigText('BIRTHDAY!', 425, 290, 110) +
      balloon(130, 420, 1, 230, 640) + balloon(220, 370, 1, 230, 640) + balloon(90, 560, 0.9, 230, 640) +
      UG({ crown: true }, 470, 950, 1.0) + gift(700, 980, 1) + gift(140, 990, 0.8) },

  { title: 'Flying High', draw: () =>
      cloud(150, 150, 1) + cloud(700, 220, 0.8) + cloud(250, 880, 1.3) + cloud(650, 940, 1.1) + sun(720, 90, 34, false) +
      UC({ wings: true, prance: true, eye: 'open' }, 430, 530, 1.2) + stars([[90, 420, 18], [770, 520, 22]]) },

  { title: 'Best Friends', draw: () =>
      rainbow(425, 520, 220, 4, 26) + heart(425, 470, 50) + cloud(110, 200, 0.7) + cloud(740, 180, 0.7) + ground(780) +
      UG({ eye: 'open', headBow: true }, 225, 930, 0.85) + UG({ eye: 'open' }, 630, 930, 0.85, true) + tufts(780, [425]) },

  { title: 'Butterfly Garden', draw: () =>
      butterfly(130, 140, 1.3, -10) + butterfly(420, 110, 1, 10) + butterfly(720, 180, 1.2, 15) + butterfly(110, 520, 0.9, -20) + ground(800) +
      UG({ mark: 'heart' }, 440, 920, 1.05, true) + stemFlower(110, 990, 110, 36, 'daisy') + stemFlower(760, 985, 120, 36) + butterfly(740, 700, 0.8, 20) },

  { title: 'Mushroom Forest', draw: () =>
      tree(130, 760, 1.2) + tree(720, 740, 1.1) + ground(740) + mushroom(130, 990, 1.2) + mushroom(260, 1000, 0.7) + mushroom(720, 990, 1) +
      UG({ eye: 'open', flowerCrown: true }, 450, 940, 1.0) + butterfly(420, 120, 1) + sparkles([[250, 180, 18], [600, 140, 16]]) },

  { title: 'Day at the Beach', draw: () =>
      sun(690, 150, 60) + cloud(200, 150, 0.9) + waves(420, 60, 790, 3) +
      path('M50,560 C200,540 350,580 500,555 C620,535 720,560 800,550 L800,990 Q800,1010 780,1010 L70,1010 Q50,1010 50,990Z') +
      UG({ eye: 'open' }, 430, 900, 1.0) + shell(120, 960, 1) + starfish(720, 940, 45) + starfish(140, 700, 32, -60) + shell(700, 690, 0.8) },

  { title: 'Unicorn Portrait', draw: () =>
      scallopFrame() + hearts([[130, 140, 24], [720, 140, 24], [130, 940, 24], [720, 940, 24]]) + sparkles([[425, 110, 26], [110, 540, 20], [740, 540, 20]]) +
      PC({ flowerCrown: true, eye: 'open' }, 425, 520, 2.0) },

  { title: 'Love You!', draw: () =>
      heart(425, 460, 230) + hearts([[110, 130, 30], [740, 120, 26], [90, 900, 26], [760, 930, 30], [130, 600, 18], [730, 640, 20]]) +
      UC({ mark: 'heart', headBow: true }, 425, 600, 1.0) + bigText('LOVE YOU!', 425, 990, 90) },

  { title: 'Magic Wand', draw: () =>
      sparkles([[120, 120, 30], [700, 110, 22], [600, 260, 16], [90, 360, 18], [760, 420, 26]]) + stars([[300, 150, 22], [470, 90, 18]]) +
      wand(640, 520, 1.3, 25) + ground(820) + UG({ eye: 'open' }, 360, 950, 1.1) + tufts(820, [700]) },

  { title: 'Sunny Day', draw: () =>
      sun(150, 160, 70) + cloud(560, 140, 1) + hill(250, 760, 600, 220) + hill(650, 780, 500, 160) + tree(700, 700, 0.8) + ground(760) +
      UG({}, 420, 940, 1.05) + stemFlower(110, 990, 80, 28) + stemFlower(750, 990, 70, 26, 'daisy') + tufts(760, [250, 600]) },

  { title: 'Balloon Ride', draw: () => {
      let out = balloon(260, 140, 1.1, 400, 420) + balloon(400, 100, 1.2, 400, 420) + balloon(540, 140, 1.1, 400, 420) + balloon(330, 260, 0.9, 400, 420) + balloon(480, 250, 0.9, 400, 420);
      out += cloud(120, 700, 1) + cloud(720, 640, 0.9) + cloud(430, 960, 1.5);
      out += UC({ eye: 'open', prance: true }, 420, 650, 0.95);
      return out + stars([[100, 350, 18], [760, 380, 20]]);
    } },

  { title: 'Candy Land', draw: () =>
      lollipop(130, 760, 1.6) + lollipop(720, 740, 1.4) + candy(380, 120, 1.1, 15) + candy(600, 210, 0.9, -15) + candy(170, 330, 0.9, 30) + ground(760) +
      UG({ eye: 'open', tailBow: true }, 430, 930, 1.05, true) + donut(140, 940, 0.8) + cupcake(720, 1000, 0.8) },

  { title: 'Sweet Dreams', draw: () =>
      moon(170, 170, 80) + stars([[400, 110, 24], [600, 160, 18], [740, 100, 28], [700, 320, 16], [300, 280, 14]]) +
      cloud(425, 840, 2.6) + UG({ mark: 'star' }, 430, 830, 1.0) + sparkles([[100, 480, 18], [760, 520, 22]]) },

  { title: 'Royal Unicorn', draw: () =>
      scallopFrame() + castle(425, 620, 0.75) + ground(620, 70, 780, 990, 10) +
      UG({ crown: true, blanket: true, eye: 'open', tailBow: true }, 420, 960, 1.05) + stars([[150, 150, 22], [700, 150, 22]]) },

  { title: 'Spring Blossoms', draw: () =>
      tree(160, 780, 1.4) + butterfly(620, 130, 1.1, 15) + sun(740, 300, 34, false) + ground(780) +
      UG({ flowerCrown: true }, 480, 940, 1.05) +
      daisy(110, 960, 36) + daisy(260, 990, 26) + daisy(740, 960, 34) + flower(640, 1000, 22) + tufts(780, [380]) },

  { title: 'Twin Unicorns', draw: () =>
      star(425, 300, 70) + sparkles([[300, 180, 18], [550, 180, 18]]) + cloud(130, 170, 0.8) + cloud(720, 170, 0.8) + ground(800) +
      UG({ mark: 'star' }, 230, 930, 0.85) + UG({ mark: 'heart', eye: 'open' }, 620, 930, 0.85, true) },

  { title: 'Over the Rainbow', draw: () =>
      rainbow(425, 900, 380, 6, 32) + cloud(100, 900, 1.1) + cloud(750, 900, 1.1) + cloud(160, 150, 0.8) + sun(700, 130, 45) +
      UG({ prance: true, eye: 'open' }, 430, 530, 0.85) + sparkles([[200, 380, 20], [660, 380, 20]]) },

  { title: 'Pegasus Princess', draw: () =>
      stars([[120, 130, 26], [710, 110, 30], [430, 90, 18], [90, 520, 20], [770, 480, 22]]) + cloud(200, 900, 1.3) + cloud(640, 930, 1.3) +
      UC({ wings: true, crown: true }, 430, 560, 1.15, true) },

  { title: 'A Gift for You', draw: () =>
      bigText('FOR YOU!', 425, 160, 100) + hearts([[120, 280, 22], [730, 280, 22]]) + ground(800) +
      UG({ eye: 'open', headBow: true }, 330, 930, 1.0) + gift(680, 990, 1.3) + gift(720, 790, 0.8) },

  { title: 'Ice Cream Party', draw: () =>
      iceCream(130, 520, 1.4) + iceCream(720, 500, 1.3) + sparkles([[425, 120, 24], [260, 200, 16], [600, 190, 16]]) +
      bunting() + ground(820) + UG({ eye: 'open' }, 430, 950, 1.05) },

  { title: 'Dance Party', draw: () =>
      musicNote(140, 220, 1.3) + musicNote(560, 160, 1.2, true) + musicNote(700, 420, 1.1) + musicNote(110, 540, 1, true) +
      stars([[380, 120, 18]]) + ground(820) + UG({ prance: true, eye: 'open', tailBow: true }, 430, 940, 1.1) },

  { title: 'Snowy Day', draw: () =>
      snowflake(120, 130, 40) + snowflake(420, 100, 30) + snowflake(720, 160, 44) + snowflake(300, 300, 24) + snowflake(780, 420, 26) + snowflake(90, 420, 28) +
      ground(800) + snowman(660, 980, 0.9) + UG({ eye: 'open' }, 330, 940, 1.0) },

  { title: 'Picnic Time', draw: () =>
      tree(680, 700, 1.4) + sun(140, 140, 50) + cloud(400, 130, 0.9) + ground(700) + picnicBlanket(330, 990, 480, 150) +
      UG({ flowerCrown: true }, 330, 880, 0.95) + teacup(600, 990, 0.9) + cupcake(720, 1000, 0.7) },

  { title: 'Moonlight Magic', draw: () =>
      moon(425, 260, 170) + stars([[120, 120, 26], [730, 130, 30], [110, 420, 18], [760, 420, 20], [640, 560, 14]]) +
      sparkles([[220, 560, 18]]) + hill(425, 1000, 760, 260) + UG({ mark: 'moon', eye: 'open' }, 430, 960, 0.95) },

  { title: 'Hearts and Stars', draw: () =>
      hearts([[110, 120, 26], [300, 90, 20], [560, 110, 24], [740, 140, 20], [90, 400, 18], [760, 380, 26], [120, 760, 22], [740, 800, 20], [420, 1000, 22]]) +
      stars([[200, 240, 22], [660, 260, 24], [80, 580, 22], [780, 600, 18], [230, 960, 20], [620, 970, 22]]) +
      UC({ mark: 'heart' }, 425, 560, 1.2) },

  { title: 'Unicorn Mandala', draw: () =>
      petalRing(425, 520, 340, 24, 50, 22) + circle(425, 520, 300) + petalRing(425, 520, 270, 16, 34, 26) + circle(425, 520, 236) +
      PC({ eye: 'open', crown: true }, 430, 500, 1.15) },

  { title: 'Garden Party', draw: () =>
      bunting() + butterfly(120, 330, 0.9) + ground(780) +
      UG({ eye: 'open', headBow: true, mark: 'flower' }, 430, 920, 1.05) +
      tulip(90, 990, 90) + tulip(170, 1000, 60, 0.9) + tulip(680, 990, 80) + tulip(760, 995, 110) + flower(600, 1000, 22) },

  { title: 'Cloud Bounce', draw: () =>
      cloud(140, 160, 0.9) + cloud(700, 260, 0.8) + cloud(150, 500, 0.7) + sun(720, 90, 30, false) +
      cloud(430, 900, 2.6) + UG({ prance: true, eye: 'open' }, 430, 870, 1.0) },

  { title: 'Bubble Fun', draw: () =>
      bubbles([[150, 160, 60], [330, 110, 34], [680, 150, 70], [560, 300, 30], [110, 380, 40], [760, 440, 34], [250, 300, 22]]) + ground(820) +
      UG({ eye: 'open' }, 420, 950, 1.1) + bubbles([[100, 700, 26], [760, 740, 28]]) },

  { title: 'Baby Unicorn', draw: () =>
      hearts([[120, 130, 28], [720, 140, 30], [425, 100, 22]]) + cloud(150, 330, 0.8) + cloud(720, 360, 0.8) + ground(820) +
      UG({ eye: 'open', headBow: true, tailBow: true, mark: 'heart' }, 425, 960, 1.15) + stemFlower(100, 1000, 70, 24) + stemFlower(760, 1000, 70, 24) },

  { title: 'Rainbow Castle', draw: () =>
      rainbow(425, 700, 350, 5, 30) + castle(425, 700, 0.9) + ground(700) +
      UG({ crown: true }, 260, 990, 0.62) + UG({ eye: 'open', flowerCrown: true }, 600, 990, 0.62, true) },

  { title: 'Shooting Stars', draw: () =>
      shootingStar(680, 140, 40, 160) + shootingStar(300, 250, 30, 120) + shootingStar(760, 470, 24, 90) + stars([[100, 120, 20], [460, 100, 16]]) +
      moon(140, 420, 50) + hill(425, 1000, 760, 200) + UG({ wings: true }, 430, 950, 1.0) },

  { title: 'Kite Day', draw: () =>
      kite(620, 200, 1.1) + cloud(170, 150, 0.9) + sun(380, 100, 36, false) + ground(820) +
      UG({ eye: 'open' }, 330, 950, 1.05) + tufts(820, [620, 760]) },

  { title: 'Unicorn Family', draw: () =>
      rainbow(425, 520, 260, 4, 28) + cloud(160, 520, 0.8) + cloud(690, 520, 0.8) + ground(760) +
      UG({ crown: true }, 250, 910, 0.75) + UG({ flowerCrown: true, eye: 'open' }, 620, 910, 0.7, true) + UG({ headBow: true, eye: 'open' }, 430, 990, 0.45) },

  { title: 'Donut Day', draw: () =>
      donut(140, 160, 1.2) + donut(700, 140, 1) + donut(420, 110, 0.8) + donut(110, 500, 0.8) + donut(750, 460, 0.9) + ground(820) +
      UG({ eye: 'open', tailBow: true }, 430, 950, 1.1, true) },

  { title: 'Peekaboo!', draw: () =>
      sparkles([[120, 130, 30], [730, 140, 26], [100, 820, 22], [760, 840, 26]]) + stars([[425, 90, 20]]) +
      PC({ eye: 'open', headBow: true }, 425, 470, 2.1) + bigText('PEEKABOO!', 425, 990, 100) },

  { title: 'Sunset by the Sea', draw: () =>
      sun(425, 450, 110, true) + path('M50,450 L800,450 L800,990 Q800,1010 780,1010 L70,1010 Q50,1010 50,990Z') +
      waves(520, 70, 780, 2) + cloud(150, 200, 0.9) + cloud(700, 170, 0.8) +
      path('M50,760 C250,720 600,720 800,760 L800,990 Q800,1010 780,1010 L70,1010 Q50,1010 50,990Z') +
      UG({ eye: 'open' }, 430, 990, 0.8) + starfish(110, 940, 34) + shell(740, 960, 0.8) },

  { title: 'Rainy Day Rainbow', draw: () =>
      cloud(260, 170, 1.4) + cloud(620, 200, 1.1) + [[180, 320], [260, 380], [340, 300], [560, 340], [650, 410], [120, 460], [730, 300]].map(([x, y]) => raindrop(x, y, 1)).join('') +
      rainbow(425, 820, 260, 4, 26) + ground(820) + umbrella(680, 990, 0.9) + UG({ eye: 'open' }, 340, 960, 0.9) },

  { title: 'Space Unicorn', draw: () =>
      planet(660, 170, 70) + planet(150, 540, 40) + moon(150, 150, 60) + stars([[400, 90, 22], [750, 420, 20], [320, 280, 14], [560, 330, 16], [80, 860, 20], [770, 900, 24]]) +
      UC({ wings: true, eye: 'open', prance: true }, 440, 680, 1.05, true) },

  { title: 'Starry Crown', draw: () =>
      stars([[130, 140, 34], [720, 130, 30], [100, 600, 22], [760, 640, 26], [150, 930, 26], [700, 940, 30]]) + sparkles([[425, 90, 26]]) +
      PC({ crown: true }, 425, 520, 2.0, true) },

  { title: 'Winter Wonderland', draw: () =>
      pineTree(130, 780, 1.1, true) + pineTree(720, 760, 1.0, true) + snowflake(400, 120, 34) + snowflake(560, 220, 22) + snowflake(270, 230, 24) + ground(780) +
      UG({ eye: 'open', headBow: true }, 430, 950, 1.05) + snowflake(110, 940, 26) + snowflake(750, 950, 30) },

  { title: 'Love Letter', draw: () =>
      envelope(620, 230, 1.1) + hearts([[180, 140, 30], [330, 250, 20], [760, 420, 22], [100, 380, 18]]) + ground(820) +
      UG({ mark: 'heart', eye: 'open' }, 420, 950, 1.05, true) },

  { title: 'Magic Forest', draw: () =>
      tree(120, 720, 1.0) + pineTree(730, 720, 0.9) + tree(420, 600, 0.8) + ground(720) +
      UG({ wings: true, flowerCrown: true }, 430, 930, 0.95) + mushroom(110, 990, 1) + mushroom(740, 995, 0.9) + butterfly(250, 140, 0.9) + butterfly(620, 120, 0.8, 15) },

  { title: 'You Are Magical!', draw: () =>
      bigText('YOU ARE', 425, 150, 100) + bigText('MAGICAL!', 425, 270, 120) + sparkles([[90, 130, 26], [770, 120, 26]]) + ground(830) +
      UG({ eye: 'open', crown: true, tailBow: true }, 430, 970, 1.05) + stars([[110, 470, 24], [750, 500, 24]]) },
];

// Triangle flag bunting across the top of the page.
function bunting() {
  let out = line('M60,80 Q425,230 790,80', 0.8);
  for (let i = 0; i < 7; i++) {
    const t = (i + 0.5) / 7;
    const x = (1 - t) * (1 - t) * 60 + 2 * (1 - t) * t * 425 + t * t * 790;
    const y = (1 - t) * (1 - t) * 80 + 2 * (1 - t) * t * 230 + t * t * 80;
    out += path(`M${x - 34},${y - 4} L${x + 34},${y - 4} L${x},${y + 64}Z`);
  }
  return out;
}

module.exports = { scenes };
