"""Озвучка: бесплатные нейронные голоса Microsoft Edge (пакет edge-tts, ключ не нужен).

Каждая реплика озвучивается отдельно → получаем WAV и тайминг каждого слова (для субтитров).
Если сервис голосов не ответил — 3 попытки, затем запасной голос, затем ошибка (без голоса ролик не публикуем).

Режим TTS_MODE=silent — для локальной проверки без интернета: тишина + расчётные тайминги.
"""
import asyncio
import os
import re
import subprocess
import wave

import numpy as np

SR = 44100
FALLBACK_VOICES = ["en-US-ChristopherNeural", "en-US-GuyNeural", "en-US-AriaNeural"]


def _words(text):
    return [w for w in re.split(r"\s+", text.strip()) if w]


def _to_wav(src, dst):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ar", str(SR), "-ac", "1", dst], check=True)


def _read_wav(path):
    with wave.open(path, "rb") as w:
        n = w.getnframes()
        data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
        if w.getnchannels() == 2:
            data = data.reshape(-1, 2).mean(axis=1)
    return data


def _estimate(text, dur, start=0.0):
    """Если сервис не дал тайминги слов — распределяем по длине слов."""
    ws = _words(text)
    weights = [len(w) + 2 for w in ws]
    total = sum(weights) or 1
    out, t = [], start
    for w, k in zip(ws, weights):
        d = dur * k / total
        out.append({"w": w, "t": t, "d": d * 0.9})
        t += d
    return out


async def _edge(text, voice, rate, mp3):
    import edge_tts
    try:
        com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # старые версии edge-tts: тайминги слов идут по умолчанию
        com = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(mp3, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "t": ch["offset"] / 1e7, "d": ch["duration"] / 1e7})
    return words


def speak(text, voice, rate, tmp_prefix):
    """→ (моно float32 @44.1k, [{"w","t","d"}...]) — время в секундах от начала реплики."""
    if os.environ.get("TTS_MODE") == "silent":
        dur = 0.34 * len(_words(text)) + 0.3
        return np.zeros(int(SR * dur), dtype=np.float32), _estimate(text, dur - 0.2, 0.1)
    mp3, wav = tmp_prefix + ".mp3", tmp_prefix + ".wav"
    last = None
    for v in [voice] + [x for x in FALLBACK_VOICES if x != voice]:
        for attempt in range(3):
            try:
                words = asyncio.run(_edge(text, v, rate, mp3))
                if os.path.getsize(mp3) < 2000:
                    raise RuntimeError("пустой звук")
                _to_wav(mp3, wav)
                audio = _read_wav(wav)
                for p in (mp3, wav):
                    os.remove(p)
                if len(words) < max(1, len(_words(text)) // 2):
                    words = _estimate(text, len(audio) / SR)
                if v != voice:
                    print(f"⚠️  голос {voice} недоступен, использован {v}")
                return audio, words
            except Exception as e:  # сеть / смена API сервиса
                last = e
                print(f"⚠️  озвучка ({v}, попытка {attempt + 1}): {str(e)[:120]}")
                import time
                time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Озвучка не удалась: {last}")
