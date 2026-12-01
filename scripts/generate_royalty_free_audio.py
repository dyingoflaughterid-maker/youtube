#!/usr/bin/env python3
"""Generate 100% CC0 / Public Domain royalty-free audio packs for Comedy-Horror Roblox Shorts.

Creates verified, copyright-safe tracks in:
  - assets/audio/royalty_free/horror/  (tense low horror drones for buildup)
  - assets/audio/royalty_free/comedy/  (upbeat/goofy tracks for instant mood-flip on twist)
  - assets/audio/royalty_free/sfx/     (record-scratch & comedic twist impact SFX)

And registers every generated file in `assets/audio/royalty_free/LICENSE_MANIFEST.json`.
"""
import json
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RF_DIR = ROOT / "assets" / "audio" / "royalty_free"
MANIFEST_PATH = RF_DIR / "LICENSE_MANIFEST.json"
SR = 48000


def _save_mp3(sig: np.ndarray, out_mp3: Path):
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    peak = float(np.max(np.abs(sig)))
    if peak > 0.94:
        sig = sig / peak * 0.94
    pcm = np.clip(sig * 32767.0, -32768, 32767).astype(np.int16)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        wav_path = Path(tf.name)
    try:
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes(pcm.tobytes())
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y",
            "-i", str(wav_path),
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", str(SR), "-ac", "1",
            str(out_mp3),
        ], check=True)
    finally:
        wav_path.unlink(missing_ok=True)


def synth_horror_tense_drone(dur: float = 32.0) -> np.ndarray:
    """Deep eerie sub-drone with subtle minor-second dissonance and slow dread heartbeat."""
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    rng = np.random.default_rng(101)

    # Sub-bass + ominous minor-second shimmer
    sub = 0.45 * np.sin(2 * np.pi * 55.0 * t)
    fifth = 0.24 * np.sin(2 * np.pi * 82.41 * t + 0.35 * np.sin(2 * np.pi * 0.14 * t))
    dissonance = 0.14 * np.sin(2 * np.pi * 116.54 * t + 0.5 * np.sin(2 * np.pi * 0.22 * t))
    bow = 0.08 * np.sin(2 * np.pi * 233.08 * t + 1.2 * np.sin(2 * np.pi * 0.09 * t)) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.125 * t))

    # Muffled dark heartbeat every 1.15s
    hb = np.zeros(n, dtype=np.float64)
    beat_t = 0.25
    while beat_t < dur - 0.5:
        for dt_off, amp in ((0.0, 0.38), (0.22, 0.24)):
            i0 = int((beat_t + dt_off) * SR)
            ln = min(n - i0, int(0.18 * SR))
            if ln > 0:
                tt = np.linspace(0, ln / SR, ln, endpoint=False)
                f = 72 * np.exp(-tt * 14) + 36
                hb[i0:i0 + ln] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 18) * amp
        beat_t += 1.15

    # Filtered eerie air texture
    air = rng.standard_normal(n) * 0.018
    kernel = np.ones(18) / 18.0
    air = np.convolve(air, kernel, mode="same")

    sig = (sub + fifth + dissonance + bow) * (0.72 + 0.28 * np.sin(2 * np.pi * 0.125 * t)) + hb + air
    # Smooth loop crossfade edges
    fade = int(0.15 * SR)
    sig[:fade] *= np.linspace(0.0, 1.0, fade)
    sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    return sig


def synth_horror_musicbox_drone(dur: float = 32.0) -> np.ndarray:
    """Creepy low drone layered with sparse detuned haunted music-box notes."""
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)

    drone = (
        0.38 * np.sin(2 * np.pi * 49.0 * t)
        + 0.22 * np.sin(2 * np.pi * 73.42 * t + 0.3 * np.sin(0.4 * t))
        + 0.12 * np.sin(2 * np.pi * 103.83 * t)
    ) * (0.68 + 0.32 * np.sin(2 * np.pi * 0.15 * t))

    notes = [587.33, 698.46, 880.0, 698.46, 659.25, 830.61, 783.99, 622.25]
    sig = drone.copy()
    step = 0.3
    idx = 0
    while step < dur - 0.9:
        i0 = int(step * SR)
        ln = min(n - i0, int(0.85 * SR))
        if ln > 0:
            tt = np.linspace(0, ln / SR, ln, endpoint=False)
            f = notes[idx % len(notes)]
            bell = (0.62 * np.sin(2 * np.pi * f * tt) + 0.24 * np.sin(2 * np.pi * f * 2.006 * tt)) * np.exp(-tt * 4.8)
            sig[i0:i0 + ln] += bell * 0.26
        step += 0.68
        idx += 1

    d1 = int(0.11 * SR)
    sig[d1:] += sig[:-d1] * 0.26
    fade = int(0.15 * SR)
    sig[:fade] *= np.linspace(0.0, 1.0, fade)
    sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    return sig


