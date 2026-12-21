#!/usr/bin/env python3
"""
HOLLOW SIGNAL - previs teaser generator.

This is NOT Unreal Engine footage. It is a tiny numpy raycaster that renders the
vertical slice's real layout (same wall coordinates as AHollowLevelBuilder), with a
flashlight cone, emergency practicals, fog and the VHS post stack, plus a soundtrack
made from Python ports of the game's procedural synths (UHollowSynthWave).

usage: python3 make_teaser.py OUT_DIR
"""
import sys, os, math, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
W, H, FPS = 480, 270, 24
DUR = 36.0
NF = int(DUR * FPS)
rng = np.random.default_rng(7)

# ----------------------------------------------------------------- layout grid
CELL = 10.0
X0, Y0 = -820.0, -780.0
GW, GH = int(4840 / CELL), int(1560 / CELL)
grid = np.zeros((GW, GH), np.uint8)       # 0 empty, 1 plaster, 2 tile, 3 wood door, 4 metal gate
COLORS = {1: (0.30, 0.31, 0.28), 2: (0.45, 0.48, 0.46), 3: (0.32, 0.19, 0.10), 4: (0.25, 0.27, 0.29), 5: (0.35, 0.36, 0.38)}

def fill(x0, x1, y0, y1, v):
    a, b = int((min(x0, x1) - X0) / CELL), int(math.ceil((max(x0, x1) - X0) / CELL))
    c, d = int((min(y0, y1) - Y0) / CELL), int(math.ceil((max(y0, y1) - Y0) / CELL))
    grid[max(a, 0):b, max(c, 0):d] = v

def wall_x(y, xa, xb, openings=(), v=1, ow=120):
    cur = xa
    for o in sorted(openings):
        if o - ow / 2 > cur: fill(cur, o - ow / 2, y - 10, y + 10, v)
        cur = o + ow / 2
    if xb > cur: fill(cur, xb, y - 10, y + 10, v)

def wall_y(x, ya, yb, openings=(), v=1, ow=120):
    cur = ya
    for o in sorted(openings):
        if o - ow / 2 > cur: fill(x - 10, x + 10, cur, o - ow / 2, v)
        cur = o + ow / 2
    if yb > cur: fill(x - 10, x + 10, cur, yb, v)

wall_y(-800, -400, 400); wall_x(400, -800, 0); wall_x(-400, -800, 0)
wall_y(0, 150, 750); wall_y(0, -400, -150)
wall_x(150, 0, 3600, (400, 1400, 2400)); wall_x(-150, 0, 3600, (800, 1800, 2800))
wall_y(3600, -150, 150, (0,), ow=200); fill(3594, 3606, -100, 100, 4)   # closed gate
wall_x(750, 0, 2800)
for x in (800, 1000, 1800, 2000, 2800): wall_y(x, 150, 750)
wall_x(-750, 400, 3200, v=2)
for x in (400, 1200, 1400, 2200, 2400, 3200): wall_y(x, -750, -150, v=2)
fill(1340, 1460, 147, 153, 3)                                            # locked pharmacy door
for hx, side in ((345, 1), (2345, 1), (745, -1), (1745, -1), (2745, -1)):  # doors swung open into rooms
    fill(hx - 3, hx + 3, 150 * side, 150 * side + side * 110, 3)
fill(-575, -325, -235, -165, 5)                                          # reception desk
fill(1550, 1750, 25, 95, 5)                                              # gurney

def cell_of(x, y):
    return (np.clip(((x - X0) / CELL).astype(int), 0, GW - 1), np.clip(((y - Y0) / CELL).astype(int), 0, GH - 1))

