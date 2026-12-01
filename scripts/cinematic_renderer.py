#!/usr/bin/env python3
"""Studio-grade Cinematic Comedy-Horror Roblox YouTube Shorts Engine.

Implements every rule in `.agents/skills/roblox-comedy-horror-shorts/SKILL.md`:
  1. Punchy <120-word scripts with acting cues & 5-6 fast scene cuts per 45-58s Short.
  2. Movie-grade 9:16 3D Roblox prompts with locked character seeds + OpenAI image API
     (auto-enabled when OPENAI_API_KEY is set) and a 2x-supersampled volumetric-lit local
     3-layer scene plate renderer fallback when offline.
  3. Expressive TTS priority chain: ElevenLabs -> OpenAI tts-1-hd -> Kokoro-82M neural TTS.
  4. Whisper (`faster-whisper`) word-level alignment -> frame-accurate centered word-by-word
     multi-colored (bold white + active yellow #FFE14D) ASS karaoke captions.
  5. Silky-smooth 2x-supersampled FFmpeg Ken Burns `zoompan` + handheld horror sway,
     smooth `xfade` cross-fades & RGB-glitch scare transitions, 1080x1920 @ 30fps,
     8-12 Mbps H.264 / 192k AAC, clean audio mix (-6dB voice, -18dB ambient, -9dB SFX).
  6. Strict local validation (`ffprobe`, duration >= 40s, `silencedetect`, `blackdetect`,
     `freezedetect`, bitrate check) with automatic retry (up to 3x per part).

Usage:
  ~/.roblox-shorts-venv/bin/python3 scripts/cinematic_renderer.py --smoke-test
  ~/.roblox-shorts-venv/bin/python3 scripts/cinematic_renderer.py --batch-spec output/batch_002/batch_specs.json --out-dir output/batch_002
"""
import argparse
import base64
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

STYLE_ANCHOR = (
    "Cinematic 3D render, highly detailed blocky Roblox character, expressive animated faces, "
    "rich voxel textures, hand-held camera perspective, film-grain horror aesthetic, "
    "dramatic volumetric lighting, vibrant supernatural glows, 1080x1920, 9:16 vertical, "
    "hyper-detailed environment."
)

TARGET_W, TARGET_H = 1080, 1920
TARGET_FPS = 30
AUDIO_SR = 48000
ROYALTY_FREE_DIR = (ROOT / "assets" / "audio" / "royalty_free").resolve()
LICENSE_MANIFEST_PATH = ROYALTY_FREE_DIR / "LICENSE_MANIFEST.json"
USED_HOOKS_PATH = ROOT / "used_hooks.json"


def load_dotenv_into_env():
    """Load OpenMontage/.env or repo .env without overriding existing process env vars."""
    for env_path in (ROOT / ".env", ROOT / "OpenMontage" / ".env", Path("/home/antigravity/OpenMontage/.env")):
        if not env_path.exists():
            continue
        for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and v and k not in os.environ:
                os.environ[k] = v


# ---------- 0. YouTube Monetization Guardrails (Copyright-Safe Audio + Anti-Repetition) ----------
def validate_audio_sources(sources: list[str]) -> tuple[bool, list[str]]:
    """Verify every audio track comes ONLY from assets/audio/royalty_free/ (CC0 manifest) or procedural://."""
    errors = []
    if not sources or not isinstance(sources, list):
        return False, ["No audio_sources declared; every render must declare verified audio provenance."]

    manifest_files = {}
    if LICENSE_MANIFEST_PATH.exists():
        try:
            manifest_files = json.loads(LICENSE_MANIFEST_PATH.read_text(encoding="utf-8")).get("verified_files", {})
        except Exception as e:
            errors.append(f"Failed to parse LICENSE_MANIFEST.json: {e}")

    for src in sources:
        s = str(src).strip()
        if not s:
            errors.append("Empty audio source entry detected.")
            continue
        if s.startswith("procedural://"):
            continue
        if re.match(r"^[a-zA-Z]+://", s):
            errors.append(f"Unverified external audio URL forbidden by copyright guardrail: {s}")
            continue
        resolved = (ROOT / s).resolve() if not Path(s).is_absolute() else Path(s).resolve()
        try:
            rel = resolved.relative_to(ROYALTY_FREE_DIR)
        except ValueError:
            errors.append(f"Audio file outside assets/audio/royalty_free/ forbidden: {s}")
            continue
        if not resolved.exists():
            errors.append(f"Declared royalty-free audio file does not exist: {s}")
            continue
        if str(rel) not in manifest_files:
            errors.append(f"Audio file '{rel}' is missing CC0/public-domain verification in assets/audio/royalty_free/LICENSE_MANIFEST.json")
    return len(errors) == 0, errors


def validate_hook_uniqueness(part_spec: dict, check_registry: bool = True) -> tuple[bool, list[str]]:
    """Enforce unique opening hooks and forbid repeated clichés tracked in used_hooks.json."""
    errors = []
    lines = part_spec.get("lines", [])
    if not lines:
        return False, ["Missing lines in part_spec"]
    first_raw = ACTING_CUE_RE.sub("", lines[0]).strip()
    low = first_raw.lower()
    pref = " ".join(re.sub(r"[^a-z0-9\s]", "", low).split()[:5])
    hook_style = part_spec.get("hook_style", "")

    if check_registry and USED_HOOKS_PATH.exists():
        reg = json.loads(USED_HOOKS_PATH.read_text(encoding="utf-8"))
        allowed = set(reg.get("allowed_hook_styles", []))
        if hook_style and allowed and hook_style not in allowed:
            errors.append(f"hook_style '{hook_style}' not in allowed_hook_styles")
        for cl in reg.get("forbidden_cliche_openings", []):
            if low.startswith(cl.lower().strip()):
                errors.append(f"Opening line uses forbidden repeated cliché '{cl}': {first_raw}")
        for entry in reg.get("entries", []):
            epref = " ".join(re.sub(r"[^a-z0-9\s]", "", ACTING_CUE_RE.sub("", entry.get("opening_line", "")).lower()).split()[:5])
            if epref and epref == pref:
                errors.append(f"Opening hook prefix '{pref}' already used in used_hooks.json ({entry.get('story_title') or entry.get('file')})")
    return len(errors) == 0, errors


# ---------- 1. Script & Prompt Processing ----------
ACTING_CUE_RE = re.compile(r"\[([^\]]+)\]")


def parse_script_lines(raw_lines):
    """Strip [acting cues] for clean TTS while capturing cue tags and enforcing <120 words."""
    clean_lines = []
    cues = []
    total_words = 0
    for line in raw_lines:
        found = [m.strip().lower() for m in ACTING_CUE_RE.findall(line)]
        cues.append(found)
        spoken = ACTING_CUE_RE.sub("", line).replace("—", ", ").replace("–", ", ").replace("*", "")
        spoken = re.sub(r"\s+", " ", spoken).strip()
        total_words += len(spoken.split())
        clean_lines.append(spoken)
    if total_words > 120:
        raise ValueError(f"Script has {total_words} spoken words (strict limit <= 120 words per Short).")
    return clean_lines, cues, total_words


def build_scene_prompt(scene_spec: dict, character_seeds: dict) -> str:
    """Assemble movie-grade 9:16 vertical 3D Roblox prompt with locked character seeds."""
    chars = scene_spec.get("characters", [])
    seed_desc = "; ".join(
        f"{c}: {character_seeds[c]}" for c in chars if c in character_seeds
    )
    expr = scene_spec.get("expression_prompt", "exaggerated expressive animated face")
    action = scene_spec.get("visual_prompt", "dramatic comedy-horror Roblox moment")
    setting = scene_spec.get("setting_prompt", "foggy dusk voxel street with volumetric streetlights")
    parts = [action]
    if seed_desc:
        parts.append(f"Consistent characters: {seed_desc}.")
    parts.append(f"Facial acting: {expr}.")
    parts.append(f"Environment: {setting}.")
    parts.append(STYLE_ANCHOR)
    return " ".join(parts)


