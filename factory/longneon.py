"""Длинные ролики в неоновом стиле: «What would it feel like…?» на 10–12 минут, 1920×1080.

Темы-сценарии «что если»: остаться последним человеком на Земле, пережить апокалипсис,
проснуться через 1000 лет, жить без Солнца… От второго лица, с главами.

Кадр собирается так: вертикальный неоновый кадр (feel.Renderer — сцены, рентген-фигуры, карточки,
таймеры, штампы, молнии) → вырезается сцена → ставится в центр широкого неонового «зала» с мягкими
краями → сверху крупные слова (ключевые красным), слева вверху глава.
"""
import json
import math
import os
import random
import re
import subprocess
import time

from PIL import Image, ImageDraw, ImageFilter

from . import bank, feel, neon, tts
from .gfx import ease_out, fit, font, prog
from .net import request

LW, LH, FPS = 1920, 1080, 24
SR = tts.SR

PROMPT = """You write a LONG narrated YouTube video in the series "What would it feel like?".
It is a "what if" scenario experienced by the viewer in second person ("You wake up..."), present tense.
Scenario ideas: being the last person on Earth, surviving the first year of an apocalypse, waking up 1000 years
in the future, living one week without the Sun, being stranded on Mars, the internet disappearing forever,
falling into a black hole, living on the bottom of the ocean, a world where nobody can sleep.
Pick ONE scenario that is different from these previous ones: {titles}.

Make it gripping: start in the middle of the most intense moment, then go back ("Three days earlier...").
Ground it in real science and real numbers where possible (how long power plants keep running, how fast food spoils,
temperatures, distances), and say "scientists estimate" when something is an estimate.
Rising tension, one big surprise in the middle, an emotional or surprising ending.
Family friendly: no gore, no descriptions of injuries. Simple English. Short sentences. Never use dashes.
Length: 1700 to 2000 words in total (about 11 to 12 minutes read aloud).

Return ONE JSON object with exactly these keys:
"title": 2 to 5 words,
"yt_title": catchy YouTube title, max 70 characters, starts with "What would it feel like", may include one emoji,
"thumb_text": 2 to 4 words in capitals for the thumbnail,
"description": 2 sentences, no spoilers,
"beats": array of 55 to 80 objects, each:
   "chapter": short chapter name (2 to 4 words); consecutive beats share a chapter; 6 to 9 chapters in total,
   "text": 18 to 34 words of narration,
   "visual": one of wide, close, card, timer, stamp, crowd,
      (card = a big number or word with a small caption, timer = a time or count like DAY 3 or 72 HOURS,
       stamp = a one word verdict, crowd = many people),
   "card": text for card, timer or stamp (max 12 characters), empty otherwise,
   "sub": small caption under a card (max 24 characters), may be empty,
   "scene": one of {scenes},
   "others": other people on screen (0 to 3; use 0 when the viewer is alone),
   "fx": one of none, lightning, shake, flash,
   "red": 1 or 2 key words from the text to highlight in red.
Use at least one card, timer or stamp every 4 beats. Never the same visual three times in a row."""


# ======================================================================== история

def ask(titles):
    from .drafts import MODELS
    key = os.environ["GEMINI_API_KEY"]
    prompt = PROMPT.format(titles="; ".join(titles[-40:]) or "none", scenes=", ".join(neon.SCENES))
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.95, "responseMimeType": "application/json",
                                 "maxOutputTokens": 30000}}
    models, tried, last = list(MODELS), set(), None
    while models:
        model = models.pop(0)
        if model in tried:
            continue
        tried.add(model)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        for attempt in range(4):
            try:
                res, _ = request("POST", url, data=body, timeout=300)
                txt = res["candidates"][0]["content"]["parts"][0]["text"]
                print(f"Gemini: модель {model}")
                return json.loads(re.sub(r"^```(json)?|```$", "", txt.strip()))
            except Exception as e:
                last = e
                if attempt < 3 and re.search(r"HTTP (503|429|500)", str(e)) and "per day" not in str(e) and "quota" not in str(e).lower():
                    time.sleep(20 * (attempt + 1))
                    continue
                hint = re.search(r"use models/([\w.\-]+)", str(e))
                if hint:
                    models.insert(0, hint.group(1))
                print(f"⚠️  Gemini {model}: {str(e)[:160]}")
                break
    raise RuntimeError(f"Gemini недоступен: {last}")


