"""Копия каждого ролика тебе в Telegram (Bot API, бесплатно).

Удобно с iPhone: видео + готовая подпись с хештегами, чтобы за 10 секунд выложить ролик в TikTok.
"""
import json
import os
import uuid

from ..net import request


def send_video(path, caption, cover=None, width=1080, height=1920):
    token, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_CHAT_ID")
    if not token or not chat:
        return None
    boundary = uuid.uuid4().hex
    parts = []

    def field(name, value):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())

    def file(name, fpath, ctype):
        with open(fpath, "rb") as f:
            data = f.read()
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
                     f'filename="{os.path.basename(fpath)}"\r\nContent-Type: {ctype}\r\n\r\n'.encode() + data + b"\r\n")

    field("chat_id", chat)
    field("caption", caption[:1024])
    field("supports_streaming", "true")
    field("width", str(width))
    field("height", str(height))
    file("video", path, "video/mp4")
    if cover and os.path.exists(cover):
        file("thumbnail", cover, "image/jpeg")
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    res, _ = request("POST", f"https://api.telegram.org/bot{token}/sendVideo", raw=body,
                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=300)
    return {"ok": bool(res.get("ok")) if isinstance(res, dict) else False}


def send_text(text, return_id=False):
    token, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_CHAT_ID")
    if not token or not chat:
        print(text)
        return None
    try:
        res, _ = request("POST", f"https://api.telegram.org/bot{token}/sendMessage",
                         data={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True})
        if return_id:
            return res["result"]["message_id"]
    except Exception as e:
        print("⚠️  Telegram:", e)
    return None


def send_photo(path, caption):
    token, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_CHAT_ID")
    if not token or not chat:
        print(caption)
        return
    boundary = uuid.uuid4().hex
    with open(path, "rb") as f:
        data = f.read()
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption[:1024]}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="cover.jpg"\r\n'
            f'Content-Type: image/jpeg\r\n\r\n').encode() + data + f"\r\n--{boundary}--\r\n".encode()
    try:
        request("POST", f"https://api.telegram.org/bot{token}/sendPhoto", raw=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    except Exception as e:
        print("⚠️  Telegram photo:", e)