# ------------------------------------------------------- baked practical lights
LIGHTS = [  # x, y, z, rgb, intensity, falloff
    (-400, 0, 282, (1.0, 0.12, 0.07), 0.9, 260),     # reception emergency red
    (1800, 0, 290, (1.0, 0.55, 0.2), 1.1, 230),      # swinging amber lamp
    (3560, 0, 262, (0.1, 1.0, 0.3), 0.6, 160),       # exit sign
    (650, 650, 270, (1.0, 0.1, 0.06), 0.5, 200),     # ward A emergency
    (2050, -650, 270, (1.0, 0.1, 0.06), 0.6, 200),   # generator red
    (3050, -650, 270, (0.55, 0.7, 1.0), 0.6, 220),   # morgue cold
]

def bake(lx, ly):
    lm = np.zeros((GW, GH), np.float32)
    ang = np.linspace(0, 2 * np.pi, 1440, endpoint=False)
    d = np.arange(0, 2600, 5.0)
    px = lx + np.cos(ang)[:, None] * d[None]
    py = ly + np.sin(ang)[:, None] * d[None]
    cx, cy = cell_of(px, py)
    solid = grid[cx, cy] > 0
    first = np.where(solid.any(1), solid.argmax(1), len(d))
    vis = np.arange(len(d))[None] <= first[:, None]
    val = np.where(vis, 1.0, 0.0)
    np.maximum.at(lm, (cx.ravel(), cy.ravel()), val.ravel().astype(np.float32))
    return lm

LMAPS = [bake(l[0], l[1]) for l in LIGHTS]

def light_at(x, y, z, scale):
    """Illumination (rgb) at world points from practical lights."""
    out = np.zeros(x.shape + (3,), np.float32)
    cx, cy = cell_of(x, y)
    for (lx, ly, lz, col, inten, fo), lm, s in zip(LIGHTS, LMAPS, scale):
        dist2 = (x - lx) ** 2 + (y - ly) ** 2 + (z - lz) ** 2
        k = lm[cx, cy] * inten * s / (1.0 + dist2 / (fo * fo))
        out += k[..., None] * np.array(col, np.float32)
    return out

# ------------------------------------------------------------- camera timeline
def smooth(a, b, t):
    t = min(max(t, 0.0), 1.0); t = t * t * (3 - 2 * t); return a + (b - a) * t

def camera(t):
    """returns x, y, yaw(rad), bob, walking"""
    if t < 4: return -560.0, 0.0, 0.0, 0.0, False
    if t < 19:
        u = (t - 4) / 15.0
        x = -560 + 1860 * u
        y = 40 * math.sin(u * 3.0)
        yaw = 0.12 * math.sin(u * 5.0) + (0.5 * math.sin((t - 10) * 0.9) if 10 < t < 13 else 0) * 0.4
        return x, y, yaw, math.sin(t * 9.0) * 3.5, True
    if t < 26:
        return 1300.0, 0.0, 0.03 * math.sin(t * 0.7), 0.0, False
    u = (t - 26) / 3.0
    return 1300.0 - 120 * u, 0.0, smooth(0, -3.08, u), math.sin(t * 13) * 5 * min(u * 3, 1), True

FOV = math.radians(78)
FOCAL = (W / 2) / math.tan(FOV / 2)
EYE, CEIL = 152.0, 300.0
cols = np.arange(W)
col_ang = np.arctan((cols - W / 2) / FOCAL)
steps = np.arange(4.0, 3200.0, 3.0)
rows = np.arange(H)

