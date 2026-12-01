"""Сборка ролика: озвучка → таймлайн → кадры 1080×1920 (Pillow) → MP4 (FFmpeg).

Структура ролика (40–55 с):
  hook   — крючок крупным текстом, слова появляются вместе с голосом
  setup  — завязка, сцена + субтитры с подсветкой слова
  choice — экран выбора A / B + таймер (зритель пишет ответ в комментариях)
  a, b   — оба исхода; у одного неожиданный поворот (вспышка)
  end    — вопрос зрителю + «Comment A or B» + бренд
"""
import math
import os
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import gfx, sfx, tts
from .gfx import FLOOR, H, W, clamp, ease_back, ease_out, fit, font, prog, wrap

FPS = 30
SR = tts.SR
BLUE, ORANGE, YELLOW = (64, 128, 255), (255, 136, 40), (255, 214, 64)
PADS = {"hook": 0.45, "setup": 0.5, "choice": 0.3, "a": 0.6, "b": 0.7, "end": 1.6}


# ======================================================================== таймлайн

def plan(story, cfg, tmp):
    voice, rate, think = cfg["voice"], cfg.get("rate", "+4%"), cfg.get("thinkSeconds", 4)
    lines = [
        ("hook", story["hook"]),
        ("setup", story["setup"]),
        ("choice", f"A: {story['choice_a']}. Or B: {story['choice_b']}. "
                   f"Comment your choice before you see the ending."),
        ("a", "If you chose A. " + story["a"]),
        ("b", "If you chose B. " + story["b"]),
        ("end", story["end"] + " Comment A or B, and follow for a new story every day."),
    ]
    segs, t = [], 0.0
    for i, (kind, text) in enumerate(lines):
        audio, words = tts.speak(text, voice, rate, os.path.join(tmp, f"v{i}"))
        vdur = len(audio) / SR
        dur = vdur + PADS[kind] + (think if kind == "choice" else 0)
        segs.append({"kind": kind, "text": text, "start": t, "vdur": vdur, "dur": dur, "audio": audio,
                     "words": [dict(w, t=w["t"] + t) for w in words]})
        t += dur
    return segs, t


def seg_at(segs, t):
    for s in segs:
        if t < s["start"] + s["dur"]:
            return s
    return segs[-1]


# ======================================================================== звук

def build_audio(segs, total, path, seed, twist):
    n = int(SR * (total + 0.5))
    voice, fx = np.zeros(n, np.float32), np.zeros(n, np.float32)

    def put(buf, t, s, g=1.0):
        st = max(0, int(t * SR))
        e = min(n, st + len(s))
        buf[st:e] += g * s[:e - st]

    cache = {}

    def snd(name):
        if name not in cache:
            cache[name] = sfx.SOUNDS[name]().astype(np.float32)
        return cache[name]

    for s in segs:
        put(voice, s["start"] + 0.05, s["audio"])
        if s["kind"] != "hook":
            put(fx, s["start"] - 0.1, snd("whoosh"), 0.8)
        if s["kind"] == "hook":
            put(fx, 0.02, snd("heartbeat"), 0.9)
        elif s["kind"] == "choice":
            put(fx, s["start"] + 0.35, snd("pop"))
            put(fx, s["start"] + 0.6, snd("pop"))
            t0 = s["start"] + s["vdur"] + 0.2
            secs = int(s["dur"] - s["vdur"] - 0.3)
            for k in range(secs):
                put(fx, t0 + k, snd("tick_hi" if secs - k <= 3 else "tick"))
        elif s["kind"] == twist:
            put(fx, s["start"] + 0.05, snd("rise"), 0.8)
        elif s["kind"] == "end":
            put(fx, s["start"] + 0.05, snd("chime"))
    bed = sfx.drone(total + 0.5, seed).astype(np.float32)[:n]
    fx[:len(bed)] += bed
    # голос громче всего, эффекты приглушаются под голосом
    env = np.convolve(np.abs(voice), np.ones(2205) / 2205, mode="same")
    duck = 1.0 - 0.55 * np.clip(env * 12, 0, 1)
    out = voice * 1.0 + fx * 0.55 * duck
    out = out[:int(SR * total)]
    peak = float(np.max(np.abs(out))) or 1.0
    out = np.tanh(out / peak * 1.3) / math.tanh(1.3) * 0.92
    pcm = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.repeat(pcm[:, None], 2, axis=1).tobytes())


