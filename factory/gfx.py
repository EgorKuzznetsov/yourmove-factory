"""Графика: шрифты, анимационные утилиты, 12 фонов-локаций и персонажи-силуэты.

Всё рисуется кодом (Pillow), без чужих картинок → никаких претензий по авторским правам.
Фон рисуется один раз и кэшируется, в каждом кадре добавляется только движение
(дождь, звёзды, свет, камера, персонажи).
"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "fonts")
WEIGHTS = {"regular": "Inter-Regular.otf", "medium": "Inter-Medium.otf", "semibold": "Inter-SemiBold.otf",
           "bold": "Inter-Bold.otf", "extrabold": "Inter-ExtraBold.otf", "black": "Inter-Black.otf"}
_FONTS = {}
FLOOR = 1290  # линия пола, на которой стоят персонажи


def font(size, weight="bold"):
    size = max(8, int(round(size)))
    k = (size, weight)
    if k not in _FONTS:
        _FONTS[k] = ImageFont.truetype(os.path.join(FONT_DIR, WEIGHTS[weight]), size)
    return _FONTS[k]


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_back(t, s=1.70158):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def prog(t, start, dur):
    return clamp((t - start) / dur) if dur > 0 else (1.0 if t >= start else 0.0)


def mix(c1, c2, k):
    return tuple(int(a + (b - a) * k) for a, b in zip(c1, c2))


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def wrap(text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if fnt.getlength(test) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit(text, max_w, max_size, min_size=40, weight="black", max_lines=4):
    size = max_size
    while size >= min_size:
        lines = wrap(text, font(size, weight), max_w)
        if len(lines) <= max_lines:
            return size, lines
        size -= 4
    return min_size, wrap(text, font(min_size, weight), max_w)


def vgrad(d, x0, y0, x1, y1, c0, c1, steps=64):
    for i in range(steps):
        k = i / (steps - 1)
        ya = y0 + (y1 - y0) * i / steps
        yb = y0 + (y1 - y0) * (i + 1) / steps + 1
        d.rectangle([x0, ya, x1, yb], fill=mix(c0, c1, k))


# ======================================================================== фоны (статичные)
# Каждый фон: (рисование, цвет пола/акцент, «атмосфера» для движения)

def _floor(d, top, c0, c1):
    vgrad(d, 0, top, W, H, c0, c1, 32)


def bg_night(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#0b1026"), hexrgb("#2a2350"))
    for i in range(14):  # силуэты домов
        x = i * 90 - 40 + rnd.randint(-20, 20)
        h = rnd.randint(280, 760)
        d.rectangle([x, FLOOR - h, x + rnd.randint(80, 140), FLOOR], fill=(18, 20, 42))
        for wy in range(FLOOR - h + 30, FLOOR - 40, 56):
            for wx in range(x + 14, x + 70, 32):
                if rnd.random() < 0.28:
                    d.rectangle([wx, wy, wx + 14, wy + 22], fill=(255, 205, 120))
    d.rectangle([700, 760, 712, FLOOR], fill=(40, 42, 66))  # фонарь
    d.ellipse([660, 730, 752, 790], fill=(255, 220, 150))
    d.rectangle([140, 980, 520, 1000], fill=(60, 64, 96))  # остановка
    d.rectangle([150, 1000, 162, FLOOR], fill=(60, 64, 96))
    d.rectangle([498, 1000, 510, FLOOR], fill=(60, 64, 96))
    _floor(d, FLOOR, (32, 34, 60), (10, 10, 22))


def bg_elevator(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#3a3f4a"), hexrgb("#22252c"))
    for x in (90, 545):  # стальные двери
        vgrad(d, x, 420, x + 445, FLOOR, (150, 156, 168), (98, 102, 112))
    d.rectangle([535, 420, 545, FLOOR], fill=(40, 42, 50))
    d.rounded_rectangle([420, 270, 660, 360], 18, fill=(20, 20, 24))
    d.text((540, 315), "13 ↓", font=font(56, "bold"), fill=(255, 80, 70), anchor="mm")
    d.rectangle([0, 0, W, 60], fill=(240, 240, 230))
    _floor(d, FLOOR, (70, 72, 80), (30, 30, 36))


def bg_white(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, (246, 246, 250), (222, 224, 232))
    d.line([(0, FLOOR), (W, FLOOR)], fill=(200, 202, 212), width=4)
    for cx, col, lab in ((200, (60, 120, 255), "A"), (880, (255, 130, 40), "B")):
        d.rounded_rectangle([cx - 110, 800, cx + 110, 910], 24, fill=(190, 192, 200))
        d.ellipse([cx - 86, 730, cx + 86, 860], fill=col)
        d.text((cx, 792), lab, font=font(64, "black"), fill=(255, 255, 255), anchor="mm")
    _floor(d, FLOOR, (232, 233, 240), (205, 207, 216))


def bg_cafe(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#6b3f2a"), hexrgb("#3b2218"))
    for i in range(3):  # лампы
        x = 220 + i * 320
        d.line([(x, 0), (x, 240)], fill=(30, 20, 14), width=4)
        d.pieslice([x - 70, 200, x + 70, 320], 180, 360, fill=(255, 196, 110))
    d.rounded_rectangle([60, 420, 520, 820], 24, fill=(46, 30, 22))  # меню
    for j in range(5):
        d.rectangle([110, 480 + j * 62, 110 + rnd.randint(200, 360), 500 + j * 62], fill=(230, 210, 180))
    d.rectangle([0, 1020, W, 1080], fill=(150, 96, 60))  # стойка
    d.rectangle([0, 1080, W, FLOOR], fill=(100, 62, 40))
    for x in (640, 780, 900):
        d.rounded_rectangle([x, 960, x + 70, 1022], 12, fill=(245, 240, 232))
    _floor(d, FLOOR, (70, 44, 30), (30, 18, 12))


def bg_train(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#c9ccd6"), hexrgb("#9da2b0"))
    for i in range(3):  # окна
        x = 60 + i * 340
        d.rounded_rectangle([x, 330, x + 280, 760], 40, fill=(16, 20, 40))
    d.rectangle([0, 230, W, 260], fill=(120, 124, 140))
    for x in (330, 740):
        d.rectangle([x, 0, x + 18, FLOOR], fill=(230, 200, 60))
    d.rectangle([0, 980, W, 1100], fill=(60, 80, 150))  # сиденья
    _floor(d, FLOOR, (90, 92, 104), (40, 40, 48))


def bg_room(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#2f3e5c"), hexrgb("#1c2436"))
    d.rounded_rectangle([600, 300, 960, 760], 16, fill=(14, 18, 34))  # окно
    d.ellipse([820, 360, 900, 440], fill=(240, 236, 210))
    d.line([(780, 300), (780, 760)], fill=(60, 70, 96), width=10)
    d.line([(600, 530), (960, 530)], fill=(60, 70, 96), width=10)
    d.rectangle([90, 900, 470, 960], fill=(120, 84, 60))  # стол + лампа
    d.rectangle([110, 960, 130, FLOOR], fill=(90, 62, 44))
    d.rectangle([430, 960, 450, FLOOR], fill=(90, 62, 44))
    d.polygon([(180, 760), (300, 760), (270, 680), (210, 680)], fill=(255, 200, 110))
    d.rectangle([236, 760, 244, 900], fill=(60, 60, 70))
    _floor(d, FLOOR, (60, 46, 40), (24, 18, 16))


def bg_house(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#ff9a6b"), hexrgb("#6b4fa0"))
    d.ellipse([760, 220, 940, 400], fill=(255, 226, 160))
    d.polygon([(170, 640), (540, 380), (910, 640)], fill=(70, 40, 60))
    d.rectangle([220, 640, 860, 1150], fill=(236, 220, 200))
    for x in (280, 640):
        d.rectangle([x, 720, x + 160, 860], fill=(255, 210, 120))
    d.rectangle([470, 920, 610, 1150], fill=(110, 70, 60))
    d.rectangle([220, 1150, 860, 1190], fill=(90, 80, 90))
    _floor(d, FLOOR, (70, 110, 70), (30, 50, 34))


def bg_office(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#dfe6ee"), hexrgb("#b7c3d0"))
    for i in range(2):
        x = 90 + i * 470
        d.rectangle([x, 260, x + 430, 800], fill=(120, 170, 220))
        for k in range(5):
            bx = x + 20 + k * 82
            d.rectangle([bx, 800 - rnd.randint(120, 420), bx + 60, 800], fill=(80, 120, 170))
        d.rectangle([x, 520, x + 430, 530], fill=(220, 226, 234))
    d.rectangle([80, 1000, 1000, 1050], fill=(240, 240, 244))  # стол + монитор
    d.rounded_rectangle([640, 820, 900, 990], 12, fill=(30, 34, 44))
    d.rectangle([760, 990, 780, 1000], fill=(30, 34, 44))
    _floor(d, FLOOR, (150, 156, 168), (90, 94, 104))


def bg_park(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#8fd3ff"), hexrgb("#d8f1ff"))
    d.ellipse([110, 160, 290, 340], fill=(255, 236, 150))
    for x, r in ((120, 190), (420, 150), (800, 220), (1000, 170)):
        d.rectangle([x - 18, FLOOR - 380, x + 18, FLOOR], fill=(110, 76, 50))
        d.ellipse([x - r, FLOOR - 380 - r * 1.3, x + r, FLOOR - 380 + r * 0.5], fill=(70, 150, 80))
    d.rectangle([560, 1100, 900, 1130], fill=(150, 100, 60))  # скамейка
    _floor(d, FLOOR, (110, 180, 90), (60, 120, 50))


def bg_classroom(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#efe3c8"), hexrgb("#d6c6a4"))
    d.rectangle([90, 260, 990, 760], fill=(40, 70, 56))
    d.rectangle([90, 760, 990, 790], fill=(150, 110, 70))
    for j, w in enumerate((520, 380, 600)):
        d.line([(160, 360 + j * 110), (160 + w, 360 + j * 110)], fill=(230, 236, 230), width=8)
    d.text((820, 380), "A+", font=font(110, "black"), fill=(240, 240, 230), anchor="mm")
    d.rectangle([120, 1050, 520, 1090], fill=(170, 120, 80))
    d.rectangle([600, 1050, 1000, 1090], fill=(170, 120, 80))
    _floor(d, FLOOR, (150, 120, 90), (90, 70, 50))


def bg_mirror(d, rnd):
    vgrad(d, 0, 0, W, FLOOR, hexrgb("#b9dce0"), hexrgb("#8fb8be"))
    for y in range(0, FLOOR, 90):  # плитка
        d.line([(0, y), (W, y)], fill=(170, 206, 210), width=3)
    for x in range(0, W, 90):
        d.line([(x, 0), (x, FLOOR)], fill=(170, 206, 210), width=3)
    d.rounded_rectangle([300, 240, 780, 900], 30, fill=(200, 220, 228), outline=(230, 236, 240), width=14)
    d.rectangle([240, 1000, 840, 1060], fill=(245, 245, 248))
    _floor(d, FLOOR, (120, 150, 156), (70, 90, 96))


def bg_space(d, rnd):
    vgrad(d, 0, 0, W, H, hexrgb("#05030f"), hexrgb("#24104a"))
    d.ellipse([620, 260, 980, 620], fill=(110, 70, 200))
    d.ellipse([660, 300, 940, 470], fill=(150, 110, 230))
    d.ellipse([60, 1340, 1020, 2300], fill=(40, 26, 80))


BACKDROPS = {"night": bg_night, "elevator": bg_elevator, "white": bg_white, "cafe": bg_cafe,
             "train": bg_train, "room": bg_room, "house": bg_house, "office": bg_office, "park": bg_park,
             "classroom": bg_classroom, "mirror": bg_mirror, "space": bg_space}
LIGHT = {"white", "park", "office", "classroom", "mirror", "train"}  # светлые фоны: тёмные силуэты


def backdrop(name, seed):
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    BACKDROPS.get(name, bg_room)(d, random.Random(seed))
    # затемнение снизу под субтитры
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for i in range(60):
        y = 1300 + i * 10
        od.rectangle([0, y, W, y + 10], fill=(0, 0, 0, int(200 * i / 59)))
    img.paste(ov, (0, 0), ov)
    return img


# ======================================================================== движение поверх фона

class Atmos:
    def __init__(self, name, seed):
        self.name = name
        r = random.Random(seed)
        self.drops = [(r.uniform(0, W), r.uniform(0, H), r.uniform(900, 1500)) for _ in range(140)]
        self.stars = [(r.uniform(0, W), r.uniform(0, 1300), r.uniform(1.5, 4.5), r.uniform(0, 6.3))
                      for _ in range(110)]
        self.lights = [(r.uniform(0, 1), r.uniform(330, 760)) for _ in range(6)]
        self.dust = [(r.uniform(0, W), r.uniform(0, 1300), r.uniform(10, 30), r.uniform(0, 6.3)) for _ in range(26)]

    def draw(self, d, t):
        n = self.name
        if n == "night":
            for x, y, v in self.drops:
                yy = (y + v * t) % H
                xx = (x - 0.18 * v * t) % W
                d.line([(xx, yy), (xx - 7, yy + 34)], fill=(170, 190, 255, 110), width=3)
        elif n == "space":
            for x, y, r, ph in self.stars:
                a = int(120 + 120 * math.sin(t * 2.2 + ph))
                d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, max(30, a)))
        elif n == "train":
            for k, (ph, y) in enumerate(self.lights):
                for i in range(3):
                    xx = 60 + i * 340 + ((ph * 280 - t * 420 + k * 97) % 280)
                    d.rectangle([xx, y, xx + 40, y + 10], fill=(255, 220, 140, 200))
        elif n == "elevator":
            if int(t * 7) % 23 == 0:
                d.rectangle([0, 0, W, H], fill=(0, 0, 0, 90))
        else:
            for x, y, s, ph in self.dust:
                yy = (y - t * s) % 1300
                a = int(60 + 50 * math.sin(t + ph))
                d.ellipse([x - 3, yy - 3, x + 3, yy + 3], fill=(255, 255, 255, a))


# ======================================================================== персонажи

def person(d, x, h, color, t, phase=0.0, eyes=True, rim=None, look=0.0, alpha=255, scale=1.0, jump=0.0,
           floor=FLOOR):
    """Силуэт: голова, тело, ноги; дыхание, моргание, взгляд (look: -1 влево … 1 вправо)."""
    s = h / 600 * scale
    breathe = math.sin(t * 2.0 + phase) * 6 * s
    y0 = floor - jump
    c = color + (alpha,)
    legw, legh = 46 * s, 210 * s
    d.rounded_rectangle([x - 60 * s, y0 - legh, x - 60 * s + legw, y0], int(20 * s), fill=c)
    d.rounded_rectangle([x + 14 * s, y0 - legh, x + 14 * s + legw, y0], int(20 * s), fill=c)
    top = y0 - legh - 250 * s + breathe
    d.rounded_rectangle([x - 90 * s, top, x + 90 * s, y0 - legh + 30 * s], int(70 * s), fill=c)
    hr = 82 * s
    hy = top - hr * 0.95 + breathe * 0.3
    d.ellipse([x - hr, hy - hr, x + hr, hy + hr], fill=c)
    if rim:
        d.arc([x - hr, hy - hr, x + hr, hy + hr], 200, 320, fill=rim + (alpha,), width=max(2, int(5 * s)))
    if eyes:
        blink = (t + phase * 1.7) % 3.6 < 0.12
        ex = look * 22 * s
        for k in (-1, 1):
            cx, cy = x + ex + k * 28 * s, hy - 6 * s
            if blink:
                d.line([(cx - 11 * s, cy), (cx + 11 * s, cy)], fill=(255, 255, 255, alpha), width=max(2, int(5 * s)))
            else:
                d.ellipse([cx - 11 * s, cy - 15 * s, cx + 11 * s, cy + 15 * s], fill=(255, 255, 255, alpha))
