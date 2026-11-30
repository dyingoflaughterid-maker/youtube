#!/usr/bin/env python3
"""Unattended 56-video Comedy-Horror Roblox Shorts batch generator & renderer for OpenMontage Batch #001.

Generates:
  - output/batch_001/batch_bible.md
  - output/batch_001/batch_metadata.json
  - output/batch_001/story_001_part_01.mp4 ... story_007_part_08.mp4 (56 vertical 9:16 Shorts, 45-58s each)

Usage:
  ~/.roblox-shorts-venv/bin/python3 scripts/render_batch_001.py --sample-only
  ~/.roblox-shorts-venv/bin/python3 scripts/render_batch_001.py --all
"""
import argparse
import concurrent.futures
import json
import math
import multiprocessing
import os
import re
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "output" / "batch_001"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

sys.path.insert(0, str(ROOT / "scripts"))
from stories_1_to_4 import STORIES_1_TO_4
from stories_5_to_7 import STORIES_5_TO_7

ALL_STORIES = STORIES_1_TO_4 + STORIES_5_TO_7

W, H = 720, 1280
FPS = 20
SR = 22050  # OpenMontage Piper neural TTS native sample rate

STOP_WORDS = {
    "the", "a", "an", "and", "of", "to", "in", "on", "at", "is", "was", "his", "her", "their", "they", "he", "she",
    "it", "for", "with", "but", "then", "every", "this", "that", "into", "onto", "had", "has", "be", "them", "from",
    "only", "just", "over", "under", "right", "straight", "about", "while", "until", "before", "after", "when",
}


def write_wav_pcm16(path: Path, samples: np.ndarray, sr: int = SR):
    pcm = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------- Text & Caption Helpers ----------
def clean_line(raw: str):
    s = raw.replace("—", ", ").replace("–", ", ")
    words = s.split()
    marked = {i for i, w in enumerate(words) if "*" in w}
    spoken = s.replace("*", "")
    return spoken, marked


def build_caption_chunks(timing, names, marked_list):
    name_set = {n.lower() for n in names}
    caps = []
    for li, ln in enumerate(timing):
        ws = ln["words"]
        mset = marked_list[li]
        i = 0
        while i < len(ws):
            n = min(3, len(ws) - i)
            if len(ws) - i == 4:
                n = 2
            chunk = ws[i:i + n]
            for k, w in enumerate(chunk[:-1]):
                if re.search(r"[.,!?]$", w[0]):
                    chunk = chunk[:k + 1]
                    break
            out = []
            for k, (w, _, _) in enumerate(chunk):
                bare = re.sub(r"[^\w'\-%/]", "", w)
                if not bare:
                    continue
                is_key = (i + k) in mset or bare.lower() in name_set
                out.append(bare.upper() if is_key else bare.lower())
            if out:
                caps.append((round(chunk[0][1], 2), " ".join(out)))
            i += len(chunk)
    return caps


def proportional_word_timing(text, start, end):
    words = text.split()
    lens = [max(1, len(re.sub(r"[^a-zA-Z0-9]", "", w))) for w in words]
    tot = sum(lens)
    t = start
    out = []
    for w, L in zip(words, lens):
        d = (end - start) * L / tot
        out.append([w, round(t, 2), round(t + d, 2)])
        t += d
    return out


# ---------- OpenMontage Piper Neural TTS (Cached Per Worker Process) ----------
_PIPER_VOICES = {}


def get_piper(voice_spec: str):
    model_name = "en_US-lessac-medium" if "af_" in voice_spec else "en_US-ryan-medium"
    if model_name not in _PIPER_VOICES:
        from piper import PiperVoice
        onnx_path = os.path.expanduser(f"~/.piper/models/{model_name}.onnx")
        _PIPER_VOICES[model_name] = PiperVoice.load(onnx_path)
    return _PIPER_VOICES[model_name]


def trim_silence(x, sr=SR, thr=0.012, pad=0.03):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(pad * sr))
    b = min(len(x), idx[-1] + int(pad * sr))
    return x[a:b]


def synthesize_vo(lines_raw, voice_spec, names):
    """Single-pass OpenMontage Piper neural TTS with exact inter-line gap tuning for [46.0, 56.5]s."""
    from piper import SynthesisConfig
    v = get_piper(voice_spec)
    cleaned = [clean_line(r) for r in lines_raw]
    spoken_lines = [c[0] for c in cleaned]
    marked_list = [c[1] for c in cleaned]

    # Single fast pass at energetic Shorts cadence
    cfg = SynthesisConfig(length_scale=0.88)
    raw_clips = []
    for ln in spoken_lines:
        parts = [c.audio_float_array for c in v.synthesize(ln, syn_config=cfg)]
        x = trim_silence(np.concatenate(parts).astype(np.float32), SR) if parts else np.zeros(int(0.5 * SR), dtype=np.float32)
        raw_clips.append(x)

    spoken_total = sum(len(x) / SR for x in raw_clips)
    # Pick inter-line gap so total duration lands cleanly in [47.0, 55.5]s
    n_gaps = max(1, len(raw_clips) - 1)
    target_total = 51.0
    gap = float(np.clip((target_total - 1.1 - spoken_total) / n_gaps, 0.14, 0.85))

    chunks, spans, t = [], [], 0.0
    for i, x in enumerate(raw_clips):
        dur = len(x) / SR
        spans.append((t, t + dur))
        chunks.append(x)
        t += dur
        if i < len(raw_clips) - 1:
            chunks.append(np.zeros(int(gap * SR), dtype=np.float32))
            t += gap

    audio = np.concatenate(chunks)
    audio = audio / max(1e-6, float(np.abs(audio).max())) * 0.90

    # Safety clamp if spoken audio itself was >56s: gentle time-scale resample
    raw_end = spans[-1][1]
    if raw_end > 55.5:
        scale = 54.5 / raw_end
        new_len = int(round(len(audio) * scale))
        audio = np.interp(np.linspace(0, len(audio) - 1, new_len), np.arange(len(audio)), audio).astype(np.float32)
        spans = [(s * scale, e * scale) for s, e in spans]
        raw_end = spans[-1][1]

    timing = []
    for ln, (s, e) in zip(spoken_lines, spans):
        timing.append({
            "text": ln,
            "start": round(s, 2),
            "end": round(e, 2),
            "words": proportional_word_timing(ln, s, e),
        })
    caps = build_caption_chunks(timing, names, marked_list)
    final_dur = float(np.clip(raw_end + 1.15, 45.8, 57.5))
    return audio, timing, caps, final_dur


# ---------- Fast Procedural Comedy-Horror Soundtrack + SFX (24 kHz) ----------
def add_at(buf, sig, t_sec, gain=1.0):
    i0 = int(round(t_sec * SR))
    if i0 >= len(buf) or i0 + len(sig) <= 0:
        return
    a = max(0, i0)
    b = min(len(buf), i0 + len(sig))
    sa = a - i0
    buf[a:b] += sig[sa:sa + (b - a)] * gain


def bell(freq, dur, detune=0.0):
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    f = freq * (2.0 ** (detune / 1200.0))
    env = np.exp(-t * 4.8) * (1.0 - np.exp(-t * 180.0))
    return (0.65 * np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 2.003 * t) * np.exp(-t * 6)) * env