# ======================================================================== рисование

def txt(d, xy, s, size, weight="black", fill=(255, 255, 255), alpha=255, stroke=0, anchor="mm"):
    if alpha <= 0 or not s:
        return
    kw = {}
    if stroke:
        kw = {"stroke_width": int(stroke), "stroke_fill": (0, 0, 0, int(alpha))}
    d.text(xy, s, font=font(size, weight), fill=tuple(fill[:3]) + (int(alpha),), anchor=anchor, **kw)


def pill(d, cx, cy, s, size, bg, fg=(255, 255, 255), alpha=255, padx=34, pady=18):
    f = font(size, "black")
    w = f.getlength(s)
    d.rounded_rectangle([cx - w / 2 - padx, cy - size / 2 - pady, cx + w / 2 + padx, cy + size / 2 + pady],
                        radius=int(size / 2 + pady), fill=tuple(bg) + (int(alpha),))
    txt(d, (cx, cy + 2), s, size, "black", fg, alpha)


def chunks(words, max_w, size, max_words=4):
    """Слова → строки субтитров по 1–4 слова (по ширине)."""
    f = font(size, "extrabold")
    out, cur = [], []
    for w in words:
        test = " ".join(x["w"] for x in cur + [w])
        end_sentence = cur and cur[-1]["w"][-1:] in ".?!:"
        if cur and (f.getlength(test) > max_w or len(cur) >= max_words or end_sentence):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


SUB_STYLE = "clean"  # задаётся из config.json → subtitleStyle: box | pill | clean


def _sub_group(seg, t, max_w, size, max_words):
    key = f"_groups_{size}_{max_words}"
    if key not in seg:
        seg[key] = chunks(seg["words"], max_w, size, max_words)
    cur = None
    for g in seg[key]:
        if t >= g[0]["t"] - 0.05:
            cur = g
    if cur is None or t > cur[-1]["t"] + cur[-1]["d"] + 0.9:
        return None
    return cur


def subtitles(d, seg, t, y=1420, size=None):
    """Субтитры. Три стиля: box (плашка), pill (жёлтая подсветка слова), clean (тонкая обводка)."""
    if not seg["words"]:
        return
    style = SUB_STYLE
    size = size or {"box": 52, "pill": 54, "clean": 50}.get(style, 52)
    max_words = 5 if style == "clean" else 4
    cur = _sub_group(seg, t, 860, size, max_words)
    if not cur:
        return
    f = font(size, "extrabold")
    words = [w["w"] for w in cur]
    gap = size * 0.42
    widths = [f.getlength(w) for w in words]
    total = sum(widths) + gap * (len(words) - 1)
    x0 = W / 2 - total / 2
    k = ease_out(prog(t, cur[0]["t"] - 0.05, 0.16))
    yy = y + (1 - k) * 14
    alpha = int(255 * k)
    if style == "box":
        pad_x, pad_y = 34, 22
        d.rounded_rectangle([x0 - pad_x, yy - size / 2 - pad_y, x0 + total + pad_x, yy + size / 2 + pad_y],
                            radius=22, fill=(0, 0, 0, int(150 * k)))
    # подсвечиваем ровно одно слово — последнее начавшееся
    act = max([i for i, w in enumerate(cur) if w["t"] <= t] or [-1])
    if act >= 0 and t > cur[act]["t"] + max(cur[act]["d"], 0.15) + 0.35:
        act = -1
    x = x0
    for i, (w, s, wl) in enumerate(zip(cur, words, widths)):
        active = i == act
        cx = x + wl / 2
        if style == "pill":
            if active:
                d.rounded_rectangle([x - 12, yy - size / 2 - 10, x + wl + 12, yy + size / 2 + 12],
                                    radius=14, fill=YELLOW + (alpha,))
            txt(d, (cx, yy), s, size, "extrabold", (20, 20, 20) if active else (255, 255, 255), alpha,
                stroke=0 if active else 5)
        elif style == "clean":
            txt(d, (cx, yy), s, size, "extrabold", YELLOW if active else (255, 255, 255), alpha, stroke=4)
        else:  # box
            txt(d, (cx, yy), s, size, "extrabold", YELLOW if active else (255, 255, 255), alpha)
        x += wl + gap


