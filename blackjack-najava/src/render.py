"""Black Jack SAMP — TikTok najava 1080x1920 @ 60fps.

Usage: python3 render.py <scratch_dir> <out_video_noaudio.mp4> [start_s end_s]
"""
import sys, json, math, subprocess, os
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

S = sys.argv[1]
OUT = sys.argv[2]
W, H, FPS = 1080, 1920, 60
VO_OFF = 1.6
TOTAL = 46.2
NF = int(round(TOTAL * FPS))
F0, F1 = 0, NF
if len(sys.argv) > 4:
    F0, F1 = int(float(sys.argv[3]) * FPS), int(float(sys.argv[4]) * FPS)

FONT = '/usr/share/fonts/opentype/inter/Inter-Black.otf'
FONT_XB = '/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf'
BLUE = (79, 179, 255)       # accent (RGB)
BRAND = (61, 140, 196)
NAVY = (14, 22, 38)
GAME = os.path.join(S, 'dl', 'game.mkv')
rng = np.random.default_rng(42)

# ---------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease_out_cubic(x): x = clamp(x); return 1 - (1 - x) ** 3
def ease_in_cubic(x): x = clamp(x); return x ** 3
def ease_out_back(x, s=1.9):
    x = clamp(x); x -= 1; return x * x * ((s + 1) * x + s) + 1
def ease_out_elastic(x):
    x = clamp(x)
    if x in (0, 1): return x
    return 2 ** (-10 * x) * math.sin((x * 10 - 0.75) * (2 * math.pi / 3)) + 1

# ---------------------------------------------------------------- compositing (frames are RGB uint8)
def over(dst, src_rgba, x, y, alpha=1.0):
    """Alpha-composite RGBA uint8 array onto dst at top-left (x,y), in place."""
    if alpha <= 0.003: return
    h, w = src_rgba.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x1 <= x0 or y1 <= y0: return
    s = src_rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[..., 3:4].astype(np.float32) * (alpha / 255.0)
    d = dst[y0:y1, x0:x1]
    d[:] = (s[..., :3] * a + d * (1 - a)).astype(np.uint8)