def render(t):
    cx_, cy_, yaw, bob, walking = camera(t)
    horizon = H / 2 + bob
    # --- flicker + event timeline
    flick = 1.0
    if 18.5 < t < 21.0 and rng.random() < 0.35: flick = rng.uniform(0.0, 0.4)
    blackout = 26.5 < t < 40
    lscale = [0.25 if blackout else 1.0] * len(LIGHTS)
    lscale[1] *= flick * (0.0 if blackout else 1.0)
    torch = 1.0
    if t < 4.5: torch = 0.0
    if 23.5 < t and rng.random() < 0.18 + (0.45 if t > 26 else 0): torch = rng.uniform(0.0, 0.3)
    if 27.8 < t < 28.7: torch = 1.0 if rng.random() > 0.15 else 0.2   # the beam finds it

    ang = yaw + col_ang
    dx, dy = np.cos(ang), np.sin(ang)
    px = cx_ + dx[:, None] * steps[None]
    py = cy_ + dy[:, None] * steps[None]
    gx, gy = cell_of(px, py)
    cell = grid[gx, gy]
    hit = cell > 0
    idx = np.where(hit.any(1), hit.argmax(1), len(steps) - 1)
    dist = steps[idx]
    perp = dist * np.cos(col_ang)
    kind = cell[cols, idx]
    hx, hy = px[cols, idx - 1], py[cols, idx - 1]

    img = np.zeros((H, W, 3), np.float32)
    wall_top = horizon - (CEIL - EYE) * FOCAL / perp
    wall_bot = horizon + EYE * FOCAL / perp
    R = rows[:, None].astype(np.float32)
    is_wall = (R >= wall_top[None]) & (R <= wall_bot[None])
    # wall z for each pixel
    z_wall = EYE + (horizon - R) * perp[None] / FOCAL
    base = np.zeros((W, 3), np.float32)
    for k, c in COLORS.items(): base[kind == k] = c
    va = np.arctan((horizon - R - bob) / FOCAL)
    ha = col_ang[None]
    cone = np.exp(-((ha ** 2 + va ** 2) / 0.075)) * 1.6 + np.exp(-((ha ** 2 + va ** 2) / 0.5)) * 0.15
    # floor / ceiling distances
    below = R > horizon
    fdist = np.where(below, EYE * FOCAL / np.maximum(R - horizon, 0.5), (CEIL - EYE) * FOCAL / np.maximum(horizon - R, 0.5)) / np.cos(col_ang)[None]
    fdist = np.minimum(fdist, 4000)
    fx = cx_ + dx[None] * fdist
    fy = cy_ + dy[None] * fdist
    fz = np.where(below, 0.0, CEIL)
    d_all = np.where(is_wall, dist[None], fdist)
    x_all = np.where(is_wall, hx[None], fx)
    y_all = np.where(is_wall, hy[None], fy)
    z_all = np.where(is_wall, z_wall, fz)
    lit = light_at(x_all, y_all, z_all, lscale)
    torch_i = torch * cone / (1.0 + (d_all / 240.0) ** 2) * 1.1
    albedo = np.where(is_wall[..., None], base[None], np.where(below[..., None], np.array([0.12, 0.12, 0.11]), np.array([0.16, 0.16, 0.15])))
    warm = np.array([1.0, 0.9, 0.75], np.float32)
    col = albedo * (lit * 0.8 + torch_i[..., None] * warm + 0.006)
    # fog
    fog = 1 - np.exp(-d_all / 1700.0)
    col = col * (1 - fog[..., None]) + np.array([0.01, 0.012, 0.016]) * fog[..., None] + (torch_i * 0.02 * fog)[..., None]
    img = col

    # --- the figure: a distant silhouette mid-corridor, then the stalker right behind you
    def figure(sx, sy, half_w, height, darkness, arms=False):
        rx, ry = sx - cx_, sy - cy_
        sa = math.atan2(ry, rx) - yaw
        sa = (sa + math.pi) % (2 * math.pi) - math.pi
        sd = math.hypot(rx, ry) * math.cos(sa)
        if sd < 40 or abs(sa) > FOV:
            return
        scol = W / 2 + math.tan(sa) * FOCAL
        hw = half_w * FOCAL / sd
        aw = (half_w * 2.6 if arms else half_w) * FOCAL / sd
        top = horizon - (height - EYE) * FOCAL / sd
        bot = horizon + EYE * FOCAL / sd
        for c in range(max(int(scol - aw), 0), min(int(scol + aw) + 1, W)):
            if perp[c] <= sd:
                continue
            u = abs(c - scol) / max(hw, 1e-3)
            if u < 0.5:            # head + body
                r0 = top
            elif u < 1.0:          # shoulders
                r0 = top + (bot - top) * 0.13
            else:                  # long arms hanging past the knees
                r0, b1 = top + (bot - top) * 0.16, top + (bot - top) * 0.82
                img[max(int(r0), 0):max(int(b1), 0), c] *= darkness
                continue
            img[max(int(r0), 0):max(int(bot), 0), c] *= darkness
    if 20.0 < t < 23.0:
        figure(2550.0, -10.0, 26.0, 205.0, 0.04)
    if t > 27.7:
        figure(1000.0, -30.0, 22.0, 225.0, 0.02, arms=True)
    # --- tone map + VHS stack
    img = img / (1 + img)
    img = np.clip(img * 1.35, 0, 1)
    img = img ** (1 / 2.2)
    y_, x_ = np.mgrid[0:H, 0:W]
    vig = 1 - 0.55 * (((x_ - W / 2) / (W / 2)) ** 2 + ((y_ - H / 2) / (H / 2)) ** 2) / 2
    img *= vig[..., None]
    stress = min(1.0, max(0.0, (t - 17) / 10))
    shift = 1 + int(3 * stress)
    img[..., 0] = np.roll(img[..., 0], shift, 1)
    img[..., 2] = np.roll(img[..., 2], -shift, 1)
    img += rng.normal(0, 0.022 + 0.03 * stress, (H, W, 1))
    img[::3] *= 0.9
    if rng.random() < 0.02 + 0.15 * stress:
        b = rng.integers(0, H - 12); h = rng.integers(2, 10)
        img[b:b + h] = np.roll(img[b:b + h], rng.integers(-20, 20), 1) + 0.06
    return np.clip(img, 0, 1)

