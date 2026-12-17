"""Формат Shorts «What would it feel like…?» в неоновом стиле.

Реальное историческое событие от второго лица («You are…»), 40–60 секунд.
Каждая фраза — отдельный план: общий план, крупный план, неоновая карточка с цифрой, таймер,
штамп, толпа. Крупные слова сверху (1–3 слова, ключевые — красным), молнии, тряска, вспышки.

Очередь: stories/feel.json (пишет Gemini, см. generate / refill).
"""
import json
import math
import os
import random
import re
import subprocess
import time
import wave

import numpy as np
from PIL import Image, ImageDraw

from . import bank, neon, sfx, tts
from .gfx import ease_out, font, prog
from .net import request

W, H, FPS = neon.W, neon.H, 30
SR = tts.SR
QUEUE = os.path.join(bank.ROOT, "stories", "feel.json")
VISUALS = ("wide", "close", "card", "timer", "stamp", "crowd")
FXS = ("none", "lightning", "shake", "flash")
HEAD = (540, 650)  # центр головы героя на общем плане (стоя)
POSE = {"chair": ("sit", 1235), "rack": ("lie", 1195), "stocks": ("stand", 1562), "cage": ("stand", 1400),
        "water": ("sit", 1470)}

PROMPT_SURVIVAL = """You write scripts for YouTube Shorts in the series "What would it feel like?".
Each script puts the viewer INSIDE a real, well documented historical event, told in second person
("You are...", "You feel..."), present tense, 110 to 160 words, about 45 to 55 seconds read aloud.
Use ONLY well known, verifiable facts (dates, places, numbers). If you are not sure about a number, leave it out.
Advertiser friendly: survival, exploration, space, science, sea, mountains, extreme jobs, famous rescues,
natural disasters people survived, firsts in history. NO executions, torture, war atrocities, suicide,
terrorism, gore or descriptions of injuries. Focus on sensations, sounds, fear, time pressure, hope.
Start with a hook in the first sentence. End with a strong final fact.
Simple English. Short sentences. Never use dashes.
Every script must be about a different event than these: {topics}.

Return a JSON array of {n} objects with exactly these keys:
"topic": the event, for example "Apollo 13 explosion, 1970",
"title": 2 to 4 words,
"yt_title": catchy YouTube title, max 70 characters, starts with "What would it feel like", may include one emoji,
"beats": array of 9 to 14 objects, each:
   "text": 6 to 16 words of narration,
   "visual": one of wide, close, card, timer, stamp, crowd
      (card = a big neon number or word like a year or a distance, timer = a time like 00:17 or 3 DAYS,
       stamp = a one word verdict like LOST, SAVED, ALONE, crowd = many people watching),
   "card": text for card, timer or stamp visuals (max 12 characters), empty otherwise,
   "sub": small caption under a card (max 24 characters), may be empty,
   "scene": one of {scenes},
   "others": other people on screen (0 to 3),
   "fx": one of none, lightning, shake, flash,
   "red": 1 or 2 key words from the text to highlight in red,
"end": a short question to the viewer, for example "Would you have stayed calm?"
Use visuals in a varied rhythm: never the same visual three times in a row, at least 2 cards or timers."""

