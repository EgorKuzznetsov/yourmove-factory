"""Заголовок, описание, теги и подпись для TikTok. Ровно 5 хештегов, без длинных тире."""


def clean(s):
    return s.replace("—", ",").replace("–", "-")


def build(story, cfg):
    tags5 = cfg.get("hashtags", [])[:5]
    title = clean(story.get("yt_title") or f"{story['title']}. What would you choose?")
    desc = "\n".join([
        clean(story["hook"]),
        "",
        f"A: {story['choice_a']}",
        f"B: {story['choice_b']}",
        "",
        "What would YOU choose? Comment A or B before you see the ending.",
        "A new story every day. Subscribe to YOUR MOVE.",
        "",
        " ".join(tags5),
    ])
    tags = ["what would you do", "would you rather", "choice", "story", "animation", "a or b", story["title"]]
    caption = clean(f"{title}\n\nA: {story['choice_a']}\nB: {story['choice_b']}\n\nComment A or B 👇\n\n"
                    + " ".join(tags5))
    return {"title": title[:100], "description": desc, "tags": tags, "caption": caption}