def validate(st):
    errs = []
    for k in ("title", "yt_title", "thumb_text", "description", "beats"):
        if not st.get(k):
            errs.append(f"нет {k}")
    beats = st.get("beats") or []
    words = sum(len(str(b.get("text", "")).split()) for b in beats)
    if not 30 <= len(beats) <= 110:
        errs.append(f"фраз {len(beats)}")
    if not 1300 <= words <= 2600:
        errs.append(f"слов {words}")
    tmp = {"topic": "x", "title": "x", "yt_title": "x", "end": "x", "beats": beats}
    feel.validate(tmp)  # нормализует visual/fx/scene/others/card/sub/red
    for b in beats:
        b["chapter"] = feel.clean(b.get("chapter") or "Chapter")
    for k in ("title", "yt_title", "thumb_text", "description"):
        st[k] = feel.clean(st.get(k, ""))
    return errs


def new_story(titles):
    errs = []
    for _ in range(3):
        st = ask(titles)
        errs = validate(st)
        if not errs:
            return st
        print("⚠️  история отклонена:", errs)
    raise RuntimeError("Gemini не написал подходящую историю: " + "; ".join(errs))


# ======================================================================== таймлайн

INTRO, OUTRO = 4.0, 8.0


def plan(story, cfg, tmp):
    voice, rate = cfg.get("voice"), cfg.get("longRate", "+0%")
    segs, t = [], INTRO
    beats = story["beats"]
    for i, b in enumerate(beats):
        audio, words = tts.speak(b["text"], voice, rate, os.path.join(tmp, f"N{i}"))
        vdur = len(audio) / SR
        new_ch = i + 1 < len(beats) and beats[i + 1]["chapter"] != b["chapter"]
        dur = vdur + (0.9 if new_ch else 0.2)
        segs.append(dict(b, start=t, vdur=vdur, dur=dur, audio=audio, words=[dict(w, t=w["t"] + t) for w in words]))
        if i % 10 == 9:
            print(f"   озвучено {i + 1}/{len(beats)}")
        t += dur
    return segs, t + OUTRO


# ======================================================================== широкий кадр

def wide_background(seed):
    """Широкий неоновый «зал»: тёмные рейки, красное зарево снизу, два прожектора."""
    img = Image.new("RGBA", (LW, LH), (6, 4, 6, 255))
    d = ImageDraw.Draw(img)
    for i in range(40):
        y = int(LH * 0.4 + i * LH * 0.6 / 40)
        k = i / 39
        d.rectangle([0, y, LW, y + LH // 40 + 2], fill=(int(6 + 66 * k), int(4 + 4 * k), int(6 + 10 * k), 255))
    for x in range(-20, LW + 40, 56):
        d.rectangle([x, 0, x + 34, int(LH * 0.78)], fill=(20, 11, 13, 255))
    ov = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for cx in (LW * 0.18, LW * 0.82):
        od.polygon([(cx - 40, 0), (cx + 40, 0), (cx + 260, LH), (cx - 260, LH)], fill=(255, 255, 255, 14))
    od.ellipse([LW * 0.1, LH * 0.82, LW * 0.9, LH * 1.15], fill=(255, 40, 60, 46))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(40)))
    return img


def feather_mask(w, h, edge=110):
    m = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(m)
    for i in range(edge):
        a = int(255 * (i / edge) ** 1.4)
        d.line([(i, 0), (i, h)], fill=a)
        d.line([(w - 1 - i, 0), (w - 1 - i, h)], fill=a)
    return m