PROMPT_DARK = """You write scripts for YouTube Shorts in the series "What did it feel like?" about DARK HISTORY:
historical torture devices and punishments (for example the rack, the stocks and pillory, the ducking stool,
the scold's bridle, keelhauling, the Tower of London, the Spanish Inquisition, Chinese water torture,
the wheel, the gibbet cage, Alcatraz solitary confinement, being sentenced to the galleys).
The viewer IS the prisoner: second person ("You..."), present tense, 110 to 160 words, about 45 to 55 seconds.
Use ONLY well documented history. If a device is probably a myth (like the iron maiden or the brazen bull),
the script must say so in the last beat; that reveal is a great twist.
Never present punishments that were done to dead bodies (like gibbeting) as done to the living.
NO GORE: never describe blood, wounds, broken bones or body damage. Create horror with fear, sounds,
waiting, darkness, the crowd watching, the time passing, the creak of wood and rope, and real numbers
(years, hours, how many people). Keep it suitable for a 13+ audience. Never describe how to hurt someone today.

WHAT WORKS BEST ON THIS CHANNEL (follow this closely):
the top video was "What did it feel like in a scold's bridle?" (an iron cage locked over your head in public).
Prefer: devices locked ON your body or head (bridles, iron collars, masks of shame, the drunkard's cloak,
finger pillories, shackles), public humiliation in front of neighbours, and tiny cells where you cannot
stand or lie (little ease, oubliette, famous prison cells). The first beat must be the device closing on you
or the door locking ("Cold iron snaps shut around your entire head."). Avoid sea and ship punishments.
yt_title pattern: "What did it feel like in a [device]? [emoji]" or "What did it feel like to be locked in [place]?".

STRUCTURE (very important for retention):
beat 1: start IN THE MIDDLE of the most intense moment, max 9 words, visual "close", fx "shake" or "lightning".
beat 2: a "card" with the year (card) and the place (sub), for example card "1590", sub "TOWER OF LONDON".
beats 3+: how you got here, then the ordeal step by step, rising tension. Use at least 2 cards or timers
  (hours, days, a number of people), one "crowd" beat if there was a public, and a "stamp" near the end
  with a one word verdict (GUILTY, FREE, FORGOTTEN, MYTH...).
last beat: a surprising true fact that makes people comment.
Simple English. Short sentences. Never use dashes.
Every script must be about a different method or place than these: {topics}.

Return a JSON array of {n} objects with exactly these keys:
"topic": the method and period, for example "The rack, Tower of London, 1590s",
"title": 2 to 4 words,
"yt_title": catchy YouTube title, max 70 characters, starts with "What did it feel like", may include one emoji,
"beats": array of 9 to 14 objects, each:
   "text": 6 to 16 words of narration,
   "visual": one of wide, close, card, timer, stamp, crowd,
   "card": text for card, timer or stamp visuals (max 12 characters), empty otherwise,
   "sub": small caption under a card (max 24 characters), may be empty,
   "scene": one of {scenes} (chair = a heavy chair with straps, rack = a stretching frame,
            stocks = pillory, cage = hanging gibbet cage, water = dripping water, cell, dungeon, wheel, crowd),
   "others": guards or judges on screen (0 to 3),
   "fx": one of none, lightning, shake, flash,
   "red": 1 or 2 key words from the text to highlight in red,
"end": a short question to the viewer, for example "Could you have lasted one night?"
Never the same visual three times in a row."""

PROMPTS = {"survival": PROMPT_SURVIVAL, "dark": PROMPT_DARK}
SERIES = {"survival": "WHAT WOULD IT FEEL LIKE?", "dark": "WHAT DID IT FEEL LIKE?"}


# ======================================================================== очередь и Gemini

def queue():
    return bank.load(QUEUE, [])


def remaining():
    done = bank.published_ids()
    return sum(1 for s in queue() if s["id"] not in done)


def next_story(story_id=None):
    q = queue()
    if story_id:
        return next((s for s in q if s["id"] == story_id), None)
    done = bank.published_ids()
    return next((s for s in q if s["id"] not in done), None)


def clean(s):
    return str(s).replace("—", ",").replace("–", ",").strip()


def validate(st):
    errs = []
    for k in ("topic", "title", "yt_title", "beats", "end"):
        if not st.get(k):
            errs.append(f"нет {k}")
    beats = st.get("beats") or []
    if not 6 <= len(beats) <= 18:
        errs.append(f"фраз {len(beats)}")
    words = sum(len(str(b.get("text", "")).split()) for b in beats)
    if not 80 <= words <= 210:
        errs.append(f"слов {words}")
    for b in beats:
        b["text"] = clean(b.get("text", ""))
        b["visual"] = b.get("visual") if b.get("visual") in VISUALS else "wide"
        b["fx"] = b.get("fx") if b.get("fx") in FXS else "none"
        b["scene"] = b.get("scene") if b.get("scene") in neon.SCENES else "room"
        b["others"] = max(0, min(3, int(b.get("others") or 0)))
        b["card"] = clean(b.get("card", ""))[:14]
        b["sub"] = clean(b.get("sub", ""))[:28]
        b["red"] = [clean(x) for x in (b.get("red") or [])][:3]
        if b["visual"] in ("card", "timer", "stamp") and not b["card"]:
            b["visual"] = "wide"
    return errs


def ask_gemini(n, topics, theme="dark"):
    from .drafts import MODELS
    key = os.environ["GEMINI_API_KEY"]
    prompt = PROMPTS.get(theme, PROMPT_DARK).format(n=n, topics="; ".join(topics[-80:]) or "none",
                                                  scenes=", ".join(neon.SCENES))
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}}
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


