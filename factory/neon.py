"""Неоновая графика для формата «What would it feel like…?».

Чёрный фон, красный неон со свечением, белые линейные «рентгеновские» фигуры со скелетом.
Статичные части кадра (фон, неоновые объекты, свечение) рисуются один раз на кадр-план и кэшируются;
в каждом кадре добавляются только движение, фигуры, эффекты и надписи.
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter

from .gfx import font

W, H = 1080, 1920
RED = (255, 38, 58)
DEEP = (120, 8, 20)
BLUE = (80, 160, 255)
WHITE = (240, 240, 236)
LINE = (232, 228, 222)
BODY = (10, 10, 12)
FLOOR_Y = 1500


# ======================================================================== базовые слои

class Layers:
    """Два слоя: crisp (чёткие линии) и glow (толстые цветные линии → размытие = неоновое свечение)."""

    def __init__(self):
        self.crisp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self.glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self.c = ImageDraw.Draw(self.crisp)
        self.g = ImageDraw.Draw(self.glow)

    def neon_rect(self, box, col=RED, w=5, r=10, fill=None):
        self.g.rounded_rectangle(box, r, outline=col + (255,), width=w * 5)
        self.c.rounded_rectangle(box, r, outline=_light(col) + (255,), width=w, fill=fill)

    def neon_line(self, pts, col=RED, w=5):
        self.g.line(pts, fill=col + (255,), width=w * 5, joint="curve")
        self.c.line(pts, fill=_light(col) + (255,), width=w, joint="curve")

    def neon_ellipse(self, box, col=RED, w=5, fill=None):
        self.g.ellipse(box, outline=col + (255,), width=w * 5)
        self.c.ellipse(box, outline=_light(col) + (255,), width=w, fill=fill)

    def neon_text(self, xy, s, size, col=RED, weight="black", anchor="mm"):
        f = font(size, weight)
        self.g.text(xy, s, font=f, fill=col + (150,), anchor=anchor, stroke_width=max(3, size // 24),
                    stroke_fill=col + (150,))
        self.c.text(xy, s, font=f, fill=col + (255,), anchor=anchor, stroke_width=max(2, size // 60),
                    stroke_fill=_light(col) + (255,))

    def line(self, pts, col=LINE, w=4):
        self.c.line(pts, fill=col + (255,), width=w, joint="curve")

    def rect(self, box, col=LINE, w=4, r=6, fill=None):
        self.c.rounded_rectangle(box, r, outline=col + (255,), width=w, fill=fill)

    def compose(self, base, glow_radius=18, strength=2):
        g = self.glow.filter(ImageFilter.GaussianBlur(glow_radius))
        for _ in range(strength):
            base.alpha_composite(g)
        base.alpha_composite(self.crisp)
        return base


def _light(col):
    return tuple(min(255, int(c + (255 - c) * 0.35)) for c in col)


def background(rnd, floor=True, spot=True, slats=True, tint=DEEP):
    img = Image.new("RGBA", (W, H), (6, 4, 6, 255))
    d = ImageDraw.Draw(img)
    for i in range(48):  # снизу тёмно-красное зарево
        y = int(H * 0.45 + i * (H * 0.55) / 48)
        k = i / 47
        d.rectangle([0, y, W, y + H // 48 + 2], fill=(int(6 + tint[0] * 0.55 * k), int(4 + tint[1] * 0.5 * k),
                                                   int(6 + tint[2] * 0.5 * k), 255))
    if slats:  # задняя стена из вертикальных реек
        for x in range(-20, W + 40, 64):
            d.rectangle([x, 0, x + 40, int(FLOOR_Y - 40)], fill=(22, 12, 14, 255))
            d.line([(x + 40, 0), (x + 40, FLOOR_Y - 40)], fill=(40, 20, 24, 255), width=2)
    if floor:
        for k in range(12):  # линии пола в перспективе
            x = W / 2 + (k - 5.5) * 220
            d.line([(W / 2 + (k - 5.5) * 40, FLOOR_Y), (x, H)], fill=(70, 10, 18, 255), width=2)
        d.line([(0, FLOOR_Y), (W, FLOOR_Y)], fill=(120, 20, 30, 255), width=3)
    if spot:  # конус прожектора
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        od.polygon([(W / 2 - 90, 0), (W / 2 + 90, 0), (W / 2 + 460, FLOOR_Y + 120), (W / 2 - 460, FLOOR_Y + 120)],
                   fill=(255, 255, 255, 18))
        od.ellipse([W / 2 - 470, FLOOR_Y - 40, W / 2 + 470, FLOOR_Y + 220], fill=(255, 60, 70, 40))
        ov = ov.filter(ImageFilter.GaussianBlur(30))
        img.alpha_composite(ov)
    return img


# ======================================================================== сцены (неоновые объекты)

def sc_room(L, r):
    L.neon_rect([150, 520, 930, 1460], RED, 5, 14)
    for x in range(230, 900, 110):
        L.line([(x, 600), (x, 1380)], (120, 60, 60), 6)
    L.neon_line([(150, 1460), (930, 1460)], RED, 6)


def sc_space(L, r):
    for _ in range(140):
        x, y, s = r.uniform(0, W), r.uniform(0, H * 0.75), r.uniform(1.5, 4)
        L.c.ellipse([x - s, y - s, x + s, y + s], fill=(255, 255, 255, int(r.uniform(90, 255))))
    L.neon_ellipse([620, 220, 1020, 620], BLUE, 5)
    L.line([(640, 470), (1000, 380)], (120, 170, 255), 3)
    L.neon_ellipse([120, 760, 960, 1600], (200, 200, 210), 4)  # иллюминатор/капсула
    L.neon_ellipse([200, 840, 880, 1520], RED, 3)


def sc_ship(L, r):
    L.neon_line([(0, 1180), (W, 1180)], RED, 5)
    for x in range(30, W, 110):
        L.line([(x, 1180), (x, 1460)], LINE, 5)
    L.line([(0, 1300), (W, 1300)], LINE, 4)
    for k in range(3):
        y = 700 + k * 70
        L.neon_line([(x, y + 18 * math.sin(x / 70 + k)) for x in range(0, W + 30, 30)], BLUE, 3)
    L.neon_rect([640, 300, 900, 560], RED, 4, 30)  # труба
    L.line([(700, 300), (700, 560)], LINE, 4)


def sc_ocean(L, r):
    for k in range(5):
        y = 260 + k * 60
        L.neon_line([(x, y + 14 * math.sin(x / 60 + k * 1.7)) for x in range(0, W + 30, 30)], BLUE, 3)
    for _ in range(26):
        x, y, s = r.uniform(80, W - 80), r.uniform(600, 1400), r.uniform(8, 26)
        L.c.ellipse([x - s, y - s, x + s, y + s], outline=(170, 210, 255, 200), width=3)


def sc_mountain(L, r):
    pts = [(0, 1200), (180, 760), (330, 980), (560, 420), (760, 900), (900, 700), (W, 1050)]
    L.neon_line(pts, (220, 220, 235), 5)
    L.line([(500, 520), (560, 420), (620, 530)], LINE, 6)
    for _ in range(60):
        x, y = r.uniform(0, W), r.uniform(0, 1400)
        L.c.line([(x, y), (x - 20, y + 6)], fill=(255, 255, 255, 120), width=2)


def sc_city(L, r):
    x = 0
    while x < W:
        w, h = r.randint(90, 170), r.randint(300, 820)
        L.neon_rect([x, FLOOR_Y - 60 - h, x + w, FLOOR_Y - 60], RED, 3, 4)
        for wy in range(FLOOR_Y - 20 - h, FLOOR_Y - 100, 60):
            for wx in range(x + 18, x + w - 26, 36):
                if r.random() < 0.3:
                    L.c.rectangle([wx, wy, wx + 14, wy + 22], fill=(255, 200, 120, 220))
        x += w + r.randint(10, 30)


def sc_cave(L, r):
    L.neon_line([(60, H), (60, 700), (200, 420), (540, 300), (880, 420), (1020, 700), (1020, H)], (200, 120, 60), 5)
    for _ in range(14):
        x = r.uniform(120, 960)
        L.line([(x, r.uniform(360, 520)), (x + r.uniform(-30, 30), r.uniform(560, 700))], (140, 90, 60), 4)
    L.neon_ellipse([500, 520, 580, 600], (255, 200, 90), 4)  # лампа


def sc_plane(L, r):
    L.neon_rect([210, 360, 870, 1120], (200, 200, 210), 6, 200)  # иллюминатор
    for _ in range(6):
        y = r.uniform(480, 1000)
        L.line([(r.uniform(260, 500), y), (r.uniform(560, 820), y)], (190, 200, 220), 4)
    L.neon_line([(210, 1300), (870, 1300)], RED, 5)


def sc_lab(L, r):
    L.neon_line([(60, 1180), (1020, 1180)], RED, 5)
    for x in (180, 360, 540):
        L.rect([x, 960, x + 100, 1180], LINE, 4, 20)
        L.c.rectangle([x + 10, 1080, x + 90, 1170], fill=(80, 220, 120, 160))
    L.neon_rect([680, 760, 1000, 1000], BLUE, 4, 10)
    L.line([(700, 900), (760, 840), (820, 940), (880, 820), (980, 880)], (120, 255, 160), 4)


def sc_street(L, r):
    L.neon_line([(760, FLOOR_Y), (760, 520)], (220, 220, 230), 6)
    L.neon_ellipse([690, 450, 830, 560], (255, 200, 110), 4)
    L.neon_rect([90, 1080, 520, 1120], RED, 4, 4)
    L.line([(110, 1120), (110, FLOOR_Y)], LINE, 5)
    L.line([(500, 1120), (500, FLOOR_Y)], LINE, 5)


def sc_crowd(L, r):
    L.neon_line([(0, 1240), (W, 1240)], RED, 5)
    for x in range(20, W, 70):
        L.line([(x, 1240), (x, 1460)], LINE, 4)
    L.line([(0, 1460), (W, 1460)], LINE, 5)


SCENES = {"room": sc_room, "space": sc_space, "ship": sc_ship, "ocean": sc_ocean, "mountain": sc_mountain,
          "city": sc_city, "cave": sc_cave, "plane": sc_plane, "lab": sc_lab, "street": sc_street,
          "crowd": sc_crowd}


def sc_chair(L, r):
    """Тяжёлое кресло с ремнями (как в примере): спинка из реек, подлокотники, ремни."""
    L.neon_rect([300, 560, 780, 1180], RED, 5, 12)
    for x in range(360, 740, 70):
        L.line([(x, 620), (x, 1140)], (150, 80, 80), 8)
    L.rect([220, 1180, 860, 1260], LINE, 6, 10, fill=(30, 18, 18, 255))
    L.rect([200, 1040, 330, 1090], LINE, 5, 8, fill=(60, 36, 28, 255))
    L.rect([750, 1040, 880, 1090], LINE, 5, 8, fill=(60, 36, 28, 255))
    for x in (250, 830):
        L.line([(x, 1260), (x, FLOOR_Y)], LINE, 8)
    L.neon_line([(200, FLOOR_Y), (880, FLOOR_Y)], RED, 5)


def sc_rack(L, r):
    """Дыба: длинная рама, валы с обеих сторон, верёвки."""
    L.rect([120, 1180, 960, 1240], LINE, 6, 8, fill=(40, 24, 20, 255))
    for x in (150, 930):
        L.line([(x, 1240), (x, FLOOR_Y)], LINE, 8)
        L.neon_ellipse([x - 60, 1110, x + 60, 1230], RED, 5)
        for a in range(0, 360, 60):
            L.line([(x, 1170), (x + 80 * math.cos(math.radians(a)), 1170 + 80 * math.sin(math.radians(a)))], LINE, 4)


def sc_cell(L, r):
    """Тюремная камера: решётка, маленькое окно."""
    L.neon_rect([380, 360, 700, 560], (200, 200, 220), 4, 6)
    for x in range(420, 680, 60):
        L.line([(x, 360), (x, 560)], LINE, 5)
    for x in range(40, W, 90):
        L.neon_line([(x, 0), (x, FLOOR_Y)], (170, 170, 185), 4)
    L.line([(0, 700), (W, 700)], LINE, 5)


def sc_dungeon(L, r):
    """Темница: каменная арка, цепи на стене, факел."""
    L.neon_line([(80, FLOOR_Y), (80, 760), (220, 480), (540, 380), (860, 480), (1000, 760), (1000, FLOOR_Y)],
                (200, 120, 70), 5)
    for y in range(500, 1450, 110):
        off = 0 if (y // 110) % 2 else 70
        for x in range(120 + off, 960, 140):
            L.line([(x, y), (x + 120, y)], (90, 50, 40), 3)
    for x in (300, 780):
        for k in range(6):
            L.c.ellipse([x - 14, 640 + k * 34, x + 14, 680 + k * 34], outline=LINE + (255,), width=4)
    L.neon_ellipse([515, 560, 565, 630], (255, 160, 60), 4)


def sc_stocks(L, r):
    """Колодки: доска с отверстиями для головы и рук на столбе."""
    L.line([(540, 760), (540, FLOOR_Y)], LINE, 12)
    L.neon_rect([180, 640, 900, 780], RED, 5, 10)
    for x, rr in ((330, 40), (540, 70), (750, 40)):
        L.c.ellipse([x - rr, 710 - rr, x + rr, 710 + rr], outline=LINE + (255,), width=5)


def sc_cage(L, r):
    """Подвесная клетка на цепи."""
    L.line([(540, 0), (540, 360)], LINE, 6)
    L.neon_ellipse([300, 340, 780, 460], RED, 4)
    for x in range(310, 790, 60):
        L.line([(x, 400), (x + (540 - x) * 0.06, 1380)], LINE, 5)
    L.neon_ellipse([320, 1320, 760, 1440], RED, 4)


def sc_wheel(L, r):
    """Большое колесо со спицами."""
    L.neon_ellipse([140, 440, 940, 1240], RED, 6)
    L.neon_ellipse([480, 780, 600, 900], RED, 4)
    for a in range(0, 360, 30):
        L.line([(540, 840), (540 + 400 * math.cos(math.radians(a)), 840 + 400 * math.sin(math.radians(a)))], LINE, 4)
    L.line([(540, 1240), (540, FLOOR_Y)], LINE, 12)


def sc_water(L, r):
    """Капающая вода сверху, бадья."""
    L.neon_rect([380, 140, 700, 260], BLUE, 4, 10)
    for k in range(5):
        y = 320 + k * 120
        L.c.ellipse([532, y, 548, y + 26], fill=(150, 200, 255, 220))
    L.rect([300, 1280, 780, 1460], LINE, 6, 20, fill=(20, 30, 40, 255))
    L.neon_line([(300, 1300), (780, 1300)], BLUE, 4)


SCENES.update({"chair": sc_chair, "rack": sc_rack, "cell": sc_cell, "dungeon": sc_dungeon, "stocks": sc_stocks,
               "cage": sc_cage, "wheel": sc_wheel, "water": sc_water})


def sc_ruins(L, r):
    """Разрушенный город: обломанные силуэты домов, дым."""
    x = 0
    while x < W:
        w, h = r.randint(100, 180), r.randint(250, 760)
        top = FLOOR_Y - 60 - h
        pts = [(x, FLOOR_Y - 60), (x, top + r.randint(0, 80)), (x + w * 0.4, top + r.randint(60, 160)),
               (x + w * 0.7, top), (x + w, top + r.randint(40, 200)), (x + w, FLOOR_Y - 60)]
        L.neon_line(pts, (200, 90, 60), 3)
        for wy in range(int(top) + 60, FLOOR_Y - 100, 70):
            for wx in range(int(x) + 20, int(x + w) - 26, 40):
                if r.random() < 0.15:
                    L.c.rectangle([wx, wy, wx + 14, wy + 22], fill=(255, 120, 60, 200))
        x += w + r.randint(10, 40)
    for _ in range(5):
        cx, cy = r.uniform(100, W - 100), r.uniform(200, 600)
        for k in range(4):
            rr = 60 + k * 30
            L.c.ellipse([cx - rr, cy - rr - k * 40, cx + rr, cy + rr - k * 40], outline=(90, 90, 100, 120), width=3)


def sc_forest(L, r):
    for _ in range(9):
        x = r.uniform(40, W - 40)
        h = r.uniform(600, 1000)
        L.line([(x, FLOOR_Y), (x, FLOOR_Y - h)], (150, 110, 80), 8)
        L.neon_line([(x - 150, FLOOR_Y - h + 320), (x, FLOOR_Y - h), (x + 150, FLOOR_Y - h + 320)], (60, 200, 110), 4)
        L.neon_line([(x - 190, FLOOR_Y - h + 520), (x, FLOOR_Y - h + 200), (x + 190, FLOOR_Y - h + 520)],
                    (60, 200, 110), 4)


def sc_desert(L, r):
    L.neon_ellipse([620, 260, 940, 580], (255, 170, 60), 6)
    for k in range(3):
        y = 1100 + k * 120
        L.neon_line([(x, y + 40 * math.sin(x / 180 + k)) for x in range(0, W + 30, 30)], (230, 150, 70), 3)


SCENES.update({"ruins": sc_ruins, "forest": sc_forest, "desert": sc_desert})


def scene_image(name, seed):
    r = random.Random(seed)
    slats = name in ("room", "lab", "crowd", "chair", "cell", "rack", "wheel", "water")
    img = background(r, floor=name not in ("space", "ocean", "plane"), spot=name != "space", slats=slats,
                     tint=(10, 30, 90) if name in ("space", "ocean") else DEEP)
    L = Layers()
    SCENES.get(name, sc_room)(L, r)
    return L.compose(img)


# ======================================================================== рентгеновская фигура

def xray(d, cx, floor, h, t, eyes="white", phase=0.0, look=0.0, arms_up=0.0, alpha=255, lean=0.0, legs=1.0, mouth="smile"):
    """Чёрный силуэт с белым контуром, видны позвоночник и рёбра. eyes: white | red."""
    s = h / 900
    br = math.sin(t * 2.2 + phase) * 5 * s
    lw = max(2, int(5 * s))
    out = LINE + (alpha,)
    fill = BODY + (alpha,)
    hip = floor - 380 * s * legs
    sh = hip - 330 * s + br
    hw = 132 * s
    # ноги
    for k in (-1, 1):
        x0 = cx + k * 56 * s
        d.rounded_rectangle([x0 - 40 * s, hip - 20 * s, x0 + 40 * s, floor], int(26 * s), fill=fill, outline=out,
                            width=lw)
        knee = hip + (floor - hip) * 0.5
        d.line([(x0, hip + 10 * s), (x0, knee - 12 * s)], fill=out, width=lw)
        d.line([(x0, knee + 12 * s), (x0, floor - 20 * s)], fill=out, width=lw)
        d.ellipse([x0 - 16 * s, knee - 15 * s, x0 + 16 * s, knee + 15 * s], outline=out, width=lw)
    # руки (за торсом): угол от «вниз», arms_up=1 → руки подняты
    for k in (-1, 1):
        ax, ay = cx + k * (hw - 6 * s), sh + 40 * s
        a = math.radians(12 + arms_up * 120)
        ex, ey = ax + k * math.sin(a) * 190 * s, ay + math.cos(a) * 190 * s
        a2 = math.radians(6 + arms_up * 140)
        hx_, hy_ = ex + k * math.sin(a2) * 170 * s, ey + math.cos(a2) * 170 * s
        d.line([(ax, ay), (ex, ey), (hx_, hy_)], fill=out, width=int(64 * s) + lw * 2, joint="curve")
        d.line([(ax, ay), (ex, ey), (hx_, hy_)], fill=fill, width=int(64 * s), joint="curve")
        d.ellipse([hx_ - 26 * s, hy_ - 26 * s, hx_ + 26 * s, hy_ + 26 * s], fill=fill, outline=out, width=lw)
    # торс
    d.rounded_rectangle([cx - hw, sh, cx + hw, hip + 30 * s], int(60 * s), fill=fill, outline=out, width=lw)
    # таз
    d.arc([cx - 90 * s, hip - 70 * s, cx - 4 * s, hip + 40 * s], 200, 360, fill=out, width=lw)
    d.arc([cx + 4 * s, hip - 70 * s, cx + 90 * s, hip + 40 * s], 180, 340, fill=out, width=lw)
    # рёбра
    for i in range(5):
        y = sh + (55 + i * 42) * s
        w_ = (92 - i * 6) * s
        d.arc([cx - w_, y - 22 * s, cx - 10 * s, y + 30 * s], 180, 300, fill=out, width=lw)
        d.arc([cx + 10 * s, y - 22 * s, cx + w_, y + 30 * s], 240, 360, fill=out, width=lw)
    # позвоночник
    y = sh + 10 * s
    while y < hip:
        d.rounded_rectangle([cx - 11 * s, y, cx + 11 * s, y + 16 * s], int(5 * s), outline=out, width=max(1, lw - 1))
        y += 22 * s
    # шея и голова
    d.line([(cx, sh - 50 * s), (cx, sh + 5 * s)], fill=out, width=lw)
    hr = 92 * s
    hx, hy = cx + lean * 30 * s, sh - 50 * s - hr + br * 0.3
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=fill, outline=out, width=lw)
    ex = look * 22 * s
    blink = (t + phase * 1.7) % 3.4 < 0.12
    for k in (-1, 1):
        x, y = hx + ex + k * 32 * s, hy - 8 * s
        if eyes == "red":
            d.ellipse([x - 22 * s, y - 22 * s, x + 22 * s, y + 22 * s], fill=(255, 40, 50, int(alpha * 0.35)))
            d.ellipse([x - 11 * s, y - 11 * s, x + 11 * s, y + 11 * s], fill=(255, 50, 60, alpha))
        elif blink:
            d.line([(x - 13 * s, y), (x + 13 * s, y)], fill=out, width=lw)
        else:
            d.ellipse([x - 13 * s, y - 17 * s, x + 13 * s, y + 17 * s], fill=(255, 255, 255, alpha))
    if mouth == "scream":
        d.ellipse([hx - 20 * s, hy + 22 * s, hx + 20 * s, hy + 62 * s], fill=(0, 0, 0, alpha), outline=out, width=lw)
    elif mouth == "flat":
        d.line([(hx - 24 * s, hy + 40 * s), (hx + 24 * s, hy + 40 * s)], fill=out, width=lw)
    elif mouth == "sad":
        d.arc([hx - 28 * s, hy + 34 * s, hx + 28 * s, hy + 66 * s], 200, 340, fill=out, width=lw)
    else:
        d.arc([hx - 30 * s, hy + 18 * s, hx + 30 * s, hy + 52 * s], 20, 160, fill=out, width=lw)
    return (hx, hy, hr)


# ======================================================================== эффекты

def lightning(img, x0, y0, x1, y1, t, seed=0):
    """Ветвистая молния с голубым свечением, мерцает."""
    if int(t * 24 + seed) % 5 == 0:
        return
    r = random.Random(int(t * 12) * 31 + seed)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)

    def bolt(ax, ay, bx, by, depth):
        pts = [(ax, ay)]
        n = 10
        for i in range(1, n):
            k = i / n
            pts.append((ax + (bx - ax) * k + r.uniform(-40, 40), ay + (by - ay) * k + r.uniform(-20, 20)))
        pts.append((bx, by))
        od.line(pts, fill=(140, 190, 255, 255), width=14 if depth == 0 else 8)
        if depth < 2:
            for _ in range(2):
                i = r.randint(2, n - 2)
                px, py = pts[i]
                bolt(px, py, px + r.uniform(-220, 220), py + r.uniform(60, 260), depth + 1)

    bolt(x0, y0, x1, y1, 0)
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(14)))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(5)))
    core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(core).bitmap((0, 0), ov.split()[3].point(lambda a: 255 if a > 200 else 0), fill=(255, 255, 255, 255))
    img.alpha_composite(core)


def card(text, sub="", col=RED, seed=0):
    """Большая неоновая карточка: число / слово + подпись."""
    img = background(random.Random(seed), floor=False, spot=False, slats=True)
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 150))
    img.alpha_composite(dark)
    L = Layers()
    from .gfx import fit
    size, lines = fit(text.upper(), 900, 260, 90, "black", 2)
    y = 900 - (len(lines) - 1) * size * 0.55
    for j, l in enumerate(lines):
        L.neon_text((W / 2, y + j * size * 1.05), l, size, col)
    if sub:
        L.c.text((W / 2, y + len(lines) * size * 1.05 - size * 0.25 + 40), sub.upper(), font=font(44, "bold"),
                 fill=WHITE + (230,), anchor="mm")
        L.neon_line([(W / 2 - 320, y + len(lines) * size * 1.05 - size * 0.25 - 10),
                     (W / 2 + 320, y + len(lines) * size * 1.05 - size * 0.25 - 10)], col, 4)
    return L.compose(img, 16, 1)


def timer_card(text, sub="", seed=0):
    img = background(random.Random(seed), floor=False, spot=False, slats=False)
    L = Layers()
    L.neon_ellipse([180, 560, 900, 1280], BLUE, 7)
    L.neon_text((W / 2, 900), text, 190, RED)
    if sub:
        L.c.text((W / 2, 1060), sub.upper(), font=font(44, "bold"), fill=WHITE + (230,), anchor="mm")
    return L.compose(img, 16, 1)


def stamp(d, text, t0, t, cx=W / 2, cy=980):
    """Красный штамп, «падает» с поворотом."""
    k = min(1.0, max(0.0, (t - t0) / 0.18))
    if k <= 0:
        return
    sc = 1.6 - 0.6 * k
    f = font(int(130 * sc), "black")
    w = f.getlength(text) + 80 * sc
    hgt = 190 * sc
    tmp = Image.new("RGBA", (int(w + 40), int(hgt + 40)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    td.rounded_rectangle([20, 20, 20 + w, 20 + hgt], int(18 * sc), outline=RED + (int(255 * k),), width=int(14 * sc))
    td.text((20 + w / 2, 20 + hgt / 2), text, font=f, fill=RED + (int(255 * k),), anchor="mm")
    tmp = tmp.rotate(-12, expand=True, resample=Image.BICUBIC)
    return tmp, (int(cx - tmp.width / 2), int(cy - tmp.height / 2))


def figure(img, pose, cx, floor, h, t, eyes="white", phase=0.0, look=0.0, arms_up=0.0, mouth="flat"):
    """Фигура в позе: stand | sit | lie. Возвращает центр головы в координатах кадра."""
    if pose == "lie":
        tmp = Image.new("RGBA", (int(h * 1.25), int(h * 1.25)), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        xray(td, tmp.width / 2, tmp.height - 10, h, t, eyes, phase, look, arms_up=1.0, mouth=mouth)
        rot = tmp.rotate(90, expand=True, resample=Image.BICUBIC)
        x0, y0 = int(cx - rot.width / 2), int(floor - rot.height / 2 - 60)
        img.alpha_composite(rot, (x0, y0))
        return (x0 + 60, y0 + rot.height / 2)
    d = ImageDraw.Draw(img, "RGBA")
    if pose == "sit":
        return xray(d, cx, floor, h, t, eyes, phase, look, arms_up, legs=0.6, mouth=mouth)
    return xray(d, cx, floor, h, t, eyes, phase, look, arms_up, mouth=mouth)
