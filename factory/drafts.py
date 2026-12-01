"""Новые сценарии: Gemini пишет черновики → они приходят тебе в Telegram → ты одобряешь ответом.

  Ответь на сообщение с черновиком:  +  → сценарий попадает в очередь публикаций
                                     -  → черновик удаляется
  Можно ответить исправленным текстом в формате «поле: текст» (например  end: Would you stay?)
  — поле заменится, и черновик придёт снова на проверку.

Без твоего «+» ни один сценарий от Gemini не публикуется (это важно для монетизации:
каждый ролик проходит через человека).
"""
import json
import os
import re
import time

from . import bank
from .net import request
from .publish import telegram

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

PROMPT = """You write scripts for an animated YouTube Shorts channel "YOUR MOVE".
Each story: the viewer is the hero, faces a dilemma, chooses A or B, then sees both outcomes.
One outcome has a surprising but logical twist. Warm, clever, family-friendly. No real people,
brands, violence, drugs, politics or religion. Simple English (B1). Short sentences. Never use dashes.
Every story must be truly different from these existing titles: {titles}.

Return a JSON array of {n} objects with exactly these keys:
"title": 2-4 words, starts with "The",
"yt_title": catchy YouTube title, max 70 characters, ends with a question, may include one emoji,
"scene": one of {scenes},
"others": number of other characters on screen (0, 1 or 2),
"hook": max 14 words, the most intriguing line,
"setup": 2-4 sentences, max 45 words,
"choice_a": max 5 words, "choice_b": max 5 words,
"a": outcome of A, max 45 words, "b": outcome of B, max 45 words,
"twist": "a" or "b" (which outcome has the twist),
"end": short question to the viewer, max 8 words."""


def ask_gemini(n, titles):
    key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={key}"
    prompt = PROMPT.format(n=n, titles=", ".join(titles[-60:]), scenes=", ".join(bank.SCENES))
    res, _ = request("POST", url, data={"contents": [{"parts": [{"text": prompt}]}],
                                       "generationConfig": {"temperature": 1.0,
                                                            "responseMimeType": "application/json"}})
    txt = res["candidates"][0]["content"]["parts"][0]["text"]
    txt = re.sub(r"^```(json)?|```$", "", txt.strip())
    return json.loads(txt)


def card(d):
    return (f"📝 ЧЕРНОВИК {d['id']}: {d['title']}  (сцена: {d['scene']}, поворот в {d['twist'].upper()})\n\n"
            f"title: {d['yt_title']}\n\nhook: {d['hook']}\n\nsetup: {d['setup']}\n\n"
            f"choice_a: {d['choice_a']}\nchoice_b: {d['choice_b']}\n\na: {d['a']}\n\nb: {d['b']}\n\n"
            f"end: {d['end']}\n\n➡️ Ответь на это сообщение:  +  одобрить,  -  удалить,\n"
            f"или «поле: новый текст», чтобы исправить.")


def send(d):
    msg = telegram.send_text(card(d), return_id=True)
    d["tg"] = msg
    d["status"] = "sent"


def generate(n=7):
    if not os.environ.get("GEMINI_API_KEY"):
        print("GEMINI_API_KEY не задан — пропускаю генерацию")
        return 0
    drafts = bank.load(bank.DRAFTS, [])
    titles = [s["title"] for s in bank.stories()] + [d["title"] for d in drafts]
    items = ask_gemini(n, titles)
    stamp = time.strftime("%m%d")
    added = 0
    for i, it in enumerate(items):
        it = {k: (v.replace("—", ",").replace("–", ",") if isinstance(v, str) else v) for k, v in it.items()}
        it["id"] = f"g{stamp}{i + 1:02d}"
        it.setdefault("others", 0)
        errs = bank.validate(it)
        if errs or it["title"] in titles:
            print("отброшен:", it.get("title"), errs)
            continue
        send(it)
        drafts.append(it)
        added += 1
    bank.save(bank.DRAFTS, drafts)
    print(f"отправлено черновиков: {added}")
    return added


def sync():
    """Читает твои ответы в Telegram и одобряет / удаляет / правит черновики."""
    token = os.environ.get("TG_BOT_TOKEN")
    chat = str(os.environ.get("TG_CHAT_ID", ""))
    if not token:
        return
    st = bank.load(bank.TG_STATE, {"offset": 0})
    res, _ = request("GET", f"https://api.telegram.org/bot{token}/getUpdates?offset={st['offset']}&timeout=0")
    drafts = bank.load(bank.DRAFTS, [])
    by_msg = {d.get("tg"): d for d in drafts if d.get("tg")}
    stories = bank.stories()
    changed = False
    for upd in res.get("result", []):
        st["offset"] = upd["update_id"] + 1
        m = upd.get("message") or {}
        if str(m.get("chat", {}).get("id")) != chat:
            continue
        text = (m.get("text") or "").strip()
        reply = (m.get("reply_to_message") or {}).get("message_id")
        d = by_msg.get(reply)
        if not d or d.get("status") != "sent":
            continue
        changed = True
        if text in ("+", "✅", "👍", "ок", "ok", "да"):
            d["status"] = "approved"
            s = {k: v for k, v in d.items() if k not in ("tg", "status")}
            stories.append(s)
            telegram.send_text(f"✅ {d['title']} в очереди. Сценариев в запасе: "
                               f"{sum(1 for x in stories if x['id'] not in bank.published_ids())}")
        elif text in ("-", "❌", "👎", "нет"):
            d["status"] = "rejected"
            telegram.send_text(f"🗑 {d['title']} удалён")
        else:
            mm = re.match(r"^(\w+)\s*:\s*(.+)$", text, re.S)
            if mm and mm.group(1) in d:
                d[mm.group(1)] = mm.group(2).strip()
                errs = bank.validate(d)
                if errs:
                    telegram.send_text("⚠️ " + "; ".join(errs))
                send(d)
    if changed:
        bank.save(bank.DRAFTS, [d for d in drafts if d.get("status") == "sent"])
        bank.save(bank.STORIES, stories)
    bank.save(bank.TG_STATE, st)
