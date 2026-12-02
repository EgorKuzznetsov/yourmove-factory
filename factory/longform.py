"""Длинные видео: одна цельная история на 8–12 минут, без выбора. Горизонтально 1920×1080.

  python -m factory.longform produce [--no-publish] [--scheduled]

Gemini пишет историю (14–20 сцен) → озвучка каждой сцены → рендер 16:9 (локации, персонажи,
медленная панорама, главы, субтитры) → YouTube (обычное видео + главы в описании + обложка)
→ в Telegram обложка + ссылка (+ лёгкая копия видео, если влезает в 50 МБ).
"""
import argparse
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import traceback
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import bank, gfx, sfx, tts
from .drafts import MODELS
from .gfx import clamp, ease_back, ease_out, fit, font, prog
from .net import request
from .publish import telegram, youtube

LW, LH = 1920, 1080
FPS = 24
SR = tts.SR
YELLOW = (255, 214, 64)
STATE = os.path.join(bank.ROOT, "state", "longform.json")
OUT = os.path.join(bank.ROOT, "out")

PROMPT = """You write narrated stories for the YouTube channel "YOUR MOVE". This is a long video: ONE complete,
gripping story told by a narrator, 1600 to 1900 words in total, about 11 minutes when read aloud.
Original story, no real people or brands. Family friendly: no gore, drugs, politics or religion.
Genre: mystery, a strange discovery, an unexpected kindness, a life-changing decision, a twist at the end.
Hook the listener in the first two sentences. Build tension, add one surprising turn in the middle,
and end with a satisfying, emotional twist. Simple English (B1/B2). Short sentences. Never use dashes.
Must be clearly different from these previous stories: {titles}.

Return ONE JSON object with exactly these keys:
"title": 2-5 words,
"yt_title": catchy YouTube title, max 70 characters, may include one emoji,
"thumb_text": 2-4 words in capitals for the thumbnail,
"description": 2 sentences that make people want to watch, no spoilers,
"scenes": array of 16 to 22 objects, each with:
   "chapter": short chapter name (2-4 words). Consecutive scenes may share a chapter. Use 5 to 8 chapters total,
   "scene": one of {scenes},
   "others": number of other characters on screen (0, 1 or 2),
   "mood": one of calm, tense, happy, sad, mystery,
   "text": the narration for this scene, 70 to 120 words."""

MOOD_TINT = {"calm": None, "tense": (180, 40, 40), "happy": (255, 190, 80), "sad": (60, 90, 170),
             "mystery": (110, 60, 180)}


# ======================================================================== история

def load_state():
    return bank.load(STATE, {"published": []})


def ask_story(titles):
    key = os.environ["GEMINI_API_KEY"]
    prompt = PROMPT.format(titles=", ".join(titles[-40:]) or "none", scenes=", ".join(bank.SCENES))
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 1.0, "responseMimeType": "application/json"}}
    models, tried, last = list(MODELS), set(), None
    while models:
        model = models.pop(0)
        if model in tried:
            continue
        tried.add(model)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        for attempt in range(4):
            try:
                res, _ = request("POST", url, data=body, timeout=180)
                txt = res["candidates"][0]["content"]["parts"][0]["text"]
                txt = re.sub(r"^```(json)?|```$", "", txt.strip())
                print(f"Gemini: модель {model}")
                return json.loads(txt)
            except Exception as e:
                last = e
                if attempt < 3 and re.search(r"HTTP (503|429|500)", str(e)) and "per day" not in str(e) and "quota" not in str(e).lower():
                    time.sleep(15 * (attempt + 1))
                    continue
                hint = re.search(r"use models/([\w.\-]+)", str(e))
                if hint:
                    models.insert(0, hint.group(1))
                print(f"⚠️  Gemini {model}: {str(e)[:160]}")
                break
    raise RuntimeError(f"Gemini недоступен: {last}")


def clean(s):
    return s.replace("—", ",").replace("–", ",").strip()