def pad(freqs, dur, dark=False):
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    fade = np.minimum(1.0, t / 0.6) * np.minimum(1.0, (dur - t) / 0.8)
    s = np.zeros_like(t)
    for f in freqs:
        s += np.sin(2 * np.pi * f * t)
        if dark:
            s += 0.35 * np.sin(2 * np.pi * f * 1.008 * t)
    return (s / max(1, len(freqs))) * fade


def sfx_pop(pitch=1.0):
    t = np.linspace(0, 0.18, int(SR * 0.18), endpoint=False)
    f = (440 + 480 * np.exp(-t * 20)) * pitch
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 18)


def sfx_sting():
    t = np.linspace(0, 1.8, int(SR * 1.8), endpoint=False)
    f_sub = 95 * np.exp(-t * 1.6) + 34
    sub = np.sin(2 * np.pi * np.cumsum(f_sub) / SR) * np.exp(-t * 1.4) * 0.8
    sc = (np.sin(2 * np.pi * 587 * t) + np.sin(2 * np.pi * 622 * t)) * np.exp(-t * 1.8) * 0.18
    return sub + sc


def sfx_boom_gold():
    t = np.linspace(0, 2.5, int(SR * 2.5), endpoint=False)
    f_sub = 130 * np.exp(-t * 2.5) + 42
    sub = np.sin(2 * np.pi * np.cumsum(f_sub) / SR) * np.exp(-t * 1.8) * 0.65
    ch = sum(np.sin(2 * np.pi * f * t) for f in [293.66, 369.99, 440.0, 587.33, 880.0]) / 5.0
    return sub + ch * np.exp(-t * 1.1) * 0.55


def sfx_heartbeat():
    t = np.linspace(0, 0.45, int(SR * 0.45), endpoint=False)
    b1 = np.sin(2 * np.pi * 56 * t) * np.exp(-t * 20)
    t2 = np.maximum(0, t - 0.16)
    b2 = np.where(t >= 0.16, np.sin(2 * np.pi * 48 * t2) * np.exp(-t2 * 24), 0.0) * 0.72
    return b1 + b2


def mix_audio(vo, duration, part_cfg, timing, seed=1):
    n = int(math.ceil(duration * SR))
    music = np.zeros(n, dtype=np.float64)
    sfx = np.zeros(n, dtype=np.float64)

    m_start = part_cfg["monster_from"] * duration
    is_finale = part_cfg.get("is_finale", False)
    scale_notes = [587.33, 698.46, 880.0, 698.46, 659.25, 880.0, 783.99, 659.25]
    if seed % 2 == 0:
        scale_notes = [523.25, 622.25, 783.99, 622.25, 587.33, 783.99, 698.46, 587.33]

    # Playful / eerie music box before monster peak
    t = 0.15
    k = 0
    stop_box = duration * (0.45 if is_finale else max(0.35, part_cfg["monster_from"]))
    while t < stop_box:
        det = -12.0 if t > stop_box * 0.65 else 0.0
        add_at(music, bell(scale_notes[k % len(scale_notes)], 0.75, detune=det), t, gain=0.11)
        t += 0.44
        k += 1

    # Horror drone & heartbeat
    if is_finale:
        t_gold = duration * 0.25
        add_at(music, pad([73.42, 77.78, 110.0], max(2.0, t_gold), dark=True), 0.0, gain=0.18)
        add_at(music, pad([146.83, 220.0, 293.66, 369.99, 440.0], max(4.0, duration - t_gold), dark=False), t_gold, gain=0.17)
        add_at(sfx, sfx_boom_gold(), t_gold, gain=0.52)
        # Warm victory chimes
        ot = duration * 0.65
        for fn in [587.33, 659.25, 739.99, 880.0, 1174.66]:
            if ot < duration - 1.0:
                add_at(music, bell(fn, 1.4), ot, gain=0.12)
                ot += 0.85
    else:
        hdur = max(3.0, duration - m_start)
        add_at(music, pad([73.42, 77.78, 110.0, 220.0], hdur, dark=True), m_start, gain=0.20)
        hb = m_start + 0.4
        while hb < duration - 0.6:
            add_at(music, sfx_heartbeat(), hb, gain=0.26)
            hb += 0.52
        add_at(sfx, sfx_sting(), m_start, gain=0.48)
        # Dramatic cliffhanger sting at final line
        add_at(sfx, sfx_sting(), max(0.0, timing[-1]["start"] + 0.5), gain=0.42)

    # Pop chimes at scene transitions
    for idx in [1, 3, 5, 7]:
        if idx < len(timing):
            add_at(sfx, sfx_pop(0.85 + 0.1 * idx), timing[idx]["start"] + 0.2, gain=0.28)

    # Simple stereo-like echo on music
    d1 = int(0.08 * SR)
    if d1 < n:
        music[d1:] += music[:-d1] * 0.25

    vo_pad = np.zeros(n, dtype=np.float64)
    vo_pad[:min(len(vo), n)] = vo[:min(len(vo), n)]
    # Smooth VO ducking
    win = int(0.08 * SR)
    env = np.convolve(np.abs(vo_pad), np.ones(win) / win, mode="same")
    duck = 1.0 - 0.38 * np.clip(env * 5.0, 0.0, 1.0)

    mix = vo_pad * 0.94 + music * duck * 0.72 + sfx * 0.65
    peak = float(np.max(np.abs(mix)))
    if peak > 0.92:
        mix = np.tanh(mix / peak * 1.12) * 0.92
    fade = int(0.55 * SR)
    mix[-fade:] *= np.linspace(1.0, 0.0, fade)
    return mix.astype(np.float32)


# ---------- Fast High-Craft 2.5D Roblox Renderer (Pillow + NumPy, 720x1280 @ 24fps) ----------
_FONTS = {}


def font(sz):
    sz = max(14, int(sz))
    if sz not in _FONTS:
        _FONTS[sz] = ImageFont.truetype(FONT_BOLD, sz)
    return _FONTS[sz]


def lerp(a, b, u):
    return a + (b - a) * u


def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def smooth(x):
    x = clamp01(x)
    return x * x * (3.0 - 2.0 * x)


def lerp_col(c1, c2, u):
    u = clamp01(u)
    return (int(lerp(c1[0], c2[0], u)), int(lerp(c1[1], c2[1], u)), int(lerp(c1[2], c2[2], u)))


