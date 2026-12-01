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
# Strict YouTube Shorts UI Safe-Zone Bounding Box on 1080x1920:
#   - Avoids top 12% (0..230px: search/camera/status icons)
#   - Avoids bottom 25% (1440..1920px: title/description/audio bar)
#   - Avoids right 18% (886..1080px: like/comment/share/remix buttons)
SAFE_LEFT = 56
SAFE_RIGHT = 880
SAFE_TOP = 240
SAFE_BOTTOM = 1440
SAFE_W = SAFE_RIGHT - SAFE_LEFT  # 824 px
ROYALTY_FREE_DIR = (ROOT / "assets" / "audio" / "royalty_free").resolve()
LICENSE_MANIFEST_PATH = ROYALTY_FREE_DIR / "LICENSE_MANIFEST.json"
USED_HOOKS_PATH = ROOT / "used_hooks.json"
CHARACTERS_PATH = ROOT / "characters.json"

HIDDEN_EASTER_EGG_POOL = [
    "a tiny shadowy monster casually holding a slice of pepperoni pizza in the far background",
    "a crooked yellow warning sign on the wall reading 'DO NOT FEED NOOBS AFTER 3AM'",
    "a miniature blocky duck wearing a tiny detective fedora peeking out from behind a trash can",
    "a flickering vending machine labeled 'CURSED BLOXY COLA - OUT OF ORDER' in the corner",
    "a background poster showing a haunted toaster rated 'Employee of the Month'",
    "a rubber chicken taped awkwardly to a security camera on the back wall",
    "a tiny ghost cat casually reading an upside-down newspaper on a distant shelf",
    "a neon wall sign reading 'DAYS WITHOUT A CURSE: 0' glowing faintly in the background",
    "a miniature skeleton wearing bright pink sunglasses sitting in the distant background",
    "a crooked whiteboard in the background with a stick-figure diagram titled 'HOW TO NOT PANIC'",
    "a blocky pigeon wearing tiny headphones staring deadpan from a high ledge",
    "a half-eaten towering triple-decker sandwich resting mysteriously on a spooky altar",
]

_CHARACTERS_CACHE = None


def load_recurring_characters() -> dict:
    """Load recurring cast definitions from repo-root characters.json."""
    global _CHARACTERS_CACHE
    if _CHARACTERS_CACHE is not None:
        return _CHARACTERS_CACHE
    if not CHARACTERS_PATH.exists():
        _CHARACTERS_CACHE = {"characters": {}}
        return _CHARACTERS_CACHE
    _CHARACTERS_CACHE = json.loads(CHARACTERS_PATH.read_text(encoding="utf-8"))
    return _CHARACTERS_CACHE


def _build_character_alias_map() -> dict[str, dict]:
    reg = load_recurring_characters().get("characters", {})
    amap = {}
    for cid, cdata in reg.items():
        amap[cid.lower()] = cdata
        if cdata.get("name"):
            amap[cdata["name"].lower()] = cdata
        for alias in cdata.get("aliases", []):
            amap[str(alias).lower()] = cdata
    return amap


def resolve_cast_from_registry(part_spec: dict) -> tuple[dict, dict, list[str]]:
    """Merge characters.json canonical visual seeds & colors into part_spec and return matched recurring IDs."""
    alias_map = _build_character_alias_map()
    char_seeds = dict(part_spec.get("character_seeds", {}))
    cast_colors = dict(part_spec.get("cast_colors", {}))
    matched_ids = set()

    referenced_names = list(part_spec.get("recurring_cast", []))
    for sc in part_spec.get("scenes", []):
        for cname in sc.get("characters", []):
            referenced_names.append(cname)
    for cname in list(char_seeds.keys()):
        referenced_names.append(cname)

    for raw_name in referenced_names:
        key = str(raw_name).strip()
        cdata = alias_map.get(key.lower())
        if not cdata:
            continue
        matched_ids.add(cdata["id"])
        # Always inject canonical visual_seed from characters.json so cast stays recognizable across episodes
        char_seeds[key] = cdata["visual_seed"]
        char_seeds[cdata["name"]] = cdata["visual_seed"]
        if key not in cast_colors and cdata.get("cast_colors"):
            cast_colors[key] = {k: tuple(v) for k, v in cdata["cast_colors"].items()}
        if cdata["name"] not in cast_colors and cdata.get("cast_colors"):
            cast_colors[cdata["name"]] = {k: tuple(v) for k, v in cdata["cast_colors"].items()}

    return char_seeds, cast_colors, sorted(matched_ids)


def _easter_egg_mentioned_in_vo(easter_egg: str, spoken_text: str) -> bool:
    """Return True if the hidden background easter egg is accidentally spoken aloud in the voiceover."""
    if not easter_egg or not spoken_text:
        return False
    low_vo = re.sub(r"[^a-z0-9\s]", " ", spoken_text.lower())
    low_egg = re.sub(r"[^a-z0-9\s]", " ", easter_egg.lower()).strip()
    if low_egg and low_egg in low_vo:
        return True
    # Check quoted text inside the easter egg (e.g. a wall sign slogan)
    for quoted in re.findall(r"['\"]([^'\"]{4,})['\"]", easter_egg):
        q_norm = re.sub(r"[^a-z0-9\s]", " ", quoted.lower()).strip()
        if q_norm and q_norm in low_vo:
            return True
    return False


def ensure_hidden_easter_egg(part_spec: dict, clean_lines: list[str]) -> tuple[list[dict], str]:
    """Guarantee at least 1 scene carries a hidden absurd background_easter_egg NOT mentioned in VO."""
    scenes = [dict(sc) for sc in part_spec.get("scenes", [])]
    spoken_blob = " ".join(clean_lines)
    for sc in scenes:
        egg = str(sc.get("background_easter_egg", "")).strip()
        if egg:
            return scenes, egg

    # Auto-inject a deterministic, non-VO-colliding hidden easter egg into a middle scene
    seed_hash = abs(hash(part_spec.get("title", "") + spoken_blob[:60]))
    chosen = None
    for offset in range(len(HIDDEN_EASTER_EGG_POOL)):
        cand = HIDDEN_EASTER_EGG_POOL[(seed_hash + offset) % len(HIDDEN_EASTER_EGG_POOL)]
        # Also avoid picking an egg whose core prop noun appears in VO
        key_nouns = [w for w in re.findall(r"[a-z]{5,}", cand.lower()) if w not in ("background", "tiny", "crooked", "yellow", "warning", "reading", "corner", "shadowy", "distant", "casual", "casually", "holding", "wearing", "peeking", "behind", "blocky", "miniature")]
        if not _easter_egg_mentioned_in_vo(cand, spoken_blob) and not any(n in spoken_blob.lower() for n in key_nouns[:2]):
            chosen = cand
            break
    if chosen is None:
        chosen = HIDDEN_EASTER_EGG_POOL[seed_hash % len(HIDDEN_EASTER_EGG_POOL)]
    target_idx = min(len(scenes) - 1, 1 if len(scenes) >= 2 else 0)
    scenes[target_idx]["background_easter_egg"] = chosen
    return scenes, chosen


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


FORBIDDEN_INTRO_OPENERS = (
    "hey guys", "what's up", "welcome back", "hello everyone", "today we",
    "in today's video", "once upon a time", "let me tell you",
)
FORBIDDEN_GENERIC_CTAS = (
    "like and subscribe", "subscribe for more", "subscribe for part",
    "follow for part", "follow for next", "hit the bell", "don't forget to subscribe",
    "smash that like", "leave a like",
)
CORE_STORY_KEYWORDS = (
    "roblox", "server", "noob", "obby", "pizza", "shift", "haunted", "cursed",
    "curse", "monster", "midnight", "glitch", "locker", "basement", "hallway",
    "door", "3 am", "three am", "three a m", "game", "avatar", "admin", "ban",
    "mall", "subway", "carnival", "school", "camp", "shadow", "grinner", "laugh",
    "ghost", "detective", "bloop", "mort", "brix",
)
ALLOWED_TITLE_FORMULAS = (
    "rule_warning",      # e.g., Never Enter Door 99 in Roblox... Part X/8 #Shorts
    "absurd_contrast",   # e.g., The Roblox Ghost Who Refused to Work Overtime Part X/8 #Shorts
    "survival",          # e.g., I Survived 5 Minutes in a Cursed Pizza Shop Part X/8 #Shorts
    "mystery",           # e.g., Why Nobody Logs Into Server #404 Part X/8 #Shorts
)
TRENDING_ROBLOX_PARODIES = (
    "doors",
    "brookhaven",
    "work_at_a_pizza_place",
    "dress_to_impress",
    "adopt_me",
    "murder_mystery_2",
    "piggy",
    "blox_fruits",
    "natural_disaster_survival",
    "tower_of_hell",
)
ALLOWED_GAME_WORLD_THEMES = TRENDING_ROBLOX_PARODIES + ("original_cursed_server",)