def validate(st):
    errs = []
    for k in ("title", "yt_title", "thumb_text", "description", "scenes"):
        if not st.get(k):
            errs.append(f"нет {k}")
    sc = st.get("scenes") or []
    if not 12 <= len(sc) <= 26:
        errs.append(f"сцен {len(sc)}")
    words = sum(len(str(s.get("text", "")).split()) for s in sc)
    if not 1250 <= words <= 2300:
        errs.append(f"слов {words}")
    for s in sc:
        if s.get("scene") not in bank.SCENES:
            s["scene"] = "room"
        s["others"] = max(0, min(2, int(s.get("others", 0) or 0)))
        s["mood"] = s.get("mood") if s.get("mood") in MOOD_TINT else "calm"
        s["text"] = clean(str(s.get("text", "")))
        s["chapter"] = clean(str(s.get("chapter") or "Chapter"))
    return errs


def new_story():
    titles = [p["title"] for p in load_state()["published"]]
    for attempt in range(3):
        st = ask_story(titles)
        for k in ("title", "yt_title", "thumb_text", "description"):
            st[k] = clean(str(st.get(k, "")))
        errs = validate(st)
        if not errs:
            return st
        print("⚠️  история отклонена:", errs)
    raise RuntimeError("Gemini не написал подходящую историю: " + "; ".join(errs))


# ======================================================================== таймлайн и звук

INTRO, OUTRO, GAP = 4.0, 7.0, 0.7


def plan(story, cfg, tmp):
    voice, rate = cfg.get("voice"), cfg.get("longRate", cfg.get("rate", "+0%"))
    segs, t = [], INTRO
    for i, sc in enumerate(story["scenes"]):
        audio, words = tts.speak(sc["text"], voice, rate, os.path.join(tmp, f"L{i}"))
        vdur = len(audio) / SR
        dur = vdur + GAP + (0.6 if i + 1 < len(story["scenes"]) and story["scenes"][i + 1]["chapter"] != sc["chapter"] else 0)
        segs.append(dict(sc, start=t, vdur=vdur, dur=dur, audio=audio,
                         words=[dict(w, t=w["t"] + t + 0.15) for w in words]))
        t += dur
    return segs, t + OUTRO


def build_audio(segs, total, path, seed):
    n = int(SR * (total + 0.5))
    voice, fx = np.zeros(n, np.float32), np.zeros(n, np.float32)

    def put(buf, t, s, g=1.0):
        st = max(0, int(t * SR))
        e = min(n, st + len(s))
        buf[st:e] += g * s[:e - st]

    put(fx, 0.2, sfx.SOUNDS["heartbeat"]().astype(np.float32), 0.8)
    put(fx, INTRO - 0.4, sfx.SOUNDS["whoosh"]().astype(np.float32), 0.6)
    prev = None
    for s in segs:
        put(voice, s["start"] + 0.15, s["audio"])
        if prev is not None and s["chapter"] != prev:
            put(fx, s["start"] - 0.3, sfx.SOUNDS["whoosh"]().astype(np.float32), 0.45)
        prev = s["chapter"]
    put(fx, total - OUTRO + 0.2, sfx.SOUNDS["chime"]().astype(np.float32), 0.8)
    # фон: дрон, слегка меняется по главам (разные seed)
    for s in segs:
        part = sfx.drone(s["dur"] + 0.01, seed + sum(map(ord, s["chapter"])) % 97).astype(np.float32)
        put(fx, s["start"], part, 0.9)
    env = np.convolve(np.abs(voice), np.ones(2205) / 2205, mode="same")
    out = voice + fx * 0.5 * (1.0 - 0.55 * np.clip(env * 12, 0, 1))
    out = out[:int(SR * total)]
    peak = float(np.max(np.abs(out))) or 1.0
    out = np.tanh(out / peak * 1.25) / math.tanh(1.25) * 0.9
    pcm = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.repeat(pcm[:, None], 2, axis=1).tobytes())


# ======================================================================== графика 16:9

def txt(d, xy, s, size, weight="extrabold", fill=(255, 255, 255), alpha=255, stroke=0, anchor="mm"):
    if alpha <= 0 or not s:
        return
    kw = {"stroke_width": int(stroke), "stroke_fill": (0, 0, 0, int(alpha))} if stroke else {}
    d.text(xy, s, font=font(size, weight), fill=tuple(fill[:3]) + (int(alpha),), anchor=anchor, **kw)


