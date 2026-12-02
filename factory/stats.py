"""Еженедельная сводка канала в Telegram (понедельник, 9:00 по Берлину).

  python -m factory.stats [--scheduled]

Что считает (YouTube Data API, токен уже есть):
  подписчики и просмотры канала + прирост за неделю, путь к монетизации,
  топ и аутсайдеры роликов за 7 дней, какие темы заходят лучше, Shorts против длинных.
Если к токену добавлен доступ к YouTube Analytics (yt-analytics.readonly) — ещё удержание и часы просмотра.
"""
import argparse
import os
import re
import sys
import traceback
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import bank
from .net import request
from .publish import telegram, youtube

STATE = os.path.join(bank.ROOT, "state", "stats.json")
API = "https://www.googleapis.com/youtube/v3"
TZ = ZoneInfo("Europe/Berlin")


def vid_id(url):
    m = re.search(r"(?:shorts/|v=)([\w-]{11})", url or "")
    return m.group(1) if m else None


def our_videos():
    """Все наши опубликованные ролики: id → {title, kind, date, topic}."""
    out = {}
    feel = {s["id"]: s for s in bank.load(os.path.join(bank.ROOT, "stories", "feel.json"), [])}
    feel.update({s["id"]: s for s in bank.load(os.path.join(bank.ROOT, "stories", "feel_archive.json"), [])})
    for h in bank.history():
        v = vid_id(h.get("youtube"))
        if v:
            st = feel.get(h["story"], {})
            out[v] = {"title": h.get("title", ""), "kind": "short", "date": h.get("time", "")[:10],
                      "topic": st.get("topic", h.get("title", ""))}
    for p in bank.load(os.path.join(bank.ROOT, "state", "longform.json"), {"published": []})["published"]:
        v = vid_id(p.get("url"))
        if v:
            out[v] = {"title": p.get("title", ""), "kind": "long", "date": p.get("date", ""), "topic": p.get("title", "")}
    return out


def fetch(token, ids):
    h = {"Authorization": "Bearer " + token}
    ch = request("GET", f"{API}/channels?part=statistics,snippet&mine=true", headers=h)[0]["items"][0]
    stats = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        res = request("GET", f"{API}/videos?part=statistics&id={','.join(ids[i:i + 50])}", headers=h)[0]
        for it in res.get("items", []):
            s = it["statistics"]
            stats[it["id"]] = {k: int(s.get(k, 0)) for k in ("viewCount", "likeCount", "commentCount")}
    return ch, stats


def analytics(token, days=7):
    """Удержание и минуты просмотра (нужен scope yt-analytics.readonly). None, если доступа нет."""
    end = datetime.now(TZ).date()
    start = end - timedelta(days=days)
    url = ("https://youtubeanalytics.googleapis.com/v2/reports?ids=channel==MINE"
           f"&startDate={start}&endDate={end}&dimensions=video&sort=-views&maxResults=50"
           "&metrics=views,estimatedMinutesWatched,averageViewPercentage,subscribersGained")
    try:
        res = request("GET", url, headers={"Authorization": "Bearer " + token})[0]
        return {r[0]: {"views": r[1], "minutes": r[2], "avgpct": r[3], "subs": r[4]} for r in res.get("rows", [])}
    except Exception as e:
        print("Analytics недоступна:", str(e)[:120])
        return None


def n(x):
    return f"{x:,}".replace(",", " ")