CHECK = """You are a strict history fact checker. Below is a JSON array of short video scripts.
For each script: check every factual claim (dates, places, numbers, who it was done to, whether it really happened).
Fix wrong or doubtful details with correct, well documented facts, or remove the doubtful detail.
If the core premise of a script is false or presented misleadingly, set "ok" to false.
Keep the same JSON structure, length and style. Add a key "ok" (true/false) and "note" (short reason) to each.
Return ONLY the JSON array.

"""


def fact_check(items):
    """Второй проход Gemini: исправляет неточности, помечает ложные истории ok=false."""
    from .drafts import MODELS
    key = os.environ["GEMINI_API_KEY"]
    body = {"contents": [{"parts": [{"text": CHECK + json.dumps(items, ensure_ascii=False)}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    for model in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        for attempt in range(3):
            try:
                res, _ = request("POST", url, data=body, timeout=180)
                txt = res["candidates"][0]["content"]["parts"][0]["text"]
                out = json.loads(re.sub(r"^```(json)?|```$", "", txt.strip()))
                if isinstance(out, list) and len(out) == len(items):
                    return out
                break
            except Exception as e:
                if attempt < 2 and re.search(r"HTTP (503|429|500)", str(e)) and "per day" not in str(e) and "quota" not in str(e).lower():
                    time.sleep(15 * (attempt + 1))
                    continue
                print("⚠️  проверка фактов:", str(e)[:160])
                break
    print("⚠️  проверка фактов не удалась — оставляю как есть")
    return items


def card_text(st):
    lines = [f"🤖 НОВАЯ ИСТОРИЯ В ОЧЕРЕДИ {st['id']}", f"{st['topic']}", "", st["yt_title"], ""]
    lines += [f"• {b['text']}" for b in st["beats"][:4]] + ["…", "",
              "➡️ Ответь  -  чтобы убрать до публикации."]
    return "\n".join(lines)


def generate(n=6, theme=None):
    from .publish import telegram
    if not os.environ.get("GEMINI_API_KEY"):
        print("GEMINI_API_KEY не задан")
        return 0
    if theme is None:
        theme = bank.load(os.path.join(bank.ROOT, "config.json"), {}).get("feelTheme", "dark")
    q = queue()
    topics = [s["topic"] for s in q] + [s["topic"] for s in bank.load(QUEUE.replace(".json", "_archive.json"), [])]
    items = fact_check(ask_gemini(n, topics, theme))
    stamp = time.strftime("%m%d%H%M")
    drafts = bank.load(bank.DRAFTS, [])
    added = 0
    for i, it in enumerate(items):
        for k in ("topic", "title", "yt_title", "end"):
            it[k] = clean(it.get(k, ""))
        errs = validate(it)
        if it.get("ok") is False:
            errs.append("факт-чек: " + str(it.get("note", ""))[:120])
        it.pop("ok", None)
        it.pop("note", None)
        if errs or any(it["topic"].lower()[:18] == t.lower()[:18] for t in topics):
            print("отброшен:", it.get("topic"), errs)
            continue
        it["id"] = f"f{stamp}{i + 1:02d}"
        it["series"] = SERIES.get(theme, "")
        q.append(it)
        topics.append(it["topic"])
        mid = telegram.send_text(card_text(it), return_id=True)
        drafts.append({"id": it["id"], "title": it["title"], "kind": "feel", "status": "auto", "tg": mid})
        added += 1
    bank.save(QUEUE, q)
    bank.save(bank.DRAFTS, drafts[-120:])
    print(f"новых историй: {added}")
    return added


def refill(cfg):
    if not os.environ.get("GEMINI_API_KEY"):
        return 0
    if remaining() >= int(cfg.get("minQueue", 6)):
        return 0
    try:
        return generate(int(cfg.get("refillBatch", 6)), cfg.get("feelTheme", "dark"))
    except Exception as e:
        from .publish import telegram
        print("⚠️  автопополнение:", e)
        telegram.send_text(f"⚠️ YOUR MOVE: Gemini не смог написать истории: {str(e)[:300]}")
        return 0


def remove(story_id):
    q = queue()
    bank.save(QUEUE, [s for s in q if s["id"] != story_id])


# ======================================================================== таймлайн

def plan(story, cfg, tmp):
    voice, rate = cfg.get("voice"), cfg.get("feelRate", "+6%")
    beats = [dict(b) for b in story["beats"]]
    beats.append({"text": story["end"] + " Tell me in the comments.", "visual": "end", "fx": "none", "mouth": "flat",
                  "scene": "room", "others": 0, "card": "", "sub": "", "red": []})
    segs, t = [], 0.05
    for i, b in enumerate(beats):
        audio, words = tts.speak(b["text"], voice, rate, os.path.join(tmp, f"F{i}"))
        vdur = len(audio) / SR
        dur = vdur + (0.15 if b["visual"] != "end" else 1.6)
        segs.append(dict(b, start=t, vdur=vdur, dur=dur, audio=audio, words=[dict(w, t=w["t"] + t) for w in words]))
        t += dur
    return segs, t


# ======================================================================== звук

def _t(d):
    return np.arange(int(SR * d)) / SR


def boom():
    t = _t(0.9)
    f = 90 * np.exp(-t * 4) + 38
    return 0.9 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)


def zap(dur):
    r = np.random.default_rng(3)
    t = _t(dur)
    n = r.standard_normal(len(t))
    buzz = np.sign(np.sin(2 * np.pi * 120 * t)) * 0.4 + n * 0.6
    gate = (r.random(len(t) // 400 + 1) > 0.35).repeat(400)[:len(t)]
    env = np.clip(t / 0.02, 0, 1) * np.clip((dur - t) / 0.15, 0, 1)
    return 0.35 * buzz * gate * env


def build_audio(segs, total, path, seed):
    n = int(SR * (total + 0.5))
    voice, fx = np.zeros(n, np.float32), np.zeros(n, np.float32)

    def put(buf, t, s, g=1.0):
        st = max(0, int(t * SR))
        e = min(n, st + len(s))
        if e > st:
            buf[st:e] += g * np.asarray(s[:e - st], dtype=np.float32)

    put(fx, 0.0, sfx.SOUNDS["heartbeat"](), 0.9)
    put(fx, 0.7, sfx.SOUNDS["heartbeat"](), 0.7)
    for i, s in enumerate(segs):
        put(voice, s["start"], s["audio"])
        if i:
            put(fx, s["start"] - 0.08, sfx.SOUNDS["whoosh"](), 0.35)
        v = s["visual"]
        if v in ("card", "stamp", "timer", "end"):
            put(fx, s["start"] + (0.4 * s["dur"] if v == "stamp" else 0.02), boom(), 0.8)
        if v == "timer":
            for k in range(int(s["dur"])):
                put(fx, s["start"] + 0.3 + k, sfx.SOUNDS["tick_hi" if k % 2 else "tick"](), 0.8)
        if s["fx"] == "lightning":
            put(fx, s["start"], zap(s["dur"]), 1.0)
        if s["fx"] in ("shake", "flash"):
            put(fx, s["start"], boom(), 0.5)
    bed = sfx.drone(total + 0.5, seed).astype(np.float32)[:n] * 1.3
    fx[:len(bed)] += bed
    env = np.convolve(np.abs(voice), np.ones(2205) / 2205, mode="same")
    out = voice + fx * 0.55 * (1.0 - 0.5 * np.clip(env * 12, 0, 1))
    out = out[:int(SR * total)]
    peak = float(np.max(np.abs(out))) or 1.0
    out = np.tanh(out / peak * 1.3) / math.tanh(1.3) * 0.92
    pcm = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.repeat(pcm[:, None], 2, axis=1).tobytes())


# ======================================================================== кадры

def word_key(w):
    return re.sub(r"[^\w']", "", w.lower())


def groups(words, size=94, max_w=940):
    f = font(size, "black")
    out, cur = [], []
    for w in words:
        test = " ".join(x["w"] for x in cur + [w]).upper()
        end = cur and cur[-1]["w"][-1:] in ".?!,:"
        if cur and (f.getlength(test) > max_w or len(cur) >= 3 or end):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def caption(d, seg, t):
    """Крупные слова сверху: 1–3 слова, ключевые — красным, «выпрыгивают»."""
    if seg["visual"] == "end":
        return
    gs = seg.setdefault("_g", groups(seg["words"]))
    cur = None
    for g in gs:
        if t >= g[0]["t"] - 0.04:
            cur = g
    if cur is None:
        return
    red = {word_key(x) for r in seg.get("red", []) for x in r.split()}
    size = 94
    f = font(size, "black")
    ws = [w["w"].upper() for w in cur]
    widths = [f.getlength(w) for w in ws]
    gap = 26
    k = prog(t, cur[0]["t"] - 0.04, 0.12)
    sc = 1.18 - 0.18 * ease_out(k)
    total = (sum(widths) + gap * (len(ws) - 1)) * sc
    x = W / 2 - total / 2
    for w, s, wl in zip(cur, ws, widths):
        key = word_key(w["w"])
        col = neon.RED if (key in red or any(ch.isdigit() for ch in key)) else (255, 255, 255)
        fs = int(size * sc)
        d.text((x + wl * sc / 2, 300), s, font=font(fs, "black"), fill=col + (255,), anchor="mm",
               stroke_width=8, stroke_fill=(0, 0, 0, 255))
        x += (wl + gap) * sc


class Renderer:
    def __init__(self, story, segs, total, seed):
        self.story, self.segs, self.total, self.seed = story, segs, total, seed
        self.cache = {}
        self.captions = True  # длинные ролики рисуют свои подписи поверх широкого кадра

    def base(self, i):
        if i in self.cache:
            return self.cache[i]
        s = self.segs[i]
        v = s["visual"]
        if v == "card":
            img = neon.card(s["card"], s["sub"], seed=self.seed + i)
        elif v == "timer":
            img = neon.timer_card(s["card"], s["sub"], seed=self.seed + i)
        elif v == "end":
            img = self.end_card()
        elif v == "crowd":
            img = neon.scene_image("crowd", self.seed + i)
        else:
            img = neon.scene_image(s["scene"], self.seed + i)
        self.cache = {i: img}  # держим в памяти только текущий план
        return img

    def end_card(self):
        img = neon.background(random.Random(self.seed), floor=True, spot=True, slats=True)
        L = neon.Layers()
        from .gfx import fit
        size, lines = fit(self.story["end"].upper(), 900, 110, 60, "black", 3)
        y = 760 - (len(lines) - 1) * size * 0.55
        for j, l in enumerate(lines):
            L.c.text((W / 2, y + j * size * 1.1), l, font=font(size, "black"), fill=(255, 255, 255, 255),
                     anchor="mm", stroke_width=6, stroke_fill=(0, 0, 0, 255))
        L.neon_rect([210, 1010, 870, 1130], neon.RED, 5, 40)
        L.neon_text((W / 2, 1072), "COMMENT BELOW", 66, neon.RED)
        L.c.text((W / 2, 1260), "FOLLOW · YOUR MOVE", font=font(56, "black"), fill=(255, 255, 255, 235),
                 anchor="mm")
        return L.compose(img, 16, 1)

    def zoom_for(self, s, lt):
        """Ритм камеры: длинная фраза режется на общий и крупный план."""
        v = s["visual"]
        p = lt / max(s["dur"], 0.1)
        if v in ("card", "timer", "end"):
            return 1.0 + 0.05 * p, (W / 2, H / 2)
        if v == "close":
            hx, hy = getattr(self, "head", HEAD)
            return 1.75 + 0.12 * p, (hx, hy + 200)
        if v in ("wide", "stamp") and s["dur"] > 3.2 and p > 0.55:
            hx, hy = getattr(self, "head", HEAD)
            return 1.5 + 0.1 * (p - 0.55), (hx, hy + 260)
        return 1.0 + 0.07 * p, (W / 2, H * 0.52)

    def frame(self, t):
        i = next((k for k, s in enumerate(self.segs) if t < s["start"] + s["dur"]), len(self.segs) - 1)
        s = self.segs[i]
        lt = t - s["start"]
        img = self.base(i).copy()
        d = ImageDraw.Draw(img, "RGBA")
        v = s["visual"]
        if v in ("wide", "close", "stamp"):
            others = s["others"]
            xs = {0: [], 1: [860], 2: [200, 880], 3: [170, 880, 1000]}[others]
            for k, x in enumerate(xs):
                neon.xray(d, x, neon.FLOOR_Y - 10, 640, t, "red", 1.3 + k, mouth="flat")
            pose, fl = POSE.get(s["scene"], ("stand", neon.FLOOR_Y))
            intense = s["fx"] in ("lightning", "shake")
            hd = neon.figure(img, pose, 540, fl, 900 if pose != "lie" else 700, t, "white", 0.0,
                        look=0.4 if others else 0.0, mouth="scream" if intense else s.get("mouth", "flat"),
                        arms_up=0.7 if s["fx"] == "lightning" and int(t * 10) % 2 and pose == "stand" else 0.0)
            self.head = (hd[0], hd[1]) if pose != "lie" else (540, hd[1] - 200)
            d = ImageDraw.Draw(img, "RGBA")
            if s["fx"] == "lightning":
                neon.lightning(img, 540 + 180 * math.sin(t * 3), 0, self.head[0], self.head[1] - 80, t, i)
                neon.lightning(img, 120, 80, 300, 900, t + 0.13, i + 9)
            if v == "stamp":
                st = neon.stamp(d, s["card"], s["dur"] * 0.4, lt)
                if st:
                    img.alpha_composite(st[0], st[1])
        elif v == "crowd":
            for k, x in enumerate(range(130, 1000, 205)):
                neon.xray(d, x, 1240, 560, t, "red", k * 0.7)
        if v not in ("wide", "close", "stamp"):
            self.head = HEAD
        z, (cx, cy) = self.zoom_for(s, lt)
        if s["fx"] == "shake" or (v in ("card", "timer", "stamp") and lt < 0.25):
            r = random.Random(int(t * 60))
            amp = 14 if s["fx"] == "shake" else 10 * (1 - lt / 0.25)
            cx += r.uniform(-amp, amp)
            cy += r.uniform(-amp, amp)
        if z > 1.001 or cx != W / 2 or cy != H / 2:
            cw, ch = W / z, H / z
            x0 = min(max(cx - cw / 2, 0), W - cw)
            y0 = min(max(cy - ch / 2, 0), H - ch)
            img = img.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.BILINEAR)
        img = img.convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        if self.captions:
            caption(d, s, t)
        if self.captions and i == 0 and self.story.get("series"):
            k = ease_out(prog(t, 0.15, 0.25))
            f = font(46, "black")
            txt_ = self.story["series"].upper()
            w_ = f.getlength(txt_)
            d.rounded_rectangle([W / 2 - w_ / 2 - 30, 420, W / 2 + w_ / 2 + 30, 490], 14,
                                fill=neon.RED + (int(235 * k),))
            d.text((W / 2, 456), txt_, font=f, fill=(255, 255, 255, int(255 * k)), anchor="mm")
        if s["fx"] == "flash" and lt < 0.5:
            d.rectangle([0, 0, W, H], fill=(255, 30, 40, int(120 * (1 - lt / 0.5))))
        if s["fx"] == "lightning" and int(t * 24) % 7 == 0:
            d.rectangle([0, 0, W, H], fill=(200, 220, 255, 60))
        if i > 0 and lt < 0.06:
            d.rectangle([0, 0, W, H], fill=(255, 255, 255, 40))
        return img


def render(story, cfg, out_path, cover_path=None, seed=None, preview_times=None):
    tmp = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(tmp, exist_ok=True)
    seed = seed if seed is not None else sum(map(ord, story["id"]))
    segs, total = plan(story, cfg, tmp)
    r = Renderer(story, segs, total, seed)
    if preview_times:
        out = []
        for tt in preview_times:
            p = os.path.join(tmp, f"feel_{tt:05.1f}.jpg")
            r.frame(min(tt, total - 0.01)).save(p, quality=85)
            out.append(p)
        return out, segs, total
    wav = out_path[:-4] + ".wav"
    build_audio(segs, total, wav, seed)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-shortest",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    cover_t = next((s["start"] + 0.5 for s in segs if s["visual"] in ("card", "timer")), 1.0)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(int(total * FPS)):
            t = i / FPS
            img = r.frame(t)
            if cover_path and abs(t - cover_t) < 0.5 / FPS:
                img.save(cover_path, quality=90)
            proc.stdin.write(img.tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
        if os.path.exists(wav):
            os.remove(wav)
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg завершился с ошибкой")
    return total


def meta(story, cfg):
    tags5 = cfg.get("feelHashtags", ["#history", "#whatwouldyoudo", "#facts", "#story", "#shorts"])[:5]
    title = clean(story["yt_title"])[:100]
    hook = story["beats"][0]["text"]
    desc = "\n".join([hook, "", f"Topic: {story['topic']}", "",
                      "What would it feel like? A new story every day. Follow YOUR MOVE.", "", " ".join(tags5)])
    caption = f"{title}\n\n{hook}\n\n" + " ".join(tags5)
    tags = ["what would it feel like", "history", "history facts", "true story", "animation", story["title"]]
    return {"title": title, "description": desc, "tags": tags, "caption": caption}