# ----------------------------------------------------------------- overlays
def font(size, mono=False):
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf" if mono else "/usr/share/fonts/opentype/inter/Inter-Thin.otf"
    try: return ImageFont.truetype(p, size)
    except OSError: return ImageFont.load_default()

UP = 1280 / W
F_MONO = font(22, True); F_SMALL = font(18, True)
F_TITLE = font(96); F_SUB = font(30); F_CARD = font(52)

CARDS = [  # start, end, text, size
    (9.0, 12.5, "It hunts by sound.", F_CARD),
    (13.0, 16.5, "Your footsteps. Your doors.\nYour voice.", F_CARD),
    (29.5, 32.5, "One of you is its voice.", F_CARD),
]

def overlay(frame, t):
    im = Image.fromarray((frame * 255).astype(np.uint8)).resize((1280, 720), Image.BILINEAR)
    d = ImageDraw.Draw(im)
    a = lambda v: int(255 * max(0.0, min(1.0, v)))
    if 0.5 < t < 4.2:
        al = min((t - 0.5) / 1.0, (4.2 - t) / 0.6)
        d.text((640, 330), "HOLLOW SIGNAL", font=F_TITLE, anchor="mm", fill=(230, 226, 215, a(al)))
        d.text((640, 410), "co-op proximity-voice horror  ·  Unreal Engine 5 vertical slice", font=F_SUB, anchor="mm", fill=(180, 176, 168, a(al * 0.8)))
    if 4.0 < t < 29.0:
        tape = int(t - 4)
        if (t % 1.4) < 0.9: d.ellipse((40, 38, 54, 52), fill=(220, 20, 20))
        d.text((64, 34), f"REC  00:{tape // 60:02d}:{tape % 60:02d}", font=F_MONO, fill=(220, 220, 210))
        batt = "|||" if t < 24 else ("||" if t < 27 else "|")
        d.text((40, 660), f"BATT [{batt:<4}]", font=F_MONO, fill=(220, 220, 210) if t < 27 else (230, 80, 60))
        # mic meter (it hears you): a whispered line spikes at 14s
        lvl = 0.12 + 0.05 * math.sin(t * 7) + (0.55 if 14.0 < t < 15.2 else 0)
        d.text((1080, 652), "MIC", font=F_SMALL, fill=(220, 220, 210))
        d.rectangle((1130, 662, 1240, 666), fill=(80, 80, 80))
        d.rectangle((1130, 662, 1130 + int(110 * lvl), 666), fill=(230, 60, 40) if lvl > 0.22 else (220, 220, 210))
        d.line((1130 + 24, 657, 1130 + 24, 671), fill=(230, 60, 40))
    for s, e, txt, f in CARDS:
        if s < t < e:
            al = min((t - s) / 0.7, (e - t) / 0.7)
            d.multiline_text((640, 360 if t > 29 else 560), txt, font=f, anchor="mm", align="center", fill=(235, 232, 222, a(al)))
    if 32.6 < t:
        al = min((t - 32.6) / 1.0, 1.0)
        d.text((640, 320), "HOLLOW SIGNAL", font=F_TITLE, anchor="mm", fill=(230, 226, 215, a(al)))
        d.text((640, 400), "AI stalker  ·  real-mic voice detection  ·  proximity chat  ·  a traitor among you", font=F_SUB, anchor="mm", fill=(180, 176, 168, a(al * 0.85)))
    d.text((1240, 30), "PREVIS · software render of the slice layout · not UE5 footage", font=F_SMALL, anchor="ra", fill=(150, 150, 145))
    return im