class Scene:
    """Фон сцены: вертикальный фон фабрики → широкая полоса 16:9 с запасом для панорамы."""
    PAN = 1.12

    def __init__(self, name, mood, seed):
        v = gfx.backdrop(name, seed)  # 1080×1920
        band = v.crop((0, 600, 1080, 1208))  # 1080×608 ≈ 16:9
        self.img = band.resize((int(LW * self.PAN), int(LH * self.PAN)), Image.LANCZOS)
        tint = MOOD_TINT.get(mood)
        if tint:
            ov = Image.new("RGB", self.img.size, tint)
            self.img = Image.blend(self.img, ov, 0.10)
        self.dark = name not in gfx.LIGHT
        self.name = name
        r = random.Random(seed)
        self.dir = r.choice([-1, 1])
        self.drops = [(r.uniform(0, LW), r.uniform(0, LH), r.uniform(700, 1100)) for _ in range(170)]
        self.dots = [(r.uniform(0, LW), r.uniform(0, LH * 0.8), r.uniform(1.5, 4), r.uniform(0, 6.3))
                     for _ in range(90)]

    def base(self, p):
        mw, mh = self.img.size[0] - LW, self.img.size[1] - LH
        x = int(mw * (0.5 + self.dir * (p - 0.5)))
        y = int(mh * (0.6 - 0.2 * p))
        return self.img.crop((x, y, x + LW, y + LH))

    def atmos(self, d, t):
        if self.name == "night":
            for x, y, v in self.drops:
                yy, xx = (y + v * t) % LH, (x - 0.18 * v * t) % LW
                d.line([(xx, yy), (xx - 6, yy + 28)], fill=(170, 190, 255, 100), width=2)
        elif self.name == "space":
            for x, y, r, ph in self.dots:
                a = int(120 + 120 * math.sin(t * 2.0 + ph))
                d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, max(30, a)))
        else:
            for x, y, r, ph in self.dots[:30]:
                yy = (y - t * 14) % (LH * 0.8)
                d.ellipse([x - 3, yy - 3, x + 3, yy + 3], fill=(255, 255, 255, int(50 + 40 * math.sin(t + ph))))


def bottom_shade():
    ov = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for i in range(40):
        y = 700 + i * 10
        d.rectangle([0, y, LW, y + 10], fill=(0, 0, 0, int(190 * i / 39)))
    return ov


def chunks(words, max_w, size, max_words=7):
    f = font(size, "extrabold")
    out, cur = [], []
    for w in words:
        test = " ".join(x["w"] for x in cur + [w])
        end = cur and cur[-1]["w"][-1:] in ".?!:"
        if cur and (f.getlength(test) > max_w or len(cur) >= max_words or end):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def subtitles(d, seg, t, y=985, size=50):
    groups = seg.setdefault("_g", chunks(seg["words"], 1500, size))
    cur = None
    for g in groups:
        if t >= g[0]["t"] - 0.05:
            cur = g
    if cur is None or t > cur[-1]["t"] + cur[-1]["d"] + 0.8:
        return
    f = font(size, "extrabold")
    words = [w["w"] for w in cur]
    widths = [f.getlength(w) for w in words]
    gap = size * 0.42
    x = LW / 2 - (sum(widths) + gap * (len(words) - 1)) / 2
    act = max([i for i, w in enumerate(cur) if w["t"] <= t] or [-1])
    k = ease_out(prog(t, cur[0]["t"] - 0.05, 0.15))
    for i, (s, wl) in enumerate(zip(words, widths)):
        txt(d, (x + wl / 2, y + (1 - k) * 10), s, size, "extrabold", YELLOW if i == act else (255, 255, 255),
            255 * k, stroke=4)
        x += wl + gap