def wide_caption(d, seg, t):
    """Крупные слова сверху, как в Shorts, но под широкий кадр."""
    gs = seg.setdefault("_wg", feel.groups(seg["words"], size=78, max_w=1500))
    cur = None
    for g in gs:
        if t >= g[0]["t"] - 0.04:
            cur = g
    if cur is None or t > cur[-1]["t"] + cur[-1]["d"] + 0.6:
        return
    red = {feel.word_key(x) for r in seg.get("red", []) for x in r.split()}
    f = font(78, "black")
    ws = [w["w"].upper() for w in cur]
    widths = [f.getlength(w) for w in ws]
    gap = 24
    k = prog(t, cur[0]["t"] - 0.04, 0.12)
    sc = 1.15 - 0.15 * ease_out(k)
    x = LW / 2 - (sum(widths) + gap * (len(ws) - 1)) * sc / 2
    for w, s, wl in zip(cur, ws, widths):
        key = feel.word_key(w["w"])
        col = neon.RED if (key in red or any(ch.isdigit() for ch in key)) else (255, 255, 255)
        d.text((x + wl * sc / 2, 120), s, font=font(int(78 * sc), "black"), fill=col + (255,), anchor="mm",
               stroke_width=7, stroke_fill=(0, 0, 0, 255))
        x += (wl + gap) * sc


