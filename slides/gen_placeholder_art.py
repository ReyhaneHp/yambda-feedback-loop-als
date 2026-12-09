"""Generates the default abstract artwork used on the image slots of the final deck.
Replace any of these with AI-generated art (see IMAGE_PROMPTS.md): in PowerPoint right-click the picture -> Change Picture."""
import math, os, random
from PIL import Image, ImageDraw

CEL, GOLD, OLD, CHE, BLK = "#BBD8B3", "#F3B61F", "#A29F15", "#510D0A", "#191102"
CEL_L, GOLD_L = "#DCEBD8", "#FBE6A8"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images")
S = 2  # supersample


def canvas(w, h, bg=CEL):
    im = Image.new("RGB", (w * S, h * S), bg)
    return im, ImageDraw.Draw(im)


def finish(im, name, w, h):
    im.resize((w, h), Image.LANCZOS).save(os.path.join(OUT, name), quality=92)


def circle(d, cx, cy, r, fill=None, outline=None, width=0):
    d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=fill, outline=outline, width=width * S)


def rrect(d, x, y, w, h, r, fill):
    d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=r * S, fill=fill)


def equalizer(d, x0, y_base, n, bw, gap, hmax, colors, seed):
    rnd = random.Random(seed)
    for i in range(n):
        h = hmax * (0.25 + 0.75 * abs(math.sin(i * 0.55 + rnd.random())))
        rrect(d, x0 + i * (bw + gap), y_base - h, bw, h, bw / 2, colors[i % len(colors)])


# 1. Title hero (5.6 x 7.5 in at 300 px/in -> 1680 x 2250)
W, H = 1680, 2250
im, d = canvas(W, H)
circle(d, 1250, 620, 560, fill=GOLD)
circle(d, 1250, 620, 400, fill=CEL)
circle(d, 1250, 620, 250, fill=CHE)
circle(d, 1250, 620, 90, fill=GOLD)
for r in (700, 820, 940):
    circle(d, 1250, 620, r, outline=CHE, width=5)
equalizer(d, 120, 2050, 20, 52, 28, 760, [BLK, CHE, OLD, GOLD], 3)
circle(d, 330, 1010, 150, fill=OLD)
circle(d, 330, 1010, 70, fill=CEL_L)
finish(im, "slot1_title.png", W, H)

# 2. Recommender intro (5.0 x 5.3 in -> 1500 x 1590)
W, H = 1500, 1590
im, d = canvas(W, H, CEL_L)
cols = [CEL, GOLD_L, "#E8EFC0", CEL, GOLD_L, CEL]
k = 0
for r_ in range(4):
    for c_ in range(4):
        x, y = 120 + c_ * 320, 140 + r_ * 320
        rrect(d, x, y, 270, 270, 36, cols[(r_ + c_) % len(cols)])
        circle(d, x + 135, y + 135, 70, fill=[OLD, CHE, GOLD, BLK][(r_ * 2 + c_) % 4])
        circle(d, x + 135, y + 135, 22, fill=CEL_L)
# highlighted pick
rrect(d, 120 + 2 * 320 - 14, 140 + 1 * 320 - 14, 298, 298, 44, GOLD)
rrect(d, 120 + 2 * 320, 140 + 1 * 320, 270, 270, 36, CHE)
circle(d, 120 + 2 * 320 + 135, 140 + 320 + 135, 70, fill=GOLD)
circle(d, 120 + 2 * 320 + 135, 140 + 320 + 135, 22, fill=CHE)
finish(im, "slot2_recommender.png", W, H)

# 3. Feedback loop (5.0 x 5.3 in)
W, H = 1500, 1590
im, d = canvas(W, H, CEL_L)
cx, cy, R = 750, 795, 470
for i, col in enumerate([GOLD, OLD, CHE, BLK]):
    a = math.radians(-90 + i * 90)
    circle(d, cx + R * math.cos(a), cy + R * math.sin(a), 150, fill=col)
    circle(d, cx + R * math.cos(a), cy + R * math.sin(a), 52, fill=CEL_L)
for i in range(4):
    a0 = -90 + i * 90 + 24
    a1 = a0 + 42
    d.arc([(cx - R) * S, (cy - R) * S, (cx + R) * S, (cy + R) * S], a0, a1 + 0, fill=BLK, width=22 * S)
    ar = math.radians(a1)
    px, py = cx + R * math.cos(ar), cy + R * math.sin(ar)
    tx, ty = -math.sin(ar), math.cos(ar)
    nx, ny = math.cos(ar), math.sin(ar)
    d.polygon([((px + tx * 50) * S, (py + ty * 50) * S), ((px - tx * 10 + nx * 38) * S, (py - ty * 10 + ny * 38) * S),
               ((px - tx * 10 - nx * 38) * S, (py - ty * 10 - ny * 38) * S)], fill=BLK)
circle(d, cx, cy, 190, fill=CEL)
circle(d, cx, cy, 90, fill=GOLD)
finish(im, "slot3_feedback_loop.png", W, H)

# 4. Closing (5.6 x 7.5 in)
W, H = 1680, 2250
im, d = canvas(W, H)
for i, (r, col) in enumerate([(900, CEL_L), (700, GOLD_L), (500, CEL), (300, GOLD), (140, CHE)]):
    circle(d, 840, 1125, r, fill=col)
equalizer(d, 150, 2150, 26, 38, 24, 520, [BLK, CHE, OLD], 9)
finish(im, "slot4_closing.png", W, H)
print("done")