def add_glow(dst, src_rgba, x, y, alpha=1.0):
    """Additive blend (for light rays / glows)."""
    if alpha <= 0.003: return
    h, w = src_rgba.shape[:2]
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x1 <= x0 or y1 <= y0: return
    s = src_rgba[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    a = s[..., 3:4] / 255.0 * alpha
    d = dst[y0:y1, x0:x1].astype(np.float32)
    dst[y0:y1, x0:x1] = np.clip(d + s[..., :3] * a, 0, 255).astype(np.uint8)

def scaled(rgba, sc, angle=0.0):
    if abs(sc - 1) < 1e-3 and abs(angle) < 1e-3: return rgba
    h, w = rgba.shape[:2]
    nw, nh = max(2, int(w * sc)), max(2, int(h * sc))
    r = cv2.resize(rgba, (nw, nh), interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_LINEAR)
    if abs(angle) > 1e-3:
        d = int(math.hypot(nw, nh)) + 4
        pad = np.zeros((d, d, 4), np.uint8)
        pad[(d - nh) // 2:(d - nh) // 2 + nh, (d - nw) // 2:(d - nw) // 2 + nw] = r
        M = cv2.getRotationMatrix2D((d / 2, d / 2), angle, 1.0)
        r = cv2.warpAffine(pad, M, (d, d), flags=cv2.INTER_LINEAR)
    return r

def over_center(dst, rgba, cx, cy, sc=1.0, alpha=1.0, angle=0.0, additive=False):
    r = scaled(rgba, sc, angle)
    h, w = r.shape[:2]
    (add_glow if additive else over)(dst, r, cx - w / 2, cy - h / 2, alpha)

def pil2np(im): return np.array(im.convert('RGBA'))

# ---------------------------------------------------------------- assets
logo = Image.open(os.path.join(S, 'logo.png')).convert('RGBA')

def logo_at(h):
    w = int(logo.width * h / logo.height)
    return logo.resize((w, h), Image.LANCZOS)

def glow_of(im, color, radius, grow=1.0):
    a = im.split()[3]
    g = Image.new('RGBA', im.size, color + (0,))
    pad = radius * 3
    big = Image.new('L', (im.width + pad * 2, im.height + pad * 2), 0)
    big.paste(a, (pad, pad))
    big = big.filter(ImageFilter.GaussianBlur(radius))
    big = big.point(lambda v: min(255, int(v * grow)))
    out = Image.new('RGBA', big.size, color + (0,))
    out.putalpha(big)
    return out

LOGO_BIG = logo_at(560)
LOGO_BIG_NP = pil2np(LOGO_BIG)
LOGO_BIG_GLOW = pil2np(glow_of(LOGO_BIG, BLUE, 40, 1.6))
LOGO_MID = logo_at(520)
LOGO_MID_NP = pil2np(LOGO_MID)
LOGO_MID_GLOW = pil2np(glow_of(LOGO_MID, BLUE, 34, 1.6))
LOGO_SM = logo_at(170)
LOGO_SM_NP = pil2np(LOGO_SM)
LOGO_SM_GLOW = pil2np(glow_of(LOGO_SM, BLUE, 14, 1.8))

# light rays
def make_rays(size=1500, n=18):
    im = Image.new('L', (size, size), 0)
    d = ImageDraw.Draw(im)
    c = size / 2
    for i in range(n):
        a0 = i * 2 * math.pi / n
        a1 = a0 + math.pi / n * 0.55
        pts = [(c, c), (c + math.cos(a0) * size, c + math.sin(a0) * size),
               (c + math.cos(a1) * size, c + math.sin(a1) * size)]
        d.polygon(pts, fill=255)
    im = im.filter(ImageFilter.GaussianBlur(6))
    yy, xx = np.mgrid[0:size, 0:size]
    r = np.hypot(xx - c, yy - c) / c
    fall = np.clip(1 - r, 0, 1) ** 1.6
    a = (np.array(im, np.float32) * fall).astype(np.uint8)
    out = np.zeros((size, size, 4), np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = BLUE
    out[..., 3] = a
    return out
RAYS = make_rays()

def make_ring(size=900, thick=18):
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([thick, thick, size - thick, size - thick], outline=(200, 235, 255, 255), width=thick)
    return pil2np(im.filter(ImageFilter.GaussianBlur(3)))
RING = make_ring()

# vignette (float multiplier)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
vr = np.hypot((xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2))
VIGN = np.clip(1.0 - 0.42 * np.clip(vr - 0.45, 0, None) ** 1.5, 0.35, 1)[..., None]
# top/bottom dark gradient for legibility
grad = np.ones((H, 1, 1), np.float32)
grad[:380, 0, 0] = np.linspace(0.55, 1, 380)
grad[H - 600:, 0, 0] = np.linspace(1, 0.55, 600)
VIGN = (VIGN * grad).astype(np.float32)

# color grade LUT: contrast + cool winter tint
x = np.arange(256, dtype=np.float32) / 255
curve = np.clip(0.5 + (x - 0.5) * 1.14, 0, 1)
LUT_R = np.clip(curve * 0.94 * 255, 0, 255).astype(np.uint8)
LUT_G = np.clip((curve * 0.99 + 0.005) * 255, 0, 255).astype(np.uint8)
LUT_B = np.clip((curve * 1.0 + 0.05 * (1 - curve)) * 255 + 6, 0, 255).astype(np.uint8)

def grade(fr):
    fr[..., 0] = LUT_R[fr[..., 0]]
    fr[..., 1] = LUT_G[fr[..., 1]]
    fr[..., 2] = LUT_B[fr[..., 2]]
    return (fr * VIGN).astype(np.uint8)

# ---------------------------------------------------------------- snow
NSNOW = 170
snow = {
    'x': rng.uniform(0, W, NSNOW), 'y0': rng.uniform(0, H, NSNOW),
    'r': rng.choice([2, 3, 3, 4, 5, 7, 9], NSNOW), 'sp': rng.uniform(90, 260, NSNOW),
    'sw': rng.uniform(10, 45, NSNOW), 'ph': rng.uniform(0, 6.28, NSNOW), 'fq': rng.uniform(0.5, 1.6, NSNOW),
}
snow['sp'] *= snow['r'] / 5.0 + 0.4  # parallax: bigger = closer = faster

def draw_snow(fr, t, strength=1.0):
    ov = fr.copy()
    ys = (snow['y0'] + snow['sp'] * t) % (H + 40) - 20
    xs = snow['x'] + snow['sw'] * np.sin(snow['fq'] * t + snow['ph']) + 25 * t
    xs = xs % (W + 40) - 20
    for x_, y_, r_ in zip(xs, ys, snow['r']):
        cv2.circle(ov, (int(x_), int(y_)), int(r_), (245, 250, 255), -1, cv2.LINE_AA)
    cv2.addWeighted(ov, 0.75 * strength, fr, 1 - 0.75 * strength, 0, fr)

# ---------------------------------------------------------------- text rendering
def text_img(text, size, fill=(255, 255, 255), stroke=0, stroke_fill=(0, 0, 0), font=FONT, shadow=True, track=0):
    f = ImageFont.truetype(font, size)
    tmp = Image.new('RGBA', (10, 10))
    d = ImageDraw.Draw(tmp)
    if track:
        widths = [d.textlength(ch, font=f) for ch in text]
        tw = int(sum(widths) + track * (len(text) - 1))
    else:
        tw = int(d.textlength(text, font=f))
    asc, desc = f.getmetrics()
    pad = stroke + 30
    im = Image.new('RGBA', (tw + pad * 2, asc + desc + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    def put(dr, xy, col, sw=0, sf=None):
        if track:
            xx = xy[0]
            for ch, wch in zip(text, widths):
                dr.text((xx, xy[1]), ch, font=f, fill=col, stroke_width=sw, stroke_fill=sf)
                xx += wch + track
        else:
            dr.text(xy, text, font=f, fill=col, stroke_width=sw, stroke_fill=sf)
    if shadow:
        sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
        put(ImageDraw.Draw(sh), (pad + 6, pad + 10), (0, 0, 0, 170), stroke, (0, 0, 0, 170))
        sh = sh.filter(ImageFilter.GaussianBlur(8))
        im.alpha_composite(sh)
    put(d, (pad, pad), fill, stroke, stroke_fill)
    return im

# ---------------------------------------------------------------- captions
FIX = {'zvamično': 'zvanično', 'registruvati': 'registrovati', 'posjetiti': 'posetiti'}
words = json.load(open(os.path.join(S, 'words.json')))
W_ = []
for w, a, b in words:
    w = w.strip()
    key = w.lower().strip('.,!?')
    if key in FIX:
        w = w.lower().replace(key, FIX[key])
    W_.append([w, a + VO_OFF, b + VO_OFF])

chunks = []
cur = []
for i, (w, a, b) in enumerate(W_):
    if cur:
        gap = a - cur[-1][2]
        chars = sum(len(x[0]) for x in cur) + len(w)
        if len(cur) >= 3 or gap > 0.28 or chars > 17 or cur[-1][0][-1] in '.,!?':
            chunks.append(cur); cur = []
    cur.append([w, a, b])
if cur: chunks.append(cur)
for i, c in enumerate(chunks):
    st = c[0][1]
    en = chunks[i + 1][0][1] if i + 1 < len(chunks) else c[-1][2] + 0.5
    if en - c[-1][2] > 0.6: en = c[-1][2] + 0.4
    c.append((st, en))

CAP_SIZE = 96
CAP_Y = 1250
cap_cache = {}

def cap_word_img(word, active):
    key = (word, active)
    if key not in cap_cache:
        w = word.upper().rstrip(',')
        col = BLUE + (255,) if active else (255, 255, 255, 255)
        cap_cache[key] = pil2np(text_img(w, CAP_SIZE, col, stroke=11, stroke_fill=(5, 10, 20, 255)))
    return cap_cache[key]

def draw_captions(fr, t):
    for c in chunks:
        st, en = c[-1]
        if not (st <= t < en): continue
        ws = c[:-1]
        age = t - st
        pop = ease_out_back(age / 0.16, 2.2) if age < 0.16 else 1.0
        sc_chunk = 0.55 + 0.45 * pop
        fade_out = clamp((en - t) / 0.06)
        imgs = []
        for k, (w, a, b) in enumerate(ws):
            nxt = ws[k + 1][1] if k + 1 < len(ws) else 1e9
            imgs.append((cap_word_img(w, a <= t < nxt), a))
        # layout: wrap into max 2 lines width 980
        gap = -30
        widths = [im.shape[1] for im, _ in imgs]
        lines, line, lw = [], [], 0
        for (im, a), wd in zip(imgs, widths):
            if line and lw + wd + gap > 1000:
                lines.append(line); line, lw = [], 0
            line.append((im, a)); lw += wd + gap
        if line: lines.append(line)
        lh = imgs[0][0].shape[0] - 40
        y = CAP_Y - (len(lines) * lh) / 2
        for ln in lines:
            tw = sum(im.shape[1] for im, _ in ln) + gap * (len(ln) - 1)
            x = W / 2 - tw / 2 * sc_chunk
            for im, a in ln:
                wa = t - a
                bump = 1.0
                if 0 <= wa < 0.18:
                    bump = 1 + 0.14 * math.sin(math.pi * wa / 0.18)
                s = sc_chunk * bump
                w_ = im.shape[1] * sc_chunk
                over_center(fr, im, x + w_ / 2, y + lh / 2, s, fade_out)
                x += (im.shape[1] + gap) * sc_chunk
            y += lh
        break

# ---------------------------------------------------------------- info cards
def make_card(label, title, sub=None, icon=None, width=900):
    f_l = ImageFont.truetype(FONT_XB, 38)
    ts = 84
    while ImageDraw.Draw(Image.new('L', (4, 4))).textlength(title, font=ImageFont.truetype(FONT, ts)) > width - 120:
        ts -= 2
    f_t = ImageFont.truetype(FONT, ts)
    f_s = ImageFont.truetype(FONT_XB, 40)
    h = 70 + 100 + (60 if sub else 0) + 40
    pad = 40
    im = Image.new('RGBA', (width + pad * 2, h + pad * 2), (0, 0, 0, 0))
    # shadow
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad + 8, pad + 14, pad + width + 8, pad + h + 14], 34, fill=(0, 0, 0, 160))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    # gradient panel
    g = np.zeros((h, width, 4), np.uint8)
    tt = np.linspace(0, 1, width)[None, :, None]
    c0 = np.array([12, 24, 44], np.float32); c1 = np.array([28, 78, 128], np.float32)
    g[..., :3] = (c0 * (1 - tt) + c1 * tt).astype(np.uint8)
    g[..., 3] = 235
    panel = Image.fromarray(g, 'RGBA')
    m = Image.new('L', (width, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, width - 1, h - 1], 34, fill=255)
    pm = Image.new('RGBA', (width, h), (0, 0, 0, 0)); pm.paste(panel, (0, 0), m)
    im.alpha_composite(pm, (pad, pad))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([pad, pad, pad + width, pad + h], 34, outline=BLUE + (255,), width=5)
    # accent bar
    d.rounded_rectangle([pad + 34, pad + 40, pad + 44, pad + h - 40], 5, fill=BLUE + (255,))
    x0 = pad + 72
    d.text((x0, pad + 34), label, font=f_l, fill=BLUE + (255,))
    d.text((x0, pad + 80), title, font=f_t, fill=(255, 255, 255, 255))
    if sub:
        d.text((x0, pad + 186), sub, font=f_s, fill=(200, 225, 245, 255))
    return pil2np(im)

CARDS = [
    # (start, end, y, img)
    (5.4, 10.4, 560, make_card('BLACK JACK SAMP', 'USKORO OTVARANJE', 'Potpuno novo roleplay iskustvo')),
    (11.2, 18.4, 560, make_card('NAJVEĆI UPDATE DO SADA', 'NOVI SISTEMI', 'Pregršt noviteta i mogućnosti')),
    (19.0, 25.4, 560, make_card('ZVANIČNO OTVARANJE', '04. DECEMBAR', 'u 20:00 časova')),
    (25.6, 29.0, 560, make_card('UCP PORTAL', 'REGISTRUJ NALOG', 'Pripremi se za početak')),
    (29.2, 35.4, 560, make_card('BONUS ZA RANU REGISTRACIJU', '$ NOVAC + KUTIJE', 'Black Jack kutije na poklon')),
]

def draw_cards(fr, t):
    for st, en, y, img in CARDS:
        if not (st <= t < en): continue
        a, b = t - st, en - t
        h, w = img.shape[:2]
        if a < 0.5:
            p = ease_out_back(a / 0.5, 1.6)
            x = -w + (W / 2 - w / 2 + w) * p
            alpha = clamp(a / 0.15)
            rot = (1 - p) * 6
        elif b < 0.35:
            p = ease_in_cubic(1 - b / 0.35)
            x = W / 2 - w / 2 + p * (W + 100)
            alpha = 1 - p * 0.5
            rot = -p * 4
        else:
            x = W / 2 - w / 2; alpha = 1; rot = 0
        fy = y + 6 * math.sin(t * 2.4)
        card = img
        # shine sweep at 0.55s after start
        sa = a - 0.55
        if 0 <= sa < 0.6:
            card = img.copy()
            band_x = -200 + (w + 400) * (sa / 0.6)
            xx = np.arange(w)[None, :] + np.arange(h)[:, None] * 0.35
            band = np.clip(1 - np.abs(xx - band_x) / 70, 0, 1) * 0.55
            rgb = card[..., :3].astype(np.float32)
            rgb += (255 - rgb) * band[..., None]
            card[..., :3] = rgb.astype(np.uint8)
        if rot:
            over_center(fr, card, x + w / 2, fy + h / 2, 1.0, alpha, rot)
        else:
            over(fr, card, x, fy, alpha)

# ---------------------------------------------------------------- watermark
def draw_watermark(fr, t, alpha=1.0):
    if alpha <= 0: return
    bob = 5 * math.sin(t * 2.0)
    pulse = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 3.0))
    cx, cy = 120, 250 + bob
    over_center(fr, LOGO_SM_GLOW, cx, cy, 1.0, alpha * pulse, additive=True)
    over_center(fr, LOGO_SM_NP, cx, cy, 1.0 + 0.015 * math.sin(t * 3.0), alpha)

# ---------------------------------------------------------------- scenes
# (start_out, end_out, src_start, zoom_from, zoom_to, pan, transition_in)
SCENES = [
    (3.4, 6.8, 4.0, 1.18, 1.02, 0.00, 'zoom'),
    (6.8, 10.6, 18.0, 1.00, 1.15, -0.25, 'whip'),
    (10.6, 14.2, 25.0, 1.15, 1.00, 0.25, 'glitch'),
    (14.2, 18.5, 31.0, 1.02, 1.18, 0.00, 'spin'),
    (18.5, 21.8, 43.0, 1.15, 1.00, 0.30, 'flash'),
    (21.8, 25.2, 48.0, 1.00, 1.14, -0.30, 'whip'),
    (25.2, 28.8, 52.0, 1.18, 1.02, 0.00, 'zoom'),
    (28.8, 32.4, 56.5, 1.00, 1.15, 0.20, 'glitch'),
    (32.4, 35.6, 61.0, 1.14, 1.00, -0.20, 'whip'),
    (35.6, 39.0, 64.5, 1.00, 1.16, 0.00, 'spin'),
]
INTRO_END = 3.4
END_START = 39.0
SRC_W, SRC_H = 1152, 1944   # pre-scaled source crop (640x1080 center of 1920x1080)

TMASK = np.load(os.path.join(S, 'textmask3.npy'))[:, 40:]   # region y 795..855, x 640..1080 of source
MY0 = 795
def clean(fr640):
    fr = fr640.copy()
    mh, mw = TMASK.shape
    reg = np.ascontiguousarray(fr[MY0 - 10:MY0 + mh + 10, 0:mw + 10])
    m = np.zeros(reg.shape[:2], np.uint8); m[10:10 + mh, 0:mw] = TMASK
    fr[MY0 - 10:MY0 + mh + 10, 0:mw + 10] = cv2.inpaint(reg, m, 9, cv2.INPAINT_NS)
    return cv2.resize(fr, (SRC_W, SRC_H), interpolation=cv2.INTER_CUBIC)

class Clip:
    def __init__(self, src, dur, blur=False):
        self.raw = not blur
        vf = 'crop=640:1080:640:0'
        if blur:
            vf = 'crop=640:1080:640:0,scale=%d:%d,gblur=sigma=12,scale=%d:%d' % (SRC_W // 4, SRC_H // 4, SRC_W, SRC_H)
        self.p = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', str(src), '-i', GAME, '-t', str(dur + 0.5),
                                   '-vf', vf + ',fps=60', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
                                  stdout=subprocess.PIPE, bufsize=SRC_W * SRC_H * 3 * 2)
        self.last = None
    def next(self):
        if self.raw:
            b = self.p.stdout.read(640 * 1080 * 3)
            if len(b) == 640 * 1080 * 3:
                self.last = clean(np.frombuffer(b, np.uint8).reshape(1080, 640, 3))
            return self.last
        b = self.p.stdout.read(SRC_W * SRC_H * 3)
        if len(b) == SRC_W * SRC_H * 3:
            self.last = np.frombuffer(b, np.uint8).reshape(SRC_H, SRC_W, 3)
        return self.last
    def close(self):
        try: self.p.kill()
        except Exception: pass

def view(src, zoom, pan):
    """crop a 9:16 window from the pre-scaled source with zoom (>=1) and pan (-1..1)."""
    cw = SRC_H * 9 / 16 / zoom
    ch = SRC_H / zoom
    maxoff = (SRC_W - cw) / 2
    cx = SRC_W / 2 + pan * maxoff
    x0 = cx - cw / 2; y0 = SRC_H / 2 - ch / 2
    M = np.array([[W / cw, 0, -x0 * W / cw], [0, H / ch, -y0 * H / ch]], np.float32)
    return cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

# scene frames are produced lazily but sequentially; keep clip handles per scene
clips = {}
def scene_frame(i, t):
    st, en, src, z0, z1, pan, _ = SCENES[i]
    want = int(round((t - st) * FPS))
    if i not in clips:
        # start a bit early so transitions before the cut have frames
        clips[i] = [Clip(max(0, src - 0.25), en - st + 0.6), -int(0.25 * FPS) - 1]
    c = clips[i]
    fr = c[0].last
    while c[1] < want:
        nf = c[0].next(); c[1] += 1
        if nf is not None: fr = nf
    if fr is None:
        fr = c[0].next()
    p = clamp((t - st) / (en - st))
    e = p * p * (3 - 2 * p)
    zoom = z0 + (z1 - z0) * e
    return view(fr, zoom, pan * (e - 0.5) * 1.0)

bg_clips = {}
def blurred_bg(key, src, t, t0, dur, zoom=1.1):
    if key not in bg_clips:
        bg_clips[key] = [Clip(src, dur, blur=True), -1]
    c = bg_clips[key]
    want = int((t - t0) * FPS)
    fr = c[0].last
    while c[1] < want:
        nf = c[0].next(); c[1] += 1
        if nf is not None: fr = nf
    if fr is None: fr = c[0].next()
    return view(fr, zoom + 0.05 * (t - t0) / dur, 0)

# ---------------------------------------------------------------- transitions
TW = 0.14  # half-window seconds

def fx_zoom(fr, p):
    # zoom blur: blend scaled copies
    acc = fr.astype(np.float32)
    n = 5
    for k in range(1, n):
        s = 1 + 0.06 * p * k
        M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, s)
        acc += cv2.warpAffine(fr, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    return (acc / n).astype(np.uint8)

def fx_spin(fr, p, sign):
    M = cv2.getRotationMatrix2D((W / 2, H / 2), sign * 14 * p, 1 + 0.25 * p)
    out = cv2.warpAffine(fr, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    return fx_zoom(out, p * 0.7)

def fx_whip(fr, p, sign):
    sh = int(sign * p * W * 0.45)
    out = np.roll(fr, sh, axis=1)
    k = int(5 + 120 * p) | 1
    return cv2.blur(out, (k, 1))

def fx_glitch(fr, p, seed):
    r = np.random.default_rng(seed)
    out = fr.copy()
    off = int(30 * p)
    out[..., 0] = np.roll(fr[..., 0], off, axis=1)
    out[..., 2] = np.roll(fr[..., 2], -off, axis=1)
    for _ in range(int(10 * p)):
        y = r.integers(0, H - 80); hh = r.integers(10, 90)
        out[y:y + hh] = np.roll(out[y:y + hh], int(r.integers(-120, 120) * p), axis=1)
    return out

def apply_transition(fr, kind, dt, seed):
    """dt in [-TW, TW]; negative = before cut (outgoing), positive = after (incoming)."""
    p = 1 - abs(dt) / TW
    p = p * p
    if kind == 'zoom':
        fr = fx_zoom(fr, p)
        M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, 1 + 0.18 * p)
        fr = cv2.warpAffine(fr, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    elif kind == 'spin':
        fr = fx_spin(fr, p, -1 if dt < 0 else 1)
    elif kind == 'whip':
        fr = fx_whip(fr, p, -1 if dt < 0 else 1)
    elif kind == 'glitch':
        fr = fx_glitch(fr, p, seed)
    elif kind == 'flash':
        fr = fx_zoom(fr, p * 0.5)
    return fr

def flash_amount(t):
    """white flash level for cuts that use flash + light flash on every cut."""
    best = 0
    for st, _, _, _, _, _, kind in SCENES:
        d = abs(t - st)
        if kind == 'flash' and d < 0.22: best = max(best, (1 - d / 0.22) ** 2)
        elif d < 0.08: best = max(best, 0.35 * (1 - d / 0.08))
    for tt_, dur, amp in ((0.42, 0.35, 1.0), (END_START, 0.3, 1.0)):
        d = t - tt_
        if -0.03 < d < dur: best = max(best, amp * (1 - clamp(d / dur)) ** 2)
    return best

def shake(t):
    """camera shake offsets (logo impact + cuts)."""
    amp = 0
    for tt_, dur, a in ((0.42, 0.5, 26), (END_START, 0.45, 20)):
        d = t - tt_
        if 0 <= d < dur: amp = max(amp, a * (1 - d / dur) ** 2)
    for st, *_ in SCENES:
        d = t - st
        if 0 <= d < 0.18: amp = max(amp, 10 * (1 - d / 0.18))
    if amp == 0: return 0, 0
    return amp * math.sin(t * 97.0), amp * math.cos(t * 83.0)

def shift(fr, dx, dy):
    if dx == 0 and dy == 0: return fr
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(fr, M, (W, H), borderMode=cv2.BORDER_REFLECT)

# ---------------------------------------------------------------- intro / outro texts
T_BLACKJACK = text_img('BLACK JACK', 150, (255, 255, 255, 255), stroke=8, stroke_fill=(5, 10, 20, 255), track=6)
T_BLACKJACK_NP = pil2np(T_BLACKJACK)
T_SAMP = pil2np(text_img('S A M P   R O L E P L A Y', 46, BLUE + (255,), stroke=4, stroke_fill=(5, 10, 20, 255)))
T_DATE = pil2np(text_img('4. DECEMBAR', 130, (255, 255, 255, 255), stroke=9, stroke_fill=(5, 10, 20, 255)))
T_TIME = pil2np(text_img('20:00h', 110, BLUE + (255,), stroke=8, stroke_fill=(5, 10, 20, 255)))
T_SEE = pil2np(text_img('VIDIMO SE NA OTVARANJU!', 66, (255, 255, 255, 255), stroke=6, stroke_fill=(5, 10, 20, 255)))
T_UCP = pil2np(text_img('REGISTRUJ SE NA UCP PORTALU', 44, (200, 228, 250, 255), stroke=4, stroke_fill=(5, 10, 20, 255)))

def letters_drop(fr, text, size, cx, cy, t0, t, col=(255, 255, 255, 255), stagger=0.045):
    """per-letter drop-in animation."""
    key = ('L', text, size, col)
    if key not in cap_cache:
        f = ImageFont.truetype(FONT, size)
        d = ImageDraw.Draw(Image.new('RGBA', (4, 4)))
        imgs = [(pil2np(text_img(ch, size, col, stroke=8, stroke_fill=(5, 10, 20, 255))), d.textlength(ch, font=f)) for ch in text]
        cap_cache[key] = imgs
    imgs = cap_cache[key]
    total = sum(wd for _, wd in imgs)
    x = cx - total / 2
    for i, (im, wd) in enumerate(imgs):
        a = t - t0 - i * stagger
        if a > 0:
            p = ease_out_back(a / 0.35, 2.4)
            y = cy - (1 - p) * 160
            over_center(fr, im, x + wd / 2, y, 0.6 + 0.4 * clamp(p, 0, 1.2), clamp(a / 0.12))
        x += wd

def draw_intro(fr, t):
    # rays
    ra = ease_out_cubic((t - 0.35) / 0.6)
    over_center(fr, RAYS, W / 2, 620, 1.0 + 0.1 * math.sin(t), 0.55 * ra, angle=t * 18, additive=True)
    # shockwave ring
    d = t - 0.42
    if 0 <= d < 0.6:
        p = ease_out_cubic(d / 0.6)
        over_center(fr, RING, W / 2, 620, 0.3 + 1.4 * p, (1 - p) * 0.9, additive=True)
    # logo slam: from huge & transparent to 1 with elastic
    a = t - 0.05
    if a > 0:
        if a < 0.37:
            p = ease_in_cubic(a / 0.37)
            sc = 3.2 - 2.2 * p; alpha = clamp(a / 0.2); rot = -12 * (1 - p)
        else:
            e = ease_out_elastic((a - 0.37) / 0.9)
            sc = 1.0 + 0.12 * (1 - e) * math.cos((a - 0.37) * 18) * math.exp(-(a - 0.37) * 3)
            alpha = 1; rot = 0
        sc *= 1 + 0.02 * math.sin(t * 2.6)
        over_center(fr, LOGO_BIG_GLOW, W / 2, 620, sc, alpha * (0.6 + 0.3 * math.sin(t * 4)), additive=True)
        over_center(fr, LOGO_BIG_NP, W / 2, 620, sc, alpha, rot)
    letters_drop(fr, 'BLACK JACK', 140, W / 2, 1000, 0.75, t)
    s = t - 1.35
    if s > 0:
        p = ease_out_cubic(s / 0.4)
        over_center(fr, T_SAMP, W / 2, 1100 + 20 * (1 - p), 1.0, p)

def draw_outro(fr, t):
    a = t - END_START
    over_center(fr, RAYS, W / 2, 560, 1.05, 0.5 * ease_out_cubic(a / 0.5), angle=t * 15, additive=True)
    if a < 0.6:
        p = ease_out_cubic(a / 0.6)
        over_center(fr, RING, W / 2, 560, 0.3 + 1.3 * p, (1 - p) * 0.9, additive=True)
    p = ease_out_back(a / 0.55, 2.0)
    sc = (0.2 + 0.8 * p) * (1 + 0.025 * math.sin(t * 2.4))
    over_center(fr, LOGO_MID_GLOW, W / 2, 560, sc, 0.6 + 0.3 * math.sin(t * 4), additive=True)
    over_center(fr, LOGO_MID_NP, W / 2, 560 + 8 * math.sin(t * 1.8), sc, clamp(a / 0.15))
    # date & time (above caption zone)
    d = a - 0.45
    if d > 0:
        p = ease_out_back(d / 0.45, 2.0)
        over_center(fr, T_DATE, W / 2 - (1 - clamp(p)) * 700, 905, 1.0, clamp(d / 0.2))
    d = a - 0.7
    if d > 0:
        p = ease_out_back(d / 0.45, 2.0)
        over_center(fr, T_TIME, W / 2 + (1 - clamp(p)) * 700, 1040, 1.0 + 0.04 * math.sin(t * 5), clamp(d / 0.2))
    # after the voice ends: closing lines in caption zone
    d = t - 43.35
    if d > 0:
        p = ease_out_back(d / 0.4, 2.0)
        over_center(fr, T_SEE, W / 2, 1250, 0.5 + 0.5 * p, clamp(d / 0.15))
    d = t - 43.7
    if d > 0:
        p = ease_out_cubic(d / 0.4)
        over_center(fr, T_UCP, W / 2, 1340 + 20 * (1 - p), 1.0, p)
    # final fade to black
    f = clamp((t - (TOTAL - 0.6)) / 0.6)
    if f > 0:
        fr[:] = (fr * (1 - f)).astype(np.uint8)

# ---------------------------------------------------------------- main loop
def base_frame(t):
    if t < SCENES[0][0]:
        bg = blurred_bg('intro', 20.0, t, 0, INTRO_END + 0.5, 1.15)
        bg = (bg.astype(np.float32) * 0.45 + np.array(NAVY, np.float32) * 0.55).astype(np.uint8)
        return bg, 'intro'
    if t >= END_START:
        bg = blurred_bg('outro', 58.0, t, END_START, TOTAL - END_START + 0.5, 1.12)
        bg = (bg.astype(np.float32) * 0.5 + np.array(NAVY, np.float32) * 0.5).astype(np.uint8)
        return bg, 'outro'
    for i, sc in enumerate(SCENES):
        if sc[0] <= t < sc[1]:
            return scene_frame(i, t), i
    return scene_frame(len(SCENES) - 1, t), len(SCENES) - 1

def render(fi):
    t = fi / FPS
    fr, which = base_frame(t)
    fr = np.ascontiguousarray(fr)
    if which == 'intro':
        draw_intro(fr, t)
    elif which == 'outro':
        pass
    # transitions at scene boundaries (incl. intro->scene1 and last->outro)
    cuts = [(s[0], s[6]) for s in SCENES] + [(END_START, 'flash')]
    for k, (ct, kind) in enumerate(cuts):
        dt = t - ct
        if -TW <= dt <= TW:
            fr = apply_transition(fr, kind, dt, fi)
    fr = grade(fr)
    if which == 'outro':
        draw_outro(fr, t)
    draw_snow(fr, t, 0.9)
    if which not in ('intro', 'outro'):
        draw_watermark(fr, t, clamp((t - INTRO_END) / 0.4))
        draw_cards(fr, t)
    draw_captions(fr, t)
    # progress bar (bottom, keeps eye engaged)
    pw = int(W * t / TOTAL)
    fr[H - 10:H, :pw] = (fr[H - 10:H, :pw] * 0.3 + np.array(BLUE) * 0.7).astype(np.uint8)
    fl = flash_amount(t)
    if fl > 0:
        fr[:] = (fr.astype(np.float32) * (1 - fl) + 255 * fl).astype(np.uint8)
    dx, dy = shake(t)
    fr = shift(fr, dx, dy)
    return fr

if __name__ == '__main__':
    if OUT.endswith('.png'):
        for tt in sys.argv[3:]:
            fi = int(float(tt) * FPS)
            # warm up scene readers by rendering sequentially is expensive; direct render is fine for stills
            Image.fromarray(render(fi)).save(OUT.replace('.png', '_%s.png' % tt))
        sys.exit()
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H),
                            '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17',
                            '-pix_fmt', 'yuv420p', '-profile:v', 'high', '-movflags', '+faststart', OUT],
                           stdin=subprocess.PIPE)
    import time
    t0 = time.time()
    for fi in range(F0, F1):
        enc.stdin.write(render(fi).tobytes())
        # close finished scene readers
        t = fi / FPS
        for i in list(clips):
            if t > SCENES[i][1] + TW + 0.1:
                clips[i][0].close(); del clips[i]
        if fi % 300 == 0:
            print('frame', fi, '/', F1, '%.1fs' % (time.time() - t0), flush=True)
    enc.stdin.close(); enc.wait()
    print('done', time.time() - t0)