def report(cfg=None):
    token = youtube.access_token()
    if not token:
        print("YouTube не подключён")
        return
    vids = our_videos()
    ch, stats = fetch(token, vids.keys())
    an = analytics(token)
    st = bank.load(STATE, {"weeks": []})
    prev = st["weeks"][-1] if st["weeks"] else None
    s = ch["statistics"]
    subs, views = int(s.get("subscriberCount", 0)), int(s.get("viewCount", 0))
    now = datetime.now(TZ)
    week_ago = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    prev_views = (prev or {}).get("videos", {})

    lines = [f"📊 YOUR MOVE · неделя до {now:%d.%m}", ""]
    d_subs = subs - prev["subs"] if prev else None
    d_views = views - prev["views"] if prev else None
    lines.append(f"👥 Подписчики: {n(subs)}" + (f"  ({'+' if d_subs >= 0 else ''}{n(d_subs)} за неделю)" if prev else ""))
    lines.append(f"👁 Просмотры канала: {n(views)}" + (f"  (+{n(d_views)} за неделю)" if prev else ""))

    # прирост просмотров по каждому ролику за неделю
    rows = []
    for v, meta in vids.items():
        if v not in stats:
            continue
        total = stats[v]["viewCount"]
        gained = total - prev_views.get(v, 0) if prev else total
        rows.append(dict(meta, id=v, total=total, gained=gained, likes=stats[v]["likeCount"],
                         comments=stats[v]["commentCount"]))
    shorts = [r for r in rows if r["kind"] == "short"]
    longs = [r for r in rows if r["kind"] == "long"]
    sh_week = sum(r["gained"] for r in shorts)
    lg_week = sum(r["gained"] for r in longs)
    lines += ["", f"🎬 Shorts: +{n(sh_week)} просмотров ({len(shorts)} роликов всего)",
              f"🎞 Длинные: +{n(lg_week)} просмотров ({len(longs)} роликов всего)"]

    new = sorted([r for r in rows if r["date"] >= week_ago], key=lambda r: -r["total"])
    if new:
        lines += ["", "🏆 Лучшие ролики недели:"]
        for r in new[:3]:
            lines.append(f"  {n(r['total'])} 👁 · {r['likes']} ❤️ · {r['comments']} 💬 · {r['topic'][:60]}")
        if len(new) > 4:
            lines += ["", "🥶 Слабее всех:"]
            for r in new[-2:]:
                lines.append(f"  {n(r['total'])} 👁 · {r['topic'][:60]}")
        avg = sum(r["total"] for r in new) / len(new)
        lines.append(f"\nСредний ролик недели: {n(int(avg))} просмотров")

    if an:
        mins = sum(x["minutes"] for x in an.values())
        lines += ["", f"⏱ Время просмотра за неделю: {mins / 60:.0f} ч"]
        best = sorted(((vids.get(v, {}).get("topic", v), x) for v, x in an.items() if x["views"] >= 50),
                      key=lambda p: -p[1]["avgpct"])[:3]
        if best:
            lines.append("🎯 Лучше всего досматривают:")
            for t, x in best:
                lines.append(f"  {x['avgpct']:.0f}% · {t[:60]}")
    else:
        lines += ["", "ℹ️ Удержание и часы просмотра появятся, если добавить доступ к YouTube Analytics (README)."]

    # путь к монетизации
    ninety = (now - timedelta(days=90)).strftime("%Y-%m-%d")
    sh90 = sum(r["total"] for r in shorts if r["date"] >= ninety)
    lines += ["", "💰 До монетизации:",
              f"  подписчики {n(subs)} / 1 000 ({min(100, subs / 10):.0f}%)",
              f"  Shorts за 90 дней ≈ {n(sh90)} / 10 000 000 ({min(100, sh90 / 100000):.1f}%)"]

    # совет
    if new:
        top = new[0]
        lines += ["", f"💡 Больше всего зашла тема: «{top['topic'][:70]}». Похожие темы стоит повторить."]

    msg = "\n".join(lines)
    print(msg)
    telegram.send_text(msg)
    st["weeks"].append({"date": now.strftime("%Y-%m-%d"), "subs": subs, "views": views,
                        "videos": {r["id"]: r["total"] for r in rows}})
    st["weeks"] = st["weeks"][-30:]
    bank.save(STATE, st)


def due():
    now = datetime.now(TZ)
    if now.weekday() != 0 or now.hour < 9:
        return False
    last = bank.load(STATE, {"weeks": []})["weeks"]
    return not (last and last[-1]["date"] == now.strftime("%Y-%m-%d"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheduled", action="store_true")
    a = ap.parse_args()
    try:
        if a.scheduled and not due():
            print("Не понедельник 9:00 или сводка уже была — пропуск")
            return
        report()
    except Exception as e:
        traceback.print_exc()
        telegram.send_text(f"❌ YOUR MOVE, сводка: {str(e)[:500]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