# ------------------------------------------------------------------ soundtrack
SR = 48000
N = int(DUR * SR)
tt = np.arange(N) / SR
mix = np.zeros(N, np.float64)

def lp_fast(x, a):
    # exponential smoothing via FFT convolution with an exponential kernel (fast)
    n = int(min(len(x), 6.0 / a))
    k = a * (1 - a) ** np.arange(n)
    return np.convolve(x, k)[:len(x)]

noise = rng.uniform(-1, 1, N)
# drone (UHollowSynthWave::Drone)
I = np.clip((tt - 8) / 20, 0, 1)
lfo = 0.65 + 0.35 * np.sin(2 * np.pi * 0.06 * tt)
drone = 0.45 * np.sin(2 * np.pi * 36 * tt) + 0.35 * np.sin(2 * np.pi * 36.6 * tt) + (0.1 + 0.2 * I) * np.sin(2 * np.pi * 54 * tt)
drone += 0.05 * I * np.sin(2 * np.pi * 233.1 * tt) * np.sin(2 * np.pi * 0.31 * tt)
drone += (0.6 + 1.6 * I) * lp_fast(noise, 0.015) * 3
drone *= lfo * 0.42 * np.clip(tt / 4, 0, 1) * np.where(tt > 29.0, np.clip(1 - (tt - 29.0) * 0.6, 0, 1), 1)
mix += drone * 0.8

def place(sig, t0, gain=1.0):
    i = int(t0 * SR)
    if i >= N: return
    n = min(len(sig), N - i); mix[i:i + n] += sig[:n] * gain

def footstep(pitch=1.0):
    n = int(0.4 * SR / pitch); x = np.arange(n) / SR * pitch
    g = lp_fast(rng.uniform(-1, 1, n), 0.35)
    return (np.sin(2 * np.pi * 68 * x) * np.exp(-x * 28) * 0.75 + g * np.exp(-x * 42) * 0.9) * 0.9

def knock(pitch=1.0):
    n = int(1.4 * SR / pitch); x = np.arange(n) / SR * pitch; s = np.zeros(n)
    for h in (0, 0.34, 0.63):
        u = x - h; m = (u >= 0) & (u < 0.4)
        s[m] += (np.sin(2 * np.pi * 92 * u[m]) * 0.8 + rng.uniform(-1, 1, m.sum()) * 0.35) * np.exp(-u[m] * 30)
    return s

def stinger():
    n = int(3.6 * SR); x = np.arange(n) / SR
    env = np.minimum(1, x / 0.03) * np.exp(-x * 0.95)
    cl = 0.25 * sum(np.sin(2 * np.pi * f * x) for f in (196, 207.7, 277.2, 415.3)) * (0.7 + 0.3 * np.sin(2 * np.pi * 7.3 * x))
    air = lp_fast(rng.uniform(-1, 1, n), 0.09) * 2.2 * np.exp(-x * 1.4)
    sub = np.sin(2 * np.pi * 31 * x) * np.exp(-x * 1.8) * 0.7
    return (cl * 0.6 + air + sub) * env * 0.8

