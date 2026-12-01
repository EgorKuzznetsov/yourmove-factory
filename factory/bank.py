"""Банк сценариев и история публикаций (всё хранится в git, в папках stories/ и state/)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORIES = os.path.join(ROOT, "stories", "stories.json")
DRAFTS = os.path.join(ROOT, "stories", "drafts.json")
HISTORY = os.path.join(ROOT, "state", "history.json")
TG_STATE = os.path.join(ROOT, "state", "telegram.json")

SCENES = ["night", "elevator", "white", "cafe", "train", "room", "house", "office", "park", "classroom",
          "mirror", "space"]
FIELDS = ["id", "title", "scene", "hook", "setup", "choice_a", "choice_b", "a", "b", "twist", "end"]
LIMITS = {"hook": 18, "setup": 50, "choice_a": 6, "choice_b": 6, "a": 50, "b": 50, "end": 9}


def load(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def stories():
    return load(STORIES, [])


def history():
    return load(HISTORY, [])


def published_ids():
    return {h["story"] for h in history() if h.get("status") in ("published", "locked_private", "telegram_only")}


def next_story(story_id=None):
    all_ = stories()
    if story_id:
        return next((s for s in all_ if s["id"] == story_id), None)
    done = published_ids()
    return next((s for s in all_ if s["id"] not in done), None)


def remaining():
    done = published_ids()
    return sum(1 for s in stories() if s["id"] not in done)


def validate(s):
    errs = [f"нет поля {k}" for k in FIELDS if not str(s.get(k, "")).strip()]
    if errs:
        return errs
    for k, lim in LIMITS.items():
        n = len(str(s[k]).split())
        if n > lim:
            errs.append(f"{k}: {n} слов (макс. {lim})")
    if s["scene"] not in SCENES:
        errs.append(f"неизвестная сцена {s['scene']}")
    if s["twist"] not in ("a", "b"):
        errs.append("twist должен быть a или b")
    if not 0 <= int(s.get("others", 0)) <= 2:
        errs.append("others: 0–2")
    return errs