class LongRenderer:
    def __init__(self, story, segs, total, seed):
        self.story, self.segs, self.total = story, segs, total
        self.scenes = {}
        self.seed = seed
        self.shade = bottom_shade()
        self.chapters = []
        for s in segs:
            if not self.chapters or self.chapters[-1][1] != s["chapter"]:
                self.chapters.append((s["start"], s["chapter"]))

    def scene(self, i):
        if i not in self.scenes:
            s = self.segs[i]
            self.scenes = {i: Scene(s["scene"], s["mood"], self.seed + i * 7)}
        return self.scenes[i]

    def seg_index(self, t):
        for i, s in enumerate(self.segs):
            if t < s["start"] + s["dur"]:
                return i
        return len(self.segs) - 1

    def people(self, d, t, sc, seg, dark):
        others = seg["others"]
        hero_x = LW / 2 if others == 0 else 760
        col_h = (6, 6, 12) if dark else (14, 16, 26)
        col_o = (36, 36, 48) if dark else (62, 64, 78)
        rim = (255, 200, 120) if dark else None
        floor = LH + 150
        gfx.person(d, hero_x, 900, col_h, t, 0.0, rim=rim, look=0.0 if others == 0 else 0.6, floor=floor)
        for j, x in enumerate([1180] if others == 1 else [1130, 1420] if others >= 2 else []):
            gfx.person(d, x, 860 - j * 50, col_o, t, 1.3 + j, rim=rim, look=-0.6, floor=floor)

    def frame(self, t):
        if t < INTRO:
            return self.intro(t)
        if t >= self.total - OUTRO:
            return self.outro(t)
        i = self.seg_index(t)
        seg = self.segs[i]
        sc = self.scene(i)
        p = clamp((t - seg["start"]) / max(seg["dur"], 0.1))
        img = sc.base(p).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        sc.atmos(d, t)
        self.people(d, t, sc, seg, sc.dark)
        img.paste(self.shade, (0, 0), self.shade)
        d = ImageDraw.Draw(img, "RGBA")
        txt(d, (LW - 40, 46), "YOUR MOVE", 30, "black", (255, 255, 255), 200, stroke=3, anchor="rm")
        # заголовок главы
        for st, name in self.chapters:
            if st <= t < st + 3.2:
                k = ease_out(prog(t, st, 0.4)) * (1 - prog(t, st + 2.6, 0.6))
                n = [c[1] for c in self.chapters].index(name) + 1
                txt(d, (70, 70), f"CHAPTER {n}", 28, "bold", YELLOW, 255 * k, stroke=3, anchor="lm")
                txt(d, (70, 118), name.upper(), 46, "black", (255, 255, 255), 255 * k, stroke=4, anchor="lm")
        subtitles(d, seg, t)
        lt = t - seg["start"]
        if lt < 0.35 and i > 0:
            d.rectangle([0, 0, LW, LH], fill=(0, 0, 0, int(255 * (1 - lt / 0.35))))
        return img

    def intro(self, t):
        sc = self.scene(0)
        img = sc.base(0.0).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        sc.atmos(d, t)
        d.rectangle([0, 0, LW, LH], fill=(0, 0, 0, 150))
        k = ease_back(prog(t, 0.3, 0.6))
        txt(d, (LW / 2, 400), "YOUR MOVE PRESENTS", 34, "bold", YELLOW, 255 * clamp(k * 2), stroke=3)
        size, lines = fit(self.story["title"].upper(), 1500, 120, 60, "black", 2)
        for j, l in enumerate(lines):
            txt(d, (LW / 2, 540 + j * size * 1.1), l, size * (0.8 + 0.2 * k), "black", (255, 255, 255),
                255 * clamp(k * 2), stroke=6)
        if t > INTRO - 0.5:
            d.rectangle([0, 0, LW, LH], fill=(0, 0, 0, int(255 * (t - INTRO + 0.5) / 0.5)))
        return img

    def outro(self, t):
        lt = t - (self.total - OUTRO)
        sc = self.scene(len(self.segs) - 1)
        img = sc.base(1.0).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        d.rectangle([0, 0, LW, LH], fill=(0, 0, 0, int(190 * ease_out(lt / 0.6))))
        k = ease_back(prog(lt, 0.3, 0.5))
        txt(d, (LW / 2, 430), "THE END", 110, "black", (255, 255, 255), 255 * clamp(k * 2), stroke=6)
        k2 = ease_out(prog(lt, 1.0, 0.5))
        txt(d, (LW / 2, 580), "What would YOU have done? Tell us in the comments.", 44, "bold",
            (255, 255, 255), 255 * k2, stroke=3)
        txt(d, (LW / 2, 680), "SUBSCRIBE  ·  NEW STORIES EVERY DAY", 46, "black", YELLOW, 255 * k2, stroke=3)
        return img


