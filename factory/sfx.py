"""Звуковые эффекты (синтезируются кодом, без чужих сэмплов). Взято из station-deutsch-factory."""
import wave

import numpy as np

SR = 44100
_rng = np.random.default_rng(7)


def _t(dur):
    return np.arange(int(SR * dur)) / SR


def _env(n, attack=0.004, decay=8.0):
    t = np.arange(n) / SR
    a = np.clip(t / attack, 0, 1) if attack > 0 else 1
    return a * np.exp(-t * decay)


def _tone(freq, dur, decay=6.0, harmonics=(1.0, 0.35, 0.12), attack=0.004):
    t = _t(dur)
    s = sum(a * np.sin(2 * np.pi * freq * (i + 1) * t) for i, a in enumerate(harmonics))
    return s * _env(len(t), attack, decay)


def _lowpass(x, k):
    k = max(1, int(k))
    return np.convolve(x, np.ones(k) / k, mode="same")


def pop():
    t = _t(0.09)
    f = 950 * np.exp(-t * 18) + 380
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(t), 0.002, 38)
    return 0.55 * s


def tick(high=False):
    t = _t(0.05)
    f = 2300 if high else 1700
    s = np.sin(2 * np.pi * f * t) * _env(len(t), 0.001, 90)
    s[:60] += _rng.uniform(-1, 1, 60) * np.linspace(0.6, 0, 60)
    return (0.5 if high else 0.3) * s


def whoosh():
    n = int(SR * 0.38)
    noise = _rng.uniform(-1, 1, n)
    out = np.zeros(n)
    for i, k in enumerate((40, 22, 12)):  # «раскрывающийся» фильтр → эффект пролёта
        seg = slice(i * n // 3, (i + 1) * n // 3)
        out[seg] = _lowpass(noise, k)[seg]
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    return 0.45 * _lowpass(out, 3) * env


def correct():
    s = np.zeros(int(SR * 0.75))
    for i, f in enumerate((1046.5, 1318.5, 1568.0)):  # до-ми-соль (мажор)
        tone = _tone(f, 0.75 - i * 0.07, decay=5.5)
        start = int(SR * 0.07 * i)
        s[start:start + len(tone)] += tone
    return 0.33 * s


def wrong():
    t = _t(0.28)
    sq = np.sign(np.sin(2 * np.pi * 150 * t)) * 0.6 + np.sin(2 * np.pi * 155 * t) * 0.4
    gate = ((t % 0.14) < 0.1).astype(float)
    return 0.22 * _lowpass(sq, 6) * gate * _env(len(t), 0.003, 4)


def sparkle():
    s = np.zeros(int(SR * 0.7))
    for _ in range(9):
        f = _rng.uniform(2600, 5200)
        tone = _tone(f, 0.18, decay=26, harmonics=(1.0,))
        st = int(_rng.uniform(0, 0.5) * SR)
        s[st:st + len(tone)] += tone * _rng.uniform(0.3, 0.7)
    return 0.16 * s


def rise():
    t = _t(0.35)
    f = 420 + 900 * (t / t[-1]) ** 1.5
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.linspace(0, np.pi, len(t)))
    out = np.zeros(int(SR * 0.9))
    out[:len(s)] += 0.25 * s
    c = _tone(1568.0, 0.55, decay=5)
    out[int(SR * 0.3):int(SR * 0.3) + len(c)] += 0.3 * c
    return out


def chime():
    s = np.zeros(int(SR * 1.6))
    for i, f in enumerate((783.99, 987.77, 1174.66, 1567.98)):  # соль-си-ре-соль
        tone = _tone(f, 1.2, decay=3.2, harmonics=(1.0, 0.25))
        st = int(SR * 0.11 * i)
        s[st:st + len(tone)] += tone
    return 0.26 * s


SOUNDS = {"pop": pop, "tick": lambda: tick(False), "tick_hi": lambda: tick(True), "whoosh": whoosh,
          "correct": correct, "wrong": wrong, "sparkle": sparkle, "rise": rise, "chime": chime}




def drone(dur, seed=1):
    """Тихий атмосферный фон под голосом: два мягких тона + медленное «дыхание»."""
    rng = np.random.default_rng(seed)
    base = rng.choice([55.0, 61.74, 65.41, 73.42])
    t = _t(dur)
    s = (np.sin(2 * np.pi * base * t) + 0.6 * np.sin(2 * np.pi * base * 1.5 * t)
         + 0.3 * np.sin(2 * np.pi * base * 2.0 * t + 0.5))
    lfo = 0.65 + 0.35 * np.sin(2 * np.pi * 0.11 * t)
    fade = np.clip(t / 1.5, 0, 1) * np.clip((dur - t) / 1.5, 0, 1)
    return 0.05 * s * lfo * fade


def heartbeat():
    s = np.zeros(int(SR * 0.6))
    for st in (0.0, 0.22):
        tt = _t(0.14)
        b = np.sin(2 * np.pi * 52 * tt) * _env(len(tt), 0.003, 22)
        i = int(st * SR)
        s[i:i + len(b)] += b
    return 0.6 * s


SOUNDS["heartbeat"] = heartbeat