def header(d, story, t):
    a = int(255 * clamp(t / 0.4))
    txt(d, (W / 2, 128), "YOUR MOVE", 40, "black", (255, 255, 255), a * 0.9, stroke=3)
    txt(d, (W / 2, 180), story["title"].upper(), 30, "bold", (255, 214, 64), a * 0.85, stroke=3)


def glow(img, x, y, r, color, alpha):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for i in range(10):
        rr = r * (1 - i / 10)
        od.ellipse([x - rr, y - rr * 1.3, x + rr, y + rr * 1.3], fill=tuple(color) + (int(alpha * (i + 1) / 10),))
    img.alpha_composite(ov)


class Renderer:
    def __init__(self, story, segs, total, seed):
        self.s, self.segs, self.total = story, segs, total
        self.scene = story.get("scene", "room")
        self.bg = gfx.backdrop(self.scene, seed)
        self.atm = gfx.Atmos(self.scene, seed)
        self.dark = self.scene not in gfx.LIGHT
        self.hero_col = (14, 16, 26) if not self.dark else (6, 6, 12)
        self.other_col = (62, 64, 78) if not self.dark else (36, 36, 48)
        self.twist = story.get("twist", "b")
        # подсветка за персонажами на тёмных сценах (один раз)
        self.halo = None
        if self.dark:
            self.halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            glow(self.halo, W / 2, FLOOR - 330, 460, (255, 190, 120), 80)
            self.halo = self.halo.filter(ImageFilter.GaussianBlur(40))

    def camera(self, t):
        z = 1.0 + 0.06 * (t / self.total) + 0.08 * (1 - ease_out(t / 1.2))
        if z <= 1.001:
            return self.bg.copy()
        w, h = int(W / z), int(H / z)
        x0, y0 = (W - w) // 2, int((H - h) * 0.55)
        return self.bg.crop((x0, y0, x0 + w, y0 + h)).resize((W, H), Image.BILINEAR)

    def people(self, d, t, seg, alpha=255):
        others = int(self.s.get("others", 0))
        hero_x = 540 if others == 0 else 400
        look = 0.0 if others == 0 else 0.6
        jump = 0.0
        if seg["kind"] in ("a", "b") and seg["kind"] == self.twist:
            lt = t - seg["start"]
            jump = 60 * math.sin(math.pi * clamp(lt / 0.45)) if lt < 0.45 else 0
        rim = (255, 200, 120) if self.dark else None
        if self.scene == "mirror":  # отражение в зеркале (с задержкой на 1 секунду)
            gfx.person(d, 540, 600, (70, 96, 104), t - 1.0, 0.0, look=0.0, alpha=int(alpha * 0.8),
                       scale=0.62, floor=880)
        gfx.person(d, hero_x, 600, self.hero_col, t, 0.0, rim=rim, look=look, alpha=alpha, jump=jump)
        xs = [740] if others == 1 else [700, 890] if others >= 2 else []
        for i, x in enumerate(xs):
            gfx.person(d, x, 560 - i * 40, self.other_col, t, 1.3 + i, rim=rim, look=-0.6, alpha=alpha,
                       scale=1.0 if i == 0 else 0.9)

    def frame(self, t):
        seg = seg_at(self.segs, t)
        lt = t - seg["start"]
        img = self.camera(t)
        if self.halo is not None:
            img.paste(self.halo, (0, 0), self.halo)
        d = ImageDraw.Draw(img, "RGBA")
        self.atm.draw(d, t)
        k = seg["kind"]
        if k in ("a", "b"):
            tint = BLUE if k == "a" else ORANGE
            d.rectangle([0, 0, W, H], fill=tint + (38,))
        self.people(d, t, seg)
        getattr(self, "f_" + k)(img, d, seg, t, lt)
        if k != "hook":
            header(d, self.s, t)
        # переход: короткое затемнение на старте сегмента
        if 0 < seg["start"] and lt < 0.18:
            d.rectangle([0, 0, W, H], fill=(0, 0, 0, int(255 * (1 - lt / 0.18))))
        return img

    # ---------------------------------------------------------------- сегменты

    def f_hook(self, img, d, seg, t, lt):
        d.rectangle([0, 0, W, H], fill=(0, 0, 0, 120))
        words = seg["words"]
        size, lines = fit(seg["text"], 920, 96, 56, "black", 5)
        f = font(size, "black")
        lh = size * 1.16
        y = 760 - lh * (len(lines) - 1) / 2
        idx = 0
        for line in lines:
            ws = line.split()
            space = f.getlength(" ") + 10
            total = sum(f.getlength(w) for w in ws) + space * (len(ws) - 1)
            x = W / 2 - total / 2
            for w in ws:
                wt = words[idx]["t"] if idx < len(words) else 0
                kk = ease_back(prog(t, wt - 0.05, 0.22))
                if kk > 0:
                    wl = f.getlength(w)
                    col = YELLOW if idx == len(words) - 1 or w.isupper() else (255, 255, 255)
                    txt(d, (x + wl / 2, y), w, size * (0.6 + 0.4 * kk), "black", col, 255 * clamp(kk * 2), stroke=6)
                x += f.getlength(w) + space
                idx += 1
            y += lh
        txt(d, (W / 2, 140), "YOUR MOVE", 42, "black", (255, 255, 255), 230, stroke=3)

    def f_setup(self, img, d, seg, t, lt):
        subtitles(d, seg, t)

    def f_choice(self, img, d, seg, t, lt):
        d.rectangle([0, 0, W, H], fill=(0, 0, 0, int(170 * ease_out(lt / 0.3))))
        txt(d, (W / 2, 420), "WHAT WOULD YOU DO?", 70, "black", (255, 255, 255), 255 * ease_out(lt / 0.3), stroke=4)
        for i, (lab, key, col) in enumerate((("A", "choice_a", BLUE), ("B", "choice_b", ORANGE))):
            kk = ease_back(prog(lt, 0.35 + 0.25 * i, 0.35))
            if kk <= 0:
                continue
            y0 = 560 + i * 330
            cx = W / 2 + (1 - kk) * (-600 if i == 0 else 600)
            d.rounded_rectangle([cx - 450, y0, cx + 450, y0 + 270], 48, fill=col + (245,))
            d.ellipse([cx - 420, y0 + 55, cx - 260, y0 + 215], fill=(255, 255, 255, 255))
            txt(d, (cx - 340, y0 + 137), lab, 100, "black", col)
            size, lines = fit(self.s[key], 520, 70, 40, "black", 2)
            for j, l in enumerate(lines):
                yy = y0 + 135 + (j - (len(lines) - 1) / 2) * size * 1.12
                txt(d, (cx - 225, yy), l, size, "black", (255, 255, 255), anchor="lm")
        think_t0 = seg["vdur"] + 0.2
        think = seg["dur"] - think_t0 - 0.1
        if lt >= think_t0:
            p = clamp((lt - think_t0) / think)
            cx, cy, r = W / 2, 1360, 92
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 40))
            d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * (1 - p), fill=YELLOW + (255,), width=16)
            left = max(1, math.ceil(think * (1 - p)))
            txt(d, (cx, cy + 4), str(left), 88, "black", (255, 255, 255))
            pulse = 1 + 0.06 * math.sin(lt * 8)
            pill(d, W / 2, 1560, "COMMENT A OR B", int(58 * pulse), YELLOW, (20, 20, 20))
        else:
            subtitles(d, seg, t, y=1620)

    def outcome(self, d, seg, t, lt, lab, col):
        kk = ease_back(prog(lt, 0.1, 0.35))
        if kk > 0:
            pill(d, W / 2, 330, f"IF YOU CHOSE {lab}", int(54 * (0.7 + 0.3 * kk)), col, alpha=255 * clamp(kk * 2))
            txt(d, (W / 2, 445), self.s["choice_a" if lab == "A" else "choice_b"], 46, "bold",
                (255, 255, 255), 230 * clamp(kk), stroke=4)
        if seg["kind"] == self.twist and lt < 0.35:
            d.rectangle([0, 0, W, H], fill=(255, 255, 255, int(200 * (1 - lt / 0.35))))
        subtitles(d, seg, t)

    def f_a(self, img, d, seg, t, lt):
        self.outcome(d, seg, t, lt, "A", BLUE)

    def f_b(self, img, d, seg, t, lt):
        self.outcome(d, seg, t, lt, "B", ORANGE)

    def f_end(self, img, d, seg, t, lt):
        d.rectangle([0, 0, W, H], fill=(0, 0, 0, int(175 * ease_out(lt / 0.4))))
        kk = ease_back(prog(lt, 0.1, 0.4))
        size, lines = fit(self.s["end"], 900, 100, 60, "black", 3)
        for j, l in enumerate(lines):
            y = 720 + (j - (len(lines) - 1) / 2) * size * 1.15
            txt(d, (W / 2, y), l, size * (0.7 + 0.3 * kk), "black", (255, 255, 255), 255 * clamp(kk * 2), stroke=6)
        k2 = ease_back(prog(lt, 0.7, 0.35))
        if k2 > 0:
            pulse = 1 + 0.05 * math.sin(lt * 7)
            pill(d, W / 2, 1010, "COMMENT A OR B", int(62 * pulse * (0.7 + 0.3 * k2)), YELLOW, (20, 20, 20),
                 alpha=255 * clamp(k2 * 2))
        k3 = prog(lt, 1.3, 0.4)
        if k3 > 0:
            txt(d, (W / 2, 1180), "New story every day", 50, "bold", (255, 255, 255), 255 * k3, stroke=3)
            txt(d, (W / 2, 1270), "FOLLOW  ·  YOUR MOVE", 46, "black", YELLOW, 255 * k3, stroke=3)