def thumbnail(story, path, seed):
    sc = Scene(story["scenes"][0]["scene"], "mystery", seed)
    img = sc.base(0.5).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([0, 0, LW, LH], fill=(0, 0, 0, 90))
    gfx.person(d, 1450, 1000, (6, 6, 12), 0.5, 0.0, rim=(255, 200, 120), look=-0.5, floor=LH + 150)
    size, lines = fit(story["thumb_text"].upper(), 1100, 190, 90, "black", 3)
    y = LH / 2 - (len(lines) - 1) * size * 0.55
    for j, l in enumerate(lines):
        txt(d, (90, y + j * size * 1.08), l, size, "black", YELLOW if j == len(lines) - 1 else (255, 255, 255),
            stroke=12, anchor="lm")
    txt(d, (90, 90), "YOUR MOVE", 50, "black", (255, 255, 255), stroke=5, anchor="lm")
    img.resize((1280, 720), Image.LANCZOS).save(path, quality=92)


# ======================================================================== сборка

def render(story, cfg, out_path, seed=7, preview_times=None):
    tmp = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(tmp, exist_ok=True)
    segs, total = plan(story, cfg, tmp)
    r = LongRenderer(story, segs, total, seed)
    if preview_times:
        return [r.frame(tt).save(os.path.join(tmp, f"long_{tt:06.1f}.jpg"), quality=85) or
                os.path.join(tmp, f"long_{tt:06.1f}.jpg") for tt in preview_times], segs, total
    wav = out_path[:-4] + ".wav"
    build_audio(segs, total, wav, seed)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LW}x{LH}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-shortest",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(int(total * FPS)):
            proc.stdin.write(r.frame(i / FPS).tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
        if os.path.exists(wav):
            os.remove(wav)
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg завершился с ошибкой")
    return segs, total, r.chapters


def fmt(t):
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def description(story, chapters, cfg):
    lines = [story["description"], "", "Chapters:", "0:00 Intro"]
    lines += [f"{fmt(st)} {name}" for st, name in chapters]
    lines += ["", "What would it feel like? New stories every day. Subscribe to YOUR MOVE.", "",
              "#whatif #whatwoulditfeellike #story #animation #yourmove"]
    return "\n".join(lines)


def small_copy(src, dst):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf", "scale=854:480", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "32", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart",
                    dst], check=True)
    return os.path.getsize(dst) < 49 * 1024 * 1024


def due(cfg):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    lc = cfg.get("longform", {})
    now = datetime.now(ZoneInfo(cfg.get("timezone", "Europe/Berlin")))
    if now.weekday() != int(lc.get("weekday", 6)):
        return False
    hh, mm = map(int, lc.get("time", "14:00").split(":"))
    if now.hour * 60 + now.minute < hh * 60 + mm - 10:
        return False
    today = now.strftime("%Y-%m-%d")
    return not any(p.get("date") == today for p in load_state()["published"])