class WideRenderer:
    CROP = (0, 240, 1080, 1620)  # из вертикального кадра: сцена + фигура (1080×1380)

    def __init__(self, story, segs, total, seed):
        self.story, self.segs, self.total = story, segs, total
        self.inner = feel.Renderer({"end": "", "series": ""}, segs, total, seed)
        self.inner.captions = False
        self.bg = wide_background(seed)
        ih = LH
        iw = int(1080 * ih / (self.CROP[3] - self.CROP[1]))
        self.isize = (iw, ih)
        self.mask = feather_mask(iw, ih)
        self.chapters = []
        for s in segs:
            if not self.chapters or self.chapters[-1][1] != s["chapter"]:
                self.chapters.append((s["start"], s["chapter"]))

    def compose(self, vert):
        img = self.bg.copy()
        inner = vert.crop(self.CROP).resize(self.isize, Image.BILINEAR)
        img.paste(inner, ((LW - self.isize[0]) // 2, 0), self.mask)
        return img

    def frame(self, t):
        if t < INTRO:
            return self.intro(t)
        if t >= self.total - OUTRO:
            return self.outro(t)
        vert = self.inner.frame(t)
        img = self.compose(vert).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        seg = next((s for s in self.segs if t < s["start"] + s["dur"]), self.segs[-1])
        wide_caption(d, seg, t)
        d.text((LW - 40, LH - 40), "YOUR MOVE", font=font(30, "black"), fill=(255, 255, 255, 170), anchor="rs")
        for n, (st, name) in enumerate(self.chapters, 1):
            if st <= t < st + 3.4:
                k = ease_out(prog(t, st, 0.4)) * (1 - prog(t, st + 2.8, 0.6))
                d.text((60, LH - 150), f"CHAPTER {n}", font=font(30, "bold"), fill=neon.RED + (int(255 * k),),
                       anchor="ls")
                d.text((60, LH - 90), name.upper(), font=font(54, "black"), fill=(255, 255, 255, int(255 * k)),
                       anchor="ls", stroke_width=5, stroke_fill=(0, 0, 0, int(255 * k)))
        return img

    def title_card(self, title_top, title, sub=None, k=1.0):
        img = self.bg.copy()
        L = neon.Layers.__new__(neon.Layers)
        L.crisp = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
        L.glow = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
        L.c, L.g = ImageDraw.Draw(L.crisp), ImageDraw.Draw(L.glow)
        L.c.text((LW / 2, 330), title_top, font=font(40, "bold"), fill=(255, 255, 255, int(230 * k)), anchor="mm")
        size, lines = fit(title.upper(), 1600, 150, 70, "black", 2)
        for j, l in enumerate(lines):
            L.neon_text((LW / 2, 520 + j * size * 1.05), l, size, neon.RED)
        if sub:
            L.c.text((LW / 2, 520 + len(lines) * size * 1.05 + 20), sub, font=font(46, "black"),
                     fill=(255, 255, 255, int(235 * k)), anchor="mm")
        return L.compose(img, 18, 1).convert("RGB")

    def intro(self, t):
        if not hasattr(self, "_intro"):
            self._intro = self.title_card("WHAT WOULD IT FEEL LIKE", self.story["title"])
        img = self._intro.copy()
        d = ImageDraw.Draw(img, "RGBA")
        a = 1 - ease_out(prog(t, 0.0, 0.6))
        if t > INTRO - 0.4:
            a = prog(t, INTRO - 0.4, 0.4)
        d.rectangle([0, 0, LW, LH], fill=(0, 0, 0, int(255 * a)))
        return img

    def outro(self, t):
        if not hasattr(self, "_outro"):
            self._outro = self.title_card("THANK YOU FOR WATCHING", "WHAT WOULD YOU DO?",
                                          "COMMENT BELOW  ·  SUBSCRIBE TO YOUR MOVE")
        img = self._outro.copy()
        d = ImageDraw.Draw(img, "RGBA")
        lt = t - (self.total - OUTRO)
        d.rectangle([0, 0, LW, LH], fill=(0, 0, 0, int(255 * (1 - ease_out(prog(lt, 0, 0.6))))))
        return img


def thumbnail(story, path, seed):
    img = wide_background(seed)
    v = neon.scene_image(story["beats"][0]["scene"], seed)
    d = ImageDraw.Draw(v, "RGBA")
    neon.xray(d, 540, neon.FLOOR_Y, 900, 0.5, "white", mouth="scream")
    inner = v.crop((0, 240, 1080, 1620)).resize((845, 1080), Image.LANCZOS)
    img.paste(inner, (LW - 845 - 40, 0), feather_mask(845, 1080, 90))
    L = neon.Layers.__new__(neon.Layers)
    L.crisp = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
    L.glow = Image.new("RGBA", (LW, LH), (0, 0, 0, 0))
    L.c, L.g = ImageDraw.Draw(L.crisp), ImageDraw.Draw(L.glow)
    size, lines = fit(story["thumb_text"].upper(), 1000, 200, 90, "black", 3)
    y = LH / 2 - (len(lines) - 1) * size * 0.55
    for j, l in enumerate(lines):
        if j == len(lines) - 1:
            L.neon_text((80, y + j * size * 1.05), l, size, neon.RED, anchor="lm")
        else:
            L.c.text((80, y + j * size * 1.05), l, font=font(size, "black"), fill=(255, 255, 255, 255), anchor="lm",
                     stroke_width=10, stroke_fill=(0, 0, 0, 255))
    L.c.text((80, 90), "WHAT WOULD IT FEEL LIKE?", font=font(46, "black"), fill=neon.RED + (255,), anchor="lm")
    L.compose(img, 18, 1).convert("RGB").resize((1280, 720), Image.LANCZOS).save(path, quality=92)


def render(story, cfg, out_path, seed=7, preview_times=None):
    from .longform import build_audio  # тот же звук: голос + дрон по главам + переходы
    tmp = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(tmp, exist_ok=True)
    segs, total = plan(story, cfg, tmp)
    r = WideRenderer(story, segs, total, seed)
    if preview_times:
        out = []
        for tt in preview_times:
            p = os.path.join(tmp, f"ln_{tt:06.1f}.jpg")
            r.frame(min(tt, total - 0.01)).save(p, quality=85)
            out.append(p)
        return out, segs, total
    wav = out_path[:-4] + ".wav"
    build_audio(segs, total, wav, seed)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LW}x{LH}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-shortest",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    try:
        n = int(total * FPS)
        for i in range(n):
            proc.stdin.write(r.frame(i / FPS).tobytes())
            if i % (FPS * 60) == 0 and i:
                print(f"   рендер {i // FPS // 60} мин из {total / 60:.1f}, {time.time() - t0:.0f} с")
    finally:
        proc.stdin.close()
        proc.wait()
        if os.path.exists(wav):
            os.remove(wav)
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg завершился с ошибкой")
    return segs, total, r.chapters