# ======================================================================== рендер

def render(story, cfg, out_path, cover_path=None, preview_every=None, seed=None):
    tmp = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(tmp, exist_ok=True)
    seed = seed if seed is not None else sum(map(ord, story["id"]))
    global SUB_STYLE
    SUB_STYLE = cfg.get("subtitleStyle", "box")
    segs, total = plan(story, cfg, tmp)
    wav = out_path[:-4] + ".wav"
    build_audio(segs, total, wav, seed, story.get("twist", "b"))
    r = Renderer(story, segs, total, seed)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", wav, "-map", "0:v", "-map", "1:a", "-shortest",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    choice = next(s for s in segs if s["kind"] == "choice")
    cover_t = choice["start"] + 1.4
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(int(total * FPS)):
            t = i / FPS
            img = r.frame(t)
            if cover_path and abs(t - cover_t) < 0.5 / FPS:
                img.save(cover_path, quality=90)
            if preview_every and i % preview_every == 0:
                img.save(out_path.replace(".mp4", f"_f{i:04d}.jpg"), quality=80)
            proc.stdin.write(img.tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
        if os.path.exists(wav):
            os.remove(wav)
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg завершился с ошибкой")
    return total


def preview(story, cfg, times, out_dir, seed=None):
    """Отдельные кадры без кодирования видео (для проверки дизайна)."""
    global SUB_STYLE
    SUB_STYLE = cfg.get("subtitleStyle", "box")
    seed = seed if seed is not None else sum(map(ord, story["id"]))
    segs, total = plan(story, cfg, out_dir)
    r = Renderer(story, segs, total, seed)
    paths = []
    for tt in times:
        p = os.path.join(out_dir, f"{story['id']}_{tt:05.1f}.jpg")
        r.frame(min(tt, total - 0.01)).save(p, quality=85)
        paths.append(p)
    return paths, segs, total