def produce(publish=True, scheduled=False):
    cfg = bank.load(os.path.join(bank.ROOT, "config.json"), {})
    if scheduled and not due(cfg):
        print("Не время для длинного видео — пропуск")
        return
    if scheduled and publish and not os.environ.get("YT_REFRESH_TOKEN"):
        print("YouTube не подключён — пропуск")
        return
    t0 = time.time()
    style = cfg.get("longform", {}).get("style", "neon")
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "long.mp4")
    thumb = os.path.join(OUT, "long_thumb.jpg")
    seed = int(time.time()) % 10000
    if style == "neon":
        from . import longneon
        story = longneon.new_story([p["title"] for p in load_state()["published"]])
        segs, total, chapters = longneon.render(story, cfg, path, seed)
        longneon.thumbnail(story, thumb, seed)
    else:
        story = new_story()
        segs, total, chapters = render(story, cfg, path, seed)
        thumbnail(story, thumb, seed)
    desc = description(story, chapters, cfg)
    bank.save(os.path.join(OUT, "long_meta.json"), {
        "title": story["title"], "yt_title": story["yt_title"][:100], "description": desc,
        "minutes": round(total / 60, 1),
        "tags": ["what would it feel like", "what if", "story", "animation", story["title"]]})
    print(f"🎬 «{story['title']}»: {total / 60:.1f} мин, {len(segs)} сцен, рендер {time.time() - t0:.0f} с")
    url = None
    if publish:
        tok = youtube.access_token()
        if tok:
            meta = {"title": story["yt_title"][:100], "description": desc,
                    "tags": ["what would it feel like", "what if", "story", "animation", "apocalypse",
                             "last person on earth", story["title"]]}
            yt = youtube.upload(path, meta, tok, cfg.get("youtube", {}).get("privacy", "public"), "24", short=False)
            url = yt["url"]
            youtube.set_thumbnail(yt["id"], thumb, tok)
            print("▶️ YouTube:", url)
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo(cfg.get("timezone", "Europe/Berlin")))
    if publish:
        st = load_state()
        st["published"].append({"date": now.strftime("%Y-%m-%d"), "title": story["title"], "url": url,
                                "minutes": round(total / 60, 1)})
        bank.save(STATE, st)
    cap = (f"🎞 Длинная история: {story['title']} ({total / 60:.1f} мин)\n"
           + (f"▶️ {url}\n" if url else "(проверочный запуск, на YouTube не загружено)\n")
           + f"\n{story['yt_title']}\n\n" + "\n".join(f"{fmt(s)} {n}" for s, n in chapters))
    telegram.send_photo(thumb, cap)
    small = os.path.join(OUT, "long_small.mp4")
    try:
        if small_copy(path, small):
            telegram.send_video(small, f"🎞 {story['title']} (лёгкая копия)", None, 854, 480)
    except Exception as e:
        print("⚠️  копия в Telegram:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["produce", "preview", "publish-saved", "set-thumb"])
    ap.add_argument("--video", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--desc", default="")
    ap.add_argument("--scheduled", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "set-thumb":
            tok = youtube.access_token()
            ok = youtube.set_thumbnail(a.video, os.path.join(OUT, "long_thumb.jpg"), tok)
            telegram.send_text("🖼 Обложка установлена" if ok else "⚠️ Обложку поставить не удалось, см. лог")
            if not ok:
                sys.exit(1)
        elif a.cmd == "publish-saved":
            publish_saved(OUT, a.title or None, a.desc or None)
        else:
            produce(publish=a.cmd == "produce", scheduled=a.scheduled)
    except Exception as e:
        traceback.print_exc()
        telegram.send_text(f"❌ YOUR MOVE, длинное видео: {str(e)[:800]}")
        sys.exit(1)



def publish_saved(out_dir, yt_title=None, desc=None):
    """Публикует уже собранный ролик (out/long.mp4 + long_thumb.jpg + long_meta.json) без пересборки."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    meta = bank.load(os.path.join(out_dir, "long_meta.json"), {})
    title = (yt_title or meta.get("yt_title") or "").strip()
    if not title:
        raise RuntimeError("Нет названия: укажи его в поле title при запуске")
    body = (desc or meta.get("description") or "").strip()
    body = body.replace("\\n", "\n")
    if "#" not in body:
        body += "\n\nWhat would it feel like? New stories every day. Subscribe to YOUR MOVE.\n\n" \
                "#whatif #whatwoulditfeellike #story #animation #yourmove"
    tok = youtube.access_token()
    if not tok:
        raise RuntimeError("YouTube не подключён")
    yt = youtube.upload(os.path.join(out_dir, "long.mp4"),
                        {"title": title[:100], "description": body,
                         "tags": meta.get("tags", ["what would it feel like", "what if", "story", "animation"])},
                        tok, "public", "24", short=False)
    thumb = os.path.join(out_dir, "long_thumb.jpg")
    ok = os.path.exists(thumb) and youtube.set_thumbnail(yt["id"], thumb, tok)
    st = load_state()
    st["published"].append({"date": datetime.now(ZoneInfo("Europe/Berlin")).strftime("%Y-%m-%d"),
                            "title": meta.get("title", title), "url": yt["url"], "minutes": meta.get("minutes")})
    bank.save(STATE, st)
    telegram.send_text(f"🎞 Опубликовано: {title}\n▶️ {yt['url']}\n"
                       + ("🖼 Обложка установлена" if ok else "⚠️ Обложка не установлена: подтверди канал по телефону "
                          "(youtube.com/verify) и загрузи её вручную в YouTube Studio"))
    print("▶️", yt["url"])


if __name__ == "__main__":
    main()