THEMES = {
    "lantern_alley":     {"sky_top": (22, 18, 44),  "sky_bot": (54, 38, 72),  "ground": (34, 34, 48), "accent": (255, 194, 96),  "bldg": (62, 48, 72)},
    "haunted_school":    {"sky_top": (14, 24, 36),  "sky_bot": (28, 48, 62),  "ground": (36, 44, 52), "accent": (90, 245, 195),  "bldg": (42, 54, 68)},
    "haunted_mall":      {"sky_top": (28, 16, 46),  "sky_bot": (68, 28, 76),  "ground": (42, 36, 56), "accent": (255, 92, 164),  "bldg": (64, 44, 82)},
    "lava_suburbs":      {"sky_top": (32, 16, 26),  "sky_bot": (84, 34, 28),  "ground": (36, 26, 30), "accent": (255, 128, 44),  "bldg": (68, 44, 46)},
    "midnight_carnival": {"sky_top": (20, 12, 46),  "sky_bot": (56, 24, 88),  "ground": (38, 30, 52), "accent": (196, 98, 255),  "bldg": (68, 38, 86)},
    "camp_bridge":       {"sky_top": (12, 26, 24),  "sky_bot": (28, 56, 46),  "ground": (34, 46, 36), "accent": (160, 255, 108), "bldg": (40, 62, 48)},
    "neon_subway":       {"sky_top": (10, 22, 22),  "sky_bot": (22, 48, 44),  "ground": (28, 34, 38), "accent": (56, 255, 146),  "bldg": (32, 48, 50)},
}


_Y_LIN = np.linspace(0, 1, H, dtype=np.float32)


def make_sky_gradient(top, bot):
    strip = np.empty((H, 1, 3), dtype=np.uint8)
    for c in range(3):
        strip[:, 0, c] = np.clip(top[c] * (1.0 - _Y_LIN) + bot[c] * _Y_LIN, 0, 255).astype(np.uint8)
    return Image.fromarray(strip, "RGB").resize((W, H), Image.Resampling.NEAREST)