def validate_viral_retention(part_spec: dict) -> tuple[bool, list[str]]:
    """Enforce 0-3s hook, Frame-1 text hook, mini-payoff (Parts 1-7), duo cast, parody theme, title formula, no CTAs & 3-5 hashtags."""
    errors = []
    lines = part_spec.get("lines", [])
    if not lines:
        return False, ["Missing lines in part_spec"]

    first_clean = ACTING_CUE_RE.sub("", lines[0]).strip().lower()
    first_words = re.sub(r"[^a-z0-9\s]", " ", first_clean).split()[:9]
    first_window = " ".join(first_words)

    for bad_intro in FORBIDDEN_INTRO_OPENERS:
        if first_clean.startswith(bad_intro):
            errors.append(f"Forbidden slow intro/greeting opener '{bad_intro}': must start mid-action in 0-3s.")

    hook_kw = str(part_spec.get("hook_keyword", "")).strip().lower()
    if hook_kw:
        if hook_kw not in first_window:
            errors.append(f"Declared hook_keyword '{hook_kw}' missing from first 3 seconds (first 9 words: '{first_window}').")
    elif not any(kw in first_window for kw in CORE_STORY_KEYWORDS):
        errors.append(f"Opening 0-3s must speak a core story keyword (e.g. Roblox, haunted server, pizza shift); got '{first_window}'.")

    # Recurring character cast check against characters.json
    if CHARACTERS_PATH.exists():
        _, _, matched_ids = resolve_cast_from_registry(part_spec)
        if not matched_ids:
            errors.append("Short must reference at least 1 recurring character from characters.json (Bloop/Noob, Mort/Ghost, or Inspector Brix/Detective).")

    # Hidden easter egg must NOT be mentioned in voiceover
    spoken_all = " ".join(ACTING_CUE_RE.sub("", ln) for ln in lines)
    for idx, sc in enumerate(part_spec.get("scenes", [])):
        egg = str(sc.get("background_easter_egg", "")).strip()
        if egg and _easter_egg_mentioned_in_vo(egg, spoken_all):
            errors.append(f"Scene {idx + 1} background_easter_egg must stay hidden (never spoken aloud in VO): '{egg}'")

    # Title formula validation (must be one of the 4 rotating viral title formulas)
    t_formula = str(part_spec.get("title_formula", "")).strip().lower()
    if t_formula and t_formula not in ALLOWED_TITLE_FORMULAS:
        errors.append(f"Invalid title_formula '{t_formula}'; must be one of {ALLOWED_TITLE_FORMULAS}")

    # Trending Roblox game parody / world theme check
    gw_theme = str(part_spec.get("game_world_theme", "")).strip().lower()
    if gw_theme and gw_theme not in ALLOWED_GAME_WORLD_THEMES:
        errors.append(f"Invalid game_world_theme '{gw_theme}'; expected one of {ALLOWED_GAME_WORLD_THEMES}")

    # Frame-1 bold text hook (first 1.5s) must be punchy 3-5 words (strictly 2-6 words max)
    f1_hook = str(part_spec.get("frame1_hook_text", "")).strip()
    if f1_hook:
        f1_words = f1_hook.split()
        if not (2 <= len(f1_words) <= 6):
            errors.append(f"frame1_hook_text must be a punchy 3-5 word hook (2-6 words max), got {len(f1_words)} words: '{f1_hook}'")

    # Mini payoff before cliffhanger (required on Parts 1-7 so viewers feel rewarded before every cliffhanger!)
    part_num = part_spec.get("part")
    if part_num is not None and 1 <= int(part_num) <= 7:
        if not str(part_spec.get("mini_payoff", "")).strip():
            errors.append(f"Part {part_num}/8 must define a genuine 'mini_payoff' delivered before the final cliffhanger (no hollow clickbait).")

    # Forbid generic CTAs across all text surfaces
    surfaces = [
        ("lines", " ".join(lines)),
        ("title", str(part_spec.get("title", ""))),
        ("description", str(part_spec.get("description", ""))),
        ("comment_trigger", str(part_spec.get("comment_trigger", ""))),
        ("frame1_hook_text", f1_hook),
    ]
    for field_name, blob in surfaces:
        low_blob = blob.lower()
        for cta in FORBIDDEN_GENERIC_CTAS:
            if cta in low_blob:
                errors.append(f"Forbidden generic CTA '{cta}' detected in {field_name}; use a specific viewer question instead.")

    # Require a specific viewer comment_trigger question (no generic CTAs)
    ct = str(part_spec.get("comment_trigger", "")).strip()
    if not ct or "?" not in ct:
        errors.append("Missing specific viewer question in 'comment_trigger' (e.g. 'Would you open the door or log off?').")

    desc = str(part_spec.get("description", "")).strip()
    if desc:
        hashtags = re.findall(r"#[A-Za-z0-9_]+", desc)
        if not (3 <= len(hashtags) <= 5):
            errors.append(f"Description must contain 3-5 tightly relevant hashtags, found {len(hashtags)}: {hashtags}")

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
    """Assemble movie-grade 9:16 vertical 3D Roblox prompt with characters.json seeds + hidden visual easter egg."""
    alias_map = _build_character_alias_map()
    chars = scene_spec.get("characters", [])
    seed_entries = []
    for c in chars:
        cdata = alias_map.get(str(c).strip().lower())
        if cdata:
            seed_entries.append(f"{cdata['name']} ({cdata['archetype']}): {cdata['visual_seed']}")
        elif c in character_seeds:
            seed_entries.append(f"{c}: {character_seeds[c]}")
    seed_desc = "; ".join(seed_entries)
    expr = scene_spec.get("expression_prompt", "exaggerated expressive animated face")
    action = scene_spec.get("visual_prompt", "dramatic comedy-horror Roblox moment")
    setting = scene_spec.get("setting_prompt", "foggy dusk voxel street with volumetric streetlights")
    easter_egg = str(scene_spec.get("background_easter_egg", "")).strip()
    parts = [action]
    if seed_desc:
        parts.append(f"Recurring consistent cast (characters.json): {seed_desc}.")
    parts.append(f"Facial acting: {expr}.")
    parts.append(f"Environment: {setting}.")
    if easter_egg:
        parts.append(f"Hidden absurd background easter egg (unmentioned visual joke for rewatches): {easter_egg}.")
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

    # Subtle hidden visual easter egg prop in background (never mentioned in VO; framed inside left 82% safe zone)
    egg_text = str(scene_spec.get("background_easter_egg", "")).lower()
    if egg_text:
        ex0, ey0 = int(SW * 0.66), horizon - 330
        if "pizza" in egg_text:
            # Tiny glowing pepperoni pizza slice floating/propped in far background
            bd.polygon([(ex0, ey0 + 130), (ex0 + 95, ey0 + 10), (ex0 + 150, ey0 + 115)], fill=(248, 198, 68, 235), outline=(42, 22, 12, 255))
            bd.line([(ex0 + 95, ey0 + 10), (ex0 + 150, ey0 + 115)], fill=(198, 122, 54, 255), width=16)
            for px, py in ((ex0 + 68, ey0 + 82), (ex0 + 98, ey0 + 58), (ex0 + 108, ey0 + 96)):
                bd.ellipse([px - 12, py - 12, px + 12, py + 12], fill=(208, 42, 38, 245))
        else:
            # Crooked goofy yellow warning sign mounted on distant background wall
            bd.rounded_rectangle([ex0 - 30, ey0, ex0 + 230, ey0 + 135], radius=16, fill=(246, 206, 46, 228), outline=(22, 18, 14, 255), width=8)
            egg_font = ImageFont.truetype(FONT_BOLD, 30)
            bd.text((ex0 + 100, ey0 + 44), "NO NOOBS", font=egg_font, fill=(20, 16, 14, 255), anchor="mm")
            bd.text((ex0 + 100, ey0 + 92), "PAST 3AM", font=egg_font, fill=(180, 24, 28, 255), anchor="mm")

    # Layer 2: Grounded Midground Action (Monster + Characters framed inside Shorts center safe zone)
    mid = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    md = ImageDraw.Draw(mid)
    ground_y = int(SH * 0.69)

    if scene_spec.get("show_monster"):
        mcx = int(SW * min(0.66, float(scene_spec.get("monster_x", 0.58))))
        ms = scene_spec.get("monster_scale", 1.20)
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
    # Safe-zone horizontal anchors (strictly <= 68% x so faces NEVER enter the right 18% YouTube UI column!)
    positions = [0.43] if len(chars) == 1 else ([0.29, 0.57] if len(chars) == 2 else [0.22, 0.44, 0.65])
    if scene_spec.get("show_monster") and len(chars) == 1:
        positions = [0.30]
    for idx, cname in enumerate(chars[:3]):
        cx = int(SW * positions[idx])
        sc = scene_spec.get("char_scale", 1.30 if len(chars) == 1 else 1.12)
        expr = scene_spec.get("expression", "terror" if mood == "horror" else "goofy")
        pose = scene_spec.get("pose", "panic" if mood == "horror" else "laugh")
        tag = scene_spec.get("tag_values", {}).get(cname)
        tcol = (255, 42, 78) if mood == "horror" else ((255, 214, 72) if mood == "climax" else (90, 215, 255))
        _draw_volumetric_blocky_char(md, cx, ground_y + idx * 24, sc, cast_colors.get(cname, {}), expr, pose, tag=tag, tag_col=tcol)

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
    base_speed = float(voice_cfg.get("speed", 1.08))
    base_speed = max(1.05, min(1.10, base_speed))  # Enforce snappy 1.05x-1.10x narration pace
    provider = "kokoro-82m"
    if tts_elevenlabs(full_text, out_wav, voice_id=voice_cfg.get("elevenlabs_id", "pNInz6obpgDQGcFmaJgB")):
        provider = "elevenlabs"
    elif tts_openai(full_text, out_wav, voice=voice_cfg.get("openai_voice", "onyx"), speed=base_speed):
        provider = "openai-tts-1-hd"
    else:
        tts_kokoro(lines, out_wav, voice_spec=voice_cfg.get("kokoro_voice", "am_michael:0.55,am_onyx:0.45"), speed=base_speed, cues=cues)

    # Zero dead air: strip all leading silence, slow breaths, and gaps >0.18s via FFmpeg silenceremove
    trimmed = out_wav.with_suffix(".trim.wav")
    af_parts = [
        "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-38dB:stop_periods=-1:stop_duration=0.18:stop_threshold=-38dB"
    ]
    if provider == "elevenlabs":
        af_parts.append(f"atempo={base_speed:.4f}")
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-i", str(out_wav),
        "-af", ",".join(af_parts), "-ar", str(AUDIO_SR), "-ac", "1", str(trimmed)
    ], check=True)
    trimmed.replace(out_wav)

    dur = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(out_wav)
    ], text=True).strip())

    # Support BOTH 22-30s high-energy micro-parts AND 30-50s tight story parts (never pad/stretch!)
    if dur < 21.0 or dur > 50.5:
        target = 23.5 if dur < 21.0 else 48.0
        tempo = max(0.86, min(1.22, dur / target))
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

    toks = fallback_text.split()
    lens = [max(1, len(re.sub(r"[^a-zA-Z0-9]", "", w))) for w in toks]
    tot = sum(lens)
    t, out = 0.0, []
    for w, L in zip(toks, lens):
        d = duration * L / tot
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


