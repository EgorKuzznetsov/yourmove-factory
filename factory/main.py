"""Точка входа фабрики YOUR MOVE.

  python -m factory.main produce [--story s03] [--no-publish]   # следующий сценарий → видео → YouTube + Telegram
  python -m factory.main preview --story s01                       # только видео в Telegram, без YouTube
  python -m factory.main drafts [--n 7]                            # Gemini → черновики в Telegram
  python -m factory.main sync                                      # забрать твои «+» / «-» из Telegram
  python -m factory.main validate                                  # проверить банк сценариев
"""
import argparse
import json
import os
import sys
import time
import traceback

from . import bank, drafts, meta
from .publish import telegram, youtube

OUT = os.path.join(bank.ROOT, "out")


def config():
    return bank.load(os.path.join(bank.ROOT, "config.json"), {})


def summary(text):
    print(text)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text + "\n\n")


def due_today(cfg):
    """Для расписания: публикуем в каждом слоте из config.json → times (по Берлину), один раз на слот.
    GitHub запускает с запасом (летнее/зимнее время), лишние запуски пропускаются."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo(cfg.get("timezone", "Europe/Berlin")))
    today = now.strftime("%Y-%m-%d")
    mins = now.hour * 60 + now.minute
    slots = [t for t in cfg.get("times", [cfg.get("time", "18:00")])]
    started = [t for t in slots if int(t[:2]) * 60 + int(t[3:]) - 10 <= mins < int(t[:2]) * 60 + int(t[3:]) + 240]
    if not started:
        return False
    slot = max(started)  # последний начавшийся слот сегодня
    done = [h for h in bank.history() if h.get("time", "").startswith(today)
            and h.get("status") in ("published", "locked_private") and h["time"][11:16] >= _minus10(slot)]
    return not done


def _minus10(hhmm):
    m = int(hhmm[:2]) * 60 + int(hhmm[3:]) - 10
    return f"{m // 60:02d}:{m % 60:02d}"


def produce(story_id=None, publish=True, scheduled=False):
    cfg = config()
    fmt = cfg.get("format", "feel")
    drafts.sync()
    if fmt == "feel":
        from . import feel
        feel.refill(cfg)
    else:
        drafts.refill(cfg)
    if scheduled and not due_today(cfg):
        summary("Не время публикации или сегодня уже был ролик — пропуск")
        return
    if scheduled and publish and not os.environ.get("YT_REFRESH_TOKEN"):
        summary("YouTube ещё не подключён (нет YT_REFRESH_TOKEN) — плановый запуск пропущен")
        return
    if fmt == "feel":
        story = feel.next_story(story_id) or (bank.next_story(story_id) if story_id else None)
    else:
        story = bank.next_story(story_id)
    if not story:
        telegram.send_text("⚠️ YOUR MOVE: сценарии закончились. Ответь «+» на черновики или запусти drafts.")
        summary("Нет неопубликованных сценариев")
        return
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{story['id']}.mp4")
    cover = os.path.join(OUT, f"{story['id']}.jpg")
    t0 = time.time()
    if "beats" in story:
        from . import feel
        dur = feel.render(story, cfg, path, cover)
        m = feel.meta(story, cfg)
    else:
        from . import video  # тяжёлые зависимости грузим только для рендера
        dur = video.render(story, cfg, path, cover)
        m = meta.build(story, cfg)
    summary(f"🎬 {story['id']} «{story['title']}»: {dur:.1f} с, рендер {time.time() - t0:.0f} с")

    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo(cfg.get("timezone", "Europe/Berlin"))).strftime("%Y-%m-%d %H:%M")
    entry = {"story": story["id"], "title": story["title"], "time": now,
             "duration": round(dur, 1)}
    yt = None
    if publish and cfg.get("publish", {}).get("youtube", True):
        tok = youtube.access_token()
        if tok:
            try:
                yt = youtube.upload(path, m, tok, cfg.get("youtube", {}).get("privacy", "public"),
                                    cfg.get("youtube", {}).get("category", "24"))
                entry.update(status=yt["status"], youtube=yt["url"])
                summary(f"▶️ YouTube: {yt['url']} ({yt['privacy']})")
            except Exception as e:
                entry["status"] = "error"
                entry["error"] = str(e)[:300]
                telegram.send_text(f"❌ YouTube: не удалось загрузить {story['title']}\n{str(e)[:500]}")
        else:
            entry["status"] = "telegram_only"
            summary("YouTube не подключён (нет YT_REFRESH_TOKEN): видео только в Telegram")
    else:
        entry["status"] = "preview"

    if cfg.get("publish", {}).get("telegram", True):
        head = f"🎬 {story['title']}"
        if yt:
            head += f"\n▶️ {yt['url']}"
            if yt["status"] == "locked_private":
                head += "\n⚠️ YouTube сделал видео приватным (нужен аудит API, см. README)"
        telegram.send_video(path, head + "\n\nПодпись для TikTok:\n\n" + m["caption"], cover)

    if entry["status"] != "preview":
        h = bank.history()
        h.append(entry)
        bank.save(bank.HISTORY, h)
    left = feel.remaining() if fmt == "feel" else bank.remaining()
    if publish and left <= 4 and not (cfg.get("autoApprove", True) and os.environ.get("GEMINI_API_KEY")):
        telegram.send_text(f"📉 YOUR MOVE: в запасе {left} сценария(ев). Одобри черновики ответом «+».")


def validate():
    bad = 0
    ids = set()
    for s in bank.stories():
        errs = bank.validate(s)
        if s["id"] in ids:
            errs.append("повтор id")
        ids.add(s["id"])
        if errs:
            bad += 1
            print(f"❌ {s['id']} {s['title']}: " + "; ".join(errs))
    print(f"Сценариев: {len(ids)}, с ошибками: {bad}, в очереди: {bank.remaining()}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["produce", "preview", "drafts", "sync", "validate", "feel-refill"])
    ap.add_argument("--story", default="")
    ap.add_argument("--n", type=int, default=7)
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--scheduled", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "produce":
            produce(a.story or None, not a.no_publish, a.scheduled)
        elif a.cmd == "preview":
            produce(a.story or None, publish=False)
        elif a.cmd == "drafts":
            drafts.sync()
            drafts.generate(a.n, auto=config().get("autoApprove", True))
        elif a.cmd == "sync":
            drafts.sync()
        elif a.cmd == "feel-refill":
            from . import feel
            drafts.sync()
            feel.generate(a.n)
        elif a.cmd == "validate":
            sys.exit(1 if validate() else 0)
    except Exception as e:
        traceback.print_exc()
        telegram.send_text(f"❌ YOUR MOVE, ошибка в «{a.cmd}»:\n{str(e)[:800]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