def draw_background(theme_name, t, horror, gold, cam_x, shake_x, shake_y):
    th = THEMES[theme_name]
    sky_top = lerp_col(th["sky_top"], (6, 4, 14), horror * 0.85)
    sky_bot = lerp_col(th["sky_bot"], (20, 10, 28), horror * 0.85)
    if gold > 0.01:
        sky_top = lerp_col(sky_top, (58, 42, 24), gold * 0.6)
        sky_bot = lerp_col(sky_bot, (132, 94, 42), gold * 0.7)

    img = make_sky_gradient(sky_top, sky_bot)
    d = ImageDraw.Draw(img)

    ox = int(-cam_x * 26 + shake_x)
    oy = int(shake_y)

    # Stars / Moon
    star_col = lerp_col(sky_top, (230, 240, 255), 0.72 * (1.0 - horror * 0.5))
    for i in range(28):
        sx = (i * 97 + ox // 4) % W
        sy = 45 + (i * 61) % 340
        d.ellipse([sx, sy, sx + 3, sy + 3], fill=star_col)
    mx = 560 + ox // 5
    mc = lerp_col((255, 242, 200), (255, 70, 90), horror * 0.65)
    d.ellipse([mx - 58, 95 + oy // 3, mx + 58, 211 + oy // 3], fill=lerp_col(sky_top, mc, 0.22))
    d.ellipse([mx - 36, 117 + oy // 3, mx + 36, 189 + oy // 3], fill=mc)

    horizon = 830 + oy

    # Theme-specific parallax architecture silhouettes
    bcol = lerp_col(th["bldg"], (14, 12, 22), horror * 0.75)
    acc = th["accent"] if horror < 0.65 else lerp_col(th["accent"], (255, 38, 68), 0.4)
    win_col = lerp_col(bcol, acc, 0.14 if horror > 0.65 else 0.88)

    if theme_name == "camp_bridge":
        for i in range(-2, 10):
            tx = i * 115 + (ox % 115)
            h_tree = 260 + (i % 3) * 65
            d.rectangle([tx - 10, horizon - 70, tx + 10, horizon], fill=(48, 34, 24))
            d.polygon([(tx, horizon - h_tree), (tx - 65, horizon - 55), (tx + 65, horizon - 55)], fill=bcol)
            d.polygon([(tx, horizon - h_tree - 65), (tx - 48, horizon - 140), (tx + 48, horizon - 140)], fill=lerp_col(bcol, (20, 40, 30), 0.3))
        d.line([(0, horizon - 180), (W // 2, horizon - 40), (W, horizon - 180)], fill=(110, 92, 68), width=5)
    elif theme_name == "midnight_carnival":
        fx, fy = 360 + ox // 3, 470 + oy // 2
        d.ellipse([fx - 210, fy - 210, fx + 210, fy + 210], outline=lerp_col(sky_bot, acc, 0.55), width=6)
        for k in range(12):
            ang = k * math.pi / 6 + t * (0.04 if horror > 0.5 else 0.35)
            d.line([(fx, fy), (fx + math.cos(ang) * 210, fy + math.sin(ang) * 210)], fill=bcol, width=3)
            gx, gy = fx + math.cos(ang) * 210, fy + math.sin(ang) * 210
            d.rectangle([gx - 12, gy - 10, gx + 12, gy + 10], fill=win_col)
        for i in range(-1, 6):
            tx = i * 190 + (ox % 190)
            d.polygon([(tx, horizon - 170), (tx - 85, horizon), (tx + 85, horizon)], fill=bcol)
    elif theme_name == "neon_subway":
        for i in range(-1, 6):
            ax = i * 180 + (ox % 180)
            d.rectangle([ax, 230 + oy, ax + 34, horizon], fill=bcol)
            d.rectangle([ax + 40, 280 + oy, ax + 160, 294 + oy], fill=win_col)
        d.rectangle([0, 220 + oy, W, 245 + oy], fill=(18, 26, 28))
    else:
        for i in range(-1, 7):
            bx = i * 155 + (ox % 155)
            bh = 290 + ((i * 73) % 190)
            d.rectangle([bx, horizon - bh, bx + 138, horizon], fill=bcol)
            d.rectangle([bx - 6, horizon - bh - 16, bx + 144, horizon - bh + 4], fill=(22, 18, 30))
            for wy in range(horizon - bh + 34, horizon - 55, 62):
                for wx in [bx + 24, bx + 78]:
                    d.rectangle([wx, wy, wx + 34, wy + 40], fill=win_col)

    # Vintage Streetlamps / Neon Poles
    for lx in [110 + (ox % 260), 370 + (ox % 260), 630 + (ox % 260)]:
        d.rectangle([lx - 5, horizon - 270, lx + 5, horizon + 10], fill=(24, 26, 36))
        if horror < 0.65:
            d.ellipse([lx - 40, horizon - 310, lx + 40, horizon - 230], fill=lerp_col(bcol, acc, 0.32))
            d.ellipse([lx - 15, horizon - 285, lx + 15, horizon - 255], fill=(255, 248, 210))
        else:
            d.ellipse([lx - 13, horizon - 283, lx + 13, horizon - 257], fill=(40, 42, 52))

    # Perspective Ground / Street / Floor
    gcol = lerp_col(th["ground"], (12, 10, 18), horror * 0.72)
    d.rectangle([0, horizon, W, H], fill=gcol)
    d.rectangle([0, horizon, W, horizon + 12], fill=lerp_col(gcol, (80, 80, 105), 0.35))
    if theme_name == "lava_suburbs" and horror > 0.25:
        for k in range(5):
            y0 = horizon + 35 + k * 75
            d.line([(20, y0), (240 + (k * 43) % 140, y0 + 25), (490, y0 - 10), (700, y0 + 30)], fill=(255, 110, 28), width=7)
            d.line([(20, y0), (240 + (k * 43) % 140, y0 + 25), (490, y0 - 10), (700, y0 + 30)], fill=(255, 235, 130), width=2)
    else:
        for k in range(6):
            rx = (k * 160 + ox) % (W + 160) - 80
            d.rectangle([rx, horizon + 120, rx + 76, horizon + 134], fill=lerp_col(gcol, (125, 128, 154), 0.55))

    # Subtle Mist / Fog Ribbons along horizon (pre-blended RGB)
    fog_col = lerp_col(gcol, lerp_col((140, 165, 200), (110, 82, 155), horror), 0.22 + 0.28 * horror)
    for i in range(5):
        fx = int(((i * 210 + t * (28 + i * 7)) % (W + 320)) - 160)
        fy = horizon + 18 + (i % 3) * 32
        d.ellipse([fx - 150, fy - 26, fx + 150, fy + 26], fill=fog_col)

    return img, d


def draw_face(d, cx, cy, hs, expr):
    """Draw authentic DrawFace.lua Roblox classic expressions on a character head."""
    ink = (20, 20, 26, 255)
    ew = max(4, int(hs * 0.085))
    ex_off = int(hs * 0.22)
    ey = cy - int(hs * 0.07)

    # Eyes & brows
    for side in (-1, 1):
        ex = cx + side * ex_off
        if expr == "laugh":
            d.arc([ex - ew * 2, ey - ew, ex + ew * 2, ey + ew * 2], 195, 345, fill=ink, width=max(3, ew // 2))
        elif expr == "goofy":
            r = ew + (3 if side > 0 else -1)
            d.ellipse([ex - r, ey - r * 1.4, ex + r, ey + r * 1.4], fill=ink)
            d.ellipse([ex - 2, ey - r, ex + 3, ey - r + 5], fill=(255, 255, 255, 255))
        else:
            eh = int(ew * (1.55 if expr in ("scared", "shocked") else 1.25))
            d.ellipse([ex - ew, ey - eh, ex + ew, ey + eh], fill=ink)
            d.ellipse([ex - ew // 2, ey - eh + 2, ex - ew // 2 + 4, ey - eh + 6], fill=(255, 255, 255, 255))
        # Brow
        by = ey - int(hs * 0.22)
        tilt = -6 if expr in ("sad", "scared") else (7 if expr == "determined" else 0)
        d.line([(ex - ew * 1.8, by - tilt * side), (ex + ew * 1.8, by + tilt * side)], fill=ink, width=max(3, int(hs * 0.05)))

    # Mouth
    my = cy + int(hs * 0.20)
    mw = int(hs * 0.24)
    if expr == "smile":
        d.arc([cx - mw, my - mw // 2, cx + mw, my + mw // 2], 15, 165, fill=ink, width=max(3, int(hs * 0.05)))
    elif expr == "sad":
        d.arc([cx - mw, my, cx + mw, my + mw], 195, 345, fill=ink, width=max(3, int(hs * 0.05)))
    elif expr == "laugh":
        d.chord([cx - mw * 1.2, my - mw // 2, cx + mw * 1.2, my + mw], 0, 180, fill=ink)
        d.rectangle([cx - mw * 0.85, my + 2, cx + mw * 0.85, my + int(hs * 0.08)], fill=(255, 255, 255, 255))
    elif expr == "goofy":
        d.chord([cx - mw * 1.1, my - mw // 3, cx + mw * 1.1, my + mw * 0.8], 0, 180, fill=ink)
        d.ellipse([cx + 2, my + 4, cx + int(mw * 0.85), my + int(mw * 1.25)], fill=(255, 108, 140, 255))
    elif expr == "scared":
        d.ellipse([cx - int(mw * 0.7), my - int(mw * 0.35), cx + int(mw * 0.7), my + int(mw * 0.55)], fill=ink)
        d.rectangle([cx - int(mw * 0.45), my - int(mw * 0.25), cx + int(mw * 0.45), my - int(mw * 0.1)], fill=(255, 255, 255, 255))
    elif expr == "shocked":
        d.ellipse([cx - int(mw * 0.45), my - int(mw * 0.35), cx + int(mw * 0.45), my + int(mw * 0.65)], fill=ink)
    else:  # determined
        d.line([(cx - mw * 0.85, my + 4), (cx + mw * 0.85, my + 4)], fill=ink, width=max(3, int(hs * 0.055)))


def draw_roblox_char(d, cx, ground_y, scale, spec, pose, expr, t, tag_text=None, tag_style="normal", pop_u=0.0):
    """Draw an articulated, beveled blocky R15 Roblox character + glowing floating LifeTag."""
    s = scale
    # Ground shadow
    d.ellipse([cx - int(58 * s), ground_y - int(14 * s), cx + int(58 * s), ground_y + int(16 * s)], fill=(0, 0, 0, 110))

    bob = 0.0
    leg_sw = 0.0
    arm_l_ang = 0.08
    arm_r_ang = -0.08
    body_tilt = 0.0

    if pose == "walk":
        bob = abs(math.sin(t * 7.5)) * 12 * s
        leg_sw = math.sin(t * 7.5) * 18 * s
        arm_l_ang = -math.sin(t * 7.5) * 0.45
        arm_r_ang = math.sin(t * 7.5) * 0.45
    elif pose == "run":
        bob = abs(math.sin(t * 13.0)) * 20 * s
        leg_sw = math.sin(t * 13.0) * 28 * s
        arm_l_ang = -math.sin(t * 13.0) * 0.85
        arm_r_ang = math.sin(t * 13.0) * 0.85
    elif pose == "laugh":
        bob = abs(math.sin(t * 14.0)) * 14 * s
        arm_l_ang = 0.85 + math.sin(t * 14) * 0.25
        arm_r_ang = -0.85 - math.sin(t * 14) * 0.25
    elif pose == "scared":
        cx += int(math.sin(t * 32) * 5 * s)
        arm_l_ang = 1.15
        arm_r_ang = -1.15
    elif pose == "hero":
        bob = abs(math.sin(t * 10.0)) * 16 * s
        arm_l_ang = 2.15
        arm_r_ang = -2.15
    else:
        bob = math.sin(t * 3.0) * 4 * s

    skin = tuple(spec["skin"])
    shirt = tuple(spec["shirt"])
    shirt_dark = tuple(max(0, c - 36) for c in shirt)
    pants = tuple(spec["pants"])
    pants_dark = tuple(max(0, c - 24) for c in pants)

    # Proportions
    leg_w, leg_h = int(34 * s), int(88 * s)
    torso_w, torso_h = int(78 * s), int(92 * s)
    arm_w, arm_h = int(28 * s), int(84 * s)
    head_s = int(68 * s)

    hip_y = int(ground_y - leg_h - bob)
    shoulder_y = hip_y - torso_h

    # Legs
    d.rounded_rectangle([cx - leg_w - 3, hip_y - int(leg_sw * 0.4), cx - 3, ground_y - int(bob) - int(leg_sw * 0.4)], radius=int(6 * s), fill=(*pants, 255), outline=(14, 14, 22, 255), width=3)
    d.rounded_rectangle([cx + 3, hip_y + int(leg_sw * 0.4), cx + leg_w + 3, ground_y - int(bob) + int(leg_sw * 0.4)], radius=int(6 * s), fill=(*pants_dark, 255), outline=(14, 14, 22, 255), width=3)

    # Arms (articulated around shoulder)
    for side, ang in ((-1, arm_l_ang), (1, arm_r_ang)):
        sx = cx + side * (torso_w // 2 + arm_w // 2 + 2)
        sy = shoulder_y + int(12 * s)
        ex = sx + int(math.sin(ang) * arm_h)
        ey = sy + int(math.cos(ang) * arm_h)
        d.line([(sx, sy), (ex, ey)], fill=(14, 14, 22, 255), width=arm_w + 6)
        d.line([(sx, sy), (ex, ey)], fill=(*shirt_dark, 255), width=arm_w)
        # Hand
        hr = arm_w // 2
        d.ellipse([ex - hr, ey - hr, ex + hr, ey + hr], fill=(*skin, 255), outline=(14, 14, 22, 255), width=2)

    # Torso + jacket stripe
    d.rounded_rectangle([cx - torso_w // 2, shoulder_y, cx + torso_w // 2, hip_y + 4], radius=int(10 * s), fill=(*shirt, 255), outline=(14, 14, 22, 255), width=3)
    d.rectangle([cx - int(7 * s), shoulder_y + 3, cx + int(7 * s), hip_y + 1], fill=(*shirt_dark, 255))

    # Head
    head_cy = shoulder_y - head_s // 2 - int(4 * s)
    d.rounded_rectangle([cx - head_s // 2, head_cy - head_s // 2, cx + head_s // 2, head_cy + head_s // 2], radius=int(16 * s), fill=(*skin, 255), outline=(14, 14, 22, 255), width=3)
    draw_face(d, cx, head_cy + int(3 * s), head_s, expr)

    # Hair / Hat
    hcol = tuple(spec["hat_color"])
    hat = spec["hat"]
    ht = head_cy - head_s // 2
    if hat == "cap":
        d.rounded_rectangle([cx - head_s // 2 - 4, ht - int(14 * s), cx + head_s // 2 + 4, ht + int(16 * s)], radius=int(8 * s), fill=(*hcol, 255), outline=(14, 14, 22, 255), width=3)
        d.rectangle([cx - head_s // 2 - 6, ht + int(8 * s), cx + head_s // 2 + int(22 * s), ht + int(18 * s)], fill=(*hcol, 255), outline=(14, 14, 22, 255), width=2)
    elif hat == "beanie":
        d.rounded_rectangle([cx - head_s // 2 - 4, ht - int(18 * s), cx + head_s // 2 + 4, ht + int(14 * s)], radius=int(14 * s), fill=(*hcol, 255), outline=(14, 14, 22, 255), width=3)
        d.ellipse([cx - int(11 * s), ht - int(32 * s), cx + int(11 * s), ht - int(10 * s)], fill=(*hcol, 255), outline=(14, 14, 22, 255), width=2)
    elif hat == "bob":
        d.rounded_rectangle([cx - head_s // 2 - 6, ht - int(10 * s), cx + head_s // 2 + 6, ht + int(16 * s)], radius=int(10 * s), fill=(*hcol, 255), outline=(14, 14, 22, 255), width=2)
        d.rectangle([cx - head_s // 2 - 6, ht + int(8 * s), cx - head_s // 2 + int(8 * s), head_cy + int(26 * s)], fill=(*hcol, 255))
        d.rectangle([cx + head_s // 2 - int(8 * s), ht + int(8 * s), cx + head_s // 2 + 6, head_cy + int(26 * s)], fill=(*hcol, 255))
    elif hat == "spiky":
        d.polygon([
            (cx - head_s // 2, ht + int(12 * s)),
            (cx - int(22 * s), ht - int(22 * s)),
            (cx - int(6 * s), ht - int(4 * s)),
            (cx + int(6 * s), ht - int(26 * s)),
            (cx + int(20 * s), ht - int(4 * s)),
            (cx + int(32 * s), ht - int(18 * s)),
            (cx + head_s // 2, ht + int(12 * s)),
        ], fill=(*hcol, 255), outline=(14, 14, 22, 255))

    # Glowing Floating Device Tag above head!
    if tag_text:
        pop = 1.0 + 0.35 * math.sin(math.pi * clamp01(pop_u))
        fsz = int(52 * s * pop)
        fnt = font(fsz)
        ty = ht - int(58 * s)
        tx = cx + (int(math.sin(t * 42) * 5) if tag_style == "red" else 0)
        if tag_style == "red":
            glow, fg, out_c = (255, 28, 60, 110), (255, 58, 88, 255), (56, 4, 14, 255)
        elif tag_style == "gold":
            glow, fg, out_c = (255, 220, 72, 130), (255, 226, 92, 255), (120, 56, 0, 255)
        elif tag_style == "warn":
            glow, fg, out_c = (255, 160, 56, 100), (255, 206, 114, 255), (72, 32, 8, 255)
        else:
            glow, fg, out_c = (110, 205, 255, 100), (235, 248, 255, 255), (22, 42, 92, 255)

        bb = d.textbbox((0, 0), tag_text, font=fnt)
        tw, th_t = bb[2] - bb[0], bb[3] - bb[1]
        pill_bg = lerp_col((14, 14, 24), glow[:3], 0.25)
        d.rounded_rectangle([tx - tw * 0.62 - 8, ty - th_t * 0.58 - 6, tx + tw * 0.62 + 8, ty + th_t * 0.58 + 6], radius=18, fill=pill_bg, outline=glow[:3], width=3)
        d.text((tx, ty), tag_text, font=fnt, fill=fg[:3], anchor="mm", stroke_width=max(4, int(fsz * 0.11)), stroke_fill=out_c[:3])


def draw_monster(d, cx, ground_y, scale, monster_cfg, t, lunge=0.0):
    """Draw one of the 7 towering Comedy-Horror Roblox monsters with glowing aura & claws."""
    s = scale * (1.0 + 0.25 * lunge)
    col = tuple(monster_cfg["color"])
    acc = tuple(monster_cfg["accent"])
    kind = monster_cfg["kind"]

    bob = math.sin(t * 5.0) * 14 * s
    twitch = math.sin(t * 18.0) * 6 * s
    cx = int(cx + twitch)

    # Orbiting shadow/neon aura cubes
    for i in range(12):
        ang = t * 2.4 + i * 0.55
        ax = cx + int(math.cos(ang) * 140 * s)
        ay = ground_y - int(220 * s) + int(math.sin(ang * 1.4) * 145 * s)
        sz = int((12 + (i % 3) * 6) * s)
        d.rectangle([ax - sz, ay - sz, ax + sz, ay + sz], fill=(*(acc if i % 2 == 0 else col), 185))

    # Towering blocky body
    bw, bh = int(130 * s), int(230 * s)
    body_top = int(ground_y - 310 * s - bob)
    d.rounded_rectangle([cx - bw // 2, body_top, cx + bw // 2, ground_y - int(40 * s)], radius=int(18 * s), fill=(*col, 248), outline=(*acc, 180), width=4)

    # Elongated twitching claws
    for side in (-1, 1):
        ax0 = cx + side * (bw // 2)
        ay0 = body_top + int(30 * s)
        reach = int((110 + 70 * lunge) * s)
        ax1 = ax0 + side * reach
        ay1 = ay0 + int((95 - 110 * lunge) * s + math.sin(t * 7 + side) * 20 * s)
        d.line([(ax0, ay0), (ax1, ay1)], fill=(*col, 250), width=int(26 * s))
        for k in (-1, 0, 1):
            d.line([(ax1, ay1), (ax1 + side * int(34 * s), ay1 + k * int(22 * s))], fill=(*acc, 220), width=5)

    # Monster Head
    hs = int(118 * s)
    hcy = body_top - hs // 2 + int(6 * s)
    d.rounded_rectangle([cx - hs // 2, hcy - hs // 2, cx + hs // 2, hcy + hs // 2], radius=int(18 * s), fill=(*col, 255), outline=(*acc, 210), width=4)

    # Monster-specific terrifying iconic face
    if kind == "grinner" or kind == "shadow_twin":
        for side in (-1, 1):
            ex = cx + side * int(hs * 0.23)
            ey = hcy - int(hs * 0.14)
            r = int(hs * 0.13)
            d.ellipse([ex - r * 1.5, ey - r * 1.5, ex + r * 1.5, ey + r * 1.5], fill=(*acc, 90))
            d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=(255, 255, 255, 255))
            d.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill=(10, 5, 14, 255))
        # Ear-to-ear jagged grin
        my = hcy + int(hs * 0.14)
        mw = int(hs * 0.44)
        d.chord([cx - mw, my - int(hs * 0.22), cx + mw, my + int(hs * 0.30)], 0, 180, fill=(255, 245, 248, 255), outline=(*acc, 255), width=4)
        for tx in range(cx - mw + 12, cx + mw - 8, max(10, int(14 * s))):
            d.line([(tx, my + 2), (tx, my + int(hs * 0.25))], fill=(18, 6, 12, 255), width=3)
    elif kind == "eyeball":
        # Huge searchlight eyes + stern clipboard brow
        for side in (-1, 1):
            ex = cx + side * int(hs * 0.24)
            ey = hcy - int(hs * 0.04)
            r = int(hs * 0.22)
            d.ellipse([ex - r * 1.4, ey - r * 1.4, ex + r * 1.4, ey + r * 1.4], fill=(*acc, 110))
            d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=(255, 255, 255, 255))
            d.ellipse([ex - r // 3, ey - r // 3, ex + r // 3, ey + r // 3], fill=(12, 24, 20, 255))
        d.line([(cx - int(hs * 0.3), hcy + int(hs * 0.28)), (cx + int(hs * 0.3), hcy + int(hs * 0.28))], fill=(*acc, 255), width=6)
    elif kind == "mannequin":
        # Blank eerie white face + floating pink speech bubbles!
        d.ellipse([cx - int(hs * 0.35), hcy - int(hs * 0.25), cx + int(hs * 0.35), hcy + int(hs * 0.25)], outline=(*acc, 160), width=3)
        for b in (-1, 1):
            bx = cx + b * int(hs * 0.95)
            by = hcy - int(hs * 0.35) + int(math.sin(t * 4 + b) * 14)
            d.rounded_rectangle([bx - 36, by - 22, bx + 36, by + 22], radius=12, fill=(*acc, 210))
            d.text((bx, by), "?!", font=font(24), fill=(255, 255, 255, 255), anchor="mm")
    elif kind == "caller":
        # Glowing neon green rotary phone dial head!
        r = int(hs * 0.36)
        d.ellipse([cx - r, hcy - r, cx + r, hcy + r], outline=(*acc, 255), width=6)
        for k in range(8):
            ang = k * math.pi / 4 + t * 2.5
            dx = cx + int(math.cos(ang) * r * 0.62)
            dy = hcy + int(math.sin(ang) * r * 0.62)
            d.ellipse([dx - 8, dy - 8, dx + 8, dy + 8], fill=(*acc, 240))
    else:
        # Lava Titan / Bridge Troll fierce glowing eyes & roar mouth
        for side in (-1, 1):
            ex = cx + side * int(hs * 0.24)
            ey = hcy - int(hs * 0.12)
            r = int(hs * 0.14)
            d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=(*acc, 255))
        d.rounded_rectangle([cx - int(hs * 0.32), hcy + int(hs * 0.10), cx + int(hs * 0.32), hcy + int(hs * 0.36)], radius=10, fill=(*acc, 230))


def draw_captions(d, t, caps, duration):
    active = None
    for c in caps:
        if c[0] <= t:
            active = c
        else:
            break
    if not active or t > duration - 0.35:
        return
    age = t - active[0]
    if age > 2.6:
        return
    pop = lerp(0.76, 1.06, smooth(age / 0.12)) if age < 0.12 else (lerp(1.06, 1.0, (age - 0.12) / 0.10) if age < 0.22 else 1.0)
    words = active[1].split()
    base_sz = int(52 * pop)
    # Auto-fit width inside 640px
    while base_sz > 26:
        fnt = font(base_sz)
        total_w = sum(d.textlength(w, font=fnt) for w in words) + 14 * (len(words) - 1)
        if total_w <= W - 76:
            break
        base_sz -= 3
    fnt = font(base_sz)
    total_w = sum(d.textlength(w, font=fnt) for w in words) + 14 * (len(words) - 1)
    x = (W - total_w) / 2.0
    y = int(H * 0.74)
    for w in words:
        is_key = bool(re.match(r"^[A-Z0-9][A-Z0-9'\-%/]+$", w))
        fill = (255, 225, 77, 255) if is_key else (255, 255, 255, 255)
        d.text((x, y), w, font=fnt, fill=fill, anchor="lm", stroke_width=max(6, base_sz // 6), stroke_fill=(10, 10, 16, 255))
        x += d.textlength(w, font=fnt) + 14


def render_single_video(story, part_cfg, out_mp4: Path, save_contact_sheet: Path = None):
    """Synthesize VO + dynamic soundtrack + render 720x1280 24fps H.264 MP4."""
    t0 = time.time()
    vo, timing, caps, duration = synthesize_vo(part_cfg["lines"], story["voice"], story["names"])
    mixed = mix_audio(vo, duration, part_cfg, timing, seed=story["story_number"] * 10 + part_cfg["part"])

    tmp_wav = out_mp4.with_suffix(".wav")
    write_wav_pcm16(tmp_wav, mixed, SR)

    ff = subprocess.Popen([
        "ffmpeg", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(tmp_wav),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ], stdin=subprocess.PIPE)

    total_frames = int(math.ceil(duration * FPS))
    cast_map = story["cast"]
    hero = part_cfg["hero"]
    foil = part_cfg["foil"]
    extra = part_cfg["extra"]
    vals = part_cfg["device_vals"]
    m_start = part_cfg["monster_from"] * duration
    is_finale = part_cfg.get("is_finale", False)
    part_badge = f"PART {part_cfg['part']}/8" + (" • FINALE" if is_finale else "")

    sample_indices = set()
    sample_imgs = []
    if save_contact_sheet is not None:
        sample_indices = {int(total_frames * f) for f in [0.08, 0.25, 0.44, 0.62, 0.78, 0.92]}

    for fi in range(total_frames):
        t = fi / FPS
        u_all = clamp01(t / duration)

        # Find current narration line (0..9)
        li = 0
        for idx, ln in enumerate(timing):
            if t >= ln["start"]:
                li = idx
        l_start = timing[li]["start"]
        l_end = timing[li + 1]["start"] if li + 1 < len(timing) else duration
        lt = t - l_start
        lu = smooth(lt / max(0.25, l_end - l_start))

        # Emotional atmosphere curves
        horror = 0.0
        gold = 0.0
        if is_finale:
            t_gold = duration * 0.25
            if t < t_gold:
                horror = 0.95
            else:
                g_u = smooth((t - t_gold) / 1.4)
                horror = 0.95 * (1.0 - g_u)
                gold = g_u * (1.0 - 0.5 * smooth((t - duration * 0.72) / 3.0))
        else:
            if t >= m_start:
                horror = smooth((t - m_start) / 0.85)
            elif u_all > 0.45:
                horror = 0.35 * smooth((u_all - 0.45) / 0.25)

        # Camera pan & dramatic shake
        cam_x = math.sin(u_all * math.pi * 2.0 + li * 0.7) * 2.6 + li * 0.8
        shake_amp = 0.0
        if not is_finale and (abs(t - m_start) < 0.7 or li == len(timing) - 1):
            shake_amp = 10.0
        if is_finale and abs(t - duration * 0.25) < 0.9:
            shake_amp = 14.0
        sx = math.sin(t * 53.0) * shake_amp
        sy = math.cos(t * 47.0) * shake_amp * 0.7

        img, d = draw_background(story["theme"], t, horror, gold, cam_x, sx, sy)
        ground_y = int(1030 + sy)

        # Device counter value progression across 4 quarters
        q_idx = min(3, int(u_all * 4))
        hero_val = vals[q_idx]
        if is_finale and t >= duration * 0.25:
            hero_style = "gold"
        elif horror > 0.65:
            hero_style = "red"
        elif q_idx >= 2:
            hero_style = "warn"
        else:
            hero_style = "normal"

        # Monster presence & lunge
        monster_visible = False
        monster_lunge = 0.0
        if is_finale:
            if t < duration * 0.38:
                monster_visible = True
                monster_lunge = max(0.0, 1.0 - (t / (duration * 0.25))) * 0.4
        elif t >= m_start:
            monster_visible = True
            monster_lunge = smooth((t - m_start) / max(1.0, duration - m_start))

        # Shot choreography based on line index (varied framing: wide -> comic duo -> close-up -> monster reveal -> climax)
        if monster_visible and li in (6, 7, 8, 9) and not is_finale:
            # Dramatic monster reveal / lunge composition!
            m_cx = int(lerp(540, 410, lu) + sx)
            draw_monster(d, m_cx, ground_y - 30, 1.08 + 0.16 * monster_lunge, story["monster"], t, monster_lunge)
            draw_roblox_char(d, int(195 + sx), ground_y + 15, 1.05, cast_map[hero], "scared", "scared", t, hero_val, hero_style, pop_u=(lt if lt < 0.4 else 0.0))
            if li != 9:
                draw_roblox_char(d, int(555 + sx), ground_y + 20, 0.90, cast_map[foil], "scared", "shocked", t, vals[0], "normal")
        elif is_finale and t >= duration * 0.22 and t < duration * 0.55:
            # Radiant golden climax & monster shattering!
            dt_g = t - duration * 0.25
            if dt_g >= 0:
                r = int(60 + dt_g * 360)
                al = int(clamp01(1.0 - dt_g / 1.8) * 210)
                if al > 4:
                    d.ellipse([360 - r, 620 - r, 360 + r, 620 + r], outline=(255, 232, 110, al), width=14)
                # Golden burst particles
                for p in range(36):
                    ang = p * 0.175 + dt_g * 0.8
                    dist = dt_g * (160 + (p % 7) * 55)
                    px = int(360 + math.cos(ang) * dist)
                    py = int(640 + math.sin(ang) * dist - 40 * dt_g)
                    pal = int(clamp01(1.0 - dt_g / 2.2) * 240)
                    if pal > 4:
                        d.rectangle([px - 7, py - 7, px + 7, py + 7], fill=(255, 224, 96, pal))
            if monster_visible:
                draw_monster(d, int(500 + dt_g * 120), ground_y - 25, max(0.3, 1.1 - max(0, dt_g) * 0.7), story["monster"], t, 0.0)
            draw_roblox_char(d, int(330 + sx), ground_y + 10, 1.25, cast_map[hero], "hero", "laugh", t, hero_val, "gold", pop_u=(dt_g if 0 <= dt_g < 0.5 else 0.0))
        elif li % 3 == 1:
            # Tight expressive hero close-up!
            h_pose = "laugh" if (is_finale or li <= 2) else ("scared" if horror > 0.35 else "walk")
            h_expr = "laugh" if is_finale else ("goofy" if li == 1 and part_cfg["part"] % 2 == 0 else ("scared" if horror > 0.35 else "smile"))
            draw_roblox_char(d, int(lerp(335, 385, lu) + sx), ground_y + 95, 1.55, cast_map[hero], h_pose, h_expr, t, hero_val, hero_style, pop_u=(lt if lt < 0.45 else 0.0))
        else:
            # Dynamic multi-character comedic/action staging!
            h_x = int(lerp(200, 270, lu) + sx)
            f_x = int(lerp(520, 455, lu) + sx)
            e_x = int(365 + math.sin(t * 2.0) * 35 + sx)
            h_pose = "hero" if is_finale else ("walk" if li % 2 == 0 else "laugh")
            h_expr = "smile" if is_finale else ("determined" if li >= 5 else "laugh")
            f_expr = "goofy" if li in (2, 3) else ("shocked" if horror > 0.35 else "laugh")
            draw_roblox_char(d, e_x, ground_y - 35, 0.88, cast_map[extra], "walk", "smile", t, vals[0], "normal")
            draw_roblox_char(d, h_x, ground_y + 12, 1.12, cast_map[hero], h_pose, h_expr, t, hero_val, hero_style, pop_u=(lt if lt < 0.4 else 0.0))
            draw_roblox_char(d, f_x, ground_y + 18, 1.08, cast_map[foil], "laugh" if horror < 0.4 else "scared", f_expr, t, vals[1], "warn" if horror > 0.4 else "normal")

        # Flash overlay on horror slam or golden burst (fast Image.blend on rare flash frames)
        if not is_finale and 0.0 <= (t - m_start) < 0.25:
            fl = (1.0 - (t - m_start) / 0.25) * 0.55
            img = Image.blend(img, Image.new("RGB", (W, H), (255, 30, 56)), fl)
            d = ImageDraw.Draw(img)
        if is_finale and 0.0 <= (t - duration * 0.25) < 0.35:
            fl = (1.0 - (t - duration * 0.25) / 0.35) * 0.65
            img = Image.blend(img, Image.new("RGB", (W, H), (255, 240, 150)), fl)
            d = ImageDraw.Draw(img)

        # Top series & part badge
        d.rounded_rectangle([28, 34, 28 + int(d.textlength(part_badge, font=font(24))) + 34, 80], radius=14, fill=(18, 16, 30), outline=(255, 225, 77), width=2)
        d.text((45, 57), part_badge, font=font(24), fill=(255, 225, 77), anchor="lm")
        d.text((W - 30, 57), story["story_title"].upper(), font=font(21), fill=(230, 236, 250), anchor="rm", stroke_width=3, stroke_fill=(10, 10, 18))

        # Burned-in viral Shorts captions
        draw_captions(d, t, caps, duration)

        # Cliffhanger / Finale closing banner on last 1.2s
        if t > duration - 1.25:
            end_txt = "FOLLOW FOR NEXT STORY!" if is_finale else f"PART {part_cfg['part'] + 1} TOMORROW!"
            d.rounded_rectangle([120, H - 155, W - 120, H - 92], radius=18, fill=(220, 36, 62, 235) if not is_finale else (240, 184, 36, 240))
            d.text((W // 2, H - 123), end_txt, font=font(30), fill=(255, 255, 255, 255) if not is_finale else (24, 16, 8, 255), anchor="mm")

        if fi in sample_indices:
            sample_imgs.append(img.copy())

        ff.stdin.write(img.tobytes())

    ff.stdin.close()
    ff.wait()
    if tmp_wav.exists():
        tmp_wav.unlink()
    if ff.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {out_mp4}")

    if save_contact_sheet is not None and sample_imgs:
        sheet = Image.new("RGB", (360 * 3, 640 * 2))
        for idx, im in enumerate(sample_imgs[:6]):
            r, c = divmod(idx, 3)
            sheet.paste(im.resize((360, 640), Image.Resampling.LANCZOS), (c * 360, r * 640))
        sheet.save(str(save_contact_sheet))

    return duration, time.time() - t0


def worker_job(task):
    story_idx, part_idx, force = task
    story = ALL_STORIES[story_idx]
    part_cfg = story["parts"][part_idx]
    fname = f"story_{story['story_number']:03d}_part_{part_cfg['part']:02d}.mp4"
    out_mp4 = OUT_DIR / fname
    if not force and out_mp4.exists() and out_mp4.stat().st_size > 200_000:
        return fname, 0.0, 0.0, True
    dur, elapsed = render_single_video(story, part_cfg, out_mp4)
    return fname, dur, elapsed, False


def write_batch_bible_and_metadata():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    bible_lines = ["# Batch #001 Story Bible — 7 Comedy-Horror Roblox Stories (56 Connected Shorts)\n"]
    videos = []
    for st in ALL_STORIES:
        snum = st["story_number"]
        bible_lines.append(f"\n## Story {snum:03d}: {st['story_title']}\n")
        bible_lines.append(f"- **Theme:** `{st['theme']}` | **Monster:** {st['monster']['name']} | **Device:** `{st['device_label']}` | **Voice:** `{st['voice']}`\n")
        for p in st["parts"]:
            fname = f"story_{snum:03d}_part_{p['part']:02d}.mp4"
            bible_lines.append(f"\n### Part {p['part']}/8 — {p['title']}\n")
            for idx, ln in enumerate(p["lines"], 1):
                bible_lines.append(f"{idx}. {ln}\n")
            videos.append({
                "story_number": snum,
                "part": p["part"],
                "file": fname,
                "title": p["title"],
                "description": p["description"],
                "tags": p["tags"],
            })

    (OUT_DIR / "batch_bible.md").write_text("".join(bible_lines), encoding="utf-8")
    meta = {
        "batch_title": "Weekly Batch #001 (Stories 001-007: Comedy-Horror Roblox Shorts)",
        "videos": videos,
    }
    (OUT_DIR / "batch_metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote batch_bible.md and batch_metadata.json ({len(videos)} videos).", flush=True)


def verify_all_56():
    bad = []
    durs = []
    for st in ALL_STORIES:
        for p in st["parts"]:
            fname = f"story_{st['story_number']:03d}_part_{p['part']:02d}.mp4"
            fp = OUT_DIR / fname
            if not fp.exists():
                bad.append((fname, "MISSING"))
                continue
            out = subprocess.check_output([
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-show_entries", "stream=codec_type,width,height",
                "-of", "json", str(fp)
            ], text=True)
            info = json.loads(out)
            dur = float(info["format"]["duration"])
            streams = {s["codec_type"]: s for s in info["streams"]}
            if "video" not in streams or "audio" not in streams:
                bad.append((fname, "MISSING_STREAM"))
            elif streams["video"]["width"] != W or streams["video"]["height"] != H:
                bad.append((fname, f"BAD_DIM {streams['video']}"))
            elif not (44.5 <= dur <= 58.5):
                bad.append((fname, f"BAD_DUR {dur:.2f}s"))
            else:
                durs.append(dur)
    if bad:
        print("VALIDATION FAILED:", bad)
        raise SystemExit(1)
    print(f"FFPROBE_VERIFIED_56_OK count={len(durs)} min={min(durs):.2f}s max={max(durs):.2f}s avg={sum(durs)/len(durs):.2f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample-only", action="store_true", help="Render Story 001 Part 1 + 6-frame contact sheet for QA")
    ap.add_argument("--all", action="store_true", help="Render videos in parallel across 2 workers")
    ap.add_argument("--start", type=int, default=0, help="Start task index (0..55)")
    ap.add_argument("--end", type=int, default=56, help="End task index exclusive (1..56)")
    ap.add_argument("--verify-only", action="store_true", help="Run ffprobe validation across all 56 MP4s")
    ap.add_argument("--force", action="store_true", help="Re-render existing MP4 files")
    args = ap.parse_args()

    write_batch_bible_and_metadata()

    if args.verify_only:
        verify_all_56()
        return

    if args.sample_only:
        st = ALL_STORIES[0]
        p = st["parts"][0]
        out_mp4 = OUT_DIR / "story_001_part_01.mp4"
        sheet = OUT_DIR / "sample_qa_sheet.png"
        dur, elapsed = render_single_video(st, p, out_mp4, save_contact_sheet=sheet)
        print(f"SAMPLE_OK {out_mp4.name} dur={dur:.2f}s render_time={elapsed:.1f}s sheet={sheet}", flush=True)
        return

    if args.all:
        all_tasks = [(si, pi, args.force) for si in range(len(ALL_STORIES)) for pi in range(8)]
        tasks = all_tasks[args.start:args.end]
        t_start = time.time()
        ctx = multiprocessing.get_context("spawn")
        done = args.start
        with concurrent.futures.ProcessPoolExecutor(max_workers=2, mp_context=ctx) as ex:
            for fname, dur, el, skipped in ex.map(worker_job, tasks):
                done += 1
                if skipped:
                    print(f"[{done:2d}/56] SKIP {fname} (already rendered)", flush=True)
                else:
                    print(f"[{done:2d}/56] DONE {fname} dur={dur:.2f}s ({el:.1f}s)", flush=True)
        print(f"CHUNK_DONE [{args.start}:{args.end}] in {(time.time() - t_start)/60:.1f} min!", flush=True)
        if args.start == 0 and args.end >= 56:
            verify_all_56()


if __name__ == "__main__":
    main()