def synth_comedy_pizzicato(dur: float = 20.0) -> np.ndarray:
    """Upbeat, goofy staccato pizzicato bass + bouncy marimba comedy groove."""
    n = int(dur * SR)
    sig = np.zeros(n, dtype=np.float64)
    bpm = 136.0
    step_s = 60.0 / bpm / 2.0  # eighth-note steps

    bass_seq = [130.81, 0, 196.0, 0, 146.83, 0, 196.0, 164.81, 130.81, 0, 174.61, 0, 196.0, 0, 146.83, 196.0]
    mel_seq = [523.25, 659.25, 783.99, 0, 880.0, 783.99, 659.25, 587.33, 523.25, 0, 698.46, 659.25, 587.33, 783.99, 659.25, 0]

    step_idx = 0
    t_cur = 0.0
    while t_cur < dur - 0.1:
        i0 = int(t_cur * SR)
        bf = bass_seq[step_idx % len(bass_seq)]
        if bf > 0:
            ln = min(n - i0, int(0.19 * SR))
            tt = np.linspace(0, ln / SR, ln, endpoint=False)
            pluck = (0.7 * np.sin(2 * np.pi * bf * tt) + 0.3 * np.sin(2 * np.pi * bf * 2 * tt)) * np.exp(-tt * 15.0)
            sig[i0:i0 + ln] += pluck * 0.48

        mf = mel_seq[step_idx % len(mel_seq)]
        if mf > 0:
            ln = min(n - i0, int(0.16 * SR))
            tt = np.linspace(0, ln / SR, ln, endpoint=False)
            marimba = (0.75 * np.sin(2 * np.pi * mf * tt) + 0.22 * np.sin(2 * np.pi * mf * 4 * tt) * np.exp(-tt * 30)) * np.exp(-tt * 18.0)
            sig[i0:i0 + ln] += marimba * 0.34

        # Cheeky woodblock click on off-beats
        if step_idx % 2 == 1:
            ln = min(n - i0, int(0.05 * SR))
            tt = np.linspace(0, ln / SR, ln, endpoint=False)
            wb = np.sin(2 * np.pi * 1180 * tt) * np.exp(-tt * 65.0)
            sig[i0:i0 + ln] += wb * 0.18

        t_cur += step_s
        step_idx += 1

    fade = int(0.08 * SR)
    sig[:fade] *= np.linspace(0.0, 1.0, fade)
    sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    return sig


def synth_comedy_cartoon_chase(dur: float = 20.0) -> np.ndarray:
    """Fast goofy tuba oompah + quirky chromatic xylophone comedy twist track."""
    n = int(dur * SR)
    sig = np.zeros(n, dtype=np.float64)
    bpm = 148.0
    step_s = 60.0 / bpm / 2.0

    tuba_seq = [110.0, 0, 164.81, 0, 123.47, 0, 164.81, 0, 130.81, 0, 196.0, 0, 146.83, 164.81, 130.81, 0]
    xylo_seq = [659.25, 698.46, 739.99, 783.99, 880.0, 0, 783.99, 659.25, 587.33, 622.25, 659.25, 783.99, 1046.5, 0, 880.0, 783.99]

    step_idx = 0
    t_cur = 0.0
    while t_cur < dur - 0.1:
        i0 = int(t_cur * SR)
        tf = tuba_seq[step_idx % len(tuba_seq)]
        if tf > 0:
            ln = min(n - i0, int(0.18 * SR))
            tt = np.linspace(0, ln / SR, ln, endpoint=False)
            tuba = (np.sin(2 * np.pi * tf * tt) + 0.45 * np.sin(2 * np.pi * tf * 2 * tt) + 0.2 * np.sin(2 * np.pi * tf * 3 * tt)) * np.exp(-tt * 11.0)
            sig[i0:i0 + ln] += tuba * 0.36

        xf = xylo_seq[step_idx % len(xylo_seq)]
        if xf > 0:
            ln = min(n - i0, int(0.13 * SR))
            tt = np.linspace(0, ln / SR, ln, endpoint=False)
            xylo = (np.sin(2 * np.pi * xf * tt) + 0.25 * np.sin(2 * np.pi * xf * 3 * tt) * np.exp(-tt * 35)) * np.exp(-tt * 20.0)
            sig[i0:i0 + ln] += xylo * 0.32

        t_cur += step_s
        step_idx += 1

    fade = int(0.08 * SR)
    sig[:fade] *= np.linspace(0.0, 1.0, fade)
    sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    return sig