def write_word_by_word_ass(
    words: list[tuple[str, float, float]],
    ass_path: Path,
    comment_trigger: str = "",
    total_dur: float = 40.0,
):
    """Build strict Shorts safe-zone 2-4 word active ASS subtitles + final 3.5s viewer comment-trigger.

    Strict Safe-Zone Margins (1080x1920):
      - MarginL=60, MarginR=210 -> x in [60, 870] (avoids right 18% like/comment/share buttons!)
      - ActiveCap MarginV=520 (bottom-aligned) -> y <= 1400 (avoids bottom 25% title/description!)
      - CommentPrompt MarginV=345 (top-aligned) -> y >= 345 (avoids top 12% icons + PART X/8 badge!)
    """
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ActiveCap,DejaVu Sans,74,&H00FFFFFF,&H004DE1FF,&H000A0A10,&H80000000,-1,0,0,0,100,100,1,0,1,8,3,2,60,210,520,1
Style: CommentPrompt,DejaVu Sans,48,&H004DE1FF,&H00FFFFFF,&H000A0A10,&HC0000000,-1,0,0,0,100,100,0,0,1,6,2,8,60,210,345,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # Group words into punchy 2-4 word visual chunks (never >4 words) breaking cleanly on punctuation
    chunks = []
    i = 0
    while i < len(words):
        rem = len(words) - i
        if rem >= 4 and sum(len(w[0]) for w in words[i:i + 4]) <= 20 and rem != 5:
            n = 4
        else:
            n = min(rem, 3)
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
            seg_end = ch[active_idx + 1][1] if active_idx + 1 < len(ch) else max(w_end + 0.06, w_start + 0.12)
            if seg_end <= w_start + 0.02:
                seg_end = w_start + 0.09
            rendered = []
            for j, (tok, _, _) in enumerate(ch):
                clean_tok = re.sub(r"[{}]", "", tok).upper()
                if j == active_idx:
                    rendered.append(f"{{\\c&H004DE1FF&\\fscx112\\fscy112}}{clean_tok}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}")
                else:
                    rendered.append(clean_tok)
            events.append(f"Dialogue: 0,{_ass_ts(w_start)},{_ass_ts(seg_end)},ActiveCap,,0,0,0,,{' '.join(rendered)}")

    if comment_trigger:
        clean_q = re.sub(r"[{}]", "", comment_trigger.strip())
        q_start = max(0.0, total_dur - 3.5)
        events.append(f"Dialogue: 1,{_ass_ts(q_start)},{_ass_ts(total_dur)},CommentPrompt,,0,0,0,,{clean_q}")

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


# ---------- 6. Smooth FFmpeg Ken Burns Motion + 3s Pattern Interrupts + 0.3s Punchline Beat ----------
PATTERN_INTERRUPT_STYLES = ("punch_zoom", "camera_shake", "red_flash", "freeze_frame")


def compute_scene_interrupts(cdur: float, spec: dict, idx: int) -> list[tuple[float, str]]:
    """Ensure NO static shot or slow zoom runs >3-4s uninterrupted; schedule beat interrupts every ~3.2s."""
    beats = []
    explicit_style = spec.get("pattern_interrupt")
    mood = spec.get("mood", "horror")

    def _pick_style(sub_idx: int) -> str:
        if explicit_style in PATTERN_INTERRUPT_STYLES and sub_idx == 0:
            return explicit_style
        if mood == "horror":
            return ("red_flash", "camera_shake", "punch_zoom")[(idx + sub_idx) % 3]
        if mood in ("comedy", "climax"):
            return ("freeze_frame", "punch_zoom", "camera_shake")[(idx + sub_idx) % 3]
        return PATTERN_INTERRUPT_STYLES[(idx + sub_idx) % len(PATTERN_INTERRUPT_STYLES)]

    if cdur > 3.5:
        t_mark = 3.2
        sub_i = 0
        while t_mark < cdur - 0.55:
            beats.append((round(t_mark, 2), _pick_style(sub_i)))
            t_mark += 3.2
            sub_i += 1
    elif explicit_style in PATTERN_INTERRUPT_STYLES and cdur > 1.4:
        beats.append((round(cdur * 0.52, 2), explicit_style))
    return beats