# ---------- 2. Scene Plate Generator (OpenAI Image API -> High-Res 2x Volumetric Local Renderer) ----------
def generate_openai_image(prompt: str, out_png: Path) -> bool:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return False
    for model, size in [("gpt-image-1", "1024x1536"), ("dall-e-3", "1024x1792")]:
        payload = {"model": model, "prompt": prompt, "size": size, "n": 1}
        if model == "dall-e-3":
            payload["response_format"] = "b64_json"
            payload["quality"] = "hd"
        req = urllib.request.Request(
            "https://api.openai.com/v1/images/generations",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            b64 = data["data"][0].get("b64_json")
            if b64:
                raw_bytes = base64.b64decode(b64)
                tmp = out_png.with_suffix(".raw.png")
                tmp.write_bytes(raw_bytes)
                im = Image.open(tmp).convert("RGB")
                # Center-crop to exact 9:16 and upscale cleanly to 1080x1920
                iw, ih = im.size
                target_ar = TARGET_W / TARGET_H
                if iw / ih > target_ar:
                    nw = int(ih * target_ar)
                    left = (iw - nw) // 2
                    im = im.crop((left, 0, left + nw, ih))
                else:
                    nh = int(iw / target_ar)
                    top = (ih - nh) // 2
                    im = im.crop((0, top, iw, top + nh))
                im = im.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
                im.save(str(out_png), "PNG")
                tmp.unlink(missing_ok=True)
                return True
        except Exception as e:
            print(f"  [image:{model}] fallback ({e})", flush=True)
    return False


def _lerp_rgb(c1, c2, u):
    u = max(0.0, min(1.0, u))
    return (int(c1[0] + (c2[0] - c1[0]) * u), int(c1[1] + (c2[1] - c1[1]) * u), int(c1[2] + (c2[2] - c1[2]) * u))


def _draw_volumetric_blocky_char(d, cx, ground_y, s, colors, expr, pose, tag=None, tag_col=(110, 210, 255)):
    """Draw a 2x-supersampled shaded 3D-feel Roblox character grounded with a soft contact shadow."""
    # Soft grounded contact shadow
    d.ellipse([cx - int(105 * s), ground_y - int(22 * s), cx + int(105 * s), ground_y + int(28 * s)], fill=(6, 6, 12, 165))
    d.ellipse([cx - int(72 * s), ground_y - int(14 * s), cx + int(72 * s), ground_y + int(16 * s)], fill=(4, 4, 8, 215))

    skin = tuple(colors.get("skin", (244, 206, 94)))
    skin_hi = _lerp_rgb(skin, (255, 255, 255), 0.25)
    skin_sh = _lerp_rgb(skin, (20, 14, 24), 0.28)
    shirt = tuple(colors.get("shirt", (34, 128, 92)))
    shirt_hi = _lerp_rgb(shirt, (255, 255, 255), 0.22)
    shirt_sh = _lerp_rgb(shirt, (10, 12, 22), 0.35)
    pants = tuple(colors.get("pants", (36, 40, 58)))
    pants_sh = _lerp_rgb(pants, (8, 8, 16), 0.35)
    decal = tuple(colors.get("accent", (174, 88, 255)))
    hat_c = tuple(colors.get("hat_color", (46, 32, 26)))

    leg_w, leg_h = int(58 * s), int(152 * s)
    torso_w, torso_h = int(136 * s), int(162 * s)
    arm_w, arm_h = int(48 * s), int(146 * s)
    head_s = int(120 * s)

    tilt = -18 if pose == "slip" else (14 if pose == "panic" else 0)
    hip_y = ground_y - leg_h + (int(45 * s) if pose == "slip" else 0)
    sh_y = hip_y - torso_h

    # Legs with 3D side bevel
    for side, col, xoff in ((-1, pants, -leg_w - 6), (1, pants_sh, 6)):
        lx0, lx1 = cx + xoff, cx + xoff + leg_w
        ly0 = hip_y + (int(-26 * s) if (pose == "slip" and side == -1) else 0)
        ly1 = ground_y - (int(28 * s) if (pose == "slip" and side == -1) else 0)
        d.rounded_rectangle([lx0, ly0, lx1, ly1], radius=int(12 * s), fill=(*col, 255), outline=(12, 12, 20, 255), width=max(4, int(5 * s)))
        d.rectangle([lx0 + 6, ly0 + 6, lx0 + int(14 * s), ly1 - 8], fill=(*_lerp_rgb(col, (255, 255, 255), 0.16), 255))

    # Arms posed dramatically
    arm_angles = {"panic": (2.35, -2.35), "slip": (2.6, -1.9), "laugh": (1.15, -1.55), "point": (0.35, -1.85), "hero": (2.5, -2.5)}.get(pose, (0.25, -0.25))
    for side, ang in ((-1, arm_angles[0]), (1, arm_angles[1])):
        ax0 = cx + side * (torso_w // 2 + arm_w // 2 + 4) + tilt
        ay0 = sh_y + int(22 * s)
        ax1 = ax0 + int(math.sin(ang) * arm_h)
        ay1 = ay0 + int(math.cos(ang) * arm_h)
        d.line([(ax0, ay0), (ax1, ay1)], fill=(12, 12, 20, 255), width=arm_w + 10)
        d.line([(ax0, ay0), (ax1, ay1)], fill=(*(shirt if side == -1 else shirt_sh), 255), width=arm_w)
        hr = arm_w // 2
        d.ellipse([ax1 - hr, ay1 - hr, ax1 + hr, ay1 + hr], fill=(*skin, 255), outline=(12, 12, 20, 255), width=4)

    # Torso with volumetric side highlight + hoodie decal
    tx0, tx1 = cx - torso_w // 2 + tilt, cx + torso_w // 2 + tilt
    d.rounded_rectangle([tx0, sh_y, tx1, hip_y + 8], radius=int(18 * s), fill=(*shirt, 255), outline=(12, 12, 20, 255), width=max(4, int(6 * s)))
    d.rectangle([tx0 + 8, sh_y + 10, tx0 + int(24 * s), hip_y - 6], fill=(*shirt_hi, 255))
    d.rectangle([tx1 - int(22 * s), sh_y + 10, tx1 - 8, hip_y - 6], fill=(*shirt_sh, 255))
    # Decal emblem on chest
    d.polygon([
        (cx + tilt, sh_y + int(34 * s)),
        (cx + tilt + int(28 * s), sh_y + int(76 * s)),
        (cx + tilt, sh_y + int(112 * s)),
        (cx + tilt - int(28 * s), sh_y + int(76 * s)),
    ], fill=(*decal, 235), outline=(18, 12, 28, 255))

    # Head with glossy specular rim
    hcx = cx + tilt
    hcy = sh_y - head_s // 2 - int(6 * s)
    d.rounded_rectangle([hcx - head_s // 2, hcy - head_s // 2, hcx + head_s // 2, hcy + head_s // 2], radius=int(26 * s), fill=(*skin, 255), outline=(12, 12, 20, 255), width=max(4, int(6 * s)))
    d.rounded_rectangle([hcx - head_s // 2 + 10, hcy - head_s // 2 + 10, hcx - head_s // 2 + int(26 * s), hcy + head_s // 2 - 14], radius=int(10 * s), fill=(*skin_hi, 200))
    d.rounded_rectangle([hcx + head_s // 2 - int(24 * s), hcy - head_s // 2 + 10, hcx + head_s // 2 - 10, hcy + head_s // 2 - 14], radius=int(10 * s), fill=(*skin_sh, 190))

    # Exaggerated animated Roblox face
    ink = (18, 16, 24, 255)
    ey = hcy - int(head_s * 0.08)
    for side in (-1, 1):
        ex = hcx + side * int(head_s * 0.22)
        if expr in ("terror", "panic"):
            # Wide bulging white sclera + tiny trembling pupil + sweat drop
            er = int(head_s * 0.16)
            d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(255, 255, 255, 255), outline=ink, width=5)
            pr = max(5, int(er * 0.32))
            d.ellipse([ex - pr, ey - pr, ex + pr, ey + pr], fill=ink)
            d.line([(ex - er, ey - er - 10 + side * 8), (ex + er, ey - er - 10 - side * 8)], fill=ink, width=8)
        elif expr == "goofy":
            er = int(head_s * (0.17 if side == 1 else 0.11))
            d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(255, 255, 255, 255), outline=ink, width=5)
            d.ellipse([ex - side * 6 - 7, ey - 7, ex - side * 6 + 7, ey + 7], fill=ink)
        elif expr == "laugh":
            er = int(head_s * 0.15)
            d.arc([ex - er, ey - er // 2, ex + er, ey + er], 195, 345, fill=ink, width=9)
        else:
            er = int(head_s * 0.11)
            d.ellipse([ex - er, ey - int(er * 1.3), ex + er, ey + int(er * 1.3)], fill=ink)
            d.ellipse([ex - 5, ey - er + 2, ex + 3, ey - er + 10], fill=(255, 255, 255, 255))
            d.line([(ex - er * 1.6, ey - int(head_s * 0.22) - side * 6), (ex + er * 1.6, ey - int(head_s * 0.22) + side * 6)], fill=ink, width=7)

    # Sweat drop on terror/panic
    if expr in ("terror", "panic"):
        swx, swy = hcx + head_s // 2 - int(18 * s), hcy - int(22 * s)
        d.ellipse([swx - 8, swy, swx + 8, swy + 22], fill=(120, 225, 255, 235), outline=(30, 80, 120, 255), width=2)

    # Mouth
    my = hcy + int(head_s * 0.21)
    mw = int(head_s * 0.26)
    if expr in ("terror", "panic"):
        d.ellipse([hcx - mw, my - int(mw * 0.55), hcx + mw, my + int(mw * 0.75)], fill=ink)
        d.rectangle([hcx - int(mw * 0.7), my - int(mw * 0.42), hcx + int(mw * 0.7), my - int(mw * 0.18)], fill=(255, 255, 255, 255))
        d.ellipse([hcx - int(mw * 0.45), my + int(mw * 0.25), hcx + int(mw * 0.45), my + int(mw * 0.68)], fill=(224, 68, 96, 255))
    elif expr == "goofy":
        d.chord([hcx - mw * 1.1, my - mw // 2, hcx + mw * 1.1, my + mw], 0, 180, fill=ink)
        d.ellipse([hcx + 2, my + 6, hcx + int(mw * 0.9), my + int(mw * 1.45)], fill=(255, 108, 144, 255), outline=ink, width=4)
    elif expr == "laugh":
        d.chord([hcx - mw * 1.25, my - mw // 2, hcx + mw * 1.25, my + mw * 1.05], 0, 180, fill=ink)
        d.rectangle([hcx - int(mw * 0.9), my + 2, hcx + int(mw * 0.9), my + int(head_s * 0.08)], fill=(255, 255, 255, 255))
    else:
        d.arc([hcx - mw, my - mw // 2, hcx + mw, my + mw // 2], 15, 165, fill=ink, width=8)

    # Voxel Hair / Hood
    ht = hcy - head_s // 2
    d.rounded_rectangle([hcx - head_s // 2 - 10, ht - int(22 * s), hcx + head_s // 2 + 10, ht + int(28 * s)], radius=int(18 * s), fill=(*hat_c, 255), outline=(12, 12, 20, 255), width=5)

    # Supernatural glowing floating device tag
    if tag:
        fnt = ImageFont.truetype(FONT_BOLD, max(28, int(84 * s)))
        ty = ht - int(96 * s)
        bb = d.textbbox((0, 0), tag, font=fnt)
        tw, th_t = bb[2] - bb[0], bb[3] - bb[1]
        d.ellipse([hcx - tw * 0.95, ty - th_t * 0.85, hcx + tw * 0.95, ty + th_t * 0.85], fill=(*tag_col, 95))
        d.text((hcx, ty), tag, font=fnt, fill=(255, 255, 255, 255), anchor="mm", stroke_width=max(6, int(10 * s)), stroke_fill=(*_lerp_rgb(tag_col, (10, 6, 16), 0.72), 255))


def render_local_cinematic_plate(scene_spec: dict, cast_colors: dict, out_png: Path):
    """Render a 2x-supersampled (2160x3840 -> 1080x1920 LANCZOS) 3-layer volumetric horror-comedy scene plate."""
    SW, SH = TARGET_W * 2, TARGET_H * 2
    mood = scene_spec.get("mood", "horror")  # horror | comedy | suspense | climax
    palette = {
        "horror":   ((10, 8, 22),  (32, 14, 42),  (255, 42, 78),  (24, 22, 34)),
        "comedy":   ((26, 22, 54), (66, 44, 88),  (255, 204, 88), (38, 36, 54)),
        "suspense": ((14, 20, 38), (34, 46, 72),  (92, 232, 255), (28, 34, 48)),
        "climax":   ((34, 22, 16), (118, 72, 28), (255, 224, 92), (44, 34, 30)),
    }.get(mood, ((16, 14, 32), (44, 24, 58), (255, 68, 96), (28, 26, 40)))
    sky_top, sky_bot, glow, floor_col = palette

    # Smooth sky gradient
    y = np.linspace(0, 1, SH, dtype=np.float32)
    strip = np.empty((SH, 1, 3), dtype=np.uint8)
    for c in range(3):
        strip[:, 0, c] = np.clip(sky_top[c] * (1 - y) + sky_bot[c] * y, 0, 255).astype(np.uint8)
    base = Image.fromarray(strip, "RGB").resize((SW, SH), Image.Resampling.NEAREST).convert("RGBA")

    # Layer 1: Background Architecture + Volumetric Light Shafts
    bg = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bg)
    horizon = int(SH * 0.64)

    # Volumetric diagonal light beams
    for k in range(3):
        bx = int(SW * (0.15 + k * 0.34))
        bd.polygon([(bx - 120, 0), (bx + 180, 0), (bx + 540, horizon + 350), (bx + 80, horizon + 350)], fill=(*glow, 26 if mood != "climax" else 55))

    # Detailed voxel skyline / corridor walls
    bldg_base = _lerp_rgb(sky_bot, (16, 14, 26), 0.45)
    for i in range(6):
        x0 = i * 380 - 60
        bh = 760 + ((i * 211) % 620)
        bd.rectangle([x0, horizon - bh, x0 + 340, horizon], fill=(*bldg_base, 255), outline=(10, 10, 18, 255), width=6)
        # Bevel highlight edge
        bd.rectangle([x0 + 8, horizon - bh + 8, x0 + 34, horizon], fill=(*_lerp_rgb(bldg_base, glow, 0.16), 255))
        # Glowing windows
        win_a = 42 if mood == "horror" else 225
        for wy in range(horizon - bh + 85, horizon - 110, 145):
            for wx in (x0 + 62, x0 + 196):
                bd.rectangle([wx, wy, wx + 82, wy + 96], fill=(*glow, win_a))

    # Glowing vintage streetlamps
    for lx in (340, 1820):
        bd.rectangle([lx - 14, horizon - 680, lx + 14, horizon + 20], fill=(22, 24, 34, 255))
        bd.ellipse([lx - 150, horizon - 820, lx + 150, horizon - 520], fill=(*glow, 58))
        bd.ellipse([lx - 42, horizon - 712, lx + 42, horizon - 628], fill=(255, 250, 224, 250))

    # Grounded perspective floor plane with subtle reflections
    bd.rectangle([0, horizon, SW, SH], fill=(*floor_col, 255))
    bd.rectangle([0, horizon, SW, horizon + 26], fill=(*_lerp_rgb(floor_col, glow, 0.25), 255))
    for k in range(-3, 4):
        bd.line([(SW // 2 + k * 210, horizon), (SW // 2 + k * 540, SH)], fill=(*_lerp_rgb(floor_col, (255, 255, 255), 0.10), 180), width=5)

    # Low volumetric fog
    fog = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fog)
    for i in range(6):
        fx = i * 420
        fy = horizon + (i % 3) * 110 - 60
        fd.ellipse([fx - 380, fy - 110, fx + 380, fy + 110], fill=(*_lerp_rgb(glow, (180, 195, 235), 0.6), 44))
    fog = fog.filter(ImageFilter.GaussianBlur(radius=38))

    # Layer 2: Grounded Midground Action (Monster + Characters standing on floor with contact shadows)
    mid = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    md = ImageDraw.Draw(mid)
    ground_y = int(SH * 0.77)

    if scene_spec.get("show_monster"):
        mcx = int(SW * scene_spec.get("monster_x", 0.62))
        ms = scene_spec.get("monster_scale", 1.25)
        # Towering supernatural blocky horror entity
        md.ellipse([mcx - int(220 * ms), ground_y - 40, mcx + int(220 * ms), ground_y + 45], fill=(0, 0, 0, 185))
        bw, bh = int(280 * ms), int(520 * ms)
        btop = ground_y - int(660 * ms)
        md.rounded_rectangle([mcx - bw // 2, btop, mcx + bw // 2, ground_y - 30], radius=36, fill=(10, 8, 18, 252), outline=(*glow, 220), width=10)
        # Claws
        for side in (-1, 1):
            md.line([(mcx + side * bw // 2, btop + 70), (mcx + side * int(bw * 1.15), btop + 240)], fill=(10, 8, 18, 252), width=int(56 * ms))
            for k in (-1, 0, 1):
                md.line([(mcx + side * int(bw * 1.15), btop + 240), (mcx + side * int(bw * 1.38), btop + 240 + k * 48)], fill=(*glow, 235), width=10)
        # Monster Head + glowing eyes + jagged horror grin
        hs = int(250 * ms)
        hcy = btop - hs // 2 + 12
        md.rounded_rectangle([mcx - hs // 2, hcy - hs // 2, mcx + hs // 2, hcy + hs // 2], radius=38, fill=(8, 6, 16, 255), outline=(*glow, 240), width=10)
        for side in (-1, 1):
            ex, ey = mcx + side * int(hs * 0.24), hcy - int(hs * 0.14)
            r = int(hs * 0.14)
            md.ellipse([ex - r * 1.7, ey - r * 1.7, ex + r * 1.7, ey + r * 1.7], fill=(*glow, 110))
            md.ellipse([ex - r, ey - r, ex + r, ey + r], fill=(255, 255, 255, 255))
            md.ellipse([ex - 9, ey - 9, ex + 9, ey + 9], fill=(10, 4, 14, 255))
        mw = int(hs * 0.44)
        my = hcy + int(hs * 0.16)
        md.chord([mcx - mw, my - int(hs * 0.20), mcx + mw, my + int(hs * 0.30)], 0, 180, fill=(255, 248, 250, 255), outline=(*glow, 255), width=8)
        for tx in range(mcx - mw + 24, mcx + mw - 18, 28):
            md.line([(tx, my + 4), (tx, my + int(hs * 0.26))], fill=(18, 6, 12, 255), width=6)

    chars = scene_spec.get("characters", ["Hero"])
    positions = [0.50] if len(chars) == 1 else ([0.34, 0.68] if len(chars) == 2 else [0.24, 0.52, 0.78])
    if scene_spec.get("show_monster") and len(chars) == 1:
        positions = [0.34]
    for idx, cname in enumerate(chars[:3]):
        cx = int(SW * positions[idx])
        sc = scene_spec.get("char_scale", 1.35 if len(chars) == 1 else 1.15)
        expr = scene_spec.get("expression", "terror" if mood == "horror" else "goofy")
        pose = scene_spec.get("pose", "panic" if mood == "horror" else "laugh")
        tag = scene_spec.get("tag_values", {}).get(cname)
        tcol = (255, 42, 78) if mood == "horror" else ((255, 214, 72) if mood == "climax" else (90, 215, 255))
        _draw_volumetric_blocky_char(md, cx, ground_y + idx * 32, sc, cast_colors.get(cname, {}), expr, pose, tag=tag, tag_col=tcol)

    # Layer 3: Subtle Foreground Framing Silhouettes + Soft Vignette + Film Grain
    fg = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    fgd = ImageDraw.Draw(fg)
    # Subtle side framing silhouettes (left/right dark pillar/foliage edges keeping center 100% open)
    fgd.polygon([(0, SH), (0, SH - 700), (150, SH)], fill=(8, 6, 16, 195))
    fgd.polygon([(SW, SH), (SW, SH - 700), (SW - 150, SH)], fill=(8, 6, 16, 195))
    # Soft atmospheric vignette around top/bottom edges
    fgd.rectangle([0, 0, SW, 240], fill=(6, 4, 14, 95))
    fgd.rectangle([0, SH - 340, SW, SH], fill=(6, 4, 14, 125))
    fg = fg.filter(ImageFilter.GaussianBlur(radius=24))

    comp = Image.alpha_composite(Image.alpha_composite(Image.alpha_composite(base, bg), fog), mid)
    comp = Image.alpha_composite(comp, fg).convert("RGB")
    # Downsample 2x -> razor-sharp 1080x1920 anti-aliased output
    final = comp.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)

    # Subtle cinematic horror film grain (keeps encoding crisp without muddiness)
    rng = np.random.default_rng(abs(hash(scene_spec.get("visual_prompt", ""))) % (2**32))
    arr = np.asarray(final, dtype=np.int16)
    grain = rng.integers(-5, 6, size=(TARGET_H, TARGET_W, 1), dtype=np.int16)
    arr = np.clip(arr + grain, 0, 255).astype(np.uint8)
    Image.fromarray(arr, "RGB").save(str(out_png), "PNG")


# ---------- 3. Expressive TTS Priority Chain (ElevenLabs -> OpenAI tts-1-hd -> Kokoro-82M) ----------
def tts_elevenlabs(text: str, out_wav: Path, voice_id: str = "pNInz6obpgDQGcFmaJgB") -> bool:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        return False
    payload = {
        "text": text,
        "model_id": os.environ.get("ELEVENLABS_MODEL_ID", "eleven_turbo_v2_5"),
        "voice_settings": {"stability": 0.42, "similarity_boost": 0.78, "style": 0.48, "use_speaker_boost": True},
    }
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            mp3 = out_wav.with_suffix(".mp3")
            mp3.write_bytes(resp.read())
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(mp3), "-ar", str(AUDIO_SR), "-ac", "1", str(out_wav)], check=True)
        mp3.unlink(missing_ok=True)
        return True
    except Exception as e:
        print(f"  [tts:elevenlabs] fallback ({e})", flush=True)
        return False


def tts_openai(text: str, out_wav: Path, voice: str = "onyx", speed: float = 1.08) -> bool:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return False
    payload = {"model": "tts-1-hd", "voice": voice, "input": text, "speed": speed, "response_format": "mp3"}
    req = urllib.request.Request(
        "https://api.openai.com/v1/audio/speech",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            mp3 = out_wav.with_suffix(".mp3")
            mp3.write_bytes(resp.read())
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(mp3), "-ar", str(AUDIO_SR), "-ac", "1", str(out_wav)], check=True)
        mp3.unlink(missing_ok=True)
        return True
    except Exception as e:
        print(f"  [tts:openai] fallback ({e})", flush=True)
        return False


_KOKORO = None


def tts_kokoro(lines: list[str], out_wav: Path, voice_spec: str = "am_michael:0.55,am_onyx:0.45", speed: float = 1.04, cues: list[list[str]] = None):
    global _KOKORO
    from kokoro_onnx import Kokoro
    if _KOKORO is None:
        md = os.path.expanduser("~/.cache/kokoro")
        _KOKORO = Kokoro(os.path.join(md, "kokoro-v1.0.onnx"), os.path.join(md, "voices-v1.0.bin"))
    if ":" in voice_spec or "," in voice_spec:
        parts = [p.split(":") for p in voice_spec.split(",")]
        tot = sum(float(w) for _, w in parts)
        voice = sum(_KOKORO.get_voice_style(n.strip()) * (float(w) / tot) for n, w in parts)
    else:
        voice = voice_spec

    chunks = []
    sr = 24000
    for i, ln in enumerate(lines):
        line_cues = set((cues[i] if cues and i < len(cues) else []))
        if "whispering" in line_cues or "dramatic" in line_cues:
            line_speed = max(0.90, speed * 0.92)
            gain = 0.84 if "whispering" in line_cues else 1.0
        elif "panicked" in line_cues or "screaming" in line_cues or "laughing" in line_cues:
            line_speed = min(1.22, speed * 1.09)
            gain = 1.05
        else:
            line_speed = speed
            gain = 1.0
        x, sr = _KOKORO.create(ln, voice=voice, speed=line_speed, lang="en-us")
        x = np.asarray(x, dtype=np.float32) * gain
        idx = np.where(np.abs(x) > 0.012)[0]
        if len(idx) > 0:
            x = x[max(0, idx[0] - int(0.03 * sr)):min(len(x), idx[-1] + int(0.03 * sr))]
        chunks.append(x)
        if i < len(lines) - 1:
            chunks.append(np.zeros(int(0.24 * sr), dtype=np.float32))
    audio = np.concatenate(chunks)
    audio = audio / max(1e-6, float(np.abs(audio).max())) * 0.90
    raw24 = out_wav.with_suffix(".24k.wav")
    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(raw24), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(raw24), "-ar", str(AUDIO_SR), "-ac", "1", str(out_wav)], check=True)
    raw24.unlink(missing_ok=True)


def generate_voiceover(lines: list[str], out_wav: Path, voice_cfg: dict, cues: list[list[str]] = None) -> tuple[str, float]:
    full_text = " ".join(lines)
    provider = "kokoro-82m"
    if tts_elevenlabs(full_text, out_wav, voice_id=voice_cfg.get("elevenlabs_id", "pNInz6obpgDQGcFmaJgB")):
        provider = "elevenlabs"
    elif tts_openai(full_text, out_wav, voice=voice_cfg.get("openai_voice", "onyx"), speed=1.08):
        provider = "openai-tts-1-hd"
    else:
        tts_kokoro(lines, out_wav, voice_spec=voice_cfg.get("kokoro_voice", "am_michael:0.55,am_onyx:0.45"), speed=1.02, cues=cues)

    dur = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(out_wav)
    ], text=True).strip())

    # Ensure spoken audio paces naturally inside 42..55s (so final video lands strictly 44..57s)
    if dur < 41.5 or dur > 55.5:
        target = 46.0 if dur < 41.5 else 53.0
        tempo = max(0.78, min(1.28, dur / target))
        paced = out_wav.with_suffix(".paced.wav")
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y", "-i", str(out_wav),
            "-filter:a", f"atempo={tempo:.4f}", "-ar", str(AUDIO_SR), "-ac", "1", str(paced)
        ], check=True)
        paced.replace(out_wav)
        dur = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(out_wav)
        ], text=True).strip())
    return provider, dur


# ---------- 4. Whisper Word-by-Word Active Multi-Colored ASS Subtitles ----------
_WHISPER = None


def extract_whisper_words(wav_path: Path, fallback_text: str, duration: float):
    global _WHISPER
    try:
        from faster_whisper import WhisperModel
        if _WHISPER is None:
            _WHISPER = WhisperModel("base.en", device="cpu", compute_type="int8")
        # Read 48 kHz mono WAV and resample to 16 kHz float32 numpy array (avoids PyAV decode bug)
        with wave.open(str(wav_path), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            sr = wf.getframerate()
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        n16 = int(round(len(arr) * 16000 / sr))
        a16 = np.interp(np.linspace(0, len(arr) - 1, n16), np.arange(len(arr)), arr).astype(np.float32)
        segs, _ = _WHISPER.transcribe(a16, word_timestamps=True, language="en")
        words = [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or []) if w.word.strip()]
        if len(words) >= 10:
            return words
    except Exception as e:
        print(f"  [whisper] proportional fallback ({e})", flush=True)

    # Clean proportional fallback if Whisper unavailable
    toks = fallback_text.split()
    lens = [max(1, len(re.sub(r"[^a-zA-Z0-9]", "", w))) for w in toks]
    tot = sum(lens)
    t, out = 0.05, []
    for w, L in zip(toks, lens):
        d = (duration - 0.15) * L / tot
        out.append((w, t, t + d))
        t += d
    return out


def _ass_ts(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - math.floor(sec)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def write_word_by_word_ass(words: list[tuple[str, float, float]], ass_path: Path):
    """Build centered word-by-word active yellow/white ASS subtitles (2-3 word chunks, active word pops yellow)."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ActiveCap,DejaVu Sans,76,&H00FFFFFF,&H004DE1FF,&H000A0A10,&H80000000,-1,0,0,0,100,100,1,0,1,7,3,2,60,60,460,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # Group words into punchy 2-3 word visual chunks breaking cleanly on punctuation
    chunks = []
    i = 0
    while i < len(words):
        n = min(3, len(words) - i)
        if len(words) - i == 4:
            n = 2
        ch = words[i:i + n]
        for k, (w, _, _) in enumerate(ch[:-1]):
            if re.search(r"[.,!?]$", w):
                ch = ch[:k + 1]
                break
        chunks.append(ch)
        i += len(ch)

    events = []
    for ch in chunks:
        for active_idx, (_, w_start, w_end) in enumerate(ch):
            # Hold until next word starts (prevents micro-flicker between words)
            seg_end = ch[active_idx + 1][1] if active_idx + 1 < len(ch) else max(w_end + 0.08, w_start + 0.14)
            if seg_end <= w_start + 0.02:
                seg_end = w_start + 0.10
            rendered = []
            for j, (tok, _, _) in enumerate(ch):
                clean_tok = re.sub(r"[{}]", "", tok).upper()
                if j == active_idx:
                    # Bright yellow active word (#FFE14D -> ASS &H004DE1FF&) with subtle 112% pop scale!
                    rendered.append(f"{{\\c&H004DE1FF&\\fscx112\\fscy112}}{clean_tok}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}")
                else:
                    rendered.append(clean_tok)
            events.append(f"Dialogue: 0,{_ass_ts(w_start)},{_ass_ts(seg_end)},ActiveCap,,0,0,0,,{' '.join(rendered)}")

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


# ---------- 5. Ambient Horror Music & Synchronized SFX Generator (48 kHz) ----------
def _save_wav48(path: Path, sig: np.ndarray):
    peak = float(np.max(np.abs(sig)))
    if peak > 0.95:
        sig = sig / peak * 0.95
    pcm = np.clip(sig * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(AUDIO_SR)
        wf.writeframes(pcm.tobytes())


def generate_ambient_and_sfx(duration: float, scene_cuts: list[dict], amb_wav: Path, sfx_wav: Path):
    """Synthesize lush ambient horror-comedy music bed and beat-matched impact/jumpscare/comic SFX at 48 kHz."""
    n = int(math.ceil(duration * AUDIO_SR))
    t = np.linspace(0, duration, n, endpoint=False)

    # Ambient horror bed: deep sub drone + eerie detuned music box + slow heartbeat pulse
    drone = (
        0.42 * np.sin(2 * np.pi * 55.0 * t)
        + 0.25 * np.sin(2 * np.pi * 82.41 * t + 0.4 * np.sin(0.5 * t))
        + 0.16 * np.sin(2 * np.pi * 116.54 * t)
    ) * (0.65 + 0.35 * np.sin(2 * np.pi * 0.18 * t))

    music = drone.copy()
    notes = [587.33, 698.46, 880.0, 698.46, 659.25, 830.61, 783.99, 659.25]
    step_t = 0.2
    idx = 0
    while step_t < duration - 0.8:
        i0 = int(step_t * AUDIO_SR)
        dur_n = int(0.85 * AUDIO_SR)
        i1 = min(n, i0 + dur_n)
        tt = np.linspace(0, (i1 - i0) / AUDIO_SR, i1 - i0, endpoint=False)
        f = notes[idx % len(notes)]
        note_sig = (0.6 * np.sin(2 * np.pi * f * tt) + 0.22 * np.sin(2 * np.pi * f * 2.004 * tt)) * np.exp(-tt * 4.6)
        music[i0:i1] += note_sig * 0.30
        step_t += 0.62
        idx += 1

    # Soft reverb echo
    d1 = int(0.09 * AUDIO_SR)
    if d1 < n:
        music[d1:] += music[:-d1] * 0.28

    # Synchronized SFX on scene cuts
    sfx = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(77)
    for sc in scene_cuts:
        ts = sc["start"]
        if ts < 0.1:
            continue
        i0 = int(ts * AUDIO_SR)
        if sc.get("transition") == "glitch" or sc.get("mood") == "horror":
            # Low-impact horror boom + sharp metallic sting
            dur_s = min(n - i0, int(1.4 * AUDIO_SR))
            if dur_s > 0:
                tt = np.linspace(0, dur_s / AUDIO_SR, dur_s, endpoint=False)
                f_drop = 115 * np.exp(-tt * 2.4) + 34
                boom = np.sin(2 * np.pi * np.cumsum(f_drop) / AUDIO_SR) * np.exp(-tt * 2.2) * 0.85
                sting = (np.sin(2 * np.pi * 622 * tt) + np.sin(2 * np.pi * 659 * tt)) * np.exp(-tt * 3.5) * 0.22
                noise = rng.standard_normal(dur_s) * np.exp(-tt * 8.0) * 0.20
                sfx[i0:i0 + dur_s] += boom + sting + noise
        else:
            # Subtle cinematic whoosh / comic pop transition
            dur_s = min(n - i0, int(0.45 * AUDIO_SR))
            if dur_s > 0:
                tt = np.linspace(0, dur_s / AUDIO_SR, dur_s, endpoint=False)
                f_pop = 360 + 460 * np.exp(-tt * 14)
                pop = np.sin(2 * np.pi * np.cumsum(f_pop) / AUDIO_SR) * np.exp(-tt * 10) * 0.45
                sfx[i0:i0 + dur_s] += pop

    fade = int(0.6 * AUDIO_SR)
    music[-fade:] *= np.linspace(1.0, 0.0, fade)
    _save_wav48(amb_wav, music)
    _save_wav48(sfx_wav, sfx)


# ---------- 6. Smooth FFmpeg Ken Burns Motion + Transitions + Audio Mix ----------
def compose_cinematic_video(
    scene_pngs: list[Path],
    scene_specs: list[dict],
    vo_wav: Path,
    amb_wav: Path,
    sfx_wav: Path,
    ass_path: Path,
    total_dur: float,
    out_mp4: Path,
):
    """Build smooth 2x-supersampled 30fps Ken Burns clips, join with xfade/glitch scares, burn ASS, mix audio."""
    n_scenes = len(scene_pngs)
    xfade_d = 0.30
    # Compute exact scene durations so summed duration minus (n-1)*xfade_d == total_dur
    base_d = (total_dur + (n_scenes - 1) * xfade_d) / n_scenes

    with tempfile.TemporaryDirectory(prefix="cine_clips_") as td:
        tdir = Path(td)
        clip_paths = []
        for idx, (png, spec) in enumerate(zip(scene_pngs, scene_specs)):
            cdur = base_d
            frames = int(round(cdur * TARGET_FPS))
            motion = spec.get("motion", ["zoom_in", "pan_right", "handheld_horror", "zoom_out", "pan_left", "handheld_horror"][idx % 6])

            # Supersample 2x (2160x3840) BEFORE zoompan for silky-smooth zero-stutter subpixel motion!
            if motion == "zoom_in":
                zp = f"zoompan=z='1+0.12*(on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={TARGET_W}x{TARGET_H}:fps={TARGET_FPS}"
            elif motion == "zoom_out":
                zp = f"zoompan=z='1.12-0.11*(on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={TARGET_W}x{TARGET_H}:fps={TARGET_FPS}"
            elif motion == "pan_right":
                zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*(on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={TARGET_W}x{TARGET_H}:fps={TARGET_FPS}"
            elif motion == "pan_left":
                zp = f"zoompan=z='1.10':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':d={frames}:s={TARGET_W}x{TARGET_H}:fps={TARGET_FPS}"
            else:  # handheld_horror
                zp = (
                    f"zoompan=z='1.06+0.08*(on/{frames})':"
                    f"x='iw/2-(iw/zoom/2)+18*sin(on*0.22)':"
                    f"y='ih/2-(ih/zoom/2)+14*cos(on*0.29)':"
                    f"d={frames}:s={TARGET_W}x{TARGET_H}:fps={TARGET_FPS}"
                )

            vf_parts = [f"scale={TARGET_W*2}:{TARGET_H*2}:flags=lanczos"]
            if spec.get("camera_angle") == "dutch_tilt":
                vf_parts.append("rotate=3.2*PI/180:fillcolor=black@1,crop=iw*0.92:ih*0.92")
            vf_parts += [zp, "format=yuv420p"]
            # Sudden cinematic RGB-glitch scare at scene opening on horror cuts!
            if spec.get("transition") == "glitch":
                vf_parts.append("rgbashift=rh=16:bh=-16:rv=-6:bv=6:enable='lt(t,0.28)'")
                vf_parts.append("eq=brightness=0.22:contrast=1.35:enable='lt(t,0.16)'")

            clip_mp4 = tdir / f"scene_{idx:02d}.mp4"
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-y",
                "-loop", "1", "-i", str(png),
                "-vf", ",".join(vf_parts),
                "-t", f"{cdur:.3f}",
                "-r", str(TARGET_FPS),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
                str(clip_mp4),
            ], check=True)
            clip_paths.append(clip_mp4)

        # Build chained xfade graph + fade-in/out + Whisper ASS subtitle burn + exact dB audio mix
        inputs = []
        for cp in clip_paths:
            inputs += ["-i", str(cp)]
        vo_idx = len(clip_paths)
        amb_idx = vo_idx + 1
        sfx_idx = vo_idx + 2
        inputs += ["-i", str(vo_wav), "-i", str(amb_wav), "-i", str(sfx_wav)]

        fc = []
        prev = "[0:v]"
        offset = base_d - xfade_d
        for i in range(1, len(clip_paths)):
            tr = "fadewhite" if scene_specs[i].get("transition") == "glitch" else "fade"
            out_lbl = f"[v{i}]"
            fc.append(f"{prev}[{i}:v]xfade=transition={tr}:duration={xfade_d:.2f}:offset={offset:.3f}{out_lbl}")
            prev = out_lbl
            offset += base_d - xfade_d

        # Subtle intro/outro fade + burn frame-accurate multi-colored ASS karaoke subtitles
        ass_escaped = str(ass_path).replace("\\", "\\\\").replace(":", "\\:")
        fc.append(f"{prev}fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.5, total_dur - 0.35):.2f}:d=0.35,ass={ass_escaped}[vout]")

        # Clean anti-clipping audio mix: Voice (-6 dB) + Ambient Horror (-18 dB) + SFX (-9 dB)
        fc.append(
            f"[{vo_idx}:a]loudnorm=I=-14:TP=-2:LRA=8,volume=-6dB[va];"
            f"[{amb_idx}:a]volume=-18dB[aa];"
            f"[{sfx_idx}:a]volume=-9dB[sa];"
            f"[va][aa][sa]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.92:attack=5:release=50[aout]"
        )

        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y",
            *inputs,
            "-filter_complex", ";".join(fc),
            "-map", "[vout]", "-map", "[aout]",
            "-t", f"{total_dur:.3f}",
            "-r", str(TARGET_FPS),
            "-c:v", "libx264", "-profile:v", "high", "-preset", "medium",
            "-b:v", "10M", "-minrate", "8M", "-maxrate", "12M", "-bufsize", "20M",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(AUDIO_SR),
            "-movflags", "+faststart",
            str(out_mp4),
        ], check=True)


# ---------- 7. Strict Local Validation (ffprobe + silence + visual glitch/freeze check) ----------
def validate_video(mp4_path: Path) -> tuple[bool, list[str], dict]:
    """Run strict local validation; returns (ok, errors, metrics)."""
    errors = []
    metrics = {}
    if not mp4_path.exists() or mp4_path.stat().st_size < 1_000_000:
        return False, ["File missing or unexpectedly small (<1 MB)"], metrics

    # 1. ffprobe stream & bitrate checks
    raw = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,bit_rate,size",
        "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,bit_rate,sample_rate",
        "-of", "json", str(mp4_path)
    ], text=True)
    info = json.loads(raw)
    dur = float(info["format"]["duration"])
    v_stream = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a_stream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)

    metrics["duration"] = round(dur, 2)
    metrics["size_mb"] = round(int(info["format"]["size"]) / (1024 * 1024), 2)

    if not v_stream or not a_stream:
        errors.append("Missing video or audio stream")
    else:
        vw, vh = int(v_stream["width"]), int(v_stream["height"])
        v_bps = int(v_stream.get("bit_rate") or info["format"].get("bit_rate") or 0)
        v_mbps = v_bps / 1_000_000.0
        metrics["resolution"] = f"{vw}x{vh}"
        metrics["video_mbps"] = round(v_mbps, 2)
        metrics["fps"] = v_stream.get("r_frame_rate")
        if (vw, vh) != (TARGET_W, TARGET_H):
            errors.append(f"Resolution {vw}x{vh} != {TARGET_W}x{TARGET_H}")
        if v_mbps < 7.5:
            errors.append(f"Video bitrate {v_mbps:.2f} Mbps below 8-12 Mbps studio target")

    if dur < 40.0 or dur > 59.0:
        errors.append(f"Duration {dur:.2f}s outside valid [40.0, 59.0]s window")

    # 2. Silent gap check (rejects unexpected dead silence >= 2.5s)
    sil = subprocess.run([
        "ffmpeg", "-i", str(mp4_path),
        "-af", "silencedetect=noise=-38dB:d=2.5",
        "-f", "null", "-"
    ], capture_output=True, text=True)
    sil_matches = re.findall(r"silence_duration:\s*([0-9.]+)", sil.stderr)
    # Ignore brief trailing fade silence at the very end
    bad_silences = [float(x) for x in sil_matches if float(x) >= 2.5]
    if bad_silences:
        errors.append(f"Detected dead silent gap(s): {bad_silences}s")

    # 3. Blackout / frozen-frame visual glitch check
    vis = subprocess.run([
        "ffmpeg", "-i", str(mp4_path),
        "-vf", "blackdetect=d=0.6:pix_th=0.08,freezedetect=n=0.0004:d=3.5",
        "-f", "null", "-"
    ], capture_output=True, text=True)
    if "black_duration:" in vis.stderr:
        errors.append("Detected black screen glitch >= 0.6s")
    if "freeze_duration:" in vis.stderr:
        errors.append("Detected frozen/stalled frame block >= 3.5s")

    return len(errors) == 0, errors, metrics


def render_short_with_retries(part_spec: dict, out_mp4: Path, max_retries: int = 3, contact_sheet: Path = None) -> dict:
    """Render one Short end-to-end and automatically retry up to max_retries if validation fails."""
    # Mandatory Monetization Guardrail 1: Copyright-Safe Audio Check (aborts immediately on unverified source)
    audio_sources = part_spec.get("audio_sources", ["procedural://ambient_horror_bed", "procedural://sfx_scene_impacts"])
    audio_ok, audio_errs = validate_audio_sources(audio_sources)
    if not audio_ok:
        raise RuntimeError(f"COPYRIGHT-SAFE AUDIO GUARDRAIL ABORT for {out_mp4.name}: {audio_errs}")

    # Mandatory Monetization Guardrail 2: Anti-Repetition & Unique Hook Check
    hook_ok, hook_errs = validate_hook_uniqueness(part_spec, check_registry=True)
    if not hook_ok:
        raise RuntimeError(f"ANTI-REPETITION GUARDRAIL ABORT for {out_mp4.name}: {hook_errs}")

    clean_lines, cues, word_count = parse_script_lines(part_spec["lines"])
    scenes = part_spec["scenes"]
    if not (5 <= len(scenes) <= 6):
        raise ValueError(f"Expected 5-6 scenes per Short, got {len(scenes)}")

    char_seeds = part_spec.get("character_seeds", {})
    cast_colors = part_spec.get("cast_colors", {})
    voice_cfg = part_spec.get("voice", {})

    for attempt in range(1, max_retries + 1):
        t0 = time.time()
        print(f"=== Rendering {out_mp4.name} (attempt {attempt}/{max_retries}, {word_count} words, {len(scenes)} scenes) ===", flush=True)
        with tempfile.TemporaryDirectory(prefix="short_build_") as td:
            wdir = Path(td)
            # 1. Scene Plates
            scene_pngs = []
            for idx, sc in enumerate(scenes):
                prompt = build_scene_prompt(sc, char_seeds)
                png = wdir / f"plate_{idx:02d}.png"
                if not generate_openai_image(prompt, png):
                    render_local_cinematic_plate(sc, cast_colors, png)
                scene_pngs.append(png)

            # 2. Expressive Voiceover (modulated by acting cues)
            vo_wav = wdir / "vo.wav"
            provider, vo_dur = generate_voiceover(clean_lines, vo_wav, voice_cfg, cues=cues)
            total_dur = max(44.0, min(57.5, vo_dur + 0.9))

            # 3. Whisper Frame-Accurate Word-by-Word ASS Captions
            words = extract_whisper_words(vo_wav, " ".join(clean_lines), vo_dur)
            ass_path = wdir / "captions.ass"
            write_word_by_word_ass(words, ass_path)

            # 4. Copyright-Safe Procedural Ambient Horror Bed + Beat-Synced SFX
            seg_len = total_dur / len(scenes)
            cut_meta = [{"start": i * seg_len, "mood": sc.get("mood", "horror"), "transition": sc.get("transition", "fade")} for i, sc in enumerate(scenes)]
            amb_wav = wdir / "ambient.wav"
            sfx_wav = wdir / "sfx.wav"
            generate_ambient_and_sfx(total_dur, cut_meta, amb_wav, sfx_wav)

            # 5. Compose 1080x1920 @ 30fps, 8-12 Mbps H.264 + AAC
            compose_cinematic_video(scene_pngs, scenes, vo_wav, amb_wav, sfx_wav, ass_path, total_dur, out_mp4)

        # 6. Strict Local Validation
        ok, errs, metrics = validate_video(out_mp4)
        metrics["tts_provider"] = provider
        metrics["word_count"] = word_count
        metrics["audio_sources"] = audio_sources
        metrics["render_sec"] = round(time.time() - t0, 1)
        if ok:
            print(f"  VALID_OK {out_mp4.name}: {metrics}", flush=True)
            if contact_sheet is not None:
                subprocess.run([
                    "ffmpeg", "-loglevel", "error", "-y",
                    "-i", str(out_mp4),
                    "-vf", f"fps=6/{total_dur:.2f},scale=360:640,tile=3x2",
                    "-frames:v", "1", str(contact_sheet),
                ], check=True)
            return metrics
        print(f"  VALIDATION FAILED (attempt {attempt}): {errs}", flush=True)
        out_mp4.unlink(missing_ok=True)

    raise RuntimeError(f"Failed validation after {max_retries} attempts for {out_mp4.name}")


def smoke_test_spec():
    return {
        "title": "Don't Step on the Glowing Tile at 3 AM (Smoke Test) #shorts",
        "hook_style": "cold_open_dialogue",
        "audio_sources": ["procedural://ambient_horror_bed", "procedural://sfx_scene_impacts"],
        "character_seeds": {
            "Noob": "yellow blocky noob in a torn dark green hoodie with purple decals, expressive face",
            "Ghost": "towering pitch-black blocky shadow entity with glowing crimson teeth and volumetric mist",
        },
        "cast_colors": {
            "Noob": {"skin": (244, 206, 94), "shirt": (28, 108, 72), "pants": (34, 42, 64), "accent": (176, 86, 255), "hat_color": (56, 38, 28)},
        },
        "voice": {"openai_voice": "onyx", "kokoro_voice": "am_michael:0.55,am_onyx:0.45"},
        "lines": [
            "[whispering] Never step on the glowing purple tile in the Roblox hallway after three A M.",
            "[deadpan] Most players respect the curse, because touching it spawns the Midnight Grinner right behind your locker.",
            "[laughing] Except Dave, who tries doing a cool backflip over it, slips on a stray bloxy cola, and lands face-first on the glow!",
            "[panicked] Instantly, every hallway light shatters into pitch darkness, and a glowing zero flashes above his messy hair.",
            "[dramatic] Out of the fog rises a twelve-foot shadow with razor teeth, lunging straight at Dave's hoodie.",
            "[screaming] Dave panics, throws a rubber chicken at its nose, and accidentally kicks the lock shut on himself!"
        ],
        "scenes": [
            {"mood": "suspense", "motion": "zoom_in", "transition": "fade", "characters": ["Noob"], "expression": "suspense", "pose": "idle", "tag_values": {"Noob": "3"}, "visual_prompt": "blocky noob peeking cautiously down a misty haunted corridor toward a glowing purple floor tile", "expression_prompt": "wide suspicious squinting eyes, tense eyebrows", "setting_prompt": "dark volumetric Roblox high school corridor with glowing lockers"},
            {"mood": "horror", "motion": "handheld_horror", "transition": "glitch", "characters": ["Noob"], "show_monster": True, "expression": "terror", "pose": "panic", "tag_values": {"Noob": "1"}, "visual_prompt": "towering shadow monster looming behind lockers while purple light flickers", "expression_prompt": "extreme terror, bulging eyes, sweat drops", "setting_prompt": "volumetric dark fog hallway with crimson supernatural rim light"},
            {"mood": "comedy", "motion": "pan_right", "transition": "fade", "characters": ["Noob"], "expression": "goofy", "pose": "slip", "tag_values": {"Noob": "1"}, "visual_prompt": "hilarious mid-air Roblox physics fail slipping on a spilled soda can straight onto the glowing purple tile", "expression_prompt": "unhinged goofy grin, crossed eyes, tongue sticking out mid-slip", "setting_prompt": "warm streetlight corridor with dramatic comic motion"},
            {"mood": "horror", "motion": "handheld_horror", "transition": "glitch", "characters": ["Noob"], "show_monster": True, "monster_x": 0.60, "expression": "terror", "pose": "panic", "tag_values": {"Noob": "0"}, "visual_prompt": "hallway lights exploding in sparks as a crimson zero flashes above the noob's head", "expression_prompt": "jaw dropped wide open in pure panic", "setting_prompt": "pitch black corridor with swirling volumetric mist and shattered sparks"},
            {"mood": "horror", "motion": "zoom_in", "transition": "glitch", "characters": ["Noob"], "show_monster": True, "monster_x": 0.54, "monster_scale": 1.4, "expression": "panic", "pose": "panic", "tag_values": {"Noob": "0"}, "visual_prompt": "twelve-foot Midnight Grinner lunging claws-first toward camera with razor white teeth", "expression_prompt": "extreme terror, arms flailing wildly", "setting_prompt": "intense red supernatural glow through dense hallway fog"},
            {"mood": "climax", "motion": "zoom_out", "transition": "fade", "characters": ["Noob"], "show_monster": True, "monster_x": 0.66, "expression": "goofy", "pose": "hero", "tag_values": {"Noob": "0"}, "visual_prompt": "noob throwing a bright yellow rubber chicken at the giant monster's nose in a dramatic cliffhanger", "expression_prompt": "chaotic panicked grin, eyes wide", "setting_prompt": "golden-red dramatic backlight through dusty volumetric haze"},
        ],
    }


def main():
    load_dotenv_into_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke-test", action="store_true", help="Render & validate 1 cinematic 1080x1920 30fps Short + QA sheet")
    ap.add_argument("--batch-spec", default=None, help="Path to JSON array of part specs to render")
    ap.add_argument("--out-dir", default=None, help="Output directory for rendered MP4s")
    ap.add_argument("--validate-file", default=None, help="Run strict local validation on an existing MP4")
    args = ap.parse_args()

    if args.validate_file:
        ok, errs, metrics = validate_video(Path(args.validate_file))
        print(json.dumps({"ok": ok, "errors": errs, "metrics": metrics}, indent=2))
        raise SystemExit(0 if ok else 1)

    if args.smoke_test:
        out_dir = ROOT / "output" / "smoke_test"
        out_dir.mkdir(parents=True, exist_ok=True)
        mp4 = out_dir / "cinematic_smoke_test.mp4"
        sheet = out_dir / "cinematic_smoke_sheet.png"
        metrics = render_short_with_retries(smoke_test_spec(), mp4, contact_sheet=sheet)
        print("SMOKE_TEST_PASSED:", json.dumps(metrics))
        return

    if args.batch_spec and args.out_dir:
        specs = json.loads(Path(args.batch_spec).read_text(encoding="utf-8"))
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for item in specs:
            mp4 = out_dir / item["file"]
            if mp4.exists():
                ok, _, _ = validate_video(mp4)
                if ok:
                    print(f"SKIP {mp4.name} (already passes strict validation)", flush=True)
                    continue
            render_short_with_retries(item, mp4)
        print("BATCH_RENDER_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