def whisper():
    n = int(2.6 * SR); x = np.arange(n) / SR
    env = np.sin(np.pi * x / 2.6)
    syl = 0.5 + 0.5 * np.sin(2 * np.pi * 4.4 * x + 1.7 * np.sin(2 * np.pi * 1.3 * x))
    a = lp_fast(rng.uniform(-1, 1, n), 0.6); b = lp_fast(a, 0.12)
    return (a - b) * env * syl * 1.1

def creak():
    n = int(1.9 * SR); x = np.arange(n) / SR
    f = 110 + 30 * np.sin(2 * np.pi * 0.55 * x)
    ph = np.cumsum(f / SR) % 1.0
    p = np.where(ph < 0.12, 1.0, -0.14)
    a = lp_fast(p, 0.22); b = lp_fast(a, 0.02)
    return (a - b) * np.sin(np.pi * x / 1.9) ** 1.5 * 0.75

# player footsteps synced with the camera walk cycle
for t0 in np.arange(4.3, 19.0, 0.55): place(footstep(np.random.uniform(0.92, 1.08)), t0, 0.28)
for t0 in np.arange(26.1, 29.0, 0.33): place(footstep(1.05), t0, 0.42)
place(knock(0.9), 7.0, 0.55)                # distant knock from the far end (scare trigger #1)
place(creak(), 11.4, 0.35)                  # a door somewhere
place(whisper(), 22.9, 0.55)                # the figure dissolves
place(stinger(), 23.0, 0.35)
place(knock(0.55), 26.4, 0.9)               # it shoulders a door open
for i, t0 in enumerate(np.arange(27.0, 29.0, 0.42)): place(footstep(0.55), t0, 0.5 + 0.12 * i)   # heavy steps closing in
place(stinger(), 29.0, 0.6)
# heartbeat ramps with stress (UHollowSynthWave::Heartbeat)
stress = np.clip((tt - 15) / 13, 0, 1) * (tt < 29.2)
bpm = 56 + 84 * stress
phase = np.cumsum(bpm / 60 / SR)
local = (phase % 1.0) / (bpm / 60)
beat = lambda u: np.where(u >= 0, np.sin(2 * np.pi * 46 * u) * np.exp(-u * 15), 0)
hb = (beat(local) + 0.62 * beat(local - 0.27)) * (0.04 + 0.96 * stress ** 2)
mix += hb * 0.9
# static crackle near the end (entity aura)
st = lp_fast(noise, 0.55) * 0.25 * np.clip((tt - 25) / 3, 0, 1) * (tt < 29.1)
mix += st
mix = np.tanh(mix * 1.2) * 0.8

wav_path = os.path.join(OUT, "teaser_audio.wav")
with wave.open(wav_path, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1) * 32000).astype(np.int16).tobytes())

# ------------------------------------------------------------------ video
mp4 = os.path.join(OUT, "HollowSignal_Previs_Teaser.mp4")
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1280x720", "-r", str(FPS), "-i", "-",
                       "-i", wav_path, "-c:v", "libx264", "-preset", "medium", "-crf", "25", "-pix_fmt", "yuv420p",
                       "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", mp4], stdin=subprocess.PIPE)
for f in range(NF):
    t = f / FPS
    if t < 4.0 or t > 29.0:
        frame = np.clip(rng.normal(0.02, 0.02, (H, W, 3)), 0, 1).astype(np.float32)
    else:
        frame = render(t)
    im = overlay(frame, t)
    if f in (int(8 * FPS), int(16 * FPS), int(21.5 * FPS), int(28.2 * FPS), int(33 * FPS)):
        im.save(os.path.join(OUT, f"teaser_frame_{f:04d}.png"))
    ff.stdin.write(im.tobytes())
ff.stdin.close(); ff.wait()
os.remove(wav_path)
print("wrote", mp4)