def build_scene_vf_chain(spec: dict, cdur: float, frames: int, idx: int) -> tuple[list[str], list[tuple[float, str]]]:
    """Build 2x-supersampled zoompan + 3-second visual pattern interrupt FFmpeg filter chain."""
    motion = spec.get("motion", ["zoom_in", "pan_right", "handheld_horror", "zoom_out", "pan_left", "handheld_horror"][idx % 6])
    interrupts = compute_scene_interrupts(cdur, spec, idx)

    # Dynamic frame index `t_on` supports brief comedic freeze-frame beat (0.45s = 13 frames)
    t_on = "on"
    z_boost = ""
    x_shake = ""
    y_shake = ""
    post_filters = []

    for bt, style in interrupts:
        bf = max(1, min(frames - 4, int(round(bt * TARGET_FPS))))
        if style == "punch_zoom":
            z_boost += f"+0.13*gte(on,{bf})"
        elif style == "camera_shake":
            bf_end = min(frames - 1, bf + 20)
            z_boost += f"+0.05*between(on,{bf},{bf_end})"
            x_shake += f"+26*between(on,{bf},{bf_end})*sin(on*1.9)"
            y_shake += f"+20*between(on,{bf},{bf_end})*cos(on*2.3)"
        elif style == "red_flash":
            t_end = min(cdur - 0.05, bt + 0.22)
            post_filters.append(f"colorbalance=rs=0.45:gs=-0.28:bs=-0.28:enable='between(t,{bt:.2f},{t_end:.2f})'")
            post_filters.append(f"eq=contrast=1.28:brightness=0.07:enable='between(t,{bt:.2f},{t_end:.2f})'")
            post_filters.append(f"rgbashift=rh=12:bh=-12:enable='between(t,{bt:.2f},{t_end:.2f})'")
        elif style == "freeze_frame":
            bf_end = min(frames - 1, bf + 13)  # 0.45s punchy comedic freeze-frame (well under freezedetect 3.5s)
            t_on = f"if(between(on,{bf},{bf_end}),{bf},{t_on})"
            z_boost += f"+0.12*between(on,{bf},{bf_end})"
            t_end = min(cdur - 0.05, bt + 0.45)
            post_filters.append(f"eq=saturation=1.28:contrast=1.18:enable='between(t,{bt:.2f},{t_end:.2f})'")

    if motion == "zoom_in":
        z_expr = f"1+0.12*({t_on}/{frames}){z_boost}"
        x_expr = f"iw/2-(iw/zoom/2){x_shake}"
        y_expr = f"ih/2-(ih/zoom/2){y_shake}"
    elif motion == "zoom_out":
        z_expr = f"1.12-0.11*({t_on}/{frames}){z_boost}"
        x_expr = f"iw/2-(iw/zoom/2){x_shake}"
        y_expr = f"ih/2-(ih/zoom/2){y_shake}"
    elif motion == "pan_right":
        z_expr = f"1.10{z_boost}"
        x_expr = f"(iw-iw/zoom)*({t_on}/{frames}){x_shake}"
        y_expr = f"ih/2-(ih/zoom/2){y_shake}"
    elif motion == "pan_left":
        z_expr = f"1.10{z_boost}"
        x_expr = f"(iw-iw/zoom)*(1-{t_on}/{frames}){x_shake}"
        y_expr = f"ih/2-(ih/zoom/2){y_shake}"
    else:  # handheld_horror
        z_expr = f"1.06+0.08*({t_on}/{frames}){z_boost}"
        x_expr = f"iw/2-(iw/zoom/2)+18*sin({t_on}*0.22){x_shake}"
        y_expr = f"ih/2-(ih/zoom/2)+14*cos({t_on}*0.29){y_shake}"

    zp = f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={TARGET_W}x{TARGET_H}:fps={TARGET_FPS}"

    vf_parts = [f"scale={TARGET_W*2}:{TARGET_H*2}:flags=lanczos"]
    if spec.get("camera_angle") == "dutch_tilt":
        vf_parts.append("rotate=3.2*PI/180:fillcolor=black@1,crop=iw*0.92:ih*0.92")
    vf_parts += [zp, "format=yuv420p"]
    # Sudden cinematic RGB-glitch scare at scene opening on horror cuts!
    if spec.get("transition") == "glitch":
        vf_parts.append("rgbashift=rh=16:bh=-16:rv=-6:bv=6:enable='lt(t,0.28)'")
        vf_parts.append("eq=brightness=0.22:contrast=1.35:enable='lt(t,0.16)'")
    vf_parts.extend(post_filters)
    return vf_parts, interrupts


def list_verified_royalty_free_tracks(category: str) -> list[Path]:
    """Return sorted list of CC0-verified audio tracks inside assets/audio/royalty_free/<category>/."""
    cat_dir = ROYALTY_FREE_DIR / category
    if not cat_dir.exists() or not LICENSE_MANIFEST_PATH.exists():
        return []
    manifest_files = json.loads(LICENSE_MANIFEST_PATH.read_text(encoding="utf-8")).get("verified_files", {})
    tracks = []
    for fp in sorted(cat_dir.iterdir()):
        if not fp.is_file() or fp.suffix.lower() not in (".mp3", ".wav", ".ogg", ".flac", ".m4a"):
            continue
        rel = str(fp.resolve().relative_to(ROYALTY_FREE_DIR))
        if rel in manifest_files:
            tracks.append(fp)
    return tracks


def pick_verified_royalty_free_track(category: str, seed: int = 0, preferred: str = None) -> Path:
    """Pick a verified CC0 audio file from assets/audio/royalty_free/<category>/ (rotates deterministically)."""
    tracks = list_verified_royalty_free_tracks(category)
    if not tracks:
        raise RuntimeError(
            f"No verified CC0 audio tracks found in assets/audio/royalty_free/{category}/! "
            f"Run scripts/generate_royalty_free_audio.py to populate verified CC0 assets."
        )
    if preferred:
        pref_name = Path(preferred).name.lower()
        for fp in tracks:
            if fp.name.lower() == pref_name or preferred.lower() in fp.name.lower():
                return fp
    return tracks[abs(seed) % len(tracks)]