def synth_sfx_record_scratch(dur: float = 0.55) -> np.ndarray:
    """Classic vinyl DJ record-scratch halt SFX for comedy freeze-frame twists."""
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    rng = np.random.default_rng(42)

    # Rapid forward-back-stop vinyl pitch trajectory
    u = t / dur
    freq = (
        980 * np.exp(-((u - 0.16) / 0.12) ** 2)
        + 1520 * np.exp(-((u - 0.42) / 0.11) ** 2)
        + 420 * np.exp(-((u - 0.70) / 0.18) ** 2)
        + 110
    )
    phase = 2 * np.pi * np.cumsum(freq) / SR
    # Harmonic saw/vinyl scrape tone + needle crackle
    scrape = 0.55 * np.sin(phase) + 0.28 * np.sin(2.03 * phase) + 0.16 * np.sin(3.07 * phase)
    grit = rng.standard_normal(n) * (0.22 * np.exp(-((u - 0.35) / 0.30) ** 2) + 0.05)
    env = np.sin(np.pi * np.clip(u, 0, 1)) ** 0.45 * np.exp(-np.maximum(0, u - 0.65) * 6.5)
    return (scrape + grit) * env


def synth_sfx_comedic_boom(dur: float = 0.90) -> np.ndarray:
    """Punchy dramatic bass boom + crisp slapstick pop for twist freeze-frames."""
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)
    rng = np.random.default_rng(77)

    f_drop = 145 * np.exp(-t * 6.5) + 38
    sub = np.sin(2 * np.pi * np.cumsum(f_drop) / SR) * np.exp(-t * 3.4) * 0.85
    pop = np.sin(2 * np.pi * np.cumsum(420 + 520 * np.exp(-t * 32)) / SR) * np.exp(-t * 18.0) * 0.35
    click = rng.standard_normal(n) * np.exp(-t * 45.0) * 0.30
    return sub + pop + click


def synth_sfx_cartoon_boing(dur: float = 0.65) -> np.ndarray:
    """Goofy cartoon spring boing + hollow comic bonk SFX."""
    n = int(dur * SR)
    t = np.linspace(0, dur, n, endpoint=False)

    # Hollow bonk at t=0
    bonk_f = 540 * np.exp(-t * 28) + 210
    bonk = np.sin(2 * np.pi * np.cumsum(bonk_f) / SR) * np.exp(-t * 22.0) * 0.45

    # Wobbly spring boing
    spring_f = (220 + 340 * (1 - np.exp(-t * 7.0))) * (1 + 0.18 * np.sin(2 * np.pi * 16.0 * t))
    boing = (np.sin(2 * np.pi * np.cumsum(spring_f) / SR) + 0.35 * np.sin(4 * np.pi * np.cumsum(spring_f) / SR)) * np.exp(-t * 3.8) * 0.65
    return bonk + boing


def main():
    catalog = [
        ("horror/tense_sub_drone.mp3", synth_horror_tense_drone, "Tense low horror sub-drone with heartbeat pulse for buildup"),
        ("horror/creepy_musicbox_drone.mp3", synth_horror_musicbox_drone, "Creepy dark drone with detuned haunted music-box notes"),
        ("comedy/goofy_pizzicato_bounce.mp3", synth_comedy_pizzicato, "Upbeat goofy staccato pizzicato + marimba comedy twist track"),
        ("comedy/chaotic_cartoon_chase.mp3", synth_comedy_cartoon_chase, "Fast playful tuba oompah + quirky xylophone comedy track"),
        ("sfx/record_scratch.mp3", synth_sfx_record_scratch, "Classic vinyl DJ record-scratch halt SFX for twist freeze-frame"),
        ("sfx/vine_boom_impact.mp3", synth_sfx_comedic_boom, "Dramatic comedic bass drop + pop impact SFX"),
        ("sfx/cartoon_boing_bonk.mp3", synth_sfx_cartoon_boing, "Goofy cartoon spring boing + hollow bonk SFX"),
    ]

    manifest = {
        "policy": "Only CC0 1.0 Universal / Public Domain audio files stored in assets/audio/royalty_free/ or locally synthesized procedural:// tracks are permitted.",
        "verified_files": {},
    }
    if MANIFEST_PATH.exists():
        existing = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        manifest["verified_files"].update(existing.get("verified_files", {}))

    for rel_path, fn, desc in catalog:
        out_path = RF_DIR / rel_path
        sig = fn()
        _save_mp3(sig, out_path)
        manifest["verified_files"][rel_path] = {
            "license": "CC0-1.0",
            "source": "scripts/generate_royalty_free_audio.py (original local synthesis)",
            "copyright_safe": True,
            "description": desc,
        }
        print(f"GENERATED {rel_path} ({out_path.stat().st_size // 1024} KB)")

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"UPDATED {MANIFEST_PATH} ({len(manifest['verified_files'])} verified CC0 files)")


if __name__ == "__main__":
    main()