def render_part_badge_png(label: str, out_png: Path):
    """Render a crisp 2x-supersampled high-contrast rounded pill badge (e.g. 'PART 3/8') for top-left safe zone."""
    text = (label or "PART 1/8").strip().upper()
    scale = 2
    font = ImageFont.truetype(FONT_BOLD, 34 * scale)
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    bb = td.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]

    pad_x, pad_y = 26 * scale, 16 * scale
    dot_r = 9 * scale
    dot_gap = 16 * scale
    w = pad_x * 2 + dot_r * 2 + dot_gap + tw + 12 * scale
    h = th + pad_y * 2 + 12 * scale

    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Soft drop shadow
    d.rounded_rectangle([6 * scale, 8 * scale, w - 2 * scale, h - 2 * scale], radius=h // 2, fill=(0, 0, 0, 130))
    # High-contrast dark pill with bright yellow accent border
    d.rounded_rectangle(
        [2 * scale, 2 * scale, w - 6 * scale, h - 8 * scale],
        radius=(h - 10 * scale) // 2,
        fill=(12, 12, 22, 228),
        outline=(255, 225, 77, 255),
        width=4 * scale,
    )
    cy = (h - 6 * scale) // 2
    dot_cx = pad_x + dot_r + 2 * scale
    d.ellipse([dot_cx - dot_r, cy - dot_r, dot_cx + dot_r, cy + dot_r], fill=(255, 58, 92, 255))
    tx = dot_cx + dot_r + dot_gap
    d.text((tx, cy), text, font=font, fill=(255, 255, 255, 255), anchor="lm")

    final = im.resize((w // scale, h // scale), Image.Resampling.LANCZOS)
    final.save(str(out_png), "PNG")


def derive_frame1_hook_text(part_spec: dict) -> str:
    """Return a punchy 3-5 word Frame-1 hook text (explicit or cleanly derived from title)."""
    explicit = str(part_spec.get("frame1_hook_text", "")).strip()
    if explicit:
        return explicit
    raw = str(part_spec.get("title", "Never open Door 99...")).strip()
    raw = re.sub(r"\(?Part\s*\d+/\d+[^)]*\)?", "", raw, flags=re.I)
    raw = re.sub(r"#[A-Za-z0-9_]+", "", raw).strip(" -!:")
    words = raw.split()[:5]
    return " ".join(words) if len(words) >= 2 else "Worst Roblox shift ever"


def render_frame1_hook_png(hook_text: str, out_png: Path, max_w: int = 800):
    """Render a high-contrast bold 3-5 word Frame-1 text hook PNG strictly inside the Shorts safe zone."""
    text = (hook_text or "WORST ROBLOX SHIFT EVER").strip().upper()
    scale = 2
    max_w_s = max_w * scale
    pad_x, pad_y = 28 * scale, 22 * scale

    # Auto-fit bold font size so text wraps cleanly to <=2 crisp lines strictly inside max_w
    chosen_font = None
    chosen_lines = [text]
    for fs in (58, 52, 46, 40):
        fnt = ImageFont.truetype(FONT_BOLD, fs * scale)
        tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        words = text.split()
        lines, cur = [], ""
        for w in words:
            cand = f"{cur} {w}".strip()
            bb = td.textbbox((0, 0), cand, font=fnt, stroke_width=6 * scale)
            if (bb[2] - bb[0]) <= (max_w_s - pad_x * 2) or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) <= 2:
            chosen_font, chosen_lines = fnt, lines
            break
    if chosen_font is None:
        chosen_font = ImageFont.truetype(FONT_BOLD, 38 * scale)

    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    line_boxes = [td.textbbox((0, 0), ln, font=chosen_font, stroke_width=6 * scale) for ln in chosen_lines]
    line_hs = [b[3] - b[1] for b in line_boxes]
    line_ws = [b[2] - b[0] for b in line_boxes]
    gap = 12 * scale
    box_w = min(max_w_s, max(line_ws) + pad_x * 2 + 12 * scale)
    box_h = sum(line_hs) + gap * max(0, len(chosen_lines) - 1) + pad_y * 2 + 12 * scale

    im = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # High-contrast dark backdrop card with vibrant yellow accent bar for instant mute-scroll legibility
    d.rounded_rectangle([4 * scale, 6 * scale, box_w - 2 * scale, box_h - 2 * scale], radius=24 * scale, fill=(0, 0, 0, 145))
    d.rounded_rectangle(
        [2 * scale, 2 * scale, box_w - 6 * scale, box_h - 8 * scale],
        radius=22 * scale,
        fill=(14, 12, 24, 218),
        outline=(255, 225, 77, 255),
        width=4 * scale,
    )
    y_cur = pad_y + 4 * scale
    for idx, (ln, lh) in enumerate(zip(chosen_lines, line_hs)):
        col = (255, 225, 77, 255) if idx == 0 else (255, 255, 255, 255)
        d.text(
            (box_w // 2, y_cur + lh // 2),
            ln,
            font=chosen_font,
            fill=col,
            anchor="mm",
            stroke_width=6 * scale,
            stroke_fill=(8, 8, 14, 255),
        )
        y_cur += lh + gap

    final = im.resize((box_w // scale, box_h // scale), Image.Resampling.LANCZOS)
    final.save(str(out_png), "PNG")


def select_cover_scene_index(scene_specs: list[dict]) -> int:
    """Pick the single most expressive, high-contrast scared or funny scene plate for Frame 1 cover shot."""
    if not scene_specs:
        return 0
    for idx, sc in enumerate(scene_specs):
        if sc.get("is_cover_shot"):
            return idx
    best_idx, best_score = 0, -1
    for idx, sc in enumerate(scene_specs):
        score = 0
        if sc.get("expression") in ("terror", "panic", "goofy"):
            score += 4
        if sc.get("show_monster"):
            score += 3
        if sc.get("mood") in ("climax", "horror", "comedy"):
            score += 2
        if sc.get("transition") == "glitch":
            score += 2
        if sc.get("background_easter_egg"):
            score += 1
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def compute_twist_timestamp_and_focus(
    scene_specs: list[dict],
    total_dur: float,
    xfade_d: float = 0.30,
    explicit_twist: float = None,
    explicit_focus: str = None,
) -> tuple[float, tuple[float, float]]:
    """Compute exact climax/comedic twist timestamp and safe-zone punch-zoom target (character reaction or Easter egg)."""
    n_scenes = max(1, len(scene_specs))
    base_d = (total_dur + (n_scenes - 1) * xfade_d) / n_scenes

    twist_idx = None
    for i, sc in enumerate(scene_specs):
        if sc.get("is_twist"):
            twist_idx = i
    if twist_idx is None:
        # Prefer the last comedy/climax scene cut after the buildup
        for i in range(n_scenes - 1, 0, -1):
            if scene_specs[i].get("mood") in ("climax", "comedy"):
                twist_idx = i
                break
    if twist_idx is None:
        twist_idx = max(1, n_scenes - 1)

    if explicit_twist is not None:
        twist_ts = float(explicit_twist)
    else:
        twist_ts = twist_idx * (base_d - xfade_d)
    # Clamp cleanly so horror buildup plays first AND >=1.4s remains after the 0.8s freeze-frame
    twist_ts = max(min(total_dur * 0.48, total_dur - 2.6), min(total_dur - 2.2, twist_ts))

    # Safe-zone focal targets (strictly inside left 82% & middle 63% vertical safe zone!)
    twist_scene = scene_specs[min(twist_idx, n_scenes - 1)]
    if explicit_focus == "easter_egg" or (explicit_focus is None and twist_scene.get("twist_focus") == "easter_egg"):
        focus_xy = (0.68, 0.50)
    else:
        focus_xy = (0.44, 0.44)
    return round(twist_ts, 3), focus_xy


def compute_punchline_mute_beats(
    scene_specs: list[dict],
    total_dur: float,
    xfade_d: float = 0.30,
    explicit_beat: float = None,
    twist_ts: float = None,
) -> list[float]:
    """Identify timestamps right before major jumpscares & comedic twist for a 0.30s music mute beat."""
    n_scenes = max(1, len(scene_specs))
    base_d = (total_dur + (n_scenes - 1) * xfade_d) / n_scenes
    raw_beats = []
    for i in range(1, n_scenes):
        sc = scene_specs[i]
        if sc.get("transition") == "glitch" or sc.get("mood") == "horror" or sc.get("punchline_beat"):
            raw_beats.append(i * (base_d - xfade_d))
    if twist_ts is not None:
        raw_beats.append(float(twist_ts))
    # Always place a 0.30s music-drop beat right before the delayed final 2-3s comedy twist/cliffhanger!
    final_beat = float(explicit_beat) if explicit_beat is not None else max(2.5, total_dur - 2.6)
    raw_beats.append(final_beat)

    # Sort and deduplicate beats within 1.0s of each other
    beats = []
    for ts in sorted(raw_beats):
        if ts < 0.45 or ts > total_dur - 0.15:
            continue
        if not beats or (ts - beats[-1]) >= 1.0:
            beats.append(round(ts, 3))
    return beats


def build_ambient_duck_filter(punchline_beats: list[float], mute_sec: float = 0.30, base_vol: str = "-18dB") -> str:
    """Build FFmpeg filter expression that mutes background music for 0.30s right before scares/punchlines."""
    if not punchline_beats:
        return f"volume={base_vol}"
    expr = "+".join(
        f"between(t,{max(0.0, ts - mute_sec):.3f},{ts:.3f})"
        for ts in punchline_beats
    )
    return f"volume={base_vol},volume=0:enable='{expr}'"


def compose_cinematic_video(
    scene_pngs: list[Path],
    scene_specs: list[dict],
    vo_wav: Path,
    horror_track: Path,
    comedy_track: Path,
    sfx_wav: Path,
    twist_sfx_track: Path,
    ass_path: Path,
    total_dur: float,
    out_mp4: Path,
    part_badge_label: str = "PART 1/8",
    frame1_hook_text: str = "",
    explicit_punchline_beat: float = None,
    explicit_twist_ts: float = None,
    twist_focus: str = None,
):
    """Compose 1080x1920 @ 30fps Short strictly inside YouTube Shorts UI Safe-Zone [56..880] x [240..1440]:
    - 3s visual pattern interrupts per scene + xfade/glitch transitions
    - Auto 0.8s freeze-frame punch-zoom at the twist timestamp + royalty-free record-scratch/impact SFX
    - Frame-1 Cover Shot (3 frames / 0.1s) + Frame-1 Bold Text Hook (first 1.50s, mute scroll-stopper)
    - Dynamic Audio Mood-Flipping (assets/audio/royalty_free/horror/ -> comedy/ at twist_ts + 0.3s mute beats)
    - Burned-in PART X/8 pill badge (56, 248) + animated 0%->100% progress bar (56, 1422, 820x10) + safe-zone ASS captions.
    """
    n_scenes = len(scene_pngs)
    xfade_d = 0.30
    base_d = (total_dur + (n_scenes - 1) * xfade_d) / n_scenes

    twist_ts_raw, (fx, fy) = compute_twist_timestamp_and_focus(
        scene_specs, total_dur, xfade_d=xfade_d, explicit_twist=explicit_twist_ts, explicit_focus=twist_focus
    )
    # Lock twist onto an exact frame boundary so 0.80s freeze-frame, audio mood-flip & twist SFX hit in lockstep
    freeze_frames = int(round(0.80 * TARGET_FPS))  # 24 frames = 0.80s
    total_frames = int(round(total_dur * TARGET_FPS))
    sf = max(30, min(total_frames - freeze_frames - 18, int(round(twist_ts_raw * TARGET_FPS))))
    twist_ts = round(sf / TARGET_FPS, 3)

    cover_idx_scene = select_cover_scene_index(scene_specs)
    hook_banner_text = (frame1_hook_text or "WORST ROBLOX SHIFT EVER").strip()

    with tempfile.TemporaryDirectory(prefix="cine_clips_") as td:
        tdir = Path(td)
        clip_paths = []
        for idx, (png, spec) in enumerate(zip(scene_pngs, scene_specs)):
            cdur = base_d
            frames = int(round(cdur * TARGET_FPS))
            vf_parts, _ = build_scene_vf_chain(spec, cdur, frames, idx)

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

        # Render 3-frame (0.10s) high-contrast Frame-1 Cover Shot for Shorts feed grid
        cover_mp4 = tdir / "cover_shot.mp4"
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y",
            "-loop", "1", "-i", str(scene_pngs[cover_idx_scene]),
            "-vf", (
                f"scale={int(TARGET_W * 1.06)}:{int(TARGET_H * 1.06)}:flags=lanczos,"
                f"crop={TARGET_W}:{TARGET_H},eq=contrast=1.10:saturation=1.14:brightness=0.02,format=yuv420p"
            ),
            "-frames:v", "3", "-r", str(TARGET_FPS),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p",
            str(cover_mp4),
        ], check=True)

        # Render crisp 2x-supersampled PART X/8 pill badge & Frame-1 Bold Text Hook PNG (strictly inside safe zone!)
        badge_png = tdir / "part_badge.png"
        render_part_badge_png(part_badge_label, badge_png)
        hook_png = tdir / "frame1_hook.png"
        render_frame1_hook_png(hook_banner_text, hook_png, max_w=SAFE_W - 24)

        # Assemble FFmpeg inputs
        inputs = []
        for cp in clip_paths:
            inputs += ["-i", str(cp)]
        cover_in = len(clip_paths)
        badge_in = cover_in + 1
        hook_in = cover_in + 2
        vo_idx = cover_in + 3
        horror_idx = cover_in + 4
        comedy_idx = cover_in + 5
        sfx_idx = cover_in + 6
        twist_sfx_idx = cover_in + 7
        inputs += [
            "-i", str(cover_mp4),
            "-i", str(badge_png),
            "-i", str(hook_png),
            "-i", str(vo_wav),
            "-stream_loop", "-1", "-i", str(horror_track),
            "-stream_loop", "-1", "-i", str(comedy_track),
            "-i", str(sfx_wav),
            "-i", str(twist_sfx_track),
        ]

        fc = []
        prev = "[0:v]"
        offset = base_d - xfade_d
        for i in range(1, len(clip_paths)):
            tr = "fadewhite" if scene_specs[i].get("transition") == "glitch" else "fade"
            out_lbl = f"[v{i}]"
            fc.append(f"{prev}[{i}:v]xfade=transition={tr}:duration={xfade_d:.2f}:offset={offset:.3f}{out_lbl}")
            prev = out_lbl
            offset += base_d - xfade_d

        # Auto 0.80s freeze-frame sharp punch-zoom at twist_ts (exact frame sf, zero drift)
        fc.append(f"{prev}fps={TARGET_FPS},setpts=PTS-STARTPTS,split=3[vp1][vpf][vp2]")
        fc.append(f"[vp1]trim=start_frame=0:end_frame={sf},setpts=PTS-STARTPTS[v_pre]")
        fc.append(
            f"[vpf]trim=start_frame={sf}:end_frame={sf + 1},setpts=PTS-STARTPTS,"
            f"scale={TARGET_W * 2}:{TARGET_H * 2}:flags=lanczos,"
            f"zoompan=z='min(1.30,1.08+0.011*on)':x='iw*{fx:.2f}-(iw/zoom/2)':y='ih*{fy:.2f}-(ih/zoom/2)':"
            f"d={freeze_frames}:s={TARGET_W}x{TARGET_H}:fps={TARGET_FPS},"
            f"eq=contrast=1.18:saturation=1.24,format=yuv420p,setpts=PTS-STARTPTS[v_freeze]"
        )
        fc.append(f"[vp2]trim=start_frame={sf + freeze_frames},setpts=PTS-STARTPTS[v_post]")
        fc.append("[v_pre][v_freeze][v_post]concat=n=3:v=1:a=0[v_twisted]")

        # Insert 3-frame (0.10s) Cover Shot as Frame 1 (seamless loop, zero black fades)
        fc.append(f"[{cover_in}:v]fps={TARGET_FPS},format=yuv420p,setpts=PTS-STARTPTS[v_cov]")
        fc.append("[v_twisted]trim=start_frame=3,setpts=PTS-STARTPTS[v_body]")
        fc.append("[v_cov][v_body]concat=n=2:v=1:a=0[v_with_cov]")

        # Whisper 2-4 word ASS captions + final 3.5s comment_trigger (strictly inside safe zone)
        ass_escaped = str(ass_path).replace("\\", "\\\\").replace(":", "\\:")
        fc.append(f"[v_with_cov]ass={ass_escaped}[v_caps]")

        # Strict YouTube Shorts UI Safe-Zone Overlays (avoid top 12% [<240], bottom 25% [>1440], right 18% [>880]):
        #   - PART X/8 pill badge: x=56, y=248
        #   - Frame-1 bold 3-5 word hook banner (0.00s..1.50s): centered inside [56..880], y=345
        #   - Animated bottom safe-zone progress bar (0%->100%): x=56, y=1422, size=820x10
        badge_x, badge_y = SAFE_LEFT, SAFE_TOP + 8
        hook_y = SAFE_TOP + 105
        pbar_w, pbar_h = SAFE_W - 4, 10
        pbar_x, pbar_y = SAFE_LEFT, SAFE_BOTTOM - 18

        fc.append(f"[v_caps][{badge_in}:v]overlay=x={badge_x}:y={badge_y}[v_badged]")
        fc.append(
            f"[v_badged][{hook_in}:v]overlay=x='{SAFE_LEFT}+({SAFE_W}-w)/2':y={hook_y}:enable='between(t,0,1.50)'[v_hooked]"
        )
        fc.append(f"color=c=0x0A0A12@0.58:s={pbar_w}x{pbar_h}:r={TARGET_FPS}:d={total_dur:.3f},format=rgba[pb_bg]")
        fc.append(f"color=c=0xFFE14D:s={pbar_w}x{pbar_h}:r={TARGET_FPS}:d={total_dur:.3f},format=rgba[pb_fg]")
        fc.append(f"[pb_bg][pb_fg]overlay=x='-w+(w*min(t/{total_dur:.3f},1))':y=0:shortest=1[pb_bar]")
        fc.append(f"[v_hooked][pb_bar]overlay=x={pbar_x}:y={pbar_y}:shortest=1,format=yuv420p[vout]")

        # Dynamic Horror -> Comedy Mood-Flip at twist_ts + 0.30s mute beats + Twist SFX
        punchline_beats = compute_punchline_mute_beats(
            scene_specs, total_dur, xfade_d=xfade_d, explicit_beat=explicit_punchline_beat, twist_ts=twist_ts
        )
        horror_beats = [b for b in punchline_beats if b <= twist_ts + 0.02]
        horror_duck = build_ambient_duck_filter(horror_beats, mute_sec=0.30, base_vol="-18dB")
        comedy_dur = max(0.5, total_dur - twist_ts + 0.25)
        twist_ms = int(round(twist_ts * 1000))

        fc.append(
            f"[{vo_idx}:a]loudnorm=I=-14:TP=-2:LRA=8,volume=-6dB[va];"
            f"[{horror_idx}:a]aresample={AUDIO_SR},aformat=channel_layouts=mono,atrim=0:{twist_ts:.3f},asetpts=PTS-STARTPTS,{horror_duck}[m_hor];"
            f"[{comedy_idx}:a]aresample={AUDIO_SR},aformat=channel_layouts=mono,atrim=0:{comedy_dur:.3f},asetpts=PTS-STARTPTS,volume=-17dB[m_com];"
            f"[m_hor][m_com]concat=n=2:v=0:a=1[aa];"
            f"[{sfx_idx}:a]aresample={AUDIO_SR},aformat=channel_layouts=mono,volume=-9dB[sa];"
            f"[{twist_sfx_idx}:a]aresample={AUDIO_SR},aformat=channel_layouts=mono,adelay={twist_ms}:all=1,volume=-7dB[tsa];"
            f"[va][aa][sa][tsa]amix=inputs=4:duration=first:normalize=0,alimiter=limit=0.92:attack=5:release=50[aout]"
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
    return {
        "cover_scene_index": cover_idx_scene,
        "frame1_hook_text": hook_banner_text,
        "twist_timestamp_sec": twist_ts,
        "twist_focus_xy": [fx, fy],
        "part_badge": part_badge_label,
        "safe_zone_box": {"left": SAFE_LEFT, "right": SAFE_RIGHT, "top": SAFE_TOP, "bottom": SAFE_BOTTOM},
    }


# ---------- 7. Strict Local Validation (ffprobe + zero dead air + visual glitch/freeze check) ----------
def validate_video(mp4_path: Path) -> tuple[bool, list[str], dict]:
    """Run strict local validation; returns (ok, errors, metrics)."""
    errors = []
    metrics = {}
    if not mp4_path.exists() or mp4_path.stat().st_size < 1_000_000:
        return False, ["File missing or unexpectedly small (<1 MB)"], metrics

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

    # Supports BOTH 22-30s high-energy micro-parts AND 30-50s standard parts (strictly 20.0..52.0s; never padded!)
    if dur < 20.0 or dur > 52.0:
        errors.append(f"Duration {dur:.2f}s outside [20.0, 52.0]s window (22-30s micro-parts or 30-50s tight parts)")

    # Zero dead air check (rejects any silence >= 1.2s)
    sil = subprocess.run([
        "ffmpeg", "-i", str(mp4_path),
        "-af", "silencedetect=noise=-38dB:d=1.2",
        "-f", "null", "-"
    ], capture_output=True, text=True)
    sil_matches = re.findall(r"silence_duration:\s*([0-9.]+)", sil.stderr)
    bad_silences = [float(x) for x in sil_matches if float(x) >= 1.2]
    if bad_silences:
        errors.append(f"Detected dead air / silent gap(s) >= 1.2s: {bad_silences}s")

    # Blackout / frozen-frame visual glitch check
    vis = subprocess.run([
        "ffmpeg", "-i", str(mp4_path),
        "-vf", "blackdetect=d=0.4:pix_th=0.08,freezedetect=n=0.0004:d=3.5",
        "-f", "null", "-"
    ], capture_output=True, text=True)
    if "black_duration:" in vis.stderr:
        errors.append("Detected black screen glitch >= 0.4s")
    if "freeze_duration:" in vis.stderr:
        errors.append("Detected frozen/stalled frame block >= 3.5s")

    return len(errors) == 0, errors, metrics


def render_short_with_retries(part_spec: dict, out_mp4: Path, max_retries: int = 3, contact_sheet: Path = None) -> dict:
    """Render one Short end-to-end and automatically retry up to max_retries if validation fails."""
    # Select verified CC0 mood-flipping & twist SFX tracks from assets/audio/royalty_free/{horror,comedy,sfx}/
    track_seed = abs(hash(part_spec.get("title", out_mp4.name)))
    horror_track = pick_verified_royalty_free_track("horror", seed=track_seed, preferred=part_spec.get("horror_track"))
    comedy_track = pick_verified_royalty_free_track("comedy", seed=track_seed, preferred=part_spec.get("comedy_track"))
    twist_sfx_track = pick_verified_royalty_free_track("sfx", seed=track_seed, preferred=part_spec.get("twist_sfx", "record_scratch"))

    resolved_audio_sources = list(part_spec.get("audio_sources", []))
    for fp in (horror_track, comedy_track, twist_sfx_track):
        rel = str(fp.resolve().relative_to(ROOT))
        if rel not in resolved_audio_sources:
            resolved_audio_sources.append(rel)
    if "procedural://sfx_scene_impacts" not in resolved_audio_sources:
        resolved_audio_sources.append("procedural://sfx_scene_impacts")

    # Mandatory Monetization Guardrail 1: Copyright-Safe Audio Check (aborts immediately on unverified source)
    audio_ok, audio_errs = validate_audio_sources(resolved_audio_sources)
    if not audio_ok:
        raise RuntimeError(f"COPYRIGHT-SAFE AUDIO GUARDRAIL ABORT for {out_mp4.name}: {audio_errs}")

    # Mandatory Monetization Guardrail 2: Anti-Repetition & Unique Hook Check
    hook_ok, hook_errs = validate_hook_uniqueness(part_spec, check_registry=True)
    if not hook_ok:
        raise RuntimeError(f"ANTI-REPETITION GUARDRAIL ABORT for {out_mp4.name}: {hook_errs}")

    # Mandatory Viral Retention & Growth Guardrail 3
    ret_ok, ret_errs = validate_viral_retention(part_spec)
    if not ret_ok:
        raise RuntimeError(f"VIRAL RETENTION GUARDRAIL ABORT for {out_mp4.name}: {ret_errs}")

    clean_lines, cues, word_count = parse_script_lines(part_spec["lines"])
    scenes, chosen_easter_egg = ensure_hidden_easter_egg(part_spec, clean_lines)
    if not (4 <= len(scenes) <= 6):
        raise ValueError(f"Expected 4-6 scenes per Short (4-5 for micro-parts, 5-6 for standard), got {len(scenes)}")

    char_seeds, cast_colors, recurring_ids = resolve_cast_from_registry(part_spec)
    voice_cfg = part_spec.get("voice", {})
    comment_trigger = part_spec.get("comment_trigger", "")
    explicit_punchline_beat = part_spec.get("punchline_beat_sec")
    explicit_twist_ts = part_spec.get("twist_timestamp_sec")
    twist_focus = part_spec.get("twist_focus")

    part_num = int(part_spec.get("part", 1))
    total_parts = int(part_spec.get("total_parts", 8))
    part_badge_label = str(part_spec.get("part_badge", f"PART {part_num}/{total_parts}")).upper()
    frame1_hook = derive_frame1_hook_text(part_spec)

    for attempt in range(1, max_retries + 1):
        t0 = time.time()
        print(f"=== Rendering {out_mp4.name} ({part_badge_label}, attempt {attempt}/{max_retries}, {word_count} words, {len(scenes)} scenes, cast={recurring_ids}) ===", flush=True)
        with tempfile.TemporaryDirectory(prefix="short_build_") as td:
            wdir = Path(td)
            # 1. Scene Plates (with characters.json seeds + hidden visual easter egg)
            scene_pngs = []
            for idx, sc in enumerate(scenes):
                prompt = build_scene_prompt(sc, char_seeds)
                png = wdir / f"plate_{idx:02d}.png"
                if not generate_openai_image(prompt, png):
                    render_local_cinematic_plate(sc, cast_colors, png)
                scene_pngs.append(png)

            # 2. Expressive Voiceover (1.05x-1.10x + FFmpeg silenceremove zero dead air; 22-30s micro or 30-50s standard)
            vo_wav = wdir / "vo.wav"
            provider, vo_dur = generate_voiceover(clean_lines, vo_wav, voice_cfg, cues=cues)
            # Tight 0.12s loop seam so final line loops seamlessly straight back into word 1!
            total_dur = max(21.0, min(51.0, vo_dur + 0.12))

            # 3. Whisper Frame-Accurate 2-4 Word Safe-Zone ASS Captions + Final Comment Trigger
            words = extract_whisper_words(vo_wav, " ".join(clean_lines), vo_dur)
            ass_path = wdir / "captions.ass"
            write_word_by_word_ass(words, ass_path, comment_trigger=comment_trigger, total_dur=total_dur)

            # 4. Copyright-Safe Procedural Scene-Cut SFX (music uses verified horror/ -> comedy/ mood-flip!)
            seg_len = total_dur / len(scenes)
            cut_meta = [{"start": i * seg_len, "mood": sc.get("mood", "horror"), "transition": sc.get("transition", "fade")} for i, sc in enumerate(scenes)]
            amb_wav = wdir / "ambient.wav"
            sfx_wav = wdir / "sfx.wav"
            generate_ambient_and_sfx(total_dur, cut_meta, amb_wav, sfx_wav)

            # 5. Compose 1080x1920 @ 30fps strictly inside YouTube Shorts UI Safe Zone
            compose_meta = compose_cinematic_video(
                scene_pngs, scenes, vo_wav, horror_track, comedy_track, sfx_wav, twist_sfx_track,
                ass_path, total_dur, out_mp4,
                part_badge_label=part_badge_label,
                frame1_hook_text=frame1_hook,
                explicit_punchline_beat=explicit_punchline_beat,
                explicit_twist_ts=explicit_twist_ts,
                twist_focus=twist_focus,
            )

        # 6. Strict Local Validation
        ok, errs, metrics = validate_video(out_mp4)
        metrics["tts_provider"] = provider
        metrics["word_count"] = word_count
        metrics["recurring_cast"] = recurring_ids
        metrics["hidden_easter_egg"] = chosen_easter_egg
        metrics["audio_sources"] = resolved_audio_sources
        metrics.update(compose_meta)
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
        "part": 3,
        "total_parts": 8,
        "pacing_mode": "micro",
        "game_world_theme": "work_at_a_pizza_place",
        "title_formula": "rule_warning",
        "frame1_hook_text": "Worst Roblox shift ever",
        "mini_payoff": "Bloop accidentally defeats the freezer lock with a frozen pepperoni frisbee before the shadow boss arrives.",
        "shareable_duo_moment": "Bloop panics and accidentally locks Inspector Brix outside the pizzeria freezer while Mort critiques his aim.",
        "title": "Never Work the 3 AM Roblox Pizza Shift! Part 3/8 #Shorts",
        "description": "Bloop locks Inspector Brix outside the Work at a Pizza Place freezer while Mort the ghost refuses to work overtime. Would you open the freezer door or log off? #RobloxHorror #RobloxStories #Shorts",
        "hook_style": "mid_action_panic",
        "hook_keyword": "pizza shift",
        "comment_trigger": "Would you open the freezer or log off?",
        "recurring_cast": ["Bloop", "Mort", "Inspector Brix"],
        "twist_sfx": "record_scratch.mp3",
        "audio_sources": [
            "assets/audio/royalty_free/horror/tense_sub_drone.mp3",
            "assets/audio/royalty_free/comedy/goofy_pizzicato_bounce.mp3",
            "assets/audio/royalty_free/sfx/record_scratch.mp3",
            "procedural://sfx_scene_impacts",
        ],
        "voice": {"openai_voice": "onyx", "kokoro_voice": "am_michael:0.55,am_onyx:0.45", "speed": 1.08},
        "lines": [
            "[panicked] you never work a midnight Roblox pizza shift alone!",
            "[whispering] Bloop slammed the freezer door to hide, accidentally locking Inspector Brix outside while Mort the purple ghost sighed.",
            "[laughing] Bloop tossed a frozen pepperoni like a frisbee, smashed the emergency latch, and popped the oven open!",
            "[dramatic] Every kitchen bulb exploded pitch black as the twelve-foot oven shadow crawled straight out!",
            "[screaming] Bloop jammed a traffic cone onto its head and bolted for the exit, and that's why"
        ],
        "scenes": [
            {"mood": "suspense", "motion": "zoom_in", "pattern_interrupt": "punch_zoom", "transition": "fade", "characters": ["Bloop", "Inspector Brix"], "expression": "suspense", "pose": "idle", "visual_prompt": "Bloop peeking cautiously into a dark haunted Roblox Work at a Pizza Place kitchen at 3 AM", "expression_prompt": "wide suspicious squinting eyes, tense eyebrows", "setting_prompt": "dimly lit voxel pizzeria kitchen with glowing red oven dials"},
            {"mood": "horror", "motion": "handheld_horror", "pattern_interrupt": "red_flash", "transition": "glitch", "characters": ["Bloop", "Mort"], "show_monster": True, "expression": "terror", "pose": "panic", "background_easter_egg": "a tiny shadowy monster casually holding a slice of pepperoni pizza in the far background", "visual_prompt": "Mort the sarcastic purple ghost checking his watch while Bloop accidentally locks Inspector Brix outside the freezer", "expression_prompt": "extreme terror on Bloop, half-lidded unimpressed boredom on Mort", "setting_prompt": "volumetric dark fog kitchen with purple and crimson supernatural rim light"},
            {"mood": "comedy", "motion": "pan_right", "pattern_interrupt": "freeze_frame", "transition": "fade", "characters": ["Bloop"], "expression": "goofy", "pose": "slip", "visual_prompt": "hilarious mid-air Roblox physics fail tossing a frozen pepperoni frisbee straight into the emergency latch", "expression_prompt": "unhinged goofy grin, crossed eyes, tongue sticking out mid-slip", "setting_prompt": "warm flickering pizzeria counter with chaotic comic motion"},
            {"mood": "horror", "motion": "zoom_in", "pattern_interrupt": "red_flash", "transition": "glitch", "is_cover_shot": True, "characters": ["Bloop", "Mort"], "show_monster": True, "monster_x": 0.56, "monster_scale": 1.30, "expression": "panic", "pose": "panic", "visual_prompt": "giant grinning shadow monster crawling out of the pizza oven while Mort deadpans beside it", "expression_prompt": "extreme terror, arms flailing wildly", "setting_prompt": "intense crimson supernatural glow through dense fog"},
            {"mood": "climax", "motion": "zoom_out", "pattern_interrupt": "punch_zoom", "transition": "fade", "is_twist": True, "characters": ["Bloop", "Inspector Brix"], "show_monster": True, "monster_x": 0.62, "expression": "goofy", "pose": "hero", "visual_prompt": "Bloop jamming a bright orange traffic cone onto the giant shadow monster's head in a chaotic cliffhanger", "expression_prompt": "chaotic panicked grin, eyes wide", "setting_prompt": "golden-red dramatic backlight through dusty volumetric haze"},
        ],
    }


def main():
    load_dotenv_into_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke-test", action="store_true", help="Render & validate 1 cinematic 1080x1920 30fps Short + QA sheet")
    ap.add_argument("--batch-spec", default=None, help="Path to JSON array of part specs to render")
    ap.add_argument("--out-dir", default=None, help="Output directory for rendered MP4s")
    ap.add_argument("--no-stitch", action="store_true", help="Skip auto-stitching 16:9 Full Story compilations after batch render")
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

        # Auto-stitch Parts 1-8 of each story into 16:9 (1920x1080) Full Story compilations!
        if not args.no_stitch and (out_dir / "batch_metadata.json").exists():
            stitch_script = ROOT / "scripts" / "stitch_full_stories.py"
            if stitch_script.exists():
                print("AUTO-STITCHING 16:9 FULL STORY COMPILATIONS...", flush=True)
                subprocess.run([sys.executable, str(stitch_script), "--batch-dir", str(out_dir)], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
